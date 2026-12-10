"""A versão do backend é a mesma do frontend e aparece no /api/health."""

import json
from pathlib import Path

import pytest

from app.core.versao import VERSAO
from tests.test_api import client  # noqa: F401

PACKAGE = Path(__file__).resolve().parents[2] / "frontend" / "package.json"


def test_health_informa_versao(client):
    assert client.get("/api/health").json()["versao"] == VERSAO


@pytest.mark.skipif(not PACKAGE.exists(), reason="frontend fora deste ambiente")
def test_versao_igual_no_frontend():
    assert json.loads(PACKAGE.read_text())["version"] == VERSAO
