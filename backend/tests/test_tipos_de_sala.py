"""Tipos de sala: maratona individual, maratona em equipe (1 computador por equipe) e classe."""

import csv
import io

from tests.test_api import CURSO, client, entrar, login, preparar_sala  # noqa: F401


def _h(client):
    return login(client, "p1@x.com", "senha-p1-segura")


def _csv(resp):
    return list(csv.reader(io.StringIO(resp.content.decode("utf-8-sig")), delimiter=";"))


def _membro(nome, ra):
    return {"nome_completo": nome, "ra": ra, "curso": CURSO, "periodo": 3}


def test_padrao_e_individual_sem_tamanho_de_equipe(client):
    sala, _ = preparar_sala(client, _h(client))
    assert sala["tipo"] == "individual" and sala["equipe_min"] is None


def test_equipe_cadastra_membros_e_exporta_um_por_ra(client):
    h = _h(client)
    sala, q = preparar_sala(client, h, tipo="equipe", equipe_min=2, equipe_max=3)
    assert (sala["tipo"], sala["equipe_min"], sala["equipe_max"]) == ("equipe", 2, 3)
    pub = client.post("/api/salas/verificar", json={"codigo": sala["codigo"], "senha": sala["senha"]}).json()
    assert pub["tipo"] == "equipe" and pub["equipe_max"] == 3

    # sem equipe, sozinho (abaixo do mínimo) ou acima do máximo: recusado
    assert entrar(client, sala, ra="1").status_code == 422
    assert entrar(client, sala, ra="1", equipe={"nome": "Os Pythonistas", "membros": []}).status_code == 422
    muitos = [_membro(f"M{i}", f"00000{i}") for i in range(2, 5)]
    assert entrar(client, sala, ra="1", equipe={"nome": "Grandes", "membros": muitos}).status_code == 422
    # RA repetido dentro da equipe
    r = entrar(client, sala, ra="1", equipe={"nome": "Dup", "membros": [_membro("Eu de novo", "000001")]})
    assert r.status_code == 422

    r = entrar(
        client,
        sala,
        ra="1",
        nome_completo="Ana Lima",
        equipe={"nome": "Os Pythonistas", "membros": [_membro("Bruno Reis", "000002"), _membro("Caio Dias", "000003")]},
    )
    assert r.status_code == 201, r.text
    ha = {"Authorization": f"Bearer {r.json()['token']}"}
    assert client.get("/api/aluno/prova", headers=ha).json()["nome_aluno"] == "Os Pythonistas"

    # nome de equipe repetido e membro que já está em outra equipe
    outra = {"nome": "os pythonistas", "membros": [_membro("Duda Melo", "000005")]}
    assert entrar(client, sala, ra="4", equipe=outra).status_code == 409
    r = entrar(client, sala, ra="4", equipe={"nome": "Outra", "membros": [_membro("Bruno Reis", "000002")]})
    assert r.status_code == 409 and "outra equipe" in r.json()["detail"]
    # um membro (não o 1º) tentando entrar de outro computador cai na regra da reentrada
    r = entrar(client, sala, ra="2", equipe={"nome": "Nova", "membros": [_membro("Xavier", "000009")]})
    assert r.status_code == 409 and "reentrada" in r.json()["detail"]

    client.post(f"/api/aluno/questoes/{q['id']}/enviar", json={"codigo": "CORRETO"}, headers=ha)
    painel = client.get(f"/api/professor/salas/{sala['id']}/alunos", headers=h).json()
    assert len(painel) == 1 and [m["ra"] for m in painel[0]["membros"]] == ["000001", "000002", "000003"]
    eid = painel[0]["id"]
    client.put(f"/api/professor/salas/{sala['id']}/alunos/{eid}/nota", headers=h, json={"nota": 9})

    # reentrada liberada pelo professor vale para qualquer membro
    cod = client.post(f"/api/professor/salas/{sala['id']}/alunos/{eid}/reentrada", headers=h).json()
    r = entrar(client, sala, ra="3", codigo_reentrada=cod["codigo_reentrada"])
    assert r.status_code == 201 and r.json()["aluno_id"] == eid

    linhas = _csv(
        client.get(
            f"/api/professor/salas/{sala['id']}/exportar.csv",
            params={"colunas": "nome,ra,equipe,nota_professor"},
            headers=h,
        )
    )
    assert linhas == [
        ["Nome", "RA", "Equipe", "Nota do professor"],
        ["Ana Lima", "000001", "Os Pythonistas", "9,0"],
        ["Bruno Reis", "000002", "Os Pythonistas", "9,0"],
        ["Caio Dias", "000003", "Os Pythonistas", "9,0"],
    ]
    notas = _csv(client.get(f"/api/professor/salas/{sala['id']}/notas.csv", headers=h))
    assert notas[0][:4] == ["Posição", "Nome", "RA", "Equipe"] and len(notas) == 4
    pdf = client.get(f"/api/professor/salas/{sala['id']}/relatorio.pdf", headers=h)
    assert pdf.status_code == 200
    placar = client.get(f"/api/professor/salas/{sala['id']}/placar", headers=h).json()
    assert placar[0]["nome_completo"] == "Os Pythonistas" and len(placar[0]["membros"]) == 3


