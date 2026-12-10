from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, SmallInteger, String, UniqueConstraint
from sqlalchemy import false as sql_false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, enum_col
from app.models.enums import Faixa

if TYPE_CHECKING:
    from app.models.sala import Sala
    from app.models.submissao import Infracao, Submissao


class Aluno(Base, TimestampMixin):
    """Participante de UMA sala (o cadastro é por sala, estilo Kahoot).

    Na maratona em equipe, o participante é a EQUIPE: nome_completo é o nome da equipe, ra/curso/
    período são do membro que cadastrou (o 1º), e todos os membros ficam em `membros`."""

    __tablename__ = "alunos"
    __table_args__ = (
        UniqueConstraint("sala_id", "ra", name="uq_aluno_sala_ra"),
        CheckConstraint("periodo BETWEEN 1 AND 20", name="ck_aluno_periodo"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    sala_id: Mapped[int] = mapped_column(ForeignKey("salas.id", ondelete="CASCADE"), index=True)
    nome_completo: Mapped[str] = mapped_column(String(150))
    ra: Mapped[str] = mapped_column(String(30))
    curso: Mapped[str] = mapped_column(String(120))
    periodo: Mapped[int] = mapped_column(SmallInteger)
    faixa: Mapped[Faixa] = mapped_column(enum_col(Faixa))
    # Faixa preta é marcada JUNTO com branca/amarela/azul (não as substitui).
    faixa_preta: Mapped[bool] = mapped_column(default=False, server_default=sql_false())

    # SHA-256 do token de sessão (o token puro fica só no navegador do aluno).
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    pausado: Mapped[bool] = mapped_column(default=False)  # anti-cheat: pausa após infração
    bloqueado: Mapped[bool] = mapped_column(default=False)  # bloqueio definitivo (professor/limite)
    # Por que foi bloqueado: justificativa da equipe ou o resumo do bloqueio automático.
    motivo_bloqueio: Mapped[str | None] = mapped_column(String(500))
    # Reentrada (trocou de computador/navegador): o professor gera um código de USO ÚNICO e o
    # entrega pessoalmente ao aluno. Sem ele, ninguém entra com o RA de quem já está cadastrado.
    reentrada_liberada: Mapped[bool] = mapped_column(default=False)
    reentrada_codigo_hash: Mapped[str | None] = mapped_column(String(64))
    reentrada_expira_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Chave do "modo offline": assina (HMAC) o arquivo de envios feitos sem internet.
    # Só o navegador do aluno e o servidor a conhecem.
    chave_offline: Mapped[str] = mapped_column(String(64))
    # Fim da prova PARA ESTE ALUNO: resolveu/esgotou todas as questões ou entregou antes do tempo.
    finalizado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # A prova DESTE aluno foi encerrada pelo professor/monitor (e não entregue por ele).
    encerrado_pela_equipe: Mapped[bool] = mapped_column(default=False, server_default=sql_false())
    # Justificativa de quem encerrou a prova deste aluno (aparece para ele e na auditoria).
    motivo_encerramento: Mapped[str | None] = mapped_column(String(500))
    # Nota dada pelo professor/monitor depois de revisar os envios (0 a 10). None = ainda não avaliado.
    # A nota "automática" (questões aceitas) continua existindo; esta é a que vale para exportar.
    nota_professor: Mapped[float | None] = mapped_column(Float)
    nota_professor_obs: Mapped[str | None] = mapped_column(String(1000))
    nota_professor_por: Mapped[str | None] = mapped_column(String(120))
    nota_professor_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Zerado por falta grave (no bloqueio ou no encerramento): nota do professor = 0.
    zerado: Mapped[bool] = mapped_column(default=False, server_default=sql_false())
    ultimo_acesso_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    sala: Mapped["Sala"] = relationship(back_populates="alunos")
    submissoes: Mapped[list["Submissao"]] = relationship(back_populates="aluno", cascade="all, delete-orphan")
    infracoes: Mapped[list["Infracao"]] = relationship(back_populates="aluno", cascade="all, delete-orphan")
    membros: Mapped[list["MembroEquipe"]] = relationship(
        back_populates="equipe", cascade="all, delete-orphan", order_by="MembroEquipe.ordem"
    )


class MembroEquipe(Base):
    """Integrante de uma equipe (maratona em equipe). O RA é único na sala, entre todas as equipes."""

    __tablename__ = "membros_equipe"
    __table_args__ = (
        UniqueConstraint("sala_id", "ra", name="uq_membro_sala_ra"),
        CheckConstraint("periodo BETWEEN 1 AND 20", name="ck_membro_periodo"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    aluno_id: Mapped[int] = mapped_column(ForeignKey("alunos.id", ondelete="CASCADE"), index=True)
    sala_id: Mapped[int] = mapped_column(ForeignKey("salas.id", ondelete="CASCADE"))
    ordem: Mapped[int] = mapped_column(SmallInteger)
    nome_completo: Mapped[str] = mapped_column(String(150))
    ra: Mapped[str] = mapped_column(String(30))
    curso: Mapped[str] = mapped_column(String(120))
    periodo: Mapped[int] = mapped_column(SmallInteger)

    equipe: Mapped["Aluno"] = relationship(back_populates="membros")
