"""Modo offline: envios sem internet sincronizados pelo aluno ou importados pelo professor (pendrive)."""

import copy
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.core.offline import HASH_INICIAL, assinar_pacote, hash_evento
from app.db.session import SessionLocal
from app.models import Sala
from tests.test_api import client, entrar, login, preparar_sala  # noqa: F401  (client é fixture)


def montar_pacote(aluno: dict, sala: dict, eventos: list[dict], chave: str | None = None) -> dict:
    """Igual ao que o navegador gera: eventos encadeados por hash + assinatura HMAC."""
    anterior, lista = HASH_INICIAL, []
    for i, e in enumerate(eventos, start=1):
        ev = {
            "seq": i,
            "id": str(uuid4()),
            "hash_anterior": anterior,
            "ancora": aluno["ancora"],
            "criado_em": datetime.now(UTC).isoformat(),
            **e,
        }
        ev["hash"] = hash_evento(ev)
        anterior = ev["hash"]
        lista.append(ev)
    pacote = {
        "versao": 1,
        "sala_id": sala["id"],
        "aluno_id": aluno["aluno_id"],
        "ra": "000111",
        "gerado_em": datetime.now(UTC).isoformat(),
        "eventos": lista,
    }
    pacote["assinatura"] = assinar_pacote(pacote, chave or aluno["chave_offline"])
    return pacote


def _cenario(client, **extra):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, q = preparar_sala(client, h, **extra)
    aluno = entrar(client, sala).json()
    ha = {"Authorization": f"Bearer {aluno['token']}"}
    return h, sala, q, aluno, ha


def test_aluno_sincroniza_quando_a_internet_volta(client):
    h, sala, q, aluno, ha = _cenario(client)
    pacote = montar_pacote(
        aluno,
        sala,
        [
            {"tipo": "envio", "questao_id": q["id"], "codigo": "errado"},
            {"tipo": "infracao", "infracao": "tab_hidden", "detalhes": "trocou de aba sem internet"},
            {"tipo": "envio", "questao_id": q["id"], "codigo": "CORRETO"},
        ],
    )
    rel = client.post("/api/aluno/sincronizar", json=pacote, headers=ha).json()
    assert [i["resultado"] for i in rel["itens"]] == ["aceito", "aceito", "aceito"]
    assert [i["status"] for i in rel["itens"] if i["tipo"] == "envio"] == ["wrong_answer", "accepted"]

    envios = client.get(f"/api/professor/salas/{sala['id']}/submissoes", headers=h).json()
    assert {e["origem"] for e in envios} == {"offline"}
    assert client.get(f"/api/professor/salas/{sala['id']}/placar", headers=h).json()[0]["resolvidas"] == 1
    infr = client.get(f"/api/professor/salas/{sala['id']}/infracoes", headers=h).json()
    assert infr[0]["detalhes"].startswith("[offline]")

    # Sincronizar de novo (ex.: a resposta se perdeu) não duplica nada.
    rel2 = client.post("/api/aluno/sincronizar", json=pacote, headers=ha).json()
    assert [i["resultado"] for i in rel2["itens"]] == ["duplicado"] * 3
    assert len(client.get(f"/api/professor/salas/{sala['id']}/submissoes", headers=h).json()) == 2


def test_professor_importa_pendrive_depois_do_fim(client):
    h, sala, q, aluno, _ = _cenario(client)
    pacote = montar_pacote(aluno, sala, [{"tipo": "envio", "questao_id": q["id"], "codigo": "CORRETO"}])
    client.post(f"/api/professor/salas/{sala['id']}/encerrar", headers=h)  # a prova acabou

    rel = client.post(f"/api/professor/salas/{sala['id']}/importar", json=pacote, headers=h).json()
    assert rel["aceitos"] == 1 and rel["itens"][0]["status"] == "accepted"
    envio = client.get(f"/api/professor/salas/{sala['id']}/submissoes", headers=h).json()[0]
    assert envio["origem"] == "pendrive"
    assert client.get(f"/api/professor/salas/{sala['id']}/alunos", headers=h).json()[0]["nota"] > 0


