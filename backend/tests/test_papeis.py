"""Papéis da equipe: admin (tudo + usuários), professor (o seu), monitor (dos professores vinculados, sem excluir)."""

import pytest

from app.core.security import hash_senha
from app.db.session import SessionLocal
from app.models import Papel, Professor
from tests.test_api import QUESTAO, client, entrar, login, preparar_sala  # noqa: F401


@pytest.fixture()
def equipe(client):
    with SessionLocal() as db:
        p1 = db.query(Professor).filter_by(email="p1@x.com").one()
        db.add(
            Professor(nome="Admin", email="admin@x.com", senha_hash=hash_senha("senha-admin-segura"), papel=Papel.ADMIN)
        )
        mon = Professor(
            nome="Monitor", email="mon@x.com", senha_hash=hash_senha("senha-mon-segura"), papel=Papel.MONITOR
        )
        mon.professores_auxiliados = [p1]
        db.add(mon)
        db.commit()
    return {
        "p1": login(client, "p1@x.com", "senha-p1-segura"),
        "p2": login(client, "p2@x.com", "senha-p2-segura"),
        "admin": login(client, "admin@x.com", "senha-admin-segura"),
        "mon": login(client, "mon@x.com", "senha-mon-segura"),
    }


def test_me_informa_papel_e_responsaveis(client, equipe):
    me = client.get("/api/auth/me", headers=equipe["mon"]).json()
    assert me["papel"] == "monitor" and [r["nome"] for r in me["responsaveis"]] == ["P1"]
    assert client.get("/api/auth/me", headers=equipe["p1"]).json()["papel"] == "professor"
    adm = client.get("/api/auth/me", headers=equipe["admin"]).json()
    assert adm["papel"] == "admin" and {"P1", "P2", "Admin"} <= {r["nome"] for r in adm["responsaveis"]}


def test_admin_ve_e_gerencia_tudo(client, equipe):
    sala2, q2 = preparar_sala(client, equipe["p2"])
    assert client.get(f"/api/professor/salas/{sala2['id']}", headers=equipe["admin"]).status_code == 200
    assert any(s["id"] == sala2["id"] for s in client.get("/api/professor/salas", headers=equipe["admin"]).json())
    r = client.patch(f"/api/professor/salas/{sala2['id']}", json={"duracao_minutos": 45}, headers=equipe["admin"])
    assert r.status_code == 200 and r.json()["professor_nome"] == "P2"
    # cria em nome de outro professor
    p2_id = sala2["professor_id"]
    nova = client.post(
        "/api/professor/questoes", json={**QUESTAO, "professor_id": p2_id}, headers=equipe["admin"]
    ).json()
    assert nova["professor_nome"] == "P2"
    assert client.delete(f"/api/professor/questoes/{nova['id']}", headers=equipe["admin"]).status_code == 204


def test_monitor_ajuda_so_os_professores_vinculados(client, equipe):
    sala1, q1 = preparar_sala(client, equipe["p1"])
    sala2, q2 = preparar_sala(client, equipe["p2"])
    client.put(f"/api/professor/questoes/{q2['id']}", json={**QUESTAO, "privada": True}, headers=equipe["p2"])
    m = equipe["mon"]
    assert client.get(f"/api/professor/salas/{sala1['id']}", headers=m).status_code == 200
    assert client.get(f"/api/professor/salas/{sala2['id']}", headers=m).status_code == 404  # não vinculado
    assert client.get(f"/api/professor/questoes/{q2['id']}", headers=m).status_code == 404
    assert {s["id"] for s in client.get("/api/professor/salas", headers=m).json()} == {sala1["id"]}

    # monitora e ajuda: cria questão (dono automático = P1), configura a sala, atende alunos
    nova = client.post("/api/professor/questoes", json=QUESTAO, headers=m)
    assert nova.status_code == 201 and nova.json()["professor_nome"] == "P1"
    assert client.patch(f"/api/professor/salas/{sala1['id']}", json={"max_tentativas": 5}, headers=m).status_code == 200
    aluno = entrar(client, sala1).json()
    assert (
        client.post(f"/api/professor/salas/{sala1['id']}/alunos/{aluno['aluno_id']}/liberar", headers=m).status_code
        == 200
    )
    r = client.post(f"/api/professor/salas/{sala1['id']}/alunos/{aluno['aluno_id']}/reentrada", headers=m)
    assert r.status_code == 200 and r.json()["codigo_reentrada"]
    assert client.get(f"/api/professor/salas/{sala1['id']}/relatorio.csv", headers=m).status_code == 200

    # mas NÃO exclui nada
    r = client.delete(f"/api/professor/questoes/{nova.json()['id']}", headers=m)
    assert r.status_code == 403 and "Monitores não podem excluir" in r.json()["detail"]
    sala_vazia = client.post(
        "/api/professor/salas",
        json={"nome": "Vazia", "inicio_em": "2030-01-01T10:00:00+00:00", "duracao_minutos": 60},
        headers=m,
    ).json()
    assert client.delete(f"/api/professor/salas/{sala_vazia['id']}", headers=m).status_code == 403
    # nem cria em nome de professor não vinculado
    r = client.post("/api/professor/questoes", json={**QUESTAO, "professor_id": sala2["professor_id"]}, headers=m)
    assert r.status_code == 404


