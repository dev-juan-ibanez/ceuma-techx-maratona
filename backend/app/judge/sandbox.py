"""Cliente Docker que executa código não confiável num container descartável.

Fluxo por execução (1 container por envio/execução, com N casos de teste dentro):
  create (endurecido) -> attach stdin -> start -> envia payload -> wait(timeout) -> logs -> remove(force)

O container é SEMPRE removido (finally), mesmo em timeout/erro.
"""

from __future__ import annotations

import json
import logging
import socket
import struct
import threading
from dataclasses import dataclass
from datetime import UTC, datetime

import docker
from docker.errors import APIError, DockerException, ImageNotFound, NotFound
from docker.types import LogConfig, Ulimit
from requests.exceptions import ConnectionError as RequestsConnectionError
from requests.exceptions import ReadTimeout

from app.core.config import Settings

log = logging.getLogger(__name__)

LABEL = {"app": "maratona-sandbox"}


class SandboxError(Exception):
    """Falha de infraestrutura (não é culpa do código do aluno)."""


class SandboxOcupado(SandboxError):
    """Todos os slots de execução estão ocupados."""


class SandboxIndisponivel(SandboxError):
    """Docker inacessível ou imagem ausente."""


@dataclass(frozen=True)
class Limites:
    tempo_ms: int
    memoria_mb: int
    saida_bytes: int


@dataclass(frozen=True)
class CasoBruto:
    """Resultado cru de um caso, produzido pelo runner. `status` ∈ ok|tle|mle|re|ole."""

    status: str
    stdout: str
    stderr: str
    tempo_ms: int
    wall_ms: int
    memoria_kb: int
    exit_code: int


