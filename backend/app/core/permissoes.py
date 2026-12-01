"""Quem pode ver e mexer em quê. TODAS as rotas da equipe passam por aqui.

  * admin     -> tudo (todas as salas e questões) + gerencia usuários
  * professor -> só as próprias salas e questões
  * monitor   -> salas e questões dos professores a que está vinculado; NÃO exclui nada

Questões PÚBLICAS (o padrão) são da equipe toda: qualquer um vê, usa nas salas e edita. Excluir e
mudar a privacidade continua só com quem é "dono" (regra acima). Questões privadas seguem a regra acima.

O papel é lido do banco a cada requisição (não do token): mudar o papel ou desativar alguém vale
na hora.
"""

from fastapi import HTTPException, status
from sqlalchemy import or_, true
from sqlalchemy.orm import Session

from app.models import Papel, Professor


def donos_visiveis(usuario: Professor) -> set[int] | None:
    """Ids dos professores cujas salas/questões o usuário enxerga. None = todos (admin)."""
    if usuario.papel is Papel.ADMIN:
        return None
    if usuario.papel is Papel.MONITOR:
        return {p.id for p in usuario.professores_auxiliados if p.ativo}
    return {usuario.id}


def filtro_dono(coluna, usuario: Professor):
    ids = donos_visiveis(usuario)
    if ids is None:
        return true()
    return coluna.in_(ids or [-1])


def eh_dono(usuario: Professor, professor_id: int) -> bool:
    ids = donos_visiveis(usuario)
    return ids is None or professor_id in ids


def filtro_questao_visivel(usuario: Professor):
    """Questões que o usuário vê, usa e edita: as dele (regra de dono) e todas as públicas."""
    from app.models import Questao

    return or_(filtro_dono(Questao.professor_id, usuario), Questao.privada.is_(False))


def responsaveis_possiveis(db: Session, usuario: Professor) -> list[Professor]:
    """Em nome de quem o usuário pode criar salas/questões."""
    if usuario.papel is Papel.ADMIN:
        return (
            db.query(Professor)
            .filter(Professor.ativo.is_(True), Professor.papel.in_([Papel.PROFESSOR, Papel.ADMIN]))
            .order_by(Professor.nome)
            .all()
        )
    if usuario.papel is Papel.MONITOR:
        return sorted((p for p in usuario.professores_auxiliados if p.ativo), key=lambda p: p.nome)
    return [usuario]


def dono_para_criar(db: Session, usuario: Professor, professor_id: int | None) -> int:
    """Professor responsável por uma sala/questão nova."""
    opcoes = {p.id for p in responsaveis_possiveis(db, usuario)}
    if professor_id is None:
        if usuario.papel is Papel.MONITOR:
            if not opcoes:
                raise HTTPException(status.HTTP_403_FORBIDDEN, "Você ainda não está vinculado a nenhum professor")
            if len(opcoes) > 1:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Escolha o professor responsável")
            return next(iter(opcoes))
        return usuario.id
    if professor_id not in opcoes:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Professor responsável inválido")
    return professor_id


def exigir_pode_excluir(usuario: Professor) -> None:
    if usuario.papel is Papel.MONITOR:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Monitores não podem excluir salas nem questões")
