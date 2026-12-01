from typing import TYPE_CHECKING

from sqlalchemy import JSON, CheckConstraint, ForeignKey, SmallInteger, String, Text
from sqlalchemy import false as sa_false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.professor import Professor


class Questao(Base, TimestampMixin):
    __tablename__ = "questoes"
    __table_args__ = (
        CheckConstraint("limite_tempo_ms BETWEEN 100 AND 10000", name="ck_questao_tempo"),
        CheckConstraint("limite_memoria_mb BETWEEN 32 AND 512", name="ck_questao_memoria"),
        CheckConstraint("nivel IN ('facil', 'medio', 'dificil')", name="ck_questao_nivel"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    professor_id: Mapped[int] = mapped_column(ForeignKey("professores.id", ondelete="RESTRICT"))
    titulo: Mapped[str] = mapped_column(String(200))
    descricao: Mapped[str] = mapped_column(Text)  # Markdown (sanitizar ao renderizar no front)
    formato_entrada: Mapped[str] = mapped_column(Text, default="")
    formato_saida: Mapped[str] = mapped_column(Text, default="")
    limite_tempo_ms: Mapped[int] = mapped_column(default=1000)
    limite_memoria_mb: Mapped[int] = mapped_column(SmallInteger, default=128)
    # Rascunho: pode estar incompleta; não pode ser colocada numa sala até ser publicada.
    rascunho: Mapped[bool] = mapped_column(default=False, server_default=sa_false())
    # Organização do banco: nível de dificuldade e temas (ex.: "condicionais", "laços").
    nivel: Mapped[str] = mapped_column(String(10), default="facil", server_default="facil")
    temas: Mapped[list[str]] = mapped_column(JSON, default=list, server_default="[]")
    # Pública (padrão): toda a equipe vê, usa nas salas e edita. Privada: só o dono (e seus monitores e o admin).
    privada: Mapped[bool] = mapped_column(default=False, server_default=sa_false())

    professor: Mapped["Professor"] = relationship(back_populates="questoes")
    casos: Mapped[list["CasoTeste"]] = relationship(
        back_populates="questao", cascade="all, delete-orphan", order_by="CasoTeste.ordem"
    )


class CasoTeste(Base):
    """Par entrada/saída esperada. `eh_exemplo=True` aparece para o aluno e é usado no "Executar";
    os demais são ocultos e só usados no "Enviar"."""

    __tablename__ = "casos_teste"

    id: Mapped[int] = mapped_column(primary_key=True)
    questao_id: Mapped[int] = mapped_column(ForeignKey("questoes.id", ondelete="CASCADE"), index=True)
    entrada: Mapped[str] = mapped_column(Text, default="")
    saida_esperada: Mapped[str] = mapped_column(Text)
    eh_exemplo: Mapped[bool] = mapped_column(default=False)
    ordem: Mapped[int] = mapped_column(SmallInteger, default=0)

    questao: Mapped["Questao"] = relationship(back_populates="casos")
