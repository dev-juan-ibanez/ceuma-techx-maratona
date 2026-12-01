from typing import TYPE_CHECKING

from sqlalchemy import Column, ForeignKey, String, Table
from sqlalchemy import text as sql_text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, enum_col
from app.models.enums import Papel

if TYPE_CHECKING:
    from app.models.questao import Questao
    from app.models.sala import Sala

# Monitor <-> professores que ele auxilia (N:N).
monitores_professores = Table(
    "monitores_professores",
    Base.metadata,
    Column("monitor_id", ForeignKey("professores.id", ondelete="CASCADE"), primary_key=True),
    Column("professor_id", ForeignKey("professores.id", ondelete="CASCADE"), primary_key=True),
)


class Professor(Base, TimestampMixin):
    """Usuário da EQUIPE: admin, professor ou monitor (a tabela mantém o nome histórico)."""

    __tablename__ = "professores"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    senha_hash: Mapped[str] = mapped_column(String(255))
    ativo: Mapped[bool] = mapped_column(default=True)
    papel: Mapped[Papel] = mapped_column(
        enum_col(Papel), default=Papel.PROFESSOR, server_default=sql_text("'professor'")
    )

    salas: Mapped[list["Sala"]] = relationship(back_populates="professor")
    questoes: Mapped[list["Questao"]] = relationship(back_populates="professor")
    # Para monitores: os professores que ele auxilia.
    professores_auxiliados: Mapped[list["Professor"]] = relationship(
        secondary=monitores_professores,
        primaryjoin=lambda: Professor.id == monitores_professores.c.monitor_id,
        secondaryjoin=lambda: Professor.id == monitores_professores.c.professor_id,
    )
