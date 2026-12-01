"""Administração de usuários da equipe (admin, professor, monitor) e auditoria. Só administradores."""

import json
import secrets
from datetime import UTC

from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError

from app.api.deps import DB, AdminAtual
from app.core.logs import memoria
from app.core.security import hash_senha
from app.models import Papel, Professor, Questao, Sala
from app.models.professor import monitores_professores
from app.reports import csv_seguro
from app.schemas.admin import (
    ProfessorRef,
    SenhaTemporariaOut,
    UsuarioCriadoOut,
    UsuarioIn,
    UsuarioOut,
    UsuarioPatch,
    VinculosIn,
)
from app.schemas.auditoria import PaginaAuditoriaOut, PaginaLogsOut
from app.services.auditoria import consultar, registrar

router = APIRouter(prefix="/api/admin", tags=["admin"])


# Sem caracteres que se confundem ao ditar ou copiar à mão (0/O, 1/l/I).
_ALFABETO_SENHA = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _senha_temporaria() -> str:
    """10 caracteres aleatórios (~58 bits): curta para digitar, e o login tem limite de tentativas."""
    return "".join(secrets.choice(_ALFABETO_SENHA) for _ in range(10))


def _out(db: DB, u: Professor) -> UsuarioOut:
    return UsuarioOut(
        id=u.id,
        nome=u.nome,
        email=u.email,
        papel=u.papel,
        ativo=u.ativo,
        professores=[
            ProfessorRef(id=p.id, nome=p.nome) for p in sorted(u.professores_auxiliados, key=lambda p: p.nome)
        ],
        total_salas=db.scalar(select(func.count()).select_from(Sala).where(Sala.professor_id == u.id)) or 0,
        total_questoes=db.scalar(select(func.count()).select_from(Questao).where(Questao.professor_id == u.id)) or 0,
        criado_em=u.criado_em,
    )


def _usuario(db: DB, usuario_id: int) -> Professor:
    u = db.get(Professor, usuario_id)
    if u is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Usuário não encontrado")
    return u


def _admins_ativos(db: DB) -> int:
    return (
        db.scalar(
            select(func.count()).select_from(Professor).where(Professor.papel == Papel.ADMIN, Professor.ativo.is_(True))
        )
        or 0
    )


@router.get("/usuarios", response_model=list[UsuarioOut])
def listar(admin: AdminAtual, db: DB) -> list[UsuarioOut]:
    return [_out(db, u) for u in db.scalars(select(Professor).order_by(Professor.papel, Professor.nome))]


@router.post("/usuarios", response_model=UsuarioCriadoOut, status_code=status.HTTP_201_CREATED)
def criar(dados: UsuarioIn, admin: AdminAtual, db: DB) -> UsuarioCriadoOut:
    gerada = None if dados.senha else _senha_temporaria()
    u = Professor(
        nome=dados.nome.strip(), email=dados.email, papel=dados.papel, senha_hash=hash_senha(dados.senha or gerada)
    )
    db.add(u)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Já existe um usuário com este e-mail") from None
    registrar(
        db,
        admin,
        "usuario.criar",
        f"Criou o usuário {u.nome} ({u.email}) como {u.papel.value}",
        alvo_tipo="usuario",
        alvo_id=u.id,
    )
    return UsuarioCriadoOut(usuario=_out(db, u), senha_temporaria=gerada)


