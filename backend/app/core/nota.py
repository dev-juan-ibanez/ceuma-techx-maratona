"""Nota final do aluno: escala de 0 a 10, só em passos de 0,5, arredondando PARA CIMA.

Ex.: 9,3 -> 9,5 · 9,6 -> 10 · 8,5 -> 8,5. Usa frações exatas (sem erro de ponto flutuante:
7/10 de 10 é exatamente 7, e não 7,0000001 -> 7,5).
"""

import math
from fractions import Fraction


def calcular_nota(resolvidas: int, total: int) -> float:
    if total <= 0:
        return 0.0
    resolvidas = max(0, min(resolvidas, total))
    # nota bruta = resolvidas/total * 10; em "meios pontos" = resolvidas * 20 / total
    return math.ceil(Fraction(resolvidas * 20, total)) / 2
