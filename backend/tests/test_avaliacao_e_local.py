"""Nota do professor, zerar por falta grave, exportação com colunas escolhidas e local da prova."""

import csv
import io

import pytest

from app.core.geo import distancia_m
from tests.test_api import CURSO, client, entrar, login, preparar_sala  # noqa: F401
from tests.test_papeis import equipe  # noqa: F401

# Ceuma Renascença (São Luís - MA), aproximado
CEUMA = (-2.4965, -44.2833)


def _csv(resp):
    texto = resp.content.decode("utf-8-sig")
    return list(csv.reader(io.StringIO(texto), delimiter=";"))


def test_nota_do_professor_monitor_avalia_mesmo_depois_do_fim(client, equipe):
    sala, _ = preparar_sala(client, equipe["p1"])
    aluno = entrar(client, sala).json()
    base = f"/api/professor/salas/{sala['id']}/alunos/{aluno['aluno_id']}"
    client.post(f"/api/professor/salas/{sala['id']}/encerrar", headers=equipe["p1"])

    r = client.put(f"{base}/nota", headers=equipe["mon"], json={"nota": 7.5, "observacao": "Lógica boa"})
    assert r.status_code == 200 and r.json()["nota_professor"] == 7.5 and r.json()["nota_professor_por"] == "Monitor"
    painel = client.get(f"/api/professor/salas/{sala['id']}/alunos", headers=equipe["p1"]).json()[0]
    assert painel["nota_professor"] == 7.5 and painel["nota_professor_obs"] == "Lógica boa"
    assert client.put(f"{base}/nota", headers=equipe["p1"], json={"nota": 10.5}).status_code == 422
    assert client.put(f"{base}/nota", headers=equipe["p2"], json={"nota": 5}).status_code == 404  # sala de outro
    # apagar a nota
    assert client.put(f"{base}/nota", headers=equipe["p1"], json={"nota": None}).json()["nota_professor"] is None
    aud = client.get("/api/admin/auditoria", headers=equipe["admin"]).json()["registros"]
    assert any("sem nota → 7,5" in x["descricao"] for x in aud)


def test_encerrar_exige_motivo_e_pode_zerar(client, equipe):
    sala, _ = preparar_sala(client, equipe["p1"])
    aluno = entrar(client, sala).json()
    ha = {"Authorization": f"Bearer {aluno['token']}"}
    base = f"/api/professor/salas/{sala['id']}/alunos/{aluno['aluno_id']}"
    assert client.post(f"{base}/encerrar", headers=equipe["p1"]).status_code == 422
    r = client.post(f"{base}/encerrar", headers=equipe["p1"], json={"motivo": "Cola com celular", "zerar": True})
    assert r.status_code == 200
    painel = client.get(f"/api/professor/salas/{sala['id']}/alunos", headers=equipe["p1"]).json()[0]
    assert (
        painel["zerado"]
        and painel["nota_professor"] == 0
        and painel["nota_professor_obs"] == "Zerado: Cola com celular"
    )
    assert painel["motivo_encerramento"] == "Encerrada por P1: Cola com celular"
    prova = client.get("/api/aluno/prova", headers=ha).json()
    assert prova["encerrado_pela_equipe"] and prova["motivo_encerramento"].endswith("Cola com celular")
    # dar outra nota desfaz o "zerado"
    client.put(f"{base}/nota", headers=equipe["p1"], json={"nota": 3})
    assert client.get(f"/api/professor/salas/{sala['id']}/alunos", headers=equipe["p1"]).json()[0]["zerado"] is False


def test_bloquear_com_zerar(client, equipe):
    sala, _ = preparar_sala(client, equipe["p1"])
    aluno = entrar(client, sala).json()
    base = f"/api/professor/salas/{sala['id']}/alunos/{aluno['aluno_id']}"
    r = client.post(f"{base}/bloquear", headers=equipe["mon"], json={"motivo": "Celular", "zerar": True})
    assert r.status_code == 200
    painel = client.get(f"/api/professor/salas/{sala['id']}/alunos", headers=equipe["p1"]).json()[0]
    assert painel["bloqueado"] and painel["zerado"] and painel["nota_professor"] == 0