class DockerSandbox:
    def __init__(self, settings: Settings) -> None:
        self._s = settings
        self._slots = threading.BoundedSemaphore(settings.sandbox_slots)
        log.info("Sandbox: até %d containers simultâneos", settings.sandbox_slots)
        self._client: docker.DockerClient | None = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ infra
    def _docker(self) -> docker.DockerClient:
        with self._lock:
            if self._client is None:
                try:
                    self._client = docker.from_env(timeout=30)
                    self._client.ping()
                except DockerException as exc:
                    self._client = None
                    raise SandboxIndisponivel(f"Docker indisponível: {exc}") from exc
            return self._client

    def verificar(self) -> None:
        """Checagem de startup: Docker acessível e imagem presente."""
        try:
            self._docker().images.get(self._s.sandbox_image)
        except ImageNotFound as exc:
            raise SandboxIndisponivel(
                f"Imagem '{self._s.sandbox_image}' não encontrada. Rode: "
                f"docker build -t {self._s.sandbox_image} backend/sandbox-image"
            ) from exc

    def limpar_orfaos(self, idade_minima_s: int = 600) -> int:
        """Remove containers de sandbox que sobraram (ex.: juiz reiniciado no meio de uma execução).

        Só os com mais de 10 min: nenhuma execução legítima dura isso. Sem esse filtro, subir um
        segundo juiz (ou a suíte de testes) matava os containers EM USO pelo juiz que está no ar.
        """
        n = 0
        agora = datetime.now(UTC)
        for c in self._docker().containers.list(all=True, filters={"label": "app=maratona-sandbox"}):
            criado = c.attrs.get("Created", "")
            try:
                idade = (agora - datetime.fromisoformat(criado[:19]).replace(tzinfo=UTC)).total_seconds()
            except ValueError:
                idade = idade_minima_s
            if idade < idade_minima_s:
                continue
            try:
                c.remove(force=True)
                n += 1
            except DockerException:
                log.exception("Falha removendo container órfão %s", c.id)
        return n

    def _kwargs_container(self, limites: Limites) -> dict:
        s = self._s
        memoria_total = limites.memoria_mb + s.sandbox_overhead_memory_mb + s.sandbox_tmpfs_mb
        kwargs = dict(
            image=s.sandbox_image,
            stdin_open=True,
            tty=False,
            user="0:0",  # root SEM capabilities perigosas; o código do aluno roda como nobody
            hostname="sandbox",
            environment={},
            labels=LABEL,
            # --- Rede: nenhuma ---
            network_mode="none",
            # --- Recursos (cgroups) ---
            mem_limit=f"{memoria_total}m",
            memswap_limit=f"{memoria_total}m",  # igual a mem_limit => sem swap
            nano_cpus=int(s.sandbox_cpus * 1e9),
            pids_limit=s.sandbox_pids_limit,  # contém fork bombs
            ulimits=[Ulimit(name="nofile", soft=256, hard=256), Ulimit(name="core", soft=0, hard=0)],
            # --- Sistema de arquivos ---
            read_only=True,
            tmpfs={"/tmp": f"rw,nosuid,nodev,noexec,size={s.sandbox_tmpfs_mb}m,mode=1777"},
            ipc_mode="none",
            # --- Privilégios ---
            cap_drop=["ALL"],
            cap_add=["SETUID", "SETGID", "KILL"],  # só p/ o runner rebaixar e matar processos
            security_opt=["no-new-privileges:true"],  # seccomp/AppArmor padrão permanecem ativos
            privileged=False,
            # --- Logs: limitados; é por aqui que lemos o JSON de resultado ---
            log_config=LogConfig(type=LogConfig.types.JSON, config={"max-size": "4m"}),
        )
        if s.sandbox_runtime:
            kwargs["runtime"] = s.sandbox_runtime  # ex.: "runsc" (gVisor) => kernel isolado
        return kwargs

    # ------------------------------------------------------------------ API
    def executar(self, codigo: str, entradas: list[str], limites: Limites, parar_no_erro: bool) -> list[CasoBruto]:
        if not entradas:
            return []

        payload = json.dumps(
            {
                "code": codigo,
                "inputs": entradas,
                "time_limit_ms": limites.tempo_ms,
                "memory_mb": limites.memoria_mb,
                "output_limit_bytes": limites.saida_bytes,
                "stop_on_error": parar_no_erro,
            }
        ).encode("utf-8")
        frame = struct.pack(">Q", len(payload)) + payload

        # Pior caso: todos os casos estouram o tempo de parede (2*TL + 0.5s) + overhead.
        por_caso_s = (limites.tempo_ms / 1000) * 2 + 0.5 + 0.3
        timeout_total = self._s.sandbox_startup_grace_s + por_caso_s * len(entradas)

        if not self._slots.acquire(timeout=self._s.sandbox_queue_timeout_s):
            raise SandboxOcupado("Fila de execução cheia")
        try:
            return self._executar_no_container(frame, limites, timeout_total, len(entradas))
        finally:
            self._slots.release()

    def _executar_no_container(
        self, frame: bytes, limites: Limites, timeout_total: float, n_casos: int
    ) -> list[CasoBruto]:
        client = self._docker()
        container = None
        sock = None
        try:
            container = client.containers.create(**self._kwargs_container(limites))
            # Anexa ao stdin ANTES do start (mesmo padrão do `docker run -i`).
            sock = container.attach_socket(params={"stdin": 1, "stream": 1})
            container.start()
            raw = getattr(sock, "_sock", sock)
            raw.sendall(frame)

            try:
                container.wait(timeout=timeout_total)
            except (ReadTimeout, RequestsConnectionError):
                log.warning("Sandbox excedeu timeout global (%.1fs); matando", timeout_total)
                try:
                    container.kill()
                except DockerException:
                    pass
                # Tratamos como TLE no primeiro caso: o runner não chegou a reportar.
                return [CasoBruto("tle", "", "", limites.tempo_ms, int(timeout_total * 1000), 0, -9)]

            container.reload()
            oom = bool(container.attrs.get("State", {}).get("OOMKilled"))
            logs = container.logs(stdout=True, stderr=False)
            return self._interpretar(logs, oom, limites)
        except (ImageNotFound, NotFound) as exc:
            raise SandboxIndisponivel(str(exc)) from exc
        except APIError as exc:
            if exc.status_code == 409:  # container em remoção/conflito: falha transitória => "ocupado" (503)
                raise SandboxOcupado(f"Conflito Docker: {exc}") from exc
            raise SandboxError(f"Erro Docker: {exc}") from exc
        except DockerException as exc:
            raise SandboxError(f"Erro Docker: {exc}") from exc
        finally:
            if sock is not None:
                # O docker-py pendura o HTTPResponse em `sock._response`; fechá-lo primeiro
                # evita ruído "I/O operation on closed file" quando ele é coletado pelo GC.
                # Qualquer falha aqui é engolida: NADA pode impedir a remoção do container abaixo.
                try:
                    raw = getattr(sock, "_sock", None) or sock
                    resposta = getattr(sock, "_response", None)
                    if resposta is not None:
                        resposta.close()
                    raw.shutdown(socket.SHUT_RDWR)
                    raw.close()
                except Exception:  # noqa: BLE001
                    pass
            if container is not None:
                try:
                    container.remove(force=True)
                except NotFound:
                    pass
                except DockerException:
                    log.exception("Falha ao remover container %s", container.id)

    @staticmethod
    def _interpretar(logs: bytes, oom: bool, limites: Limites) -> list[CasoBruto]:
        linhas = [ln for ln in logs.decode("utf-8", errors="replace").splitlines() if ln.strip()]
        if not linhas:
            if oom:  # o cgroup matou o container inteiro (runner incluso)
                return [CasoBruto("mle", "", "", 0, 0, limites.memoria_mb * 1024, -9)]
            raise SandboxError("Runner não produziu resultado")
        try:
            dados = json.loads(linhas[-1])
        except json.JSONDecodeError as exc:
            raise SandboxError("Resultado do runner inválido") from exc
        if not dados.get("ok"):
            raise SandboxError(f"Runner falhou: {dados.get('error')}")
        return [
            CasoBruto(
                status=r["status"],
                stdout=r["stdout"],
                stderr=r["stderr"],
                tempo_ms=int(r["time_ms"]),
                wall_ms=int(r["wall_ms"]),
                memoria_kb=int(r["memory_kb"]),
                exit_code=int(r["exit_code"]),
            )
            for r in dados["results"]
        ]
