from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, enum_col
from app.models.enums import OrigemEnvio, StatusSubmissao, TipoInfracao

if TYPE_CHECKING:
    from app.models.aluno import Aluno
    from app.models.questao import Questao


class Submissao(Base, TimestampMixin):
    """Uma tentativa OFICIAL (botão "Enviar"). O "Executar" não é persistido aqui.

    A UNIQUE (aluno_id, questao_id, tentativa) garante, no banco, que duas requisições
    simultâneas não "furem" o limite de tentativas.
    """

    __tablename__ = "submissoes"
    __table_args__ = (
        UniqueConstraint("aluno_id", "questao_id", "tentativa", name="uq_submissao_tentativa"),
        CheckConstraint("tentativa >= 1", name="ck_submissao_tentativa"),
        Index("ix_submissao_sala_aluno", "sala_id", "aluno_id"),
        UniqueConstraint("id_cliente", name="uq_submissao_id_cliente"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    aluno_id: Mapped[int] = mapped_column(ForeignKey("alunos.id", ondelete="CASCADE"))
    sala_id: Mapped[int] = mapped_column(ForeignKey("salas.id", ondelete="CASCADE"))  # p/ relatório
    questao_id: Mapped[int] = mapped_column(ForeignKey("questoes.id", ondelete="RESTRICT"))
    tentativa: Mapped[int] = mapped_column(SmallInteger)
    codigo: Mapped[str] = mapped_column(Text)
    status: Mapped[StatusSubmissao] = mapped_column(enum_col(StatusSubmissao), default=StatusSubmissao.PENDENTE)
    casos_aprovados: Mapped[int] = mapped_column(Integer, default=0)
    casos_total: Mapped[int] = mapped_column(Integer, default=0)
    # Quanto vale (0 a 1): 1 = Accepted; acerto parcial = aprovados/total quando passou em ao menos
    # 1 teste fechado; 0 = não vale. Para cada questão vale o MELHOR envio.
    aproveitamento: Mapped[float] = mapped_column(Float, default=0.0, server_default="0")
    tempo_execucao_ms: Mapped[int | None] = mapped_column(Integer)  # maior tempo de CPU entre os casos
    memoria_kb: Mapped[int | None] = mapped_column(Integer)
    # "Tempo gasto": segundos entre o início da sala e o envio (critério de desempate do relatório).
    segundos_desde_inicio: Mapped[int] = mapped_column(Integer)
    stderr: Mapped[str | None] = mapped_column(Text)  # completo, visível só ao professor
    # Envios feitos sem internet: id gerado no navegador (evita duplicar ao importar de novo)
    # e o horário em que o aluno clicou "Enviar" (validado contra a âncora e o fim da prova).
    origem: Mapped[OrigemEnvio] = mapped_column(enum_col(OrigemEnvio), default=OrigemEnvio.ONLINE)
    id_cliente: Mapped[str | None] = mapped_column(String(36))
    criado_no_cliente_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    aluno: Mapped["Aluno"] = relationship(back_populates="submissoes")
    questao: Mapped["Questao"] = relationship()


class Infracao(Base, TimestampMixin):
    __tablename__ = "infracoes"
    __table_args__ = (UniqueConstraint("id_cliente", name="uq_infracao_id_cliente"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    aluno_id: Mapped[int] = mapped_column(ForeignKey("alunos.id", ondelete="CASCADE"), index=True)
    tipo: Mapped[TipoInfracao] = mapped_column(enum_col(TipoInfracao))
    detalhes: Mapped[str | None] = mapped_column(String(500))
    id_cliente: Mapped[str | None] = mapped_column(String(36))  # registrada offline (deduplicação)

    aluno: Mapped["Aluno"] = relationship(back_populates="infracoes")
