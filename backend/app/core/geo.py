"""Distância entre dois pontos (latitude/longitude) e a regra do "local da prova".

A posição vem do navegador do aluno (Geolocation API): é uma barreira contra quem tenta fazer a
prova de casa, não uma garantia (dá para falsificar com ferramentas de desenvolvedor).
"""

from math import asin, cos, radians, sin, sqrt

RAIO_TERRA_M = 6_371_000
# Tolerância para a imprecisão do navegador (Wi-Fi costuma dar 15 a 60 m). Somada ao raio da sala,
# mas no máximo isto: uma leitura muito imprecisa não pode "esticar" a área.
TOLERANCIA_MAX_M = 150
# Acima disto a leitura não serve (ex.: localização só pelo IP, sem Wi-Fi nem GPS).
PRECISAO_MAXIMA_M = 1000


def distancia_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Fórmula de haversine (boa o bastante para distâncias de metros a quilômetros)."""
    dlat, dlng = radians(lat2 - lat1), radians(lng2 - lng1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlng / 2) ** 2
    return 2 * RAIO_TERRA_M * asin(sqrt(a))


def conferir_local(
    centro_lat: float, centro_lng: float, raio_m: int, lat: float, lng: float, precisao_m: float
) -> str | None:
    """None se está dentro da área; senão, a mensagem para o aluno."""
    if precisao_m > PRECISAO_MAXIMA_M:
        return (
            f"Sua localização está imprecisa demais (±{round(precisao_m)} m). Ligue o Wi-Fi ou a localização "
            "do computador e tente de novo. Se não der certo, chame o professor."
        )
    d = distancia_m(centro_lat, centro_lng, lat, lng)
    if d <= raio_m + min(precisao_m, TOLERANCIA_MAX_M):
        return None
    distancia = f"{d / 1000:.1f} km".replace(".", ",") if d >= 1000 else f"{round(d)} m"
    return (
        f"Esta maratona só pode ser feita no local da prova. Você está a cerca de {distancia} de lá "
        f"(limite: {raio_m} m). Se você está no local, chame o professor."
    )
