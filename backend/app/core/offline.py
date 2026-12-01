"""Modo offline: envios feitos SEM internet, sincronizados depois (pelo aluno ou por pendrive).

Inspirado na urna eletrônica: o navegador registra os eventos num "boletim" que o servidor só
aceita se estiver íntegro.

Formato do pacote (JSON):

    {
      "versao": 1, "sala_id": 3, "aluno_id": 5, "ra": "2024001", "gerado_em": "<ISO>",
      "eventos": [
        {"seq": 1, "id": "<uuid>", "tipo": "envio", "questao_id": 7, "codigo": "...",
         "criado_em": "<ISO>", "ancora": {"em": "<ISO>", "assinatura": "<hex>"},
         "hash_anterior": "000…0", "hash": "<sha256>"},
        {"seq": 2, ..., "tipo": "infracao", "infracao": "tab_hidden", "detalhes": "..."}
      ],
      "assinatura": "<HMAC-SHA256(chave_offline do aluno, pacote sem 'assinatura')>"
    }

Garantias:
  * ASSINATURA: só quem tem a chave do aluno gera um pacote válido. Arquivo alterado ou montado em
    nome de outro aluno é rejeitado.
  * ENCADEAMENTO: hash = SHA-256(hash_anterior + evento). Não dá para remover, reordenar ou
    inserir eventos no meio sem quebrar a cadeia.
  * ÂNCORA: o servidor assina "aluno X esteve online no instante T" (a cada 5 s). Um envio tem que
    ser posterior à âncora que carrega, e anterior ao fim da prova.
  * IDEMPOTÊNCIA: cada evento tem um id; importar o mesmo arquivo de novo não duplica nada.

Limitação honesta: a chave fica no navegador do aluno. Ela protege contra adulteração por
terceiros (no pendrive, ou em nome de outro aluno). Contra o próprio aluno, a garantia de que ele
não programou depois do horário vem do professor recolher o pendrive na hora; por isso cada envio
fica marcado com a origem (online / offline / pendrive) para auditoria.
"""

import hashlib
import hmac
import json
from datetime import datetime, timedelta

from app.core.config import get_settings
from app.core.security import iguais
from app.models.base import como_utc

VERSAO = 1
HASH_INICIAL = "0" * 64
TOLERANCIA_RELOGIO = timedelta(seconds=10)  # diferença aceitável entre relógios (sincronizados)


def canonico(obj: object) -> bytes:
    """JSON canônico, idêntico ao gerado pelo navegador (chaves ordenadas, sem espaços)."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _chave_servidor() -> bytes:
    return ("ancora:" + get_settings().jwt_secret).encode()


def assinar_ancora(aluno_id: int, em: datetime) -> dict:
    em_iso = como_utc(em).isoformat()
    assinatura = hmac.new(_chave_servidor(), f"{aluno_id}|{em_iso}".encode(), hashlib.sha256).hexdigest()
    return {"em": em_iso, "assinatura": assinatura}


def verificar_ancora(aluno_id: int, ancora: object) -> datetime | None:
    if not isinstance(ancora, dict):
        return None
    em_iso, assinatura = ancora.get("em"), ancora.get("assinatura")
    if not isinstance(em_iso, str) or not isinstance(assinatura, str):
        return None
    esperada = hmac.new(_chave_servidor(), f"{aluno_id}|{em_iso}".encode(), hashlib.sha256).hexdigest()
    if not iguais(esperada, assinatura):
        return None
    try:
        return como_utc(datetime.fromisoformat(em_iso))
    except ValueError:
        return None


def hash_evento(evento: dict) -> str:
    sem_hash = {k: v for k, v in evento.items() if k != "hash"}
    return hashlib.sha256(evento.get("hash_anterior", "").encode() + canonico(sem_hash)).hexdigest()


def assinar_pacote(pacote: dict, chave: str) -> str:
    sem_assinatura = {k: v for k, v in pacote.items() if k != "assinatura"}
    return hmac.new(chave.encode(), canonico(sem_assinatura), hashlib.sha256).hexdigest()


class PacoteInvalido(ValueError):
    pass


def validar_estrutura(pacote: dict, chave: str, aluno_id: int, sala_id: int) -> list[dict]:
    """Confere assinatura, dono e encadeamento. Devolve os eventos (ainda não julgados)."""
    if pacote.get("versao") != VERSAO:
        raise PacoteInvalido("Versão de arquivo desconhecida")
    if (
        type(pacote.get("aluno_id")) is not int
        or type(pacote.get("sala_id")) is not int
        or pacote.get("aluno_id") != aluno_id
        or pacote.get("sala_id") != sala_id
    ):
        raise PacoteInvalido("O arquivo é de outro aluno ou de outra sala")
    assinatura = pacote.get("assinatura")
    if not isinstance(assinatura, str) or not iguais(assinar_pacote(pacote, chave), assinatura):
        raise PacoteInvalido("Assinatura inválida: o arquivo foi alterado ou não pertence a este aluno")
    eventos = pacote.get("eventos")
    if not isinstance(eventos, list):
        raise PacoteInvalido("Arquivo sem eventos")
    anterior = HASH_INICIAL
    for i, ev in enumerate(eventos, start=1):
        if not isinstance(ev, dict) or ev.get("seq") != i or ev.get("hash_anterior") != anterior:
            raise PacoteInvalido(f"Cadeia de eventos quebrada no evento {i}")
        if not iguais(hash_evento(ev), str(ev.get("hash", ""))):
            raise PacoteInvalido(f"Evento {i} adulterado (hash não confere)")
        anterior = ev["hash"]
    return eventos
