"""Senhas (Argon2id), JWT do professor e tokens opacos dos alunos."""

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings

_hasher = PasswordHasher()  # Argon2id com parâmetros recomendados pela RFC 9106
# Hash "fantasma" para equalizar o tempo de resposta quando o e-mail não existe.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))

# Alfabeto sem caracteres ambíguos (0/O, 1/I/L) -> 31^6 ≈ 887 milhões de códigos.
_ALFABETO_SALA = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"


def iguais(a: str, b: str) -> bool:
    """Comparação em tempo constante que aceita QUALQUER texto.

    `hmac.compare_digest` com str não-ASCII lança TypeError (HTTP 500 com um emoji na assinatura);
    comparando os bytes UTF-8 isso não acontece.
    """
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def hash_senha(senha: str) -> str:
    return _hasher.hash(senha)


def verificar_senha(senha: str, senha_hash: str | None) -> bool:
    try:
        return _hasher.verify(senha_hash or _DUMMY_HASH, senha) and senha_hash is not None
    except (VerificationError, InvalidHashError):
        return False


def criar_token_professor(professor_id: int) -> str:
    s = get_settings()
    agora = datetime.now(UTC)
    payload = {
        "sub": str(professor_id),
        "role": "equipe",  # admin/professor/monitor: o papel real vem do banco a cada requisição
        "iat": agora,
        "exp": agora + timedelta(minutes=s.jwt_expire_minutes),
    }
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm)


def decodificar_token_professor(token: str) -> int | None:
    s = get_settings()
    try:
        payload = jwt.decode(
            token,
            s.jwt_secret,
            algorithms=[s.jwt_algorithm],  # lista fixa: impede ataque "alg=none"
            options={"require": ["exp", "iat", "sub"]},
        )
    except jwt.PyJWTError:
        return None
    if payload.get("role") not in ("equipe", "professor"):
        return None
    try:
        return int(payload["sub"])
    except (TypeError, ValueError):
        return None


def gerar_token_aluno() -> tuple[str, str]:
    """Retorna (token para o cliente, hash SHA-256 para o banco). O token puro nunca é salvo."""
    token = secrets.token_urlsafe(32)
    return token, hash_token(token)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def gerar_codigo_sala(tamanho: int = 6) -> str:
    return "".join(secrets.choice(_ALFABETO_SALA) for _ in range(tamanho))
