from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class RascunhoCodigo(Base):
    """Último código que o aluno salvou (sem enviar) em cada questão.

    Fica no SERVIDOR para não se perder ao trocar de computador (reentrada). Não vale nota:
    a nota vem só dos envios.
    """

    __tablename__ = "rascunhos_codigo"

    aluno_id: Mapped[int] = mapped_column(ForeignKey("alunos.id", ondelete="CASCADE"), primary_key=True)
    questao_id: Mapped[int] = mapped_column(ForeignKey("questoes.id", ondelete="CASCADE"), primary_key=True)
    codigo: Mapped[str] = mapped_column(Text)
    atualizado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
