"""Logs do sistema visíveis para o admin (tela "Logs", ao lado da Auditoria).

Um handler de logging guarda em MEMÓRIA os últimos registros da API (INFO ou mais grave), sem o
log de acesso (uma linha por requisição, barulhento demais). Zera quando a API reinicia; o log
completo continua em `docker compose logs api`.
"""

import itertools
import logging
import traceback
from collections import deque
from datetime import UTC, datetime

CAPACIDADE = 2000
_IGNORAR = ("uvicorn.access",)
# Uma linha por chamada ao juiz (httpx) lotaria a lista durante a prova: delas, só avisos e erros.
_SO_AVISOS = ("httpx", "httpcore")


class MemoriaDeLogs(logging.Handler):
    def __init__(self, capacidade: int = CAPACIDADE) -> None:
        super().__init__(level=logging.INFO)
        self.registros: deque[dict] = deque(maxlen=capacidade)
        self._ids = itertools.count(1)

    def emit(self, record: logging.LogRecord) -> None:
        if record.name.startswith(_IGNORAR):
            return
        if record.name.startswith(_SO_AVISOS) and record.levelno < logging.WARNING:
            return
        try:
            excecao = "".join(traceback.format_exception(*record.exc_info)) if record.exc_info else None
            self.registros.append(
                {
                    "id": next(self._ids),
                    "quando": datetime.fromtimestamp(record.created, UTC),
                    "nivel": record.levelname,
                    "origem": record.name,
                    "mensagem": record.getMessage()[:2000],
                    "excecao": excecao[-8000:] if excecao else None,
                }
            )
        except Exception:  # noqa: BLE001 — um log quebrado nunca pode derrubar a API
            self.handleError(record)

    def consultar(self, nivel_minimo: str = "INFO", busca: str = "", antes_de: int | None = None, limite: int = 200):
        minimo = logging.getLevelName(nivel_minimo.upper())
        minimo = minimo if isinstance(minimo, int) else logging.INFO
        termo = busca.lower().strip()
        saida = []
        for r in reversed(self.registros):  # mais recentes primeiro
            if antes_de is not None and r["id"] >= antes_de:
                continue
            if logging.getLevelName(r["nivel"]) < minimo:
                continue
            if termo and termo not in r["mensagem"].lower() and termo not in r["origem"].lower():
                continue
            saida.append(r)
            if len(saida) > limite:
                break
        return saida[:limite], (saida[limite - 1]["id"] if len(saida) > limite else None)


memoria = MemoriaDeLogs()


def instalar() -> None:
    """Liga o handler na raiz e no logger do uvicorn (que não propaga para a raiz)."""
    raiz = logging.getLogger()
    if memoria not in raiz.handlers:
        raiz.addHandler(memoria)
    if raiz.level > logging.INFO or raiz.level == logging.NOTSET:
        raiz.setLevel(logging.INFO)
    uv = logging.getLogger("uvicorn")
    if memoria not in uv.handlers:
        uv.addHandler(memoria)
    if not raiz.handlers or raiz.handlers == [memoria]:
        # Sem handler de console na raiz, os logs da app iriam só para a memória: mantém o console.
        raiz.addHandler(logging.StreamHandler())