def test_monitor_de_varios_professores_escolhe_o_responsavel(client, equipe):
    with SessionLocal() as db:
        mon = db.query(Professor).filter_by(email="mon@x.com").one()
        mon.professores_auxiliados = db.query(Professor).filter(Professor.email.in_(["p1@x.com", "p2@x.com"])).all()
        db.commit()
    r = client.post("/api/professor/questoes", json=QUESTAO, headers=equipe["mon"])
    assert r.status_code == 422 and "professor responsável" in r.json()["detail"]


def test_so_admin_acessa_a_administracao(client, equipe):
    for quem in ("p1", "mon"):
        assert client.get("/api/admin/usuarios", headers=equipe[quem]).status_code == 403
    assert client.get("/api/admin/usuarios", headers=equipe["admin"]).status_code == 200


def test_admin_cria_monitor_vincula_e_desativa(client, equipe):
    a = equipe["admin"]
    r = client.post(
        "/api/admin/usuarios", json={"nome": "Nova Monitora", "email": "Nova@X.com", "papel": "monitor"}, headers=a
    )
    assert r.status_code == 201
    novo, senha = r.json()["usuario"], r.json()["senha_temporaria"]
    assert novo["email"] == "nova@x.com" and len(senha) == 10
    assert (
        client.post(
            "/api/admin/usuarios", json={"nome": "Outra Pessoa", "email": "nova@x.com", "papel": "monitor"}, headers=a
        ).status_code
        == 409
    )

    usuarios = {u["email"]: u for u in client.get("/api/admin/usuarios", headers=a).json()}
    p1_id, admin_id = usuarios["p1@x.com"]["id"], usuarios["admin@x.com"]["id"]
    r = client.put(f"/api/admin/usuarios/{novo['id']}/professores", json={"professor_ids": [p1_id]}, headers=a)
    assert [p["nome"] for p in r.json()["professores"]] == ["P1"]
    # só professores podem ser vinculados
    assert (
        client.put(
            f"/api/admin/usuarios/{novo['id']}/professores", json={"professor_ids": [admin_id]}, headers=a
        ).status_code
        == 404
    )

    hn = login(client, "nova@x.com", senha)  # senha temporária funciona
    assert client.get("/api/auth/me", headers=hn).json()["papel"] == "monitor"
    # desativar vale NA HORA (mesmo com o token ainda válido)
    client.patch(f"/api/admin/usuarios/{novo['id']}", json={"ativo": False}, headers=a)
    assert client.get("/api/professor/salas", headers=hn).status_code == 401


def test_protecoes_do_admin(client, equipe):
    a = equipe["admin"]
    usuarios = {u["email"]: u for u in client.get("/api/admin/usuarios", headers=a).json()}
    eu = usuarios["admin@x.com"]["id"]
    assert client.patch(f"/api/admin/usuarios/{eu}", json={"ativo": False}, headers=a).status_code == 409
    assert client.patch(f"/api/admin/usuarios/{eu}", json={"papel": "professor"}, headers=a).status_code == 409
    # professor com salas não vira monitor
    preparar_sala(client, equipe["p1"])
    r = client.patch(f"/api/admin/usuarios/{usuarios['p1@x.com']['id']}", json={"papel": "monitor"}, headers=a)
    assert r.status_code == 409
    # promover e redefinir senha
    p2 = usuarios["p2@x.com"]["id"]
    assert client.patch(f"/api/admin/usuarios/{p2}", json={"papel": "admin"}, headers=a).json()["papel"] == "admin"
    nova = client.post(f"/api/admin/usuarios/{p2}/redefinir-senha", headers=a).json()["senha_temporaria"]
    login(client, "p2@x.com", nova)


