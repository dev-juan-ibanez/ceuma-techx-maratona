"""Questão padrão "Boas-vindas": existe também em produção (sem SEED_DEMO), sem duplicar."""

from sqlalchemy import func, select

from app.db.session import SessionLocal
from app.models import Professor, Questao
from scripts.questao_padrao import TITULO_BOAS_VINDAS, garantir_boas_vindas
from tests.test_api import client, login  # noqa: F401


def test_boas_vindas_publica_idempotente(client):
    with SessionLocal() as db:
        q = garantir_boas_vindas(db)
        assert q is not None and q.titulo == TITULO_BOAS_VINDAS and q.privada is False and not q.rascunho
        assert any(c.eh_exemplo for c in q.casos)
        assert garantir_boas_vindas(db).id == q.id
        assert db.scalar(select(func.count()).select_from(Questao).where(Questao.titulo == TITULO_BOAS_VINDAS)) == 1
    # Pública: qualquer professor a vê no banco.
    h2 = login(client, "p2@x.com", "senha-p2-segura")
    assert TITULO_BOAS_VINDAS in [x["titulo"] for x in client.get("/api/professor/questoes", headers=h2).json()]


def test_banco_zerado_sem_equipe_nao_cria(client):
    with SessionLocal() as db:
        for p in db.scalars(select(Professor)):
            p.ativo = False
        db.commit()
        assert garantir_boas_vindas(db) is None
