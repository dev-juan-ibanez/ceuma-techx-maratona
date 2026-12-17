"""Nota final do aluno: escala de 0 a 10, só em passos de 0,5, arredondando PARA CIMA.

Ex.: 9,3 -> 9,5 · 9,6 -> 10 · 8,5 -> 8,5. Usa frações exatas (sem erro de ponto flutuante:
7/10 de 10 é exatamente 7, e não 7,0000001 -> 7,5).
"""

import math
from fractions import Fraction


def calcular_nota(pontos: float, total: int) -> float:
    """`pontos` = soma do aproveitamento de cada questão (1 = 100%; acerto parcial vale a fração).
    Ex.: 2 questões, uma com 100% e outra com 50% -> 1,5 ponto de 2 -> 7,5."""
    if total <= 0:
        return 0.0
    # Fraction a partir do valor arredondado: 0,1 + 0,2 vira exatamente 3/10 (e não 0,30000000000000004).
    p = Fraction(str(round(max(0.0, min(float(pontos), total)), 6)))
    # nota bruta = pontos/total * 10; em "meios pontos" = pontos * 20 / total
    return math.ceil(p * 20 / total) / 2


def melhor_por_questao(linhas) -> dict:
    """[(chave, aproveitamento), ...] -> {chave: melhor aproveitamento} (vale o melhor envio)."""
    melhor: dict = {}
    for chave, valor in linhas:
        melhor[chave] = max(melhor.get(chave, 0.0), valor or 0.0)
    return melhor


def percentual(aproveitamento: float) -> int:
    """0,6 -> 60 (para baixo: 99,9% não aparece como 100%)."""
    return int(round(aproveitamento * 100, 6))
