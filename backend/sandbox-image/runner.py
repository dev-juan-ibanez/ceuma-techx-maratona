#!/usr/bin/env python3
"""
Runner CONFIÁVEL executado dentro do container de sandbox, como PID 1.

Modelo de segurança (defesa em camadas):
  1. Container Docker: sem rede, rootfs somente leitura, cgroup de memória/CPU/PIDs,
     todas as capabilities removidas exceto SETUID/SETGID/KILL, no-new-privileges, seccomp padrão.
  2. Este runner roda como root *dentro* do container (sem as capabilities perigosas) e
     executa o código do aluno como o usuário `nobody` (65534). Por isso o aluno:
       - não consegue ler/escrever nos descritores do runner (/proc/1/fd/*) e forjar o resultado;
       - não consegue matar o runner;
       - não consegue ler os arquivos de E/S dos outros casos (diretórios 0700 do root).
  3. rlimits por processo: CPU, memória virtual, tamanho de arquivo (limite de saída), core dump, fds.
  4. Após cada caso, `kill(-1, SIGKILL)` elimina qualquer processo remanescente (fork/daemon).

Protocolo:
  stdin  <- 8 bytes big-endian com o tamanho N + N bytes de JSON:
            {"code": str, "inputs": [str], "time_limit_ms": int, "memory_mb": int,
             "output_limit_bytes": int, "stop_on_error": bool}
  stdout -> uma linha JSON: {"ok": true, "results": [...]} ou {"ok": false, "error": str}

As saídas ESPERADAS nunca entram no container: a comparação é feita no backend.
"""

import json
import math
import os
import resource
import signal
import struct
import subprocess
import sys
import time

NOBODY = 65534
MAX_PAYLOAD_BYTES = 8 * 1024 * 1024
STDERR_LIMIT_BYTES = 8 * 1024
SOL_DIR = "/tmp/sol"
SOL_PATH = SOL_DIR + "/main.py"
PYTHON = "/usr/local/bin/python3"


def _ler_exato(n: int) -> bytes:
    stream = sys.stdin.buffer
    partes, restante = [], n
    while restante > 0:
        bloco = stream.read(restante)
        if not bloco:
            raise EOFError("stdin encerrado antes do payload completo")
        partes.append(bloco)
        restante -= len(bloco)
    return b"".join(partes)


def _ler_payload() -> dict:
    (tamanho,) = struct.unpack(">Q", _ler_exato(8))
    if tamanho > MAX_PAYLOAD_BYTES:
        raise ValueError("payload excede o limite")
    return json.loads(_ler_exato(tamanho).decode("utf-8"))


def _matar_tudo() -> None:
    """Mata todos os processos do container exceto o PID 1 (este runner) e reapa os zumbis."""
    try:
        os.kill(-1, signal.SIGKILL)
    except ProcessLookupError:
        pass
    prazo = time.monotonic() + 2.0
    while time.monotonic() < prazo:
        try:
            pid, _ = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            return
        if pid == 0:
            time.sleep(0.005)


def _preexec(cpu_s: int, mem_bytes: int, fsize_bytes: int):
    def aplicar():
        resource.setrlimit(resource.RLIMIT_CPU, (cpu_s, cpu_s + 1))
        resource.setrlimit(resource.RLIMIT_AS, (mem_bytes, mem_bytes))
        resource.setrlimit(resource.RLIMIT_FSIZE, (fsize_bytes, fsize_bytes))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        resource.setrlimit(resource.RLIMIT_NOFILE, (32, 32))

    return aplicar


