"""Rate limiting simples (janela deslizante) em memória.

Vale por processo: com vários workers do uvicorn, troque por Redis (mesma interface).
"""

import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

from app.core.config import get_settings


class JanelaDeslizante:
    def __init__(self, max_eventos: int, janela_s: float) -> None:
        self.max = max_eventos
        self.janela = janela_s
        self._eventos: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _limpar(self, fila: deque[float], agora: float) -> None:
        while fila and agora - fila[0] > self.janela:
            fila.popleft()

    def excedido(self, chave: str) -> bool:
        agora = time.monotonic()
        with self._lock:
            fila = self._eventos.get(chave)
            if not fila:
                return False
            self._limpar(fila, agora)
            return len(fila) >= self.max

    def registrar(self, chave: str) -> None:
        agora = time.monotonic()
        with self._lock:
            fila = self._eventos[chave]
            self._limpar(fila, agora)
            fila.append(agora)
            if len(self._eventos) > 50_000:  # evita crescimento ilimitado de memória
                for k in [k for k, f in self._eventos.items() if not f][:10_000]:
                    del self._eventos[k]

    def limpar(self, chave: str) -> None:
        with self._lock:
            self._eventos.pop(chave, None)

    def resetar_tudo(self) -> None:
        with self._lock:
            self._eventos.clear()


def ip_do_cliente(request: Request) -> str:
    """Com TRUST_PROXY, usa o ÚLTIMO X-Forwarded-For (o adicionado pelo nosso proxy).
    O primeiro valor é controlado pelo cliente e não pode ser usado."""
    if get_settings().trust_proxy:
        xff = request.headers.get("x-forwarded-for")
        if xff:
            return xff.split(",")[-1].strip()
    return request.client.host if request.client else "desconhecido"


def exigir_dentro_do_limite(limite: JanelaDeslizante, chave: str) -> None:
    if limite.excedido(chave):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Muitas tentativas. Aguarde alguns minutos.",
            headers={"Retry-After": str(int(limite.janela))},
        )


_s = get_settings()
falhas_login_ip = JanelaDeslizante(_s.login_max_falhas_ip, 15 * 60)
falhas_login_email = JanelaDeslizante(_s.login_max_falhas_email, 15 * 60)
falhas_entrar_ip = JanelaDeslizante(_s.entrar_max_falhas_ip, 60)
# Erros de código de reentrada por ALUNO: 5 erros invalidam o código (o professor gera outro).
falhas_reentrada = JanelaDeslizante(5, 15 * 60)
