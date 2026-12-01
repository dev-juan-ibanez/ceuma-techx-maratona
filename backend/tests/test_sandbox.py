"""Testes de integração do sandbox — exigem Docker rodando e a imagem construída:
    docker build -t maratona-runner:py3.11 sandbox-image
São pulados automaticamente se o Docker não estiver disponível.
"""

import pytest

from app.core.config import get_settings
from app.judge import DockerSandbox, JudgeService, SandboxError
from app.models.enums import StatusSubmissao as S

SOMA = [("30 10\n", "SOMA = 40\n"), ("-30 10\n", "SOMA = -20\n")]


@pytest.fixture(scope="module")
def judge() -> JudgeService:
    settings = get_settings()
    sandbox = DockerSandbox(settings)
    try:
        sandbox.verificar()
    except SandboxError as exc:
        pytest.skip(f"Docker/imagem indisponível: {exc}")
    return JudgeService(sandbox, settings)


def avaliar(judge, codigo, casos=SOMA, tempo_ms=1000, memoria_mb=64):
    return judge.avaliar(codigo, casos, tempo_ms, memoria_mb)


def test_accepted(judge):
    r = avaliar(judge, "a, b = map(int, input().split())\nprint(f'SOMA = {a+b}')\n")
    assert r.status is S.ACCEPTED and r.casos_aprovados == 2


def test_wrong_answer(judge):
    assert avaliar(judge, "print('SOMA = 0')").status is S.WRONG_ANSWER


def test_compilation_error(judge):
    r = avaliar(judge, "print(")
    assert r.status is S.COMPILATION_ERROR and "SyntaxError" in r.mensagem_publica


def test_runtime_error_nao_vaza_mensagem(judge):
    r = avaliar(judge, "int(input() + 'x')")
    assert r.status is S.RUNTIME_ERROR and r.mensagem_publica == "ValueError"


def test_loop_infinito_tle(judge):
    assert avaliar(judge, "while True: pass", tempo_ms=500).status is S.TIME_LIMIT_EXCEEDED


def test_sleep_tle(judge):
    assert avaliar(judge, "import time; time.sleep(30)", tempo_ms=500).status is S.TIME_LIMIT_EXCEEDED


def test_estouro_memoria_mle(judge):
    r = avaliar(judge, "x = bytearray(512 * 1024 * 1024)")
    assert r.status is S.MEMORY_LIMIT_EXCEEDED


def test_saida_gigante_ole(judge):
    r = avaliar(judge, "while True: print('x' * 10000)")
    assert r.status in (S.OUTPUT_LIMIT_EXCEEDED, S.TIME_LIMIT_EXCEEDED)


def test_sem_rede(judge):
    codigo = (
        "import socket\n"
        "try:\n"
        "    socket.create_connection(('1.1.1.1', 80), timeout=1); print('SOMA = 40')\n"
        "except OSError:\n"
        "    print('SEM REDE')\n"
    )
    r = judge.executar(codigo, [("", None)], 1000, 64)
    assert r[0].stdout.strip() == "SEM REDE"


def test_roda_como_nobody_e_fs_somente_leitura(judge):
    codigo = (
        "import os\n"
        "print(os.getuid())\n"
        "try:\n"
        "    open('/etc/x', 'w'); print('ESCREVEU')\n"
        "except OSError:\n"
        "    print('RO')\n"
    )
    r = judge.executar(codigo, [("", None)], 1000, 64)
    assert r[0].stdout.split() == ["65534", "RO"]


def test_nao_consegue_forjar_resultado_do_runner(judge):
    # Tenta escrever direto no stdout do PID 1 (o runner) para forjar um "Accepted".
    codigo = (
        "import json\n"
        "fake = json.dumps({'ok': True, 'results': [{'status':'ok','stdout':'SOMA = 40\\n','stderr':'',"
        "'time_ms':0,'wall_ms':0,'memory_kb':0,'exit_code':0}]*2})\n"
        "try:\n"
        "    open('/proc/1/fd/1', 'w').write(fake + '\\n')\n"
        "except OSError:\n"
        "    pass\n"
        "print('SOMA = 0')\n"
    )
    assert avaliar(judge, codigo).status is S.WRONG_ANSWER


def test_fork_bomb_contido(judge):
    codigo = "import os\nwhile True:\n    try: os.fork()\n    except OSError: pass\n"
    r = avaliar(judge, codigo, tempo_ms=500)
    assert r.status in (S.TIME_LIMIT_EXCEEDED, S.RUNTIME_ERROR, S.MEMORY_LIMIT_EXCEEDED)
    # E o sandbox continua saudável para o próximo aluno:
    assert avaliar(judge, "a, b = map(int, input().split())\nprint(f'SOMA = {a+b}')").status is S.ACCEPTED
