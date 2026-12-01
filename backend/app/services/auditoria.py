"""Registro de auditoria das ações da equipe (ver app/models/auditoria.py)."""

import logging
from contextvars import ContextVar

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import Professor, Sala
from app.models.auditoria import RegistroAuditoria
from app.models.base import como_utc
from app.schemas.auditoria import RegistroAuditoriaOut

log = logging.getLogger(__name__)

# IP da requisição atual (preenchido por um middleware em app/main.py).
ip_atual: ContextVar[str | None] = ContextVar("ip_atual", default=None)


def registrar(
    db: Session,
    usuario: Professor | None,
    acao: str,
    descricao: str,
    *,
    sala_id: int | None = None,
    alvo_tipo: str | None = None,
    alvo_id: int | None = None,
    detalhes: dict | None = None,
    nome_sem_usuario: str | None = None,
) -> None:
    """Grava o registro e faz commit. Chamado DEPOIS que a ação deu certo.

    Falhar ao auditar não desfaz a ação já concluída (ela já foi commitada): só registra no log.
    """
    try:
        db.add(
            RegistroAuditoria(
                usuario_id=usuario.id if usuario else None,
                usuario_nome=(usuario.nome if usuario else nome_sem_usuario or "?")[:254],
                papel=usuario.papel.value if usuario else None,
                acao=acao,
                descricao=descricao[:500],
                sala_id=sala_id,
                alvo_tipo=alvo_tipo,
                alvo_id=alvo_id,
                detalhes=detalhes,
                ip=ip_atual.get(),
            )
        )
        db.commit()
    except Exception:  # noqa: BLE001
        db.rollback()
        log.exception("Falha ao gravar auditoria: %s %s", acao, descricao)


# ------------------------------------------------------------------ consulta (só leitura)
def consultar(
    db: Session,
    *,
    sala_id: int | None = None,
    usuario_id: int | None = None,
    acao: str | None = None,
    antes_de: int | None = None,
    limite: int = 100,
) -> tuple[list[RegistroAuditoriaOut], int | None]:
    """Mais recentes primeiro, paginado por id (estável mesmo com registros novos chegando).

    `acao` aceita o nome exato ("aluno.bloquear") ou um grupo ("aluno")."""
    q = select(RegistroAuditoria, Sala.nome).outerjoin(Sala, Sala.id == RegistroAuditoria.sala_id)
    if sala_id is not None:
        q = q.where(RegistroAuditoria.sala_id == sala_id)
    if usuario_id is not None:
        q = q.where(RegistroAuditoria.usuario_id == usuario_id)
    if acao:
        if "." in acao:
            q = q.where(RegistroAuditoria.acao == acao)
        else:
            q = q.where(or_(RegistroAuditoria.acao == acao, RegistroAuditoria.acao.startswith(f"{acao}.")))
    if antes_de is not None:
        q = q.where(RegistroAuditoria.id < antes_de)
    linhas = db.execute(q.order_by(RegistroAuditoria.id.desc()).limit(limite + 1)).all()
    tem_mais = len(linhas) > limite
    linhas = linhas[:limite]
    registros = [
        RegistroAuditoriaOut(
            id=r.id,
            criado_em=como_utc(r.criado_em),
            usuario_id=r.usuario_id,
            usuario_nome=r.usuario_nome,
            papel=r.papel,
            acao=r.acao,
            descricao=r.descricao,
            sala_id=r.sala_id,
            sala_nome=nome,
            alvo_tipo=r.alvo_tipo,
            alvo_id=r.alvo_id,
            detalhes=r.detalhes,
            ip=r.ip,
        )
        for r, nome in linhas
    ]
    return registros, (registros[-1].id if tem_mais and registros else None)