def _executar_caso(idx: int, entrada: str, tl_ms: int, mem_mb: int, limite_saida: int) -> dict:
    # Diretório de E/S: apenas root (o aluno recebe só os descritores já abertos).
    io_dir = f"/tmp/io{idx}"
    os.mkdir(io_dir, 0o700)
    # Diretório de trabalho do aluno (cwd), gravável por nobody.
    work = f"/tmp/w{idx}"
    os.mkdir(work)
    os.chmod(work, 0o777)

    in_path = f"{io_dir}/in"
    with open(in_path, "wb") as f:
        f.write(entrada.encode("utf-8"))

    cpu_s = max(1, math.ceil(tl_ms / 1000)) + 1  # backstop; o veredito usa o tempo medido
    wall_s = (tl_ms / 1000) * 2 + 0.5

    with open(in_path, "rb") as fin, open(f"{io_dir}/out", "w+b") as fout, open(f"{io_dir}/err", "w+b") as ferr:
        inicio = time.monotonic()
        proc = subprocess.Popen(
            [PYTHON, "-I", "-B", SOL_PATH],
            stdin=fin,
            stdout=fout,
            stderr=ferr,
            cwd=work,
            env={
                "PATH": "/usr/local/bin:/usr/bin:/bin",
                "HOME": work,
                "PYTHONIOENCODING": "utf-8",
                "PYTHONHASHSEED": "0",
            },
            user=NOBODY,
            group=NOBODY,
            extra_groups=[],
            start_new_session=True,
            close_fds=True,
            preexec_fn=_preexec(cpu_s, mem_mb * 1024 * 1024, limite_saida + 1),
        )

        estourou_tempo = False
        prazo = inicio + wall_s
        while True:
            pid, status, uso = os.wait4(proc.pid, os.WNOHANG)
            if pid != 0:
                break
            if time.monotonic() >= prazo:
                estourou_tempo = True
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                pid, status, uso = os.wait4(proc.pid, 0)
                break
            time.sleep(0.002)

        wall_ms = int((time.monotonic() - inicio) * 1000)
        proc.returncode = os.waitstatus_to_exitcode(status)
        _matar_tudo()

        tamanho_saida = os.fstat(fout.fileno()).st_size
        fout.seek(0)
        stdout = fout.read(limite_saida).decode("utf-8", errors="replace")
        ferr.seek(0)
        stderr = ferr.read(STDERR_LIMIT_BYTES).decode("utf-8", errors="replace")

    cpu_ms = int((uso.ru_utime + uso.ru_stime) * 1000)
    codigo_saida = proc.returncode

    if estourou_tempo or cpu_ms > tl_ms or codigo_saida == -signal.SIGXCPU:
        veredito = "tle"
    elif tamanho_saida > limite_saida:
        veredito = "ole"
    elif "MemoryError" in stderr or codigo_saida == -signal.SIGKILL:
        veredito = "mle"
    elif codigo_saida != 0:
        veredito = "re"
    else:
        veredito = "ok"

    return {
        "status": veredito,
        "stdout": stdout,
        "stderr": stderr,
        "time_ms": cpu_ms,
        "wall_ms": wall_ms,
        "memory_kb": uso.ru_maxrss,
        "exit_code": codigo_saida,
    }


def main() -> None:
    os.umask(0o077)
    try:
        p = _ler_payload()
        os.mkdir(SOL_DIR, 0o755)
        os.chmod(SOL_DIR, 0o755)
        with open(SOL_PATH, "w", encoding="utf-8") as f:
            f.write(p["code"])
        os.chmod(SOL_PATH, 0o644)

        resultados = []
        estouros = 0
        for i, entrada in enumerate(p["inputs"]):
            r = _executar_caso(
                i,
                entrada,
                int(p["time_limit_ms"]),
                int(p["memory_mb"]),
                int(p["output_limit_bytes"]),
            )
            resultados.append(r)
            if p.get("stop_on_error") and r["status"] != "ok":
                break
            # Mesmo rodando todos os casos (acerto parcial), um código lento ou em laço infinito
            # não pode segurar o juiz: depois de 2 estouros de tempo, os casos restantes não rodam
            # (e contam como não aprovados).
            estouros += r["status"] == "tle"
            if estouros >= 2:
                break
        saida = {"ok": True, "results": resultados}
    except Exception as exc:  # noqa: BLE001 - qualquer falha vira erro interno reportado ao host
        saida = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    sys.stdout.write(json.dumps(saida) + "\n")
    sys.stdout.flush()


if __name__ == "__main__":
    main()