def test_exportar_com_colunas_escolhidas_e_situacao_no_fim(client, equipe):
    sala, _ = preparar_sala(client, equipe["p1"])
    bia = entrar(client, sala, ra="2", nome_completo="Bia Souza").json()
    entrar(client, sala, ra="1", nome_completo="Ana Lima")
    client.put(
        f"/api/professor/salas/{sala['id']}/alunos/{bia['aluno_id']}/nota", headers=equipe["p1"], json={"nota": 8.5}
    )
    client.post(f"/api/professor/salas/{sala['id']}/encerrar", headers=equipe["p1"])
    url = f"/api/professor/salas/{sala['id']}/exportar.csv"
    linhas = _csv(client.get(url, params={"colunas": "ra,nota_professor,nome", "ordem": "nome"}, headers=equipe["p1"]))
    assert linhas == [["Nome", "RA", "Nota do professor"], ["Ana Lima", "000001", ""], ["Bia Souza", "000002", "8,5"]]
    completo = _csv(client.get(url, headers=equipe["p1"]))
    assert completo[0][0] == "Posição" and "Situação" in completo[0]
    i = completo[0].index("Situação")
    assert {linha[i] for linha in completo[1:]} == {"Encerrada no fim do tempo"}
    assert client.get(url, params={"colunas": "xyz"}, headers=equipe["p1"]).status_code == 422
    notas = _csv(client.get(f"/api/professor/salas/{sala['id']}/notas.csv", headers=equipe["p1"]))
    assert "Nota do professor" in notas[0] and "Situação" in notas[0]
    assert client.get(f"/api/professor/salas/{sala['id']}/relatorio.pdf", headers=equipe["p1"]).status_code == 200


def test_distancia_haversine():
    # ~111 km por grau de latitude
    assert distancia_m(0, 0, 1, 0) == pytest.approx(111_195, rel=1e-3)
    assert distancia_m(*CEUMA, *CEUMA) == 0


def test_local_da_prova(client, equipe):
    h = equipe["p1"]
    sala, _ = preparar_sala(client, h)
    sid = sala["id"]
    # parcial: recusado
    assert client.patch(f"/api/professor/salas/{sid}", headers=h, json={"geo_lat": CEUMA[0]}).status_code == 422
    r = client.patch(
        f"/api/professor/salas/{sid}",
        headers=h,
        json={"geo_lat": CEUMA[0], "geo_lng": CEUMA[1], "geo_raio_m": 100, "geo_descricao": "Ceuma Renascença"},
    )
    assert r.status_code == 200 and r.json()["geo_raio_m"] == 100
    publica = client.post("/api/salas/verificar", json={"codigo": sala["codigo"], "senha": sala["senha"]})
    assert publica.json()["exige_localizacao"] and publica.json()["geo_descricao"] == "Ceuma Renascença"

    sem = entrar(client, sala, ra="1")
    assert sem.status_code == 403 and "localização" in sem.json()["detail"]
    longe = entrar(client, sala, ra="2", localizacao={"lat": -2.53, "lng": -44.30, "precisao_m": 20})  # ~4 km
    assert longe.status_code == 403 and "km" in longe.json()["detail"]
    impreciso = entrar(client, sala, ra="3", localizacao={"lat": CEUMA[0], "lng": CEUMA[1], "precisao_m": 5000})
    assert impreciso.status_code == 403 and "imprecisa" in impreciso.json()["detail"]
    # ~80 m do centro: dentro
    perto = entrar(client, sala, ra="4", localizacao={"lat": CEUMA[0] + 0.0007, "lng": CEUMA[1], "precisao_m": 30})
    assert perto.status_code == 201, perto.text

    # desligar: todos entram
    r = client.patch(
        f"/api/professor/salas/{sid}", headers=h, json={"geo_lat": None, "geo_lng": None, "geo_raio_m": None}
    )
    assert r.json()["geo_raio_m"] is None
    assert entrar(client, sala, ra="5").status_code == 201