def test_arquivo_adulterado_e_rejeitado(client):
    h, sala, q, aluno, ha = _cenario(client)
    pacote = montar_pacote(aluno, sala, [{"tipo": "envio", "questao_id": q["id"], "codigo": "errado"}])
    adulterado = copy.deepcopy(pacote)
    adulterado["eventos"][0]["codigo"] = "CORRETO"  # troca o código depois de assinado
    r = client.post(f"/api/professor/salas/{sala['id']}/importar", json=adulterado, headers=h)
    assert r.status_code == 422 and "Assinatura inválida" in r.json()["detail"]


def test_pacote_em_nome_de_outro_aluno_e_rejeitado(client):
    h, sala, q, aluno, _ = _cenario(client)
    colega = entrar(client, sala, ra="222").json()
    # Assinado com a chave do aluno, mas dizendo ser do colega.
    falso = montar_pacote(
        {**aluno, "aluno_id": colega["aluno_id"]},
        sala,
        [{"tipo": "envio", "questao_id": q["id"], "codigo": "CORRETO"}],
        chave=aluno["chave_offline"],
    )
    r = client.post(f"/api/professor/salas/{sala['id']}/importar", json=falso, headers=h)
    assert r.status_code == 422


def test_remover_evento_quebra_a_cadeia_mesmo_reassinando(client):
    h, sala, q, aluno, _ = _cenario(client)
    pacote = montar_pacote(
        aluno,
        sala,
        [
            {"tipo": "infracao", "infracao": "tab_hidden"},
            {"tipo": "envio", "questao_id": q["id"], "codigo": "CORRETO"},
        ],
    )
    sem_infracao = copy.deepcopy(pacote)
    sem_infracao["eventos"] = sem_infracao["eventos"][1:]  # some com a infração
    sem_infracao["assinatura"] = assinar_pacote(sem_infracao, aluno["chave_offline"])
    r = client.post(f"/api/professor/salas/{sala['id']}/importar", json=sem_infracao, headers=h)
    assert r.status_code == 422 and "Cadeia" in r.json()["detail"]


def test_envio_feito_depois_do_fim_e_rejeitado(client):
    h, sala, q, aluno, ha = _cenario(client)
    with SessionLocal() as db:  # a prova terminou há 1 minuto
        s = db.get(Sala, sala["id"])
        s.inicio_em = datetime.now(UTC) - timedelta(minutes=s.duracao_minutos + 1)
        db.commit()
    pacote = montar_pacote(aluno, sala, [{"tipo": "envio", "questao_id": q["id"], "codigo": "CORRETO"}])
    rel = client.post(f"/api/professor/salas/{sala['id']}/importar", json=pacote, headers=h).json()
    assert rel["itens"][0]["resultado"] == "rejeitado"
    assert rel["itens"][0]["motivo"] in (
        "feito fora do horário da prova",
        "horário inconsistente com a âncora do servidor",
    )


def test_ancora_forjada_e_rejeitada(client):
    h, sala, q, aluno, _ = _cenario(client)
    falsa = {"em": (datetime.now(UTC) - timedelta(hours=1)).isoformat(), "assinatura": "0" * 64}
    pacote = montar_pacote(
        {**aluno, "ancora": falsa}, sala, [{"tipo": "envio", "questao_id": q["id"], "codigo": "CORRETO"}]
    )
    rel = client.post(f"/api/professor/salas/{sala['id']}/importar", json=pacote, headers=h).json()
    assert rel["itens"][0]["motivo"] == "âncora de tempo inválida"


