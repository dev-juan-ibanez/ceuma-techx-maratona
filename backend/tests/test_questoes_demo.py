"""Valida o gabarito das 10 questões de demonstração rodando a solução de referência no sandbox
real (e garante que uma solução errada NÃO passa). Pulado se o Docker não estiver disponível."""

import pytest

from app.core.config import get_settings
from app.judge import DockerSandbox, JudgeService, SandboxError
from app.models.enums import StatusSubmissao as S
from scripts.questoes_demo import QUESTOES


@pytest.fixture(scope="module")
def judge() -> JudgeService:
    settings = get_settings()
    sandbox = DockerSandbox(settings)
    try:
        sandbox.verificar()
    except SandboxError as exc:
        pytest.skip(f"Docker/imagem indisponível: {exc}")
    return JudgeService(sandbox, settings)


def test_sao_dez_questoes_com_exemplos_e_casos_ocultos():
    assert len(QUESTOES) == 10
    assert len({q["titulo"] for q in QUESTOES}) == 10
    for q in QUESTOES:
        assert any(ex for _, _, ex in q["casos"]), q["titulo"]
        assert any(not ex for _, _, ex in q["casos"]), q["titulo"]


@pytest.mark.parametrize("q", QUESTOES, ids=[q["titulo"] for q in QUESTOES])
def test_solucao_de_referencia_e_aceita(judge, q):
    casos = [(e, s) for e, s, _ in q["casos"]]
    r = judge.avaliar(q["solucao"], casos, 1000, 128)
    assert r.status is S.ACCEPTED, (q["titulo"], r.status, r.stderr_completo)


@pytest.mark.parametrize("q", QUESTOES, ids=[q["titulo"] for q in QUESTOES])
def test_solucao_vazia_nao_passa(judge, q):
    casos = [(e, s) for e, s, _ in q["casos"]]
    assert judge.avaliar("print('?')", casos, 1000, 128).status is not S.ACCEPTED
