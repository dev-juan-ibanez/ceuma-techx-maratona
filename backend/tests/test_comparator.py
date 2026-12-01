from app.judge.comparator import comparar
from app.judge.service import _eh_erro_sintaxe, _nome_excecao
from app.models.enums import StatusSubmissao as S


def test_accepted_ignora_espacos_finais_e_crlf():
    assert comparar("SOMA = 40  \r\n\n\n", "SOMA = 40\n") is S.ACCEPTED


def test_presentation_error():
    assert comparar("SOMA =  40", "SOMA = 40") is S.PRESENTATION_ERROR
    assert comparar("1 2 3", "1\n2\n3") is S.PRESENTATION_ERROR


def test_wrong_answer():
    assert comparar("SOMA = 41", "SOMA = 40") is S.WRONG_ANSWER
    assert comparar("", "SOMA = 40") is S.WRONG_ANSWER


def test_detecta_erro_de_sintaxe_apenas_em_tempo_de_compilacao():
    compilacao = "  File \"/tmp/sol/main.py\", line 1\n    print(\n         ^\nSyntaxError: '(' was never closed\n"
    execucao = 'Traceback (most recent call last):\n  File "<string>", line 1\nSyntaxError: invalid syntax\n'
    assert _eh_erro_sintaxe(compilacao)
    assert not _eh_erro_sintaxe(execucao)


def test_nome_excecao_nao_vaza_mensagem():
    stderr = "Traceback (most recent call last):\n  ...\nValueError: invalid literal for int(): 'segredo'\n"
    assert _nome_excecao(stderr) == "ValueError"
