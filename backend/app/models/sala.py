import hashlib
import random
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
)
from sqlalchemy import false as sa_false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, agora_utc, como_utc
from app.models.enums import SituacaoSala

if TYPE_CHECKING:
    from app.models.aluno import Aluno
    from app.models.professor import Professor
    from app.models.questao import Questao


CURSOS_PADRAO = [
    "Análise e Desenvolvimento de Sistemas (ADS)",
    "Engenharia de Software",
    "Engenharia da Computação",
]
# Tipo da atividade:
# - "individual": maratona individual (placar ICPC, penalidade, anti-cheat);
# - "equipe": maratona em equipe, um computador por equipe (o "aluno" da sala é a equipe,
#   e os membros ficam em MembroEquipe);
# - "classe": aula com atividades, individual, sem penalidade, sem placar e sem anti-cheat.
TIPOS_SALA = ("individual", "equipe", "classe")
EQUIPE_MIN_PADRAO = 2
EQUIPE_MAX_PADRAO = 3
# A sala aceita alunos (sala de espera) a partir de X minutos antes do início agendado.
ENTRADA_ANTECEDENCIA_MIN = 30


class Sala(Base, TimestampMixin):
    __tablename__ = "salas"
    __table_args__ = (
        CheckConstraint("duracao_minutos > 0", name="ck_sala_duracao"),
        CheckConstraint("max_tentativas >= 1", name="ck_sala_tentativas"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(6), unique=True, index=True)
    # Senha da sala (mesmo formato do código). Fica visível ao professor para ele informar à turma.
    senha: Mapped[str] = mapped_column(String(6))
    nome: Mapped[str] = mapped_column(String(120))
    professor_id: Mapped[int] = mapped_column(ForeignKey("professores.id", ondelete="RESTRICT"))

    inicio_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))  # sempre UTC
    duracao_minutos: Mapped[int]
    ativa: Mapped[bool] = mapped_column(default=False)
    max_tentativas: Mapped[int] = mapped_column(SmallInteger, default=3)
    # Nº de infrações que bloqueia o aluno automaticamente (None = só pausa, nunca bloqueia).
    max_infracoes: Mapped[int | None] = mapped_column(SmallInteger, default=None)
    # True: após uma infração, só o professor pode despausar o aluno (o navegador não é confiável).
    exigir_liberacao_professor: Mapped[bool] = mapped_column(default=False)
    # Cada aluno vê as questões numa ordem própria (a 1ª, de aquecimento, fica fixa). Ver ordem_do_aluno.
    embaralhar_questoes: Mapped[bool] = mapped_column(default=True, server_default=sa_false())
    # A 1ª questão é só para aprender a usar o sistema: não entra na nota nem nas "resolvidas".
    primeira_aquecimento: Mapped[bool] = mapped_column(default=True, server_default=sa_false())
    encerrada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # encerramento manual
    # Rascunho: em preparação, invisível para os alunos (código e senha não funcionam).
    rascunho: Mapped[bool] = mapped_column(default=False, server_default=sa_false())
    # Cursos que o aluno pode escolher no cadastro.
    cursos: Mapped[list[str]] = mapped_column(JSON, default=lambda: list(CURSOS_PADRAO))
    tipo: Mapped[str] = mapped_column(String(20), default="individual", server_default="individual")
    # Tamanho das equipes (só no tipo "equipe"), contando quem cadastra.
    equipe_min: Mapped[int | None] = mapped_column(SmallInteger)
    equipe_max: Mapped[int | None] = mapped_column(SmallInteger)
    # Local da prova: só entra quem estiver a até geo_raio_m metros deste ponto. None = sem restrição.
    geo_lat: Mapped[float | None] = mapped_column(Float)
    geo_lng: Mapped[float | None] = mapped_column(Float)
    geo_raio_m: Mapped[int | None] = mapped_column(Integer)
    geo_descricao: Mapped[str | None] = mapped_column(String(200))  # ex.: "Ceuma Renascença, São Luís - MA"

    @property
    def em_equipe(self) -> bool:
        return self.tipo == "equipe"

    @property
    def classe(self) -> bool:
        """Aula: sem penalidade, sem placar e sem anti-cheat."""
        return self.tipo == "classe"

    @property
    def exige_localizacao(self) -> bool:
        return self.geo_lat is not None and self.geo_lng is not None and bool(self.geo_raio_m)

    professor: Mapped["Professor"] = relationship(back_populates="salas")
    questoes: Mapped[list["SalaQuestao"]] = relationship(
        back_populates="sala", cascade="all, delete-orphan", order_by="SalaQuestao.ordem"
    )
    alunos: Mapped[list["Aluno"]] = relationship(back_populates="sala")

    # Quando o "envio final automático" rodou (ver app/services/envio_final.py). Reabrir zera.
    envio_final_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)

    @property
    def fim_em(self) -> datetime:
        fim = como_utc(self.inicio_em) + timedelta(minutes=self.duracao_minutos)
        if self.encerrada_em is not None:
            return min(fim, como_utc(self.encerrada_em))
        return fim

    @property
    def abre_em(self) -> datetime:
        """Quando a entrada dos alunos é liberada (sala de espera)."""
        return como_utc(self.inicio_em) - timedelta(minutes=ENTRADA_ANTECEDENCIA_MIN)

    @property
    def id_aquecimento(self) -> int | None:
        """questao_id da questão de aquecimento (a 1ª), se a sala usa essa regra e tem mais de uma."""
        if not self.primeira_aquecimento or len(self.questoes) < 2:
            return None
        return min(self.questoes, key=lambda sq: sq.ordem).questao_id

    @property
    def total_que_vale(self) -> int:
        """Quantas questões entram na nota."""
        return len(self.questoes) - (1 if self.id_aquecimento is not None else 0)

    def aceita_entrada(self, agora: datetime | None = None) -> bool:
        agora = agora or agora_utc()
        sit = self.situacao(agora)
        return sit is SituacaoSala.EM_ANDAMENTO or (sit is SituacaoSala.AGUARDANDO and agora >= self.abre_em)

    def situacao(self, agora: datetime | None = None) -> SituacaoSala:
        agora = agora or agora_utc()
        if self.rascunho:
            return SituacaoSala.RASCUNHO
        if not self.ativa:
            return SituacaoSala.INATIVA
        if agora < como_utc(self.inicio_em):
            return SituacaoSala.AGUARDANDO
        if self.encerrada_em is not None and agora >= como_utc(self.encerrada_em):
            return SituacaoSala.ENCERRADA
        if agora >= self.fim_em:
            return SituacaoSala.ENCERRADA
        return SituacaoSala.EM_ANDAMENTO


