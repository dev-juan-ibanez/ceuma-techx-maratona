"""Auditoria: quem fez o quê, quando e de onde. Registro só de inclusão."""

from app.db.session import SessionLocal
from app.models import RegistroAuditoria
from tests.test_api import client, entrar, login, preparar_sala  # noqa: F401
from tests.test_papeis import equipe  # noqa: F401


def _acoes(pagina):
    return [r["acao"] for r in pagina["registros"]]


def test_acoes_da_sala_ficam_no_historico_com_autor_e_papel(client, equipe):
    sala, _ = preparar_sala(client, equipe["p1"])
    sid = sala["id"]
    m = equipe["mon"]
    aluno = entrar(client, sala).json()
    aid = aluno["aluno_id"]
    client.post(f"/api/professor/salas/{sid}/alunos/{aid}/bloquear", headers=m, json={"motivo": "Celular na mesa"})
    client.post(f"/api/professor/salas/{sid}/alunos/{aid}/desbloquear", headers=equipe["p1"])
    client.patch(f"/api/professor/salas/{sid}", json={"duracao_minutos": 90, "nome": "Sala"}, headers=m)
    client.post(f"/api/professor/salas/{sid}/nova-senha", headers=m)
    client.get(f"/api/professor/salas/{sid}/notas.csv", headers=m)
    client.post(f"/api/professor/salas/{sid}/encerrar", headers=equipe["p1"])

    h = client.get(f"/api/admin/auditoria?sala_id={sid}", headers=equipe["admin"]).json()
    assert _acoes(h) == [
        "sala.encerrar",
        "relatorio.baixar",
        "sala.nova_senha",
        "sala.editar",
        "aluno.desbloquear",
        "aluno.bloquear",
        "sala.questoes",
        "sala.criar",
    ]
    por_acao = {r["acao"]: r for r in h["registros"]}
    bloq = por_acao["aluno.bloquear"]
    assert bloq["usuario_nome"] == "Monitor" and bloq["papel"] == "monitor"
    assert "Ana" in bloq["descricao"] and bloq["alvo_tipo"] == "aluno" and bloq["alvo_id"] == aid
    assert bloq["ip"]  # IP de quem fez (aqui, o do TestClient)
    assert por_acao["aluno.desbloquear"]["usuario_nome"] == "P1"
    # só o que mudou de fato (o nome era igual)
    assert por_acao["sala.editar"]["detalhes"] == {"duracao_minutos": {"de": 60, "para": 90}}
    # a senha nova NÃO vai para o registro
    assert sala["senha"] not in str(h) and por_acao["sala.nova_senha"]["detalhes"] is None


def test_auditoria_e_so_do_admin_nem_o_dono_da_sala_ve(client, equipe):
    sala, _ = preparar_sala(client, equipe["p1"])
    url = f"/api/admin/auditoria?sala_id={sala['id']}"
    assert client.get(url, headers=equipe["admin"]).status_code == 200
    for quem in ("p1", "mon", "p2"):
        assert client.get(url, headers=equipe[quem]).status_code == 403
    # a rota antiga por sala não existe mais
    assert client.get(f"/api/professor/salas/{sala['id']}/auditoria", headers=equipe["p1"]).status_code == 404


def test_auditoria_geral_so_para_admin_com_filtros_e_paginas(client, equipe):
    preparar_sala(client, equipe["p1"], n_questoes=3)
    for quem in ("p1", "p2", "mon"):
        assert client.get("/api/admin/auditoria", headers=equipe[quem]).status_code == 403
        assert client.get("/api/admin/auditoria.csv", headers=equipe[quem]).status_code == 403

    adm = equipe["admin"]
    tudo = client.get("/api/admin/auditoria", headers=adm).json()
    assert {"login", "questao.criar", "sala.criar", "sala.questoes"} <= set(_acoes(tudo))

    questoes = client.get("/api/admin/auditoria?acao=questao", headers=adm).json()
    assert _acoes(questoes) == ["questao.criar"] * 3

    p1_id = next(r["usuario_id"] for r in tudo["registros"] if r["usuario_nome"] == "P1")
    so_p1 = client.get(f"/api/admin/auditoria?usuario_id={p1_id}", headers=adm).json()
    assert {r["usuario_nome"] for r in so_p1["registros"]} == {"P1"}

    # paginação por id: sem repetir e sem pular
    vistos, antes = [], None
    while True:
        url = "/api/admin/auditoria?limite=2" + (f"&antes_de={antes}" if antes else "")
        pg = client.get(url, headers=adm).json()
        vistos += [r["id"] for r in pg["registros"]]
        antes = pg["proximo"]
        if antes is None:
            break
    assert vistos == sorted(vistos, reverse=True) and len(vistos) == len(set(vistos))
    assert len(vistos) >= len(tudo["registros"])

    assert client.get("/api/admin/auditoria?acao=DROP%20TABLE", headers=adm).status_code == 422


def test_login_com_sucesso_e_falha_sao_registrados(client, equipe):
    client.post("/api/auth/login", json={"email": "p1@x.com", "senha": "errada-errada"})
    client.post("/api/auth/login", json={"email": "ninguem@x.com", "senha": "errada-errada"})
    pg = client.get("/api/admin/auditoria?acao=login", headers=equipe["admin"]).json()
    falhas = [r for r in pg["registros"] if r["acao"] == "login.falha"]
    assert {r["usuario_nome"] for r in falhas} == {"p1@x.com", "ninguem@x.com"}
    assert all(r["usuario_id"] is None for r in falhas)  # quem tentou não é, necessariamente, o dono da conta
    assert "errada" not in str(pg)  # a senha tentada nunca é gravada
    assert any(r["acao"] == "login" and r["usuario_nome"] == "Monitor" for r in pg["registros"])


