"""Numeração das tentativas: a forma de o BANCO garantir o limite de envios por questão.

Cada envio ocupa uma VAGA de 1 a N (N = máximo da sala). Como (aluno, questão, tentativa) é
UNIQUE, dois envios simultâneos que escolhem a mesma vaga colidem e só um entra. Assim nunca há
mais de N registros, mesmo sob corrida (antes usávamos "maior número + 1", que permitia N+1 quando
duas requisições passavam pela contagem ao mesmo tempo — achado do teste de segurança).
Vagas liberadas (tentativa devolvida porque o juiz falhou) são reaproveitadas.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Submissao


def vaga_livre(db: Session, aluno_id: int, questao_id: int, maximo: int) -> int | None:
    ocupadas = set(
        db.scalars(
            select(Submissao.tentativa).where(Submissao.aluno_id == aluno_id, Submissao.questao_id == questao_id)
        )
    )
    return next((n for n in range(1, maximo + 1) if n not in ocupadas), None)