@router.patch("/usuarios/{usuario_id}", response_model=UsuarioOut)
def atualizar(usuario_id: int, dados: UsuarioPatch, admin: AdminAtual, db: DB) -> UsuarioOut:
    u = _usuario(db, usuario_id)
    campos = dados.model_dump(exclude_unset=True)
    eu = u.id == admin.id
    if eu and ("papel" in campos and campos["papel"] is not Papel.ADMIN or campos.get("ativo") is False):
        raise HTTPException(status.HTTP_409_CONFLICT, "Você não pode rebaixar nem desativar a si mesmo")
    deixa_de_ser_admin = u.papel is Papel.ADMIN and (
        ("papel" in campos and campos["papel"] is not Papel.ADMIN) or campos.get("ativo") is False
    )
    if deixa_de_ser_admin and _admins_ativos(db) <= 1:
        raise HTTPException(status.HTTP_409_CONFLICT, "O sistema precisa de ao menos um administrador ativo")
    if campos.get("papel") is Papel.MONITOR and u.papel is not Papel.MONITOR:
        tem_conteudo = db.scalar(select(func.count()).select_from(Sala).where(Sala.professor_id == u.id)) or db.scalar(
            select(func.count()).select_from(Questao).where(Questao.professor_id == u.id)
        )
        if tem_conteudo:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Este usuário é responsável por salas/questões: um monitor não pode ser dono de conteúdo",
            )
    antes = {"nome": u.nome, "papel": u.papel.value, "ativo": u.ativo}
    if "nome" in campos and campos["nome"]:
        u.nome = campos["nome"].strip()
    if campos.get("papel") is not None:
        u.papel = campos["papel"]
        if u.papel is not Papel.MONITOR:
            u.professores_auxiliados = []  # vínculos só fazem sentido para monitores
    if campos.get("ativo") is not None:
        u.ativo = campos["ativo"]
    db.commit()
    depois = {"nome": u.nome, "papel": u.papel.value, "ativo": u.ativo}
    mudancas = {k: {"de": antes[k], "para": v} for k, v in depois.items() if antes[k] != v}
    if mudancas:
        partes = []
        if "ativo" in mudancas:
            partes.append("ativou" if u.ativo else "desativou")
        if "papel" in mudancas:
            partes.append(f"mudou o papel para {u.papel.value}")
        if "nome" in mudancas:
            partes.append("renomeou")
        registrar(
            db,
            admin,
            "usuario.editar",
            f"{', '.join(partes).capitalize()}: {u.nome} ({u.email})",
            alvo_tipo="usuario",
            alvo_id=u.id,
            detalhes=mudancas,
        )
    return _out(db, u)