def test_equipe_tamanho_invalido_e_tipo_travado_com_alunos(client):
    h = _h(client)
    sala, _ = preparar_sala(client, h)
    r = client.post(
        "/api/professor/salas",
        headers=h,
        json={
            "nome": "X",
            "inicio_em": sala["inicio_em"],
            "duracao_minutos": 30,
            "tipo": "equipe",
            "equipe_min": 4,
            "equipe_max": 2,
        },
    )
    assert r.status_code == 422
    # padrão 2 a 3 ao mudar para equipe sem informar o tamanho
    s = client.patch(f"/api/professor/salas/{sala['id']}", headers=h, json={"tipo": "equipe"}).json()
    assert (s["equipe_min"], s["equipe_max"]) == (2, 3)
    s = client.patch(f"/api/professor/salas/{sala['id']}", headers=h, json={"tipo": "individual"}).json()
    assert s["equipe_min"] is None
    entrar(client, sala)
    r = client.patch(f"/api/professor/salas/{sala['id']}", headers=h, json={"tipo": "classe"})
    assert r.status_code == 409


def test_classe_sem_anti_cheat_e_sem_penalidade(client):
    h = _h(client)
    sala, q = preparar_sala(client, h, tipo="classe", max_infracoes=2, exigir_liberacao_professor=True)
    assert sala["tipo"] == "classe" and sala["max_infracoes"] is None and not sala["exigir_liberacao_professor"]
    r = entrar(client, sala).json()
    ha = {"Authorization": f"Bearer {r['token']}"}
    assert r["sala"]["tipo"] == "classe"
    for _ in range(3):
        estado = client.post("/api/aluno/infracoes", json={"tipo": "tab_hidden"}, headers=ha).json()
        assert not estado["pausado"] and not estado["bloqueado"] and estado["total_infracoes"] == 0

    client.post(f"/api/aluno/questoes/{q['id']}/enviar", json={"codigo": "errado"}, headers=ha)
    client.post(f"/api/aluno/questoes/{q['id']}/enviar", json={"codigo": "CORRETO"}, headers=ha)
    placar = client.get(f"/api/professor/salas/{sala['id']}/placar", headers=h).json()
    assert placar[0]["resolvidas"] == 1 and placar[0]["penalidade_s"] == 0
    linhas = _csv(
        client.get(f"/api/professor/salas/{sala['id']}/exportar.csv", params={"colunas": "posicao,nome"}, headers=h)
    )
    assert linhas[1] == ["", "Ana"]  # classe não tem classificação


def test_classe_pode_durar_semanas_e_maratona_ate_24h(client):
    h = _h(client)
    um_mes = 30 * 24 * 60
    sala, _ = preparar_sala(client, h, tipo="classe", duracao_minutos=um_mes)
    assert sala["duracao_minutos"] == um_mes
    r = entrar(client, sala).json()
    assert r["sala"]["situacao"] == "em_andamento"
    # maratona (individual ou em equipe) continua limitada a 24 h
    corpo = {"nome": "M", "inicio_em": sala["inicio_em"], "duracao_minutos": 25 * 60}
    r = client.post("/api/professor/salas", headers=h, json=corpo)
    assert r.status_code == 422 and "Classe" in r.text
    r = client.post("/api/professor/salas", headers=h, json={**corpo, "tipo": "equipe"})
    assert r.status_code == 422
    assert (
        client.post(
            "/api/professor/salas", headers=h, json={**corpo, "duracao_minutos": 181 * 24 * 60, "tipo": "classe"}
        ).status_code
        == 422
    )
    m = client.post("/api/professor/salas", headers=h, json={**corpo, "duracao_minutos": 60}).json()
    r = client.patch(f"/api/professor/salas/{m['id']}", headers=h, json={"duracao_minutos": 7 * 24 * 60})
    assert r.status_code == 422
    s = client.patch(
        f"/api/professor/salas/{m['id']}", headers=h, json={"duracao_minutos": 7 * 24 * 60, "tipo": "classe"}
    )
    assert s.status_code == 200 and s.json()["duracao_minutos"] == 7 * 24 * 60
    assert client.get(f"/api/professor/salas/{sala['id']}/relatorio.pdf", headers=h).status_code == 200


IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148"
ANDROID = "Mozilla/5.0 (Linux; Android 15; SM-S921B) AppleWebKit/537.36 Chrome/131.0 Mobile Safari/537.36"


def test_maratona_so_em_computador_classe_aceita_celular(client):
    h = _h(client)
    individual, _ = preparar_sala(client, h)
    equipe, _ = preparar_sala(client, h, tipo="equipe")
    classe, _ = preparar_sala(client, h, tipo="classe")
    corpo = lambda s, ra: {  # noqa: E731
        "codigo": s["codigo"],
        "senha": s["senha"],
        "nome_completo": "Ana",
        "ra": ra,
        "curso": CURSO,
        "periodo": 2,
        "faixa": "branca",
    }
    for ua in (IPHONE, ANDROID):
        r = client.post("/api/salas/entrar", json=corpo(individual, "000001"), headers={"User-Agent": ua})
        assert r.status_code == 403 and "computador ou notebook" in r.json()["detail"]
    eq = {**corpo(equipe, "000002"), "equipe": {"nome": "Time", "membros": [_membro("Bruno Reis", "000003")]}}
    assert client.post("/api/salas/entrar", json=eq, headers={"User-Agent": ANDROID}).status_code == 403
    # "modo computador" do celular: User-Agent de desktop, mas o navegador avisa que é tela de toque
    r = client.post("/api/salas/entrar", json={**corpo(individual, "000004"), "dispositivo_movel": True})
    assert r.status_code == 403
    # computador entra; a classe aceita celular
    assert client.post("/api/salas/entrar", json=corpo(individual, "000005")).status_code == 201
    r = client.post("/api/salas/entrar", json=corpo(classe, "000006"), headers={"User-Agent": IPHONE})
    assert r.status_code == 201