def test_limite_de_tentativas_vale_somando_online_e_offline(client):
    h, sala, q, aluno, ha = _cenario(client, max_tentativas=2)
    client.post(f"/api/aluno/questoes/{q['id']}/enviar", json={"codigo": "errado"}, headers=ha)  # online
    pacote = montar_pacote(
        aluno,
        sala,
        [
            {"tipo": "envio", "questao_id": q["id"], "codigo": "errado"},
            {"tipo": "envio", "questao_id": q["id"], "codigo": "CORRETO"},  # seria a 3ª
        ],
    )
    rel = client.post("/api/aluno/sincronizar", json=pacote, headers=ha).json()
    assert [i["resultado"] for i in rel["itens"]] == ["aceito", "rejeitado"]
    assert rel["itens"][1]["motivo"] == "limite de tentativas atingido"


def test_professor_nao_importa_em_sala_errada(client):
    h, sala, q, aluno, _ = _cenario(client)
    outra, _ = preparar_sala(client, h)
    pacote = montar_pacote(aluno, sala, [{"tipo": "envio", "questao_id": q["id"], "codigo": "CORRETO"}])
    assert client.post(f"/api/professor/salas/{outra['id']}/importar", json=pacote, headers=h).status_code == 404
    h2 = login(client, "p2@x.com", "senha-p2-segura")
    assert client.post(f"/api/professor/salas/{sala['id']}/importar", json=pacote, headers=h2).status_code == 404


def test_entradas_hostis_nao_geram_erro_500(client):
    """Achados do teste de segurança: emoji na assinatura, ids booleanos/gigantes."""
    h, sala, q, aluno, ha = _cenario(client)
    base = {"versao": 1, "aluno_id": aluno["aluno_id"], "sala_id": sala["id"], "eventos": [], "assinatura": "😀" * 10}
    assert client.post("/api/aluno/sincronizar", json=base, headers=ha).status_code == 422
    for aluno_id in (True, 2**63, -1, "1"):
        r = client.post(f"/api/professor/salas/{sala['id']}/importar", json={**base, "aluno_id": aluno_id}, headers=h)
        assert r.status_code in (404, 422), (aluno_id, r.status_code)
    for rota in (f"/api/professor/salas/{2**63}", f"/api/professor/questoes/{2**63}"):
        assert client.get(rota, headers=h).status_code == 404
    pacote = montar_pacote(aluno, sala, [{"tipo": "envio", "questao_id": q["id"], "codigo": "CORRETO"}])
    pacote["eventos"][0]["hash"] = "ção" * 20
    assert client.post("/api/aluno/sincronizar", json=pacote, headers=ha).status_code == 422


def test_mesmo_pacote_sincronizado_em_paralelo_nao_duplica_nem_quebra(client):
    """Achado do teste de segurança: corridas na sincronização davam HTTP 500."""
    from concurrent.futures import ThreadPoolExecutor

    h, sala, q, aluno, ha = _cenario(client)
    pacote = montar_pacote(
        aluno,
        sala,
        [{"tipo": "envio", "questao_id": q["id"], "codigo": "CORRETO"}, {"tipo": "infracao", "infracao": "tab_hidden"}],
    )
    with ThreadPoolExecutor(max_workers=6) as ex:
        rs = list(ex.map(lambda _: client.post("/api/aluno/sincronizar", json=pacote, headers=ha), range(6)))
    assert all(r.status_code in (200, 409, 503) for r in rs), [r.status_code for r in rs]
    assert len(client.get(f"/api/professor/salas/{sala['id']}/submissoes", headers=h).json()) == 1
    assert len(client.get(f"/api/professor/salas/{sala['id']}/infracoes", headers=h).json()) == 1
    # Pela importação do professor ao mesmo tempo: idem.
    with ThreadPoolExecutor(max_workers=4) as ex:
        rs = list(
            ex.map(
                lambda _: client.post(f"/api/professor/salas/{sala['id']}/importar", json=pacote, headers=h), range(4)
            )
        )
    assert all(r.status_code == 200 for r in rs)
    assert len(client.get(f"/api/professor/salas/{sala['id']}/submissoes", headers=h).json()) == 1