@router.delete("/usuarios/{usuario_id}", status_code=status.HTTP_204_NO_CONTENT)
def excluir(usuario_id: int, admin: AdminAtual, db: DB) -> Response:
    """Exclui uma conta que não é dona de nada (ex.: criada por engano).

    Quem já é responsável por salas ou questões não pode ser excluído (o histórico apontaria
    para ninguém): desative a conta. Os registros de auditoria guardam o nome e continuam."""
    u = _usuario(db, usuario_id)
    if u.id == admin.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "Você não pode excluir a si mesmo")
    salas = db.scalar(select(func.count()).select_from(Sala).where(Sala.professor_id == u.id)) or 0
    questoes = db.scalar(select(func.count()).select_from(Questao).where(Questao.professor_id == u.id)) or 0
    if salas or questoes:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"{u.nome} é responsável por {salas} sala(s) e {questoes} questão(ões): desative a conta em vez de excluir",
        )
    nome, email, uid, papel = u.nome, u.email, u.id, u.papel.value
    # vínculos dos dois lados (como monitor e como professor auxiliado)
    db.execute(
        delete(monitores_professores).where(
            or_(monitores_professores.c.monitor_id == uid, monitores_professores.c.professor_id == uid)
        )
    )
    db.delete(u)
    db.commit()
    registrar(
        db, admin, "usuario.excluir", f"Excluiu o usuário {nome} ({email}, {papel})", alvo_tipo="usuario", alvo_id=uid
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/usuarios/{usuario_id}/redefinir-senha", response_model=SenhaTemporariaOut)
def redefinir_senha(usuario_id: int, admin: AdminAtual, db: DB) -> SenhaTemporariaOut:
    """Gera uma senha temporária (mostrada uma vez). O usuário troca em "Alterar senha"."""
    u = _usuario(db, usuario_id)
    nova = _senha_temporaria()
    u.senha_hash = hash_senha(nova)
    db.commit()
    registrar(
        db,
        admin,
        "usuario.redefinir_senha",
        f"Redefiniu a senha de {u.nome} ({u.email})",
        alvo_tipo="usuario",
        alvo_id=u.id,
    )
    return SenhaTemporariaOut(senha_temporaria=nova)


@router.put("/usuarios/{usuario_id}/professores", response_model=UsuarioOut)
def vincular_professores(usuario_id: int, dados: VinculosIn, admin: AdminAtual, db: DB) -> UsuarioOut:
    """Define quais professores um MONITOR auxilia."""
    u = _usuario(db, usuario_id)
    if u.papel is not Papel.MONITOR:
        raise HTTPException(status.HTTP_409_CONFLICT, "Vínculos só se aplicam a monitores")
    profs = list(
        db.scalars(select(Professor).where(Professor.id.in_(dados.professor_ids), Professor.papel == Papel.PROFESSOR))
    )
    if len(profs) != len(set(dados.professor_ids)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Professor inexistente (ou o usuário não é professor)")
    u.professores_auxiliados = profs
    db.commit()
    nomes = ", ".join(sorted(p.nome for p in profs)) or "nenhum professor"
    registrar(
        db,
        admin,
        "usuario.vincular",
        f"Vínculos de {u.nome}: {nomes}",
        alvo_tipo="usuario",
        alvo_id=u.id,
        detalhes={"professor_ids": sorted(p.id for p in profs)},
    )
    return _out(db, u)


# ================================================================== auditoria (registro só de inclusão)
_FILTROS_AUDITORIA = {
    "usuario_id": Query(default=None, ge=1, lt=2**31),
    "sala_id": Query(default=None, ge=1, lt=2**31),
    "acao": Query(default=None, max_length=40, pattern=r"^[a-z_.]+$"),
}


@router.get("/auditoria", response_model=PaginaAuditoriaOut)
def auditoria(
    admin: AdminAtual,
    db: DB,
    usuario_id: int | None = _FILTROS_AUDITORIA["usuario_id"],
    sala_id: int | None = _FILTROS_AUDITORIA["sala_id"],
    acao: str | None = _FILTROS_AUDITORIA["acao"],
    antes_de: int | None = Query(default=None, ge=1, lt=2**31),
    limite: int = Query(default=100, ge=1, le=500),
) -> PaginaAuditoriaOut:
    registros, proximo = consultar(
        db, usuario_id=usuario_id, sala_id=sala_id, acao=acao, antes_de=antes_de, limite=limite
    )
    return PaginaAuditoriaOut(registros=registros, proximo=proximo)


@router.get("/auditoria.csv")
def auditoria_csv(
    admin: AdminAtual,
    db: DB,
    usuario_id: int | None = _FILTROS_AUDITORIA["usuario_id"],
    sala_id: int | None = _FILTROS_AUDITORIA["sala_id"],
    acao: str | None = _FILTROS_AUDITORIA["acao"],
) -> Response:
    registros, _ = consultar(db, usuario_id=usuario_id, sala_id=sala_id, acao=acao, limite=_LIMITE_CSV)
    linhas = [
        [
            r.criado_em.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S"),
            r.usuario_nome,
            r.papel or "",
            r.acao,
            r.descricao,
            r.sala_nome or "",
            r.ip or "",
            json.dumps(r.detalhes, ensure_ascii=False) if r.detalhes else "",
        ]
        for r in registros
    ]
    conteudo = csv_seguro(["Quando (UTC)", "Quem", "Papel", "Ação", "Descrição", "Sala", "IP", "Detalhes"], linhas)
    registrar(db, admin, "auditoria.exportar", f"Exportou a auditoria em CSV ({len(linhas)} registros)")
    return Response(
        content=conteudo,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="auditoria.csv"'},
    )


_LIMITE_CSV = 20_000


# ================================================================== logs do sistema
@router.get("/logs", response_model=PaginaLogsOut)
def logs_do_sistema(
    admin: AdminAtual,
    nivel: str = Query(default="INFO", pattern=r"^(DEBUG|INFO|WARNING|ERROR|CRITICAL)$"),
    busca: str = Query(default="", max_length=100),
    antes_de: int | None = Query(default=None, ge=1),
    limite: int = Query(default=200, ge=1, le=500),
) -> PaginaLogsOut:
    """Últimos registros da API (avisos, erros com o detalhe técnico, eventos de funcionamento)."""
    registros, proximo = memoria.consultar(nivel, busca, antes_de, limite)
    return PaginaLogsOut(registros=registros, proximo=proximo)
