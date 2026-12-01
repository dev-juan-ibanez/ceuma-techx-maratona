"""Cliente do serviço do juiz. Tem a mesma interface do DockerSandbox, então o JudgeService
não sabe (nem precisa saber) se o Docker é local ou remoto."""

from __future__ import annotations

import httpx

from app.core.config import Settings
from app.judge.sandbox import CasoBruto, Limites, SandboxError, SandboxIndisponivel, SandboxOcupado


class RemoteSandbox:
    def __init__(self, settings: Settings) -> None:
        if len(settings.judge_token) < 32:
            raise RuntimeError("JUDGE_TOKEN ausente ou curto (mín. 32 caracteres)")
        self._s = settings
        self._client = httpx.Client(
            base_url=settings.judge_url or "",
            headers={"X-Judge-Token": settings.judge_token},
            # A fila do juiz pode esperar até sandbox_queue_timeout_s antes de começar a rodar.
            timeout=httpx.Timeout(10.0, read=settings.sandbox_queue_timeout_s + 120),
        )

    def verificar(self) -> None:
        try:
            self._client.get("/health").raise_for_status()
        except httpx.HTTPError as exc:
            raise SandboxIndisponivel(f"Juiz inacessível em {self._s.judge_url}: {exc}") from exc

    def limpar_orfaos(self) -> int:
        return 0  # responsabilidade do próprio serviço do juiz

    def executar(self, codigo: str, entradas: list[str], limites: Limites, parar_no_erro: bool) -> list[CasoBruto]:
        if not entradas:
            return []
        try:
            r = self._client.post(
                "/executar",
                json={
                    "codigo": codigo,
                    "entradas": entradas,
                    "limites": {
                        "tempo_ms": limites.tempo_ms,
                        "memoria_mb": limites.memoria_mb,
                        "saida_bytes": limites.saida_bytes,
                    },
                    "parar_no_erro": parar_no_erro,
                },
            )
        except httpx.HTTPError as exc:
            raise SandboxIndisponivel(f"Juiz inacessível: {exc}") from exc
        if r.status_code == 503:
            detalhe = r.json().get("detail", "")
            raise SandboxOcupado(detalhe) if detalhe == "ocupado" else SandboxIndisponivel(detalhe)
        if r.status_code != 200:
            raise SandboxError(f"Juiz respondeu {r.status_code}: {r.text[:200]}")
        return [CasoBruto(**c) for c in r.json()["resultados"]]
