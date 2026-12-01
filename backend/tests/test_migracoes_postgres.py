"""As migrações são geradas no SQLite do desenvolvimento, mas a produção usa PostgreSQL.
Este teste roda TODAS as migrações (sobe, desce, sobe) num Postgres real descartável.
Pegou de verdade: um `server_default` booleano escrito como `0`, que o Postgres recusa."""

import os
import subprocess
import time
from pathlib import Path

import pytest

NOME = "maratona-teste-migracoes"
PORTA = "55433"


@pytest.fixture(scope="module")
def postgres():
    try:
        subprocess.run(["docker", "info"], capture_output=True, check=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        pytest.skip("Docker indisponível")
    subprocess.run(["docker", "rm", "-f", NOME], capture_output=True)
    subprocess.run(
        [
            "docker",
            "run",
            "-d",
            "--rm",
            "--name",
            NOME,
            "-e",
            "POSTGRES_USER=t",
            "-e",
            "POSTGRES_PASSWORD=t",
            "-e",
            "POSTGRES_DB=t",
            "-p",
            f"127.0.0.1:{PORTA}:5432",
            "postgres:16-alpine",
        ],
        check=True,
        capture_output=True,
    )
    try:
        for _ in range(60):
            if subprocess.run(["docker", "exec", NOME, "pg_isready", "-U", "t"], capture_output=True).returncode == 0:
                break
            time.sleep(1)
        time.sleep(1)
        yield f"postgresql+psycopg://t:t@127.0.0.1:{PORTA}/t"
    finally:
        subprocess.run(["docker", "rm", "-f", NOME], capture_output=True)


def _alembic(url: str, *args: str) -> subprocess.CompletedProcess:
    raiz = Path(__file__).resolve().parent.parent
    env = {**os.environ, "DATABASE_URL": url}
    return subprocess.run(["alembic", *args], cwd=raiz, env=env, capture_output=True, text=True)


def test_migracoes_sobem_descem_e_sobem_no_postgres(postgres):
    for passo in (("upgrade", "head"), ("downgrade", "base"), ("upgrade", "head")):
        r = _alembic(postgres, *passo)
        assert r.returncode == 0, f"alembic {' '.join(passo)} falhou:\n{r.stderr[-2000:]}"
    r = _alembic(postgres, "check")
    assert r.returncode == 0, f"modelos e migrações divergem:\n{r.stdout}{r.stderr[-1500:]}"
