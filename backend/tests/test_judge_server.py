"""O serviço do juiz só aceita chamadas autenticadas, e autentica ANTES de processar o corpo."""

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.judge.server import app

c = TestClient(app)


def test_sem_token_e_401_mesmo_com_corpo_invalido():
    assert c.post("/executar", json={}).status_code == 401


def test_token_errado_e_401():
    assert c.post("/executar", json={}, headers={"X-Judge-Token": "errado"}).status_code == 401


def test_token_certo_valida_o_corpo():
    r = c.post("/executar", json={}, headers={"X-Judge-Token": get_settings().judge_token})
    assert r.status_code == 422
