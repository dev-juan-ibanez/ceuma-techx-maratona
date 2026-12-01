from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import decodificar_token_professor, hash_token
from app.db.session import get_db
from app.judge import JudgeService
from app.models import Aluno, Papel, Professor

_bearer = HTTPBearer(auto_error=False)

DB = Annotated[Session, Depends(get_db)]
Credenciais = Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]

_NAO_AUTENTICADO = HTTPException(
    status.HTTP_401_UNAUTHORIZED, "Não autenticado", headers={"WWW-Authenticate": "Bearer"}
)


def get_professor_atual(cred: Credenciais, db: DB) -> Professor:
    if cred is None:
        raise _NAO_AUTENTICADO
    professor_id = decodificar_token_professor(cred.credentials)
    prof = db.get(Professor, professor_id) if professor_id else None
    if prof is None or not prof.ativo:
        raise _NAO_AUTENTICADO
    return prof


def get_aluno_mesmo_bloqueado(cred: Credenciais, db: DB) -> Aluno:
    """Aluno autenticado, ainda que bloqueado. Só para consultas que não dão acesso à prova
    (ex.: saber que a maratona foi encerrada enquanto ele estava bloqueado)."""
    if cred is None:
        raise _NAO_AUTENTICADO
    aluno = db.scalar(select(Aluno).where(Aluno.token_hash == hash_token(cred.credentials)))
    if aluno is None:
        raise _NAO_AUTENTICADO
    return aluno


def get_aluno_atual(cred: Credenciais, db: DB) -> Aluno:
    aluno = get_aluno_mesmo_bloqueado(cred, db)
    if aluno.bloqueado:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Você foi bloqueado nesta prova. Procure o professor.")
    return aluno


def get_judge(request: Request) -> JudgeService:
    return request.app.state.judge


ProfessorAtual = Annotated[Professor, Depends(get_professor_atual)]  # qualquer membro da equipe


def get_admin_atual(usuario: ProfessorAtual) -> Professor:
    if usuario.papel is not Papel.ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Apenas administradores")
    return usuario


AdminAtual = Annotated[Professor, Depends(get_admin_atual)]
AlunoAtual = Annotated[Aluno, Depends(get_aluno_atual)]
AlunoMesmoBloqueado = Annotated[Aluno, Depends(get_aluno_mesmo_bloqueado)]
Judge = Annotated[JudgeService, Depends(get_judge)]