def test_perfil_muda_nome_e_email_com_senha(client, equipe):
    h = equipe["p1"]
    r = client.patch("/api/auth/me", json={"nome": "Prof. Um"}, headers=h)
    assert r.status_code == 200 and r.json()["nome"] == "Prof. Um"
    # e-mail é o login: sem a senha atual, não troca
    assert client.patch("/api/auth/me", json={"email": "novo@x.com"}, headers=h).status_code == 400
    r = client.patch("/api/auth/me", json={"email": "novo@x.com", "senha_atual": "errada"}, headers=h)
    assert r.status_code == 400
    r = client.patch("/api/auth/me", json={"email": "p2@x.com", "senha_atual": "senha-p1-segura"}, headers=h)
    assert r.status_code == 409
    r = client.patch("/api/auth/me", json={"email": "Novo@X.com", "senha_atual": "senha-p1-segura"}, headers=h)
    assert r.status_code == 200 and r.json()["email"] == "novo@x.com"
    login(client, "novo@x.com", "senha-p1-segura")
    # o papel não muda por aqui
    assert client.patch("/api/auth/me", json={"papel": "admin"}, headers=h).json()["papel"] == "professor"
    reg = client.get("/api/admin/auditoria?acao=perfil.editar", headers=equipe["admin"]).json()["registros"]
    assert {r["descricao"] for r in reg} == {"Alterou o nome do próprio perfil", "Alterou o e-mail do próprio perfil"}
    assert "senha-p1-segura" not in str(reg)


def test_perfil_do_monitor_mostra_quem_ele_auxilia(client, equipe):
    me = client.get("/api/auth/me", headers=equipe["mon"]).json()
    assert [p["nome"] for p in me["auxilia"]] == ["P1"]


def test_quem_pode_excluir_sala(client, equipe):
    from app.db.session import SessionLocal as S
    from app.models import Aluno, Submissao

    # professor: só em rascunho
    sala, q = preparar_sala(client, equipe["p1"])
    r = client.delete(f"/api/professor/salas/{sala['id']}", headers=equipe["p1"])
    assert r.status_code == 403 and "rascunho" in r.json()["detail"]
    rasc = client.post(
        "/api/professor/salas",
        json={"nome": "R", "inicio_em": "2030-01-01T10:00:00Z", "duracao_minutos": 30, "rascunho": True},
        headers=equipe["p1"],
    ).json()
    assert (
        client.delete(f"/api/professor/salas/{rasc['id']}", headers=equipe["mon"]).status_code == 403
    )  # monitor nunca
    assert client.delete(f"/api/professor/salas/{rasc['id']}", headers=equipe["p1"]).status_code == 204

    # admin: qualquer uma, mesmo com alunos e envios (apaga tudo junto)
    aluno = entrar(client, sala).json()
    ha = {"Authorization": f"Bearer {aluno['token']}"}
    client.post(f"/api/aluno/questoes/{q['id']}/enviar", json={"codigo": "CORRETO"}, headers=ha)
    client.post("/api/aluno/infracoes", json={"tipo": "tab_hidden"}, headers=ha)
    assert client.delete(f"/api/professor/salas/{sala['id']}", headers=equipe["admin"]).status_code == 204
    with S() as db:
        assert db.query(Aluno).filter_by(sala_id=sala["id"]).count() == 0
        assert db.query(Submissao).filter_by(sala_id=sala["id"]).count() == 0
    reg = client.get("/api/admin/auditoria?acao=sala.excluir", headers=equipe["admin"]).json()["registros"][0]
    assert "1 aluno(s) e 1 envio(s)" in reg["descricao"] and reg["usuario_nome"] == "Admin"


def test_questao_publica_e_da_equipe_e_privada_so_do_dono(client, equipe):
    # Pública (padrão): p2 vê, edita e usa numa sala; não exclui nem torna privada.
    pub = client.post("/api/professor/questoes", json=QUESTAO, headers=equipe["p1"]).json()
    assert pub["privada"] is False and pub["minha"] is True
    vista = client.get(f"/api/professor/questoes/{pub['id']}", headers=equipe["p2"]).json()
    assert vista["minha"] is False
    r = client.put(
        f"/api/professor/questoes/{pub['id']}",
        json={**QUESTAO, "titulo": "Editada pelo P2", "privada": True},
        headers=equipe["p2"],
    )
    assert r.status_code == 200 and r.json()["titulo"] == "Editada pelo P2" and r.json()["privada"] is False
    assert client.delete(f"/api/professor/questoes/{pub['id']}", headers=equipe["p2"]).status_code == 404
    sala = client.post(
        "/api/professor/salas",
        json={
            "nome": "Sala P2",
            "inicio_em": "2030-01-01T10:00:00Z",
            "duracao_minutos": 60,
            "questao_ids": [pub["id"]],
        },
        headers=equipe["p2"],
    )
    assert sala.status_code == 201, sala.text

    # O dono a torna privada: some para p2, mas continua na sala onde já estava.
    r = client.put(f"/api/professor/questoes/{pub['id']}", json={**QUESTAO, "privada": True}, headers=equipe["p1"])
    assert r.json()["privada"] is True
    assert pub["id"] not in [q["id"] for q in client.get("/api/professor/questoes", headers=equipe["p2"]).json()]
    assert client.get(f"/api/professor/questoes/{pub['id']}", headers=equipe["p2"]).status_code == 404
    sid = sala.json()["id"]
    assert (
        client.put(
            f"/api/professor/salas/{sid}/questoes", json={"questao_ids": [pub["id"]]}, headers=equipe["p2"]
        ).status_code
        == 200
    )
    # Monitor de p1 e admin continuam vendo a privada.
    for quem in ("mon", "admin"):
        ids = [q["id"] for q in client.get("/api/professor/questoes", headers=equipe[quem]).json()]
        assert pub["id"] in ids, quem


