from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Index, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class RegistroAuditoria(Base):
    """Quem fez o quê no painel da equipe. SÓ INCLUSÃO: não há rota para editar nem apagar.

    Nome e papel são copiados no momento da ação: o registro continua legível mesmo que o usuário
    mude de papel, seja desativado ou que a sala seja excluída (as FKs viram NULL, o texto fica).
    """

    __tablename__ = "registros_auditoria"
    __table_args__ = (
        Index("ix_auditoria_sala_quando", "sala_id", "id"),
        Index("ix_auditoria_usuario_quando", "usuario_id", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("professores.id", ondelete="SET NULL"))
    usuario_nome: Mapped[str] = mapped_column(String(254))  # nome (ou e-mail tentado, em login falho)
    papel: Mapped[str | None] = mapped_column(String(16))
    acao: Mapped[str] = mapped_column(String(40), index=True)  # ex.: "aluno.bloquear"
    descricao: Mapped[str] = mapped_column(String(500))  # frase legível para o painel
    sala_id: Mapped[int | None] = mapped_column(ForeignKey("salas.id", ondelete="SET NULL"))
    alvo_tipo: Mapped[str | None] = mapped_column(String(20))  # sala | questao | aluno | usuario
    alvo_id: Mapped[int | None] = mapped_column(Integer)
    detalhes: Mapped[dict | None] = mapped_column(JSON)
    ip: Mapped[str | None] = mapped_column(String(64))
