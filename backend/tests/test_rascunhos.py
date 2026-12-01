"""Rascunhos: questão incompleta, sala em preparação e código do aluno guardado no servidor."""

from datetime import UTC, datetime, timedelta

from tests.test_api import QUESTAO, client, entrar, login, preparar_sala  # noqa: F401


def test_questao_rascunho_pode_estar_incompleta_mas_nao_entra_em_sala(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    # Incompleta sem rascunho: recusada.
    assert client.post("/api/professor/questoes", json={"titulo": "Meia questão"}, headers=h).status_code == 422
    # Como rascunho: aceita (sem descrição, sem casos).
    r = client.post("/api/professor/questoes", json={"titulo": "Meia questão", "rascunho": True}, headers=h)
    assert r.status_code == 201 and r.json()["rascunho"] is True
    qid = r.json()["id"]
    lista = client.get("/api/professor/questoes", headers=h).json()
    assert next(q for q in lista if q["id"] == qid)["rascunho"] is True

    sala, _ = preparar_sala(client, h)
    r = client.put(f"/api/professor/salas/{sala['id']}/questoes", json={"questao_ids": [qid]}, headers=h)
    assert r.status_code == 409 and "rascunho" in r.json()["detail"]
    assert client.post(f"/api/professor/questoes/{qid}/testar", json={"codigo": "x"}, headers=h).status_code == 422

    # Publicar exige estar completa.
    assert client.put(f"/api/professor/questoes/{qid}", json={"titulo": "Meia questão"}, headers=h).status_code == 422
    pub = client.put(f"/api/professor/questoes/{qid}", json={**QUESTAO, "rascunho": False}, headers=h)
    assert pub.status_code == 200 and pub.json()["rascunho"] is False
    assert (
        client.put(f"/api/professor/salas/{sala['id']}/questoes", json={"questao_ids": [qid]}, headers=h).status_code
        == 200
    )
    # Em uso numa sala: não volta a ser rascunho.
    r = client.put(f"/api/professor/questoes/{qid}", json={**QUESTAO, "rascunho": True}, headers=h)
    assert r.status_code == 409


def test_sala_rascunho_e_invisivel_ate_publicar(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    inicio = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
    sala = client.post(
        "/api/professor/salas",
        json={"nome": "Prep", "inicio_em": inicio, "duracao_minutos": 60, "ativa": True, "rascunho": True},
        headers=h,
    ).json()
    assert sala["situacao"] == "rascunho"
    creds = {"codigo": sala["codigo"], "senha": sala["senha"]}
    assert client.post("/api/salas/verificar", json=creds).status_code == 404  # código e senha não funcionam
    assert entrar(client, sala).status_code == 404

    r = client.post(f"/api/professor/salas/{sala['id']}/publicar", headers=h)
    assert r.status_code == 409 and "questão" in r.json()["detail"]  # sala vazia não publica
    q = client.post("/api/professor/questoes", json=QUESTAO, headers=h).json()
    client.put(f"/api/professor/salas/{sala['id']}/questoes", json={"questao_ids": [q["id"]]}, headers=h)
    pub = client.post(f"/api/professor/salas/{sala['id']}/publicar", headers=h).json()
    assert pub["rascunho"] is False and pub["situacao"] == "em_andamento"
    assert entrar(client, sala).status_code == 201
    # Com aluno dentro, não volta a ser rascunho.
    r = client.patch(f"/api/professor/salas/{sala['id']}", json={"rascunho": True}, headers=h)
    assert r.status_code == 409


def test_iniciar_publica_o_rascunho(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, _ = preparar_sala(client, h, rascunho=True)
    assert sala["situacao"] == "rascunho"
    r = client.post(f"/api/professor/salas/{sala['id']}/iniciar", headers=h).json()
    assert r["rascunho"] is False and r["situacao"] == "em_andamento"


def test_rascunho_de_codigo_volta_em_outro_computador(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, q = preparar_sala(client, h)
    aluno = entrar(client, sala).json()
    ha = {"Authorization": f"Bearer {aluno['token']}"}
    r = client.put(f"/api/aluno/questoes/{q['id']}/rascunho", json={"codigo": "# meu código\nprint(1)"}, headers=ha)
    assert r.status_code == 200 and r.json()["atualizado_em"]
    # Salvar de novo na sequência: rate limit (1/s), sem erro de servidor.
    assert client.put(f"/api/aluno/questoes/{q['id']}/rascunho", json={"codigo": "x"}, headers=ha).status_code == 429

    # Trocou de computador: reentrada com código do professor -> o rascunho está lá.
    cod = client.post(f"/api/professor/salas/{sala['id']}/alunos/{aluno['aluno_id']}/reentrada", headers=h).json()
    novo = entrar(client, sala, codigo_reentrada=cod["codigo_reentrada"]).json()
    prova = client.get("/api/aluno/prova", headers={"Authorization": f"Bearer {novo['token']}"}).json()
    questao = next(x for x in prova["questoes"] if x["id"] == q["id"])
    assert questao["rascunho_servidor"]["codigo"] == "# meu código\nprint(1)"
    # Rascunho não é envio: nenhuma tentativa gasta.
    assert questao["tentativas_usadas"] == 0


def test_rascunho_de_codigo_so_durante_a_prova_e_na_propria_sala(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, q = preparar_sala(client, h)
    outra, q2 = preparar_sala(client, h)
    ha = {"Authorization": f"Bearer {entrar(client, sala).json()['token']}"}
    assert client.put(f"/api/aluno/questoes/{q2['id']}/rascunho", json={"codigo": "x"}, headers=ha).status_code == 404
    client.post("/api/aluno/finalizar", headers=ha)
    assert client.put(f"/api/aluno/questoes/{q['id']}/rascunho", json={"codigo": "x"}, headers=ha).status_code == 403


# ------------------------------------------------------------------ achados do QA
def test_sala_em_andamento_sem_questoes_nao_aceita_entrada(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    inicio = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
    sala = client.post(
        "/api/professor/salas",
        json={"nome": "Vazia", "inicio_em": inicio, "duracao_minutos": 60, "ativa": True},
        headers=h,
    ).json()
    r = client.post("/api/salas/verificar", json={"codigo": sala["codigo"], "senha": sala["senha"]})
    assert r.status_code == 409 and "não tem questões" in r.json()["detail"]
    assert entrar(client, sala).status_code == 409


def test_estado_avisa_mudanca_de_questoes_e_de_horario(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, q = preparar_sala(client, h, n_questoes=2)
    ha = {"Authorization": f"Bearer {entrar(client, sala).json()['token']}"}
    antes = client.get("/api/aluno/estado", headers=ha).json()
    ids = [x["questao_id"] for x in sala["questoes"]] if sala.get("questoes") else None
    novas = client.get(f"/api/professor/salas/{sala['id']}", headers=h).json()["questoes"]
    client.put(
        f"/api/professor/salas/{sala['id']}/questoes",
        json={"questao_ids": [x["questao_id"] for x in reversed(novas)]},
        headers=h,
    )
    client.patch(f"/api/professor/salas/{sala['id']}", json={"duracao_minutos": 90}, headers=h)
    depois = client.get("/api/aluno/estado", headers=ha).json()
    assert depois["versao_questoes"] != antes["versao_questoes"]  # o aluno recarrega as questões
    assert depois["fim_em"] != antes["fim_em"]  # e o cronômetro
    assert ids is None or ids


def test_encerrada_pelo_professor(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, _ = preparar_sala(client, h)
    ha = {"Authorization": f"Bearer {entrar(client, sala).json()['token']}"}
    client.post(f"/api/professor/salas/{sala['id']}/encerrar", headers=h)
    prova = client.get("/api/aluno/prova", headers=ha).json()
    assert prova["sala"]["situacao"] == "encerrada" and prova["sala"]["encerrada_pelo_professor"] is True


# ------------------------------------------------------------------ achados do teste de carga
def test_enviar_repetido_com_a_mesma_chave_nao_gasta_outra_tentativa(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, q = preparar_sala(client, h, max_tentativas=3)
    ha = {"Authorization": f"Bearer {entrar(client, sala).json()['token']}"}
    corpo = {"codigo": "errado", "id_envio": "a1b2c3d4-0000-4000-8000-000000000001"}
    r1 = client.post(f"/api/aluno/questoes/{q['id']}/enviar", json=corpo, headers=ha).json()
    r2 = client.post(f"/api/aluno/questoes/{q['id']}/enviar", json=corpo, headers=ha).json()  # reenvio
    assert r1["id"] == r2["id"] and r2["tentativa"] == 1 and r2["status"] == "wrong_answer"
    assert len(client.get(f"/api/professor/salas/{sala['id']}/submissoes", headers=h).json()) == 1


def test_pendentes_orfaos_devolvem_a_tentativa(client):
    from app.api.routes.aluno import limpar_pendentes_orfaos
    from app.db.session import SessionLocal
    from app.models import StatusSubmissao, Submissao

    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, q = preparar_sala(client, h)
    aluno = entrar(client, sala).json()
    with SessionLocal() as db:  # simula um envio que ficou "pending" (o banco caiu no meio)
        db.add(
            Submissao(
                aluno_id=aluno["aluno_id"],
                sala_id=sala["id"],
                questao_id=q["id"],
                tentativa=1,
                codigo="x",
                status=StatusSubmissao.PENDENTE,
                segundos_desde_inicio=0,
                criado_em=datetime.now(UTC) - timedelta(minutes=10),
            )
        )
        db.commit()
        assert limpar_pendentes_orfaos(db) == 1
        assert db.query(Submissao).count() == 0
