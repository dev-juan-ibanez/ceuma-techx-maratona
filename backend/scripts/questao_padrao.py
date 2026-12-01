"""Garante a questão padrão "Boas-vindas" (aquecimento) no banco, inclusive em produção.

Idempotente: se já existe uma questão com esse título (de qualquer dono), não faz nada.
Ela é criada PÚBLICA, em nome do primeiro admin (ou do primeiro usuário da equipe). Num banco
zerado ainda não há ninguém: aí ela é criada junto com o primeiro usuário (scripts.criar_professor).

Uso (a partir de backend/):  python -m scripts.questao_padrao
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models import CasoTeste, Papel, Professor, Questao
from scripts.questoes_demo import QUESTOES, TEMAS_DEMO

TITULO_BOAS_VINDAS = "Boas-vindas"


def garantir_boas_vindas(db: Session) -> Questao | None:
    existente = db.scalar(select(Questao).where(Questao.titulo == TITULO_BOAS_VINDAS).order_by(Questao.id))
    if existente is not None:
        return existente
    dono = db.scalar(
        select(Professor).where(Professor.ativo.is_(True), Professor.papel == Papel.ADMIN).order_by(Professor.id)
    ) or db.scalar(select(Professor).where(Professor.ativo.is_(True)).order_by(Professor.id))
    if dono is None:
        return None
    dados = next(q for q in QUESTOES if q["titulo"] == TITULO_BOAS_VINDAS)
    q = Questao(
        professor_id=dono.id,
        titulo=TITULO_BOAS_VINDAS,
        nivel="facil",
        temas=TEMAS_DEMO.get(TITULO_BOAS_VINDAS, []),
        privada=False,
        descricao=dados["descricao"],
        formato_entrada=dados["formato_entrada"],
        formato_saida=dados["formato_saida"],
        limite_tempo_ms=1000,
        limite_memoria_mb=128,
        casos=[
            CasoTeste(entrada=e, saida_esperada=s, eh_exemplo=ex, ordem=i)
            for i, (e, s, ex) in enumerate(dados["casos"])
        ],
    )
    db.add(q)
    db.commit()
    return q


if __name__ == "__main__":
    with SessionLocal() as sessao:
        q = garantir_boas_vindas(sessao)
    print(
        f'Questão padrão "{TITULO_BOAS_VINDAS}" pronta (#{q.id}).'
        if q
        else f'Questão padrão "{TITULO_BOAS_VINDAS}": será criada junto com o primeiro usuário.'
    )