def test_bloqueio_manual_exige_justificativa_e_aparece_para_o_aluno(client, equipe):
    sala, _ = preparar_sala(client, equipe["p1"])
    aluno = entrar(client, sala).json()
    ha = {"Authorization": f"Bearer {aluno['token']}"}
    url = f"/api/professor/salas/{sala['id']}/alunos/{aluno['aluno_id']}"
    assert client.post(f"{url}/bloquear", headers=equipe["mon"]).status_code == 422
    assert client.post(f"{url}/bloquear", headers=equipe["mon"], json={"motivo": "  "}).status_code == 422
    r = client.post(f"{url}/bloquear", headers=equipe["mon"], json={"motivo": "Usando o  celular"})
    assert r.status_code == 200 and r.json()["motivo_bloqueio"] == "Bloqueado por Monitor: Usando o celular"
    est = client.get("/api/aluno/estado", headers=ha).json()
    assert est["bloqueado"] and est["motivo_bloqueio"] == "Bloqueado por Monitor: Usando o celular"
    painel = client.get(f"/api/professor/salas/{sala['id']}/alunos", headers=equipe["p1"]).json()[0]
    assert painel["motivo_bloqueio"].endswith("Usando o celular")
    aud = client.get("/api/admin/auditoria", headers=equipe["admin"]).json()["registros"]
    assert any("Justificativa: Usando o celular" in x["descricao"] for x in aud)
    # Desbloquear limpa a justificativa.
    client.post(f"{url}/desbloquear", headers=equipe["p1"])
    assert client.get("/api/aluno/estado", headers=ha).json()["motivo_bloqueio"] is None


def test_bloqueio_automatico_explica_o_motivo(client, equipe):
    sala, _ = preparar_sala(client, equipe["p1"], max_infracoes=3)
    aluno = entrar(client, sala).json()
    ha = {"Authorization": f"Bearer {aluno['token']}"}
    for tipo in ("fullscreen_exit", "screenshot", "fullscreen_exit"):
        est = client.post("/api/aluno/infracoes", json={"tipo": tipo}, headers=ha).json()
        client.post("/api/aluno/retomar", headers=ha)
    assert est["bloqueado"]
    assert est["motivo_bloqueio"] == (
        "Bloqueio automático: atingiu o limite de 3 infrações (2× Saiu da tela cheia, 1× Captura de tela)."
    )
    aud = client.get("/api/admin/auditoria", headers=equipe["admin"]).json()["registros"]
    assert any(x["usuario_nome"] == "Sistema" and "Bloqueio automático" in x["descricao"] for x in aud)


def test_periodo_vai_de_1_a_10(client, equipe):
    sala, _ = preparar_sala(client, equipe["p1"])
    assert entrar(client, sala, periodo=11).status_code == 422
    assert entrar(client, sala, ra="2", periodo=10).status_code in (200, 201)


def test_senha_tem_minimo_de_8_e_temporaria_curta(client, equipe):
    h = equipe["p2"]
    r = client.post("/api/auth/senha", json={"senha_atual": "senha-p2-segura", "nova_senha": "1234567"}, headers=h)
    assert r.status_code == 422
    r = client.post("/api/auth/senha", json={"senha_atual": "senha-p2-segura", "nova_senha": "abc12345"}, headers=h)
    assert r.status_code in (200, 204), r.text
    login(client, "p2@x.com", "abc12345")
    novo = client.post(
        "/api/admin/usuarios",
        json={"nome": "Nova", "email": "nova@x.com", "papel": "professor"},
        headers=equipe["admin"],
    ).json()
    temp = novo["senha_temporaria"]
    assert len(temp) == 10 and not set(temp) & set("0O1lI")
    login(client, "nova@x.com", temp)
