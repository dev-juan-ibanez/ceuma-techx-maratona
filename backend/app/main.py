import asyncio
import logging
from contextlib import asynccontextmanager

import anyio
from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError

from app.api.routes import admin, aluno, auth, professor
from app.api.routes.aluno import limpar_pendentes_orfaos
from app.core.config import get_settings
from app.core.logs import instalar as instalar_logs
from app.core.ratelimit import ip_do_cliente
from app.core.versao import VERSAO
from app.db.session import SessionLocal
from app.judge import DockerSandbox, JudgeService, SandboxError
from app.judge.remote import RemoteSandbox
from app.services.auditoria import ip_atual
from app.services.envio_final import processar_sala, salas_pendentes

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("maratona")
settings = get_settings()

if len(settings.jwt_secret) < 32:
    raise RuntimeError("JWT_SECRET ausente ou curto (mín. 32 caracteres). Veja .env.example")


@asynccontextmanager
async def lifespan(app: FastAPI):
    instalar_logs()
    log.info("API iniciada")
    # JUDGE_URL definido => juiz remoto (a API não toca no Docker). Senão, Docker local (dev).
    sandbox = RemoteSandbox(settings) if settings.judge_url else DockerSandbox(settings)
    log.info("Juiz: %s", f"remoto ({settings.judge_url})" if settings.judge_url else "Docker local")
    try:
        sandbox.verificar()
        removidos = sandbox.limpar_orfaos()
        if removidos:
            log.info("Removidos %d containers de sandbox órfãos", removidos)
    except SandboxError as exc:
        # A API sobe mesmo assim; Executar/Enviar responderão 503 até o Docker voltar.
        log.error("Sandbox indisponível: %s", exc)
    app.state.judge = JudgeService(sandbox, settings)

    # Rotas síncronas rodam num threadpool (padrão: 40). Com 50+ alunos fazendo polling durante a
    # rajada de envios, 40 threads esgotavam; o pool do banco (110) é sempre maior que isto.
    anyio.to_thread.current_default_thread_limiter().total_tokens = 100

    async def limpeza_periodica():
        while True:
            await asyncio.sleep(60)
            try:
                n = await run_in_threadpool(_limpar_pendentes)
                if n:
                    log.warning("Devolvidas %d tentativas de envios órfãos (pending)", n)
            except Exception:  # noqa: BLE001
                log.exception("Falha na limpeza de envios pendentes")
            try:
                await run_in_threadpool(_envio_final, app.state.judge)
            except Exception:  # noqa: BLE001
                log.exception("Falha no envio final automático")

    tarefa = asyncio.create_task(limpeza_periodica())
    yield
    tarefa.cancel()


def _envio_final(judge) -> None:
    """Quem não entregou a prova: o último código salvo de cada questão é enviado no fim do tempo."""
    with SessionLocal() as db:
        for sala_id in salas_pendentes(db):
            processar_sala(db, judge, sala_id)


def _limpar_pendentes() -> int:
    with SessionLocal() as db:
        return limpar_pendentes_orfaos(db)


app = FastAPI(
    title=settings.app_name,
    version=VERSAO,
    lifespan=lifespan,
    docs_url="/docs" if settings.debug else None,
    redoc_url=None,
    openapi_url="/openapi.json" if settings.debug else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,  # usamos Bearer token, não cookies
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def ip_para_auditoria(request: Request, call_next):
    ip_atual.set(ip_do_cliente(request))
    return await call_next(request)


@app.middleware("http")
async def cabecalhos_seguranca(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "no-referrer")
    resp.headers.setdefault("Cache-Control", "no-store")
    # A API só devolve JSON/arquivos: nada nela pode carregar scripts ou ser embutido.
    resp.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
    return resp


@app.exception_handler(OverflowError)
@app.exception_handler(DataError)
async def dado_invalido(request: Request, exc: Exception) -> JSONResponse:
    # Ex.: /salas/1099511627776 — número fora do INTEGER do Postgres. Não é erro do servidor.
    log.info("Parâmetro fora do intervalo em %s: %s", request.url.path, getattr(exc, "orig", exc))
    return JSONResponse(status_code=404, content={"detail": "Não encontrado"})


app.include_router(auth.router)
app.include_router(aluno.router)
app.include_router(professor.router)
app.include_router(admin.router)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "versao": VERSAO}
