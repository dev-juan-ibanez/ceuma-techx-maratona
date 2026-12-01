"""Serviço do juiz: o ÚNICO processo com acesso ao docker.sock.

Roda numa rede interna (sem porta publicada), separado da API pública. Assim, uma falha na API
(que lida com usuários, banco, uploads) não dá acesso ao Docker do host.

    uvicorn app.judge.server:app --host 0.0.0.0 --port 9000

Autenticação: header `X-Judge-Token` (segredo compartilhado, comparação em tempo constante).
"""

import logging
from contextlib import asynccontextmanager
from dataclasses import asdict

from fastapi import Depends, FastAPI, Header, HTTPException, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.security import iguais
from app.judge.sandbox import DockerSandbox, Limites, SandboxError, SandboxIndisponivel, SandboxOcupado

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("judge")
settings = get_settings()

if len(settings.judge_token) < 32:
    raise RuntimeError("JUDGE_TOKEN ausente ou curto (mín. 32 caracteres)")

sandbox = DockerSandbox(settings)


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        sandbox.verificar()
        sandbox.limpar_orfaos()
    except SandboxError as exc:
        log.error("Sandbox indisponível: %s", exc)
    yield


app = FastAPI(title="Maratona Judge", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


class LimitesIn(BaseModel):
    tempo_ms: int = Field(ge=100, le=10_000)
    memoria_mb: int = Field(ge=32, le=512)
    saida_bytes: int = Field(ge=1024, le=4 * 1024 * 1024)


class ExecucaoIn(BaseModel):
    codigo: str = Field(max_length=settings.sandbox_max_code_kb * 1024)
    entradas: list[str] = Field(max_length=200)
    limites: LimitesIn
    parar_no_erro: bool


def _autenticar(x_judge_token: str | None = Header(default=None)) -> None:
    # Dependência: roda ANTES de o corpo ser validado/processado.
    if not x_judge_token or not iguais(x_judge_token, settings.judge_token):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "token inválido")


@app.post("/executar", dependencies=[Depends(_autenticar)])
async def executar(dados: ExecucaoIn) -> dict:
    if sum(len(e) for e in dados.entradas) > settings.sandbox_max_input_kb * 1024 * 4:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "entradas grandes demais")
    try:
        brutos = await run_in_threadpool(
            sandbox.executar,
            dados.codigo,
            dados.entradas,
            Limites(**dados.limites.model_dump()),
            dados.parar_no_erro,
        )
    except SandboxOcupado:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "ocupado") from None
    except SandboxIndisponivel as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, f"indisponivel: {exc}") from exc
    except SandboxError as exc:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, str(exc)) from exc
    return {"resultados": [asdict(b) for b in brutos]}


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