def test_acoes_do_admin_sobre_usuarios(client, equipe):
    adm = equipe["admin"]
    novo = client.post(
        "/api/admin/usuarios", json={"nome": "Nova", "email": "nova@x.com", "papel": "monitor"}, headers=adm
    ).json()
    uid = novo["usuario"]["id"]
    senha = client.post(f"/api/admin/usuarios/{uid}/redefinir-senha", headers=adm).json()["senha_temporaria"]
    client.patch(f"/api/admin/usuarios/{uid}", json={"ativo": False}, headers=adm)
    pg = client.get("/api/admin/auditoria?acao=usuario", headers=adm).json()
    assert _acoes(pg) == ["usuario.editar", "usuario.redefinir_senha", "usuario.criar"]
    assert pg["registros"][0]["detalhes"] == {"ativo": {"de": True, "para": False}}
    assert senha not in str(pg) and (novo["senha_temporaria"] or "x") not in str(pg)

    csv = client.get("/api/admin/auditoria.csv", headers=adm)
    assert csv.status_code == 200 and "Redefiniu a senha de Nova" in csv.content.decode("utf-8-sig")


def test_excluir_sala_fica_registrado_e_nao_ha_rota_para_apagar_registros(client, equipe):
    vazia = client.post(
        "/api/professor/salas",
        json={"nome": "Vazia", "inicio_em": "2030-01-01T10:00:00Z", "duracao_minutos": 30, "rascunho": True},
        headers=equipe["p1"],
    ).json()
    assert client.delete(f"/api/professor/salas/{vazia['id']}", headers=equipe["p1"]).status_code == 204
    pg = client.get("/api/admin/auditoria?acao=sala.excluir", headers=equipe["admin"]).json()
    assert pg["registros"][0]["alvo_id"] == vazia["id"] and "Vazia" in pg["registros"][0]["descricao"]

    for metodo in ("delete", "put", "patch"):
        r = getattr(client, metodo)("/api/admin/auditoria", headers=equipe["admin"])
        assert r.status_code == 405
    with SessionLocal() as db:
        assert db.query(RegistroAuditoria).count() > 0


def test_admin_exclui_usuario_sem_conteudo_e_fica_registrado(client, equipe):
    adm = equipe["admin"]
    novo = client.post(
        "/api/admin/usuarios", json={"nome": "Engano", "email": "engano@x.com", "papel": "monitor"}, headers=adm
    ).json()["usuario"]
    client.put(f"/api/admin/usuarios/{novo['id']}/professores", json={"professor_ids": []}, headers=adm)
    assert client.delete(f"/api/admin/usuarios/{novo['id']}", headers=equipe["p1"]).status_code == 403
    assert client.delete(f"/api/admin/usuarios/{novo['id']}", headers=adm).status_code == 204
    assert all(u["email"] != "engano@x.com" for u in client.get("/api/admin/usuarios", headers=adm).json())
    pg = client.get("/api/admin/auditoria?acao=usuario.excluir", headers=adm).json()
    assert "Engano" in pg["registros"][0]["descricao"]
    # os registros antigos sobre o usuário continuam
    assert client.get("/api/admin/auditoria?acao=usuario.criar", headers=adm).json()["registros"]


def test_nao_exclui_dono_de_conteudo_nem_a_si_mesmo(client, equipe):
    adm = equipe["admin"]
    preparar_sala(client, equipe["p1"])
    usuarios = client.get("/api/admin/usuarios", headers=adm).json()
    p1 = next(u for u in usuarios if u["email"] == "p1@x.com")
    eu = next(u for u in usuarios if u["email"] == "admin@x.com")
    r = client.delete(f"/api/admin/usuarios/{p1['id']}", headers=adm)
    assert r.status_code == 409 and "desative" in r.json()["detail"]
    assert client.delete(f"/api/admin/usuarios/{eu['id']}", headers=adm).status_code == 409


def test_logs_do_sistema_so_para_admin(client, equipe):
    import logging

    logging.getLogger("app.teste").warning("aviso de teste %s", 42)
    try:
        raise ValueError("falha de teste")
    except ValueError:
        logging.getLogger("app.teste").exception("erro de teste")
    for quem in ("p1", "mon"):
        assert client.get("/api/admin/logs", headers=equipe[quem]).status_code == 403
    pg = client.get("/api/admin/logs?nivel=WARNING&busca=teste", headers=equipe["admin"]).json()
    msgs = [r["mensagem"] for r in pg["registros"]]
    assert msgs[:2] == ["erro de teste", "aviso de teste 42"]  # mais recentes primeiro
    assert "ValueError: falha de teste" in pg["registros"][0]["excecao"]
    so_erros = client.get("/api/admin/logs?nivel=ERROR&busca=teste", headers=equipe["admin"]).json()
    assert [r["mensagem"] for r in so_erros["registros"]][0] == "erro de teste"
    assert all(r["nivel"] in ("ERROR", "CRITICAL") for r in so_erros["registros"])
    assert client.get("/api/admin/logs?nivel=TUDO", headers=equipe["admin"]).status_code == 422
