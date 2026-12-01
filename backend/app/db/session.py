from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

_settings = get_settings()
_is_sqlite = _settings.database_url.startswith("sqlite")

# Pool MAIOR que o threadpool (100 threads, ajustado em app/main.py): cada requisição pega uma conexão numa
# dependência e depois espera uma thread para o corpo do endpoint. Com pool menor que o nº de
# threads, 100 alunos fazendo polling travavam a API por minutos (achado do teste de QA).
_pool = {} if _is_sqlite else {"pool_size": 20, "max_overflow": 90, "pool_timeout": 10}  # 110 > 100 threads
# Rede de segurança no Postgres: transação esquecida aberta por mais de 60 s é encerrada pelo banco
# (nenhuma operação legítima fica parada tanto tempo dentro de uma transação).
_conexao = (
    {"check_same_thread": False}
    if _is_sqlite
    else {"options": "-c idle_in_transaction_session_timeout=60000 -c statement_timeout=30000"}
)
engine = create_engine(_settings.database_url, pool_pre_ping=True, connect_args=_conexao, **_pool)

if _is_sqlite:

    @event.listens_for(engine, "connect")
    def _sqlite_fk_on(dbapi_conn, _):  # SQLite ignora FKs sem este PRAGMA
        dbapi_conn.execute("PRAGMA foreign_keys=ON")


# expire_on_commit=False: permite liberar a conexão (commit) antes de rodar o juiz,
# que pode levar segundos, sem perder os atributos já carregados.
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    with SessionLocal() as db:
        yield db
