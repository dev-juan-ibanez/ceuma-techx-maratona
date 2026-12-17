"""Comparação de saída no estilo Beecrowd/URI.

- Accepted: idêntica após normalizar quebras de linha, espaços no fim das linhas e linhas vazias finais.
  Maiúsculas e minúsculas NÃO importam ("Ola, ANA!" vale o mesmo que "ola, ana!"): muita resposta
  certa era recusada só por isso.
- Presentation Error: mesmos "tokens", mas espaçamento/quebras diferentes.
- Wrong Answer: caso contrário.
"""

from app.models.enums import StatusSubmissao


def normalizar(texto: str) -> str:
    texto = texto.replace("\r\n", "\n").replace("\r", "\n")
    linhas = [ln.rstrip() for ln in texto.split("\n")]
    while linhas and linhas[-1] == "":
        linhas.pop()
    return "\n".join(linhas)


def comparar(obtida: str, esperada: str) -> StatusSubmissao:
    if normalizar(obtida).casefold() == normalizar(esperada).casefold():
        return StatusSubmissao.ACCEPTED
    if obtida.casefold().split() == esperada.casefold().split():
        return StatusSubmissao.PRESENTATION_ERROR
    return StatusSubmissao.WRONG_ANSWER
