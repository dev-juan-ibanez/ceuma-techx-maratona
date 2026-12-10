"""Fim do tempo sem entregar: o último código salvo de cada questão é enviado automaticamente."""

from datetime import timedelta

from sqlalchemy import select

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.judge import JudgeService
from app.models import Sala, Submissao
from app.models.base import agora_utc
from app.services.envio_final import processar_sala, salas_pendentes, tem_codigo
from tests.test_api import SandboxFalso, client, entrar, login, preparar_sala  # noqa: F401


def _rascunho(client, aluno, questao_id, codigo):
    from app.api.routes import aluno as rotas_aluno

    rotas_aluno._ultimo_rascunho.clear()  # limite de 1 salvamento/s por aluno
    h = {"Authorization": f"Bearer {aluno['token']}"}
    r = client.put(f"/api/aluno/questoes/{questao_id}/rascunho", json={"codigo": codigo}, headers=h)
    assert r.status_code == 200, r.text


def _terminar(sala_id, minutos_atras=3):
    with SessionLocal() as db:
        s = db.get(Sala, sala_id)
        s.inicio_em = agora_utc() - timedelta(minutes=s.duracao_minutos + minutos_atras)
        db.commit()


def _envios(aluno_id):
    with SessionLocal() as db:
        return [
            (s.questao_id, s.tentativa, s.status.value, s.origem.value)
            for s in db.scalars(select(Submissao).where(Submissao.aluno_id == aluno_id).order_by(Submissao.id))
        ]


def _rodar():
    judge = JudgeService(SandboxFalso(), get_settings())
    with SessionLocal() as db:
        return {sid: processar_sala(db, judge, sid) for sid in salas_pendentes(db)}