class SalaQuestao(Base):
    """Associação N:N Sala x Questão, com a ordem da questão na prova (exibida como 1, 2, 3...)."""

    __tablename__ = "sala_questoes"
    __table_args__ = (UniqueConstraint("sala_id", "ordem", name="uq_sala_ordem"),)

    sala_id: Mapped[int] = mapped_column(ForeignKey("salas.id", ondelete="CASCADE"), primary_key=True)
    questao_id: Mapped[int] = mapped_column(ForeignKey("questoes.id", ondelete="RESTRICT"), primary_key=True)
    ordem: Mapped[int] = mapped_column(SmallInteger)

    sala: Mapped["Sala"] = relationship(back_populates="questoes")
    questao: Mapped["Questao"] = relationship()

    @property
    def numero(self) -> int:
        return self.ordem + 1


def ordem_do_aluno(sala: "Sala", aluno_id: int, associacoes: list["SalaQuestao"]) -> list["SalaQuestao"]:
    """Ordem das questões PARA ESTE ALUNO.

    Com embaralhar_questoes, a 1ª questão (aquecimento/tutorial) fica fixa e as demais são
    embaralhadas com uma semente (sala, aluno): a mesma ordem a cada recarga e em qualquer
    computador, e diferente entre colegas. O aluno vê os números 1, 2, 3... nesta ordem; o
    professor continua vendo a numeração original da sala.
    """
    lista = sorted(associacoes, key=lambda sq: sq.ordem)
    if not sala.embaralhar_questoes or len(lista) <= 2:
        return lista
    semente = int.from_bytes(hashlib.sha256(f"{sala.id}:{aluno_id}".encode()).digest()[:8], "big")
    resto = lista[1:]
    random.Random(semente).shuffle(resto)
    return [lista[0], *resto]