def test_quem_nao_entregou_tem_o_ultimo_codigo_enviado(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, q1 = preparar_sala(client, h, n_questoes=2)
    q2 = client.get(f"/api/professor/salas/{sala['id']}", headers=h).json()["questoes"][1]["questao_id"]

    ana = entrar(client, sala, ra="001").json()  # não enviou nada; deixou a 1 pronta e a 2 só com comentário
    _rascunho(client, ana, q1["id"], "print('CORRETO')")
    _rascunho(client, ana, q2, "# Python 3.11 — leia com input() e imprima com print()\n\n")

    bia = entrar(client, sala, ra="002").json()  # enviou errado e não mexeu mais na 1; mudou a 2
    hb = {"Authorization": f"Bearer {bia['token']}"}
    client.post(f"/api/aluno/questoes/{q1['id']}/enviar", json={"codigo": "x = 1"}, headers=hb)
    _rascunho(client, bia, q1["id"], "x = 1")
    _rascunho(client, bia, q2, "errado = True")

    caio = entrar(client, sala, ra="003").json()  # entregou antes do fim: decidiu não enviar
    _rascunho(client, caio, q1["id"], "print('CORRETO')")
    client.post("/api/aluno/finalizar", headers={"Authorization": f"Bearer {caio['token']}"})

    davi = entrar(client, sala, ra="004").json()  # bloqueado e ninguém liberou até o fim: envia também
    _rascunho(client, davi, q1["id"], "print('CORRETO')")
    client.post(
        f"/api/professor/salas/{sala['id']}/alunos/{davi['aluno_id']}/bloquear",
        headers=h,
        json={"motivo": "Celular na mesa"},
    )

    # Durante a prova (e na folga logo depois do fim) nada é enviado.
    assert _rodar() == {}
    _terminar(sala["id"], minutos_atras=1)
    assert _rodar() == {}

    _terminar(sala["id"], minutos_atras=3)
    assert _rodar() == {sala["id"]: 3}
    assert _envios(ana["aluno_id"]) == [(q1["id"], 1, "accepted", "automatico")]
    assert _envios(bia["aluno_id"]) == [(q1["id"], 1, "wrong_answer", "online"), (q2, 1, "wrong_answer", "automatico")]
    assert _envios(caio["aluno_id"]) == []
    assert _envios(davi["aluno_id"]) == [(q1["id"], 1, "accepted", "automatico")]

    # Conta na nota e aparece como automático para o professor.
    alunos = {a["ra"]: a for a in client.get(f"/api/professor/salas/{sala['id']}/alunos", headers=h).json()}
    assert alunos["000001"]["resolvidas"] == 1 and alunos["000001"]["nota"] == 5.0
    envios = client.get(f"/api/professor/salas/{sala['id']}/submissoes", headers=h).json()
    assert any(e["origem"] == "automatico" for e in envios)

    # Roda uma vez só.
    assert _rodar() == {}


def test_reabrir_a_sala_permite_novo_envio_final(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, q1 = preparar_sala(client, h, n_questoes=1)
    ana = entrar(client, sala, ra="001").json()
    _rascunho(client, ana, q1["id"], "print('versão 1')")
    _terminar(sala["id"])
    assert _rodar() == {sala["id"]: 1}

    assert client.post(f"/api/professor/salas/{sala['id']}/iniciar", headers=h).status_code == 200
    _rascunho(client, ana, q1["id"], "print('CORRETO versão 2')")
    _terminar(sala["id"])
    assert _rodar() == {sala["id"]: 1}
    assert [e[2:] for e in _envios(ana["aluno_id"])] == [("wrong_answer", "automatico"), ("accepted", "automatico")]


def test_codigo_vazio_ou_so_comentario_nao_conta():
    assert not tem_codigo("")
    assert not tem_codigo("# Python 3.11 — leia com input()\n\n   \n# outro")
    assert tem_codigo("# comentário\nprint(1)")


def test_quem_estava_sem_internet_no_fim_fica_para_o_pendrive(client):
    from app.models import Aluno

    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, q1 = preparar_sala(client, h, n_questoes=1)
    eva = entrar(client, sala, ra="005").json()
    _rascunho(client, eva, q1["id"], "print('CORRETO')")  # rascunho velho: a internet caiu depois disso
    _terminar(sala["id"])
    with SessionLocal() as db:
        db.get(Aluno, eva["aluno_id"]).ultimo_acesso_em = agora_utc() - timedelta(minutes=30)
        db.commit()
    assert _rodar() == {sala["id"]: 0}
    assert _envios(eva["aluno_id"]) == []


def test_envio_final_que_chega_pelo_pendrive(client):
    from tests.test_offline import montar_pacote

    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, q1 = preparar_sala(client, h, n_questoes=2)
    q2 = client.get(f"/api/professor/salas/{sala['id']}", headers=h).json()["questoes"][1]["questao_id"]
    aluno = entrar(client, sala).json()
    ha = {"Authorization": f"Bearer {aluno['token']}"}
    client.post(f"/api/aluno/questoes/{q1['id']}/enviar", json={"codigo": "x = 1"}, headers=ha)
    final = {"tipo": "envio", "detalhes": "envio_final"}
    pacote = montar_pacote(
        aluno,
        sala,
        [
            {**final, "questao_id": q1["id"], "codigo": "x = 1"},  # igual ao último: não gasta tentativa
            {**final, "questao_id": q2, "codigo": "# só o modelo\n"},  # vazio: ignorado
            {**final, "questao_id": q2, "codigo": "print('CORRETO')"},
        ],
    )
    client.post(f"/api/professor/salas/{sala['id']}/encerrar", headers=h)
    rel = client.post(f"/api/professor/salas/{sala['id']}/importar", json=pacote, headers=h).json()
    assert [(i["resultado"], i.get("motivo")) for i in rel["itens"]] == [
        ("duplicado", "envio final igual ao último envio"),
        ("rejeitado", "envio final sem código"),
        ("aceito", None),
    ]
    assert rel["itens"][2]["status"] == "accepted"


def test_salvamento_final_no_fim_do_tempo_entra_no_envio_automatico(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, q1 = preparar_sala(client, h, n_questoes=2)
    q2 = client.get(f"/api/professor/salas/{sala['id']}", headers=h).json()["questoes"][1]["questao_id"]
    ana = entrar(client, sala, ra="006").json()
    ha = {"Authorization": f"Bearer {ana['token']}"}
    _rascunho(client, ana, q1["id"], "print('versão velha')")
    # O tempo acabou há 30 s; o navegador manda o código de todas as questões de uma vez.
    _terminar(sala["id"], minutos_atras=0.5)
    corpo = {
        "rascunhos": [{"questao_id": q1["id"], "codigo": "print('CORRETO')"}, {"questao_id": q2, "codigo": "y = 2"}]
    }
    assert client.put("/api/aluno/rascunhos/final", json=corpo, headers=ha).status_code == 204
    # Questão de outra sala é ignorada; depois da tolerância de 60 s, recusa.
    _terminar(sala["id"], minutos_atras=3)
    assert client.put("/api/aluno/rascunhos/final", json=corpo, headers=ha).status_code == 403
    assert _rodar() == {sala["id"]: 2}
    assert [e[2] for e in _envios(ana["aluno_id"])] == ["accepted", "wrong_answer"]


def test_professor_ou_monitor_encerra_a_prova_de_um_aluno_bloqueado(client):
    from app.models import Aluno

    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, q1 = preparar_sala(client, h, n_questoes=2)
    rui = entrar(client, sala, ra="007").json()
    _rascunho(client, rui, q1["id"], "print('CORRETO')")
    url = f"/api/professor/salas/{sala['id']}/alunos/{rui['aluno_id']}"
    client.post(f"{url}/bloquear", headers=h, json={"motivo": "Celular na mesa"})

    r = client.post(f"{url}/encerrar", headers=h, json={"motivo": "Excesso de infrações"})
    assert r.status_code == 200 and r.json()["enviados"] == 1
    assert _envios(rui["aluno_id"]) == [(q1["id"], 1, "accepted", "automatico")]
    with SessionLocal() as db:
        a = db.get(Aluno, rui["aluno_id"])
        assert a.finalizado_em is not None and not a.bloqueado and a.encerrado_pela_equipe
    prova = client.get("/api/aluno/prova", headers={"Authorization": f"Bearer {rui['token']}"}).json()
    assert prova["finalizado_em"] and prova["encerrado_pela_equipe"]
    # não encerra duas vezes, e o fim do tempo não envia de novo
    assert client.post(f"{url}/encerrar", headers=h, json={"motivo": "Excesso de infrações"}).status_code == 409
    _terminar(sala["id"])
    assert _rodar() == {sala["id"]: 0}
