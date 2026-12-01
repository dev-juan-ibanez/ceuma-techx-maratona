"""Testes da API (sem Docker): o juiz é substituído por um sandbox falso e determinístico."""

import re
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_judge
from app.core import ratelimit
from app.core.config import get_settings
from app.core.security import hash_senha
from app.db.session import SessionLocal, engine
from app.judge import JudgeService
from app.judge.sandbox import CasoBruto
from app.main import app
from app.models import Base, Professor


class SandboxFalso:
    """Código contendo 'CORRETO' imprime a soma dos inteiros da entrada; senão, imprime lixo."""

    def verificar(self) -> None: ...

    def limpar_orfaos(self) -> int:
        return 0

    def executar(self, codigo, entradas, limites, parar_no_erro):
        saida = []
        for e in entradas:
            if "SINTAXE" in codigo:
                bruto = CasoBruto("re", "", '  File "main.py", line 1\nSyntaxError: invalid syntax\n', 5, 5, 1000, 1)
            elif "CORRETO" in codigo:
                soma = sum(int(x) for x in re.findall(r"-?\d+", e))
                bruto = CasoBruto("ok", f"SOMA = {soma}\n", "", 5, 5, 1000, 0)
            else:
                bruto = CasoBruto("ok", "errado\n", "", 5, 5, 1000, 0)
            saida.append(bruto)
            if parar_no_erro and bruto.status != "ok":
                break
        return saida


QUESTAO = {
    "titulo": "Soma",
    "descricao": "Some A e B",
    "limite_tempo_ms": 1000,
    "limite_memoria_mb": 64,
    "casos": [
        {"entrada": "1 2", "saida_esperada": "SOMA = 3", "eh_exemplo": True},
        {"entrada": "10 -4", "saida_esperada": "SOMA = 6"},
    ],
}


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    ratelimit.falhas_login_ip.resetar_tudo()
    ratelimit.falhas_login_email.resetar_tudo()
    ratelimit.falhas_entrar_ip.resetar_tudo()
    ratelimit.falhas_reentrada.resetar_tudo()
    from app.api.routes import aluno as rotas_aluno

    rotas_aluno._ultimo_rascunho.clear()
    rotas_aluno._ultimo_executar.clear()
    get_settings().executar_intervalo_min_s = 0
    with SessionLocal() as db:
        db.add_all(
            [
                Professor(nome="P1", email="p1@x.com", senha_hash=hash_senha("senha-p1-segura")),
                Professor(nome="P2", email="p2@x.com", senha_hash=hash_senha("senha-p2-segura")),
            ]
        )
        db.commit()
    app.dependency_overrides[get_judge] = lambda: JudgeService(SandboxFalso(), get_settings())
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def login(c, email, senha):
    r = c.post("/api/auth/login", json={"email": email, "senha": senha})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def preparar_sala(c, h, n_questoes=2, **extra):
    """Cria a sala com n questões iguais e devolve (sala, primeira questão)."""
    qs = [c.post("/api/professor/questoes", json=QUESTAO, headers=h).json() for _ in range(n_questoes)]
    inicio = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
    sala = c.post(
        "/api/professor/salas",
        # Os testes antigos contam todas as questões; a regra do aquecimento tem testes próprios.
        json={
            "nome": "Sala",
            "inicio_em": inicio,
            "duracao_minutos": 60,
            "ativa": True,
            "primeira_aquecimento": False,
            **extra,
        },
        headers=h,
    ).json()
    c.put(f"/api/professor/salas/{sala['id']}/questoes", json={"questao_ids": [q["id"] for q in qs]}, headers=h)
    return sala, qs[0]


CURSO = "Engenharia de Software"


def entrar(c, sala, ra="111", minusculo=False, **extra):
    ra = ra.zfill(6) if ra.isdigit() else ra  # RA de verdade tem 6 dígitos; os testes usam "111" etc.
    codigo, senha = sala["codigo"], sala["senha"]
    if minusculo:
        codigo, senha = codigo.lower(), senha.lower()
    corpo = {"codigo": codigo, "senha": senha, "nome_completo": "Ana", "ra": ra, "curso": CURSO, "periodo": 2}
    return c.post("/api/salas/entrar", json={**corpo, "faixa": "branca", **extra})


def test_fluxo_completo(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, q = preparar_sala(client, h)
    assert re.fullmatch(r"[2-9A-HJKMNP-Z]{6}", sala["codigo"])

    r = entrar(client, sala, minusculo=True)
    assert r.status_code == 201
    ha = {"Authorization": f"Bearer {r.json()['token']}"}

    prova = client.get("/api/aluno/prova", headers=ha).json()
    assert len(prova["questoes"][0]["exemplos"]) == 1  # caso oculto não vaza

    r = client.post(f"/api/aluno/questoes/{q['id']}/executar", json={"codigo": "CORRETO"}, headers=ha)
    assert r.json()["resultados"][0]["status"] == "accepted"

    envio = lambda cod: client.post(f"/api/aluno/questoes/{q['id']}/enviar", json={"codigo": cod}, headers=ha)  # noqa: E731
    assert envio("x").json()["status"] == "wrong_answer"
    assert envio("SINTAXE").json()["status"] == "compilation_error"
    r = envio("CORRETO").json()
    assert r["status"] == "accepted" and r["tentativas_restantes"] == 0
    assert envio("CORRETO").status_code == 409

    placar = client.get(f"/api/professor/salas/{sala['id']}/placar", headers=h).json()
    # 1 WA penaliza 20 min; o Compilation Error não penaliza.
    assert placar[0]["resolvidas"] == 1 and placar[0]["penalidade_s"] >= 20 * 60

    csv = client.get(f"/api/professor/salas/{sala['id']}/relatorio.csv", headers=h)
    assert csv.status_code == 200 and "Wrong Answer" in csv.content.decode("utf-8-sig")
    pdf = client.get(f"/api/professor/salas/{sala['id']}/relatorio.pdf", headers=h)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")


def test_limite_de_tentativas(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, q = preparar_sala(client, h, max_tentativas=2)
    ha = {"Authorization": f"Bearer {entrar(client, sala).json()['token']}"}
    for _ in range(2):
        client.post(f"/api/aluno/questoes/{q['id']}/enviar", json={"codigo": "x"}, headers=ha)
    r = client.post(f"/api/aluno/questoes/{q['id']}/enviar", json={"codigo": "CORRETO"}, headers=ha)
    assert r.status_code == 409 and "Limite" in r.json()["detail"]


def test_professor_nao_acessa_recursos_de_outro(client):
    h1 = login(client, "p1@x.com", "senha-p1-segura")
    h2 = login(client, "p2@x.com", "senha-p2-segura")
    sala, q = preparar_sala(client, h1)
    # Questão privada do P1 (as públicas são da equipe toda: ver test_papeis).
    client.put(f"/api/professor/questoes/{q['id']}", json={**QUESTAO, "privada": True}, headers=h1)
    assert client.get(f"/api/professor/salas/{sala['id']}", headers=h2).status_code == 404
    assert client.get(f"/api/professor/questoes/{q['id']}", headers=h2).status_code == 404
    assert client.get(f"/api/professor/salas/{sala['id']}/relatorio.csv", headers=h2).status_code == 404
    # Nem colocar a questão do P1 numa sala do P2:
    sala2, _ = preparar_sala(client, h2)
    r = client.put(f"/api/professor/salas/{sala2['id']}/questoes", json={"questao_ids": [q["id"]]}, headers=h2)
    assert r.status_code == 404


def test_token_de_aluno_nao_acessa_rotas_de_professor(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, _ = preparar_sala(client, h)
    ha = {"Authorization": f"Bearer {entrar(client, sala).json()['token']}"}
    assert client.get("/api/professor/salas", headers=ha).status_code == 401


def test_reentrada_exige_codigo_de_uso_unico_do_professor(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, _ = preparar_sala(client, h)
    primeiro = entrar(client, sala).json()
    assert entrar(client, sala).status_code == 409

    lib = client.post(f"/api/professor/salas/{sala['id']}/alunos/{primeiro['aluno_id']}/reentrada", headers=h).json()
    codigo = lib["codigo_reentrada"]
    # Liberar a reentrada NÃO abre a porta para quem só sabe o RA:
    assert entrar(client, sala).status_code == 409
    assert entrar(client, sala, codigo_reentrada="ZZZZZZ" if codigo != "ZZZZZZ" else "YYYYYY").status_code == 409

    novo = entrar(client, sala, codigo_reentrada=codigo.lower())
    assert novo.status_code == 201 and novo.json()["aluno_id"] == primeiro["aluno_id"]
    # O token antigo (outro computador) foi invalidado e o código é de uso único.
    assert client.get("/api/aluno/prova", headers={"Authorization": f"Bearer {primeiro['token']}"}).status_code == 401
    assert entrar(client, sala, codigo_reentrada=codigo).status_code == 409


def test_codigo_de_reentrada_e_invalidado_apos_5_erros(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, _ = preparar_sala(client, h)
    aluno = entrar(client, sala).json()
    codigo = client.post(f"/api/professor/salas/{sala['id']}/alunos/{aluno['aluno_id']}/reentrada", headers=h).json()[
        "codigo_reentrada"
    ]
    errado = "ZZZZZZ" if codigo != "ZZZZZZ" else "YYYYYY"
    for _ in range(5):
        entrar(client, sala, codigo_reentrada=errado)
    # Mesmo o código certo não vale mais: alguém tentou adivinhar.
    assert entrar(client, sala, codigo_reentrada=codigo).status_code in (409, 429)
    alunos = client.get(f"/api/professor/salas/{sala['id']}/alunos", headers=h).json()
    assert alunos[0]["reentrada_liberada"] is False


def test_codigo_de_reentrada_expira(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, _ = preparar_sala(client, h)
    aluno = entrar(client, sala).json()
    codigo = client.post(f"/api/professor/salas/{sala['id']}/alunos/{aluno['aluno_id']}/reentrada", headers=h).json()[
        "codigo_reentrada"
    ]
    from app.models import Aluno

    with SessionLocal() as db:  # simula a passagem de 16 minutos
        a = db.get(Aluno, aluno["aluno_id"])
        a.reentrada_expira_em = datetime.now(UTC) - timedelta(minutes=1)
        db.commit()
    assert entrar(client, sala, codigo_reentrada=codigo).status_code == 409


def test_50_alunos_e_impostores_nao_assumem_a_prova_de_ninguem(client):
    """Turma de 50: cada impostor tenta entrar com os dados exatos de um colega já logado."""
    from concurrent.futures import ThreadPoolExecutor

    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, q = preparar_sala(client, h)
    tokens = {}
    for i in range(50):
        r = entrar(client, sala, ra=f"{200000 + i}", nome_completo=f"Aluno {i}")
        assert r.status_code == 201
        tokens[i] = r.json()["token"]

    # 50 impostores AO MESMO TEMPO, com nome, RA, curso, sala e senha idênticos aos dos colegas.
    with ThreadPoolExecutor(max_workers=16) as ex:
        respostas = list(
            ex.map(lambda i: entrar(client, sala, ra=f"{200000 + i}", nome_completo=f"Aluno {i}"), range(50))
        )
    assert all(r.status_code == 409 for r in respostas)
    assert all("token" not in r.json() for r in respostas)

    # Ninguém foi derrubado e cada um continua com a própria prova.
    for i, tok in tokens.items():
        s = client.get("/api/aluno/sessao", headers={"Authorization": f"Bearer {tok}"}).json()
        assert s["ra"] == f"{200000 + i}"
    assert len(client.get(f"/api/professor/salas/{sala['id']}/alunos", headers=h).json()) == 50


def test_mesmo_ra_ao_mesmo_tempo_so_um_entra(client):
    """Corrida: dois navegadores cadastram o MESMO RA no mesmo instante — só um ganha."""
    from concurrent.futures import ThreadPoolExecutor

    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, _ = preparar_sala(client, h)
    with ThreadPoolExecutor(max_workers=8) as ex:
        respostas = list(ex.map(lambda _: entrar(client, sala, ra="777777"), range(8)))
    assert sorted(r.status_code for r in respostas) == [201] + [409] * 7


def test_retomada_exige_professor_quando_configurado(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, q = preparar_sala(client, h, exigir_liberacao_professor=True, max_infracoes=2)
    aluno = entrar(client, sala).json()
    ha = {"Authorization": f"Bearer {aluno['token']}"}

    assert client.post("/api/aluno/infracoes", json={"tipo": "tab_hidden"}, headers=ha).json()["pausado"]
    assert client.post("/api/aluno/retomar", headers=ha).status_code == 423
    assert client.post(f"/api/aluno/questoes/{q['id']}/executar", json={"codigo": "x"}, headers=ha).status_code == 423

    client.post(f"/api/professor/salas/{sala['id']}/alunos/{aluno['aluno_id']}/liberar", headers=h)
    assert client.get("/api/aluno/estado", headers=ha).json()["pausado"] is False

    # Segunda infração atinge max_infracoes=2 => bloqueio definitivo.
    assert client.post("/api/aluno/infracoes", json={"tipo": "fullscreen_exit"}, headers=ha).json()["bloqueado"]
    assert client.get("/api/aluno/prova", headers=ha).status_code == 403


def test_sem_limite_de_infracoes_o_aluno_sempre_volta_sozinho(client):
    """Infração conta e fica registrada, mas não trava a volta (sem limite definido pelo professor)."""
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, q = preparar_sala(client, h, max_infracoes=None)
    aluno = entrar(client, sala).json()
    ha = {"Authorization": f"Bearer {aluno['token']}"}
    for tipo in ["fullscreen_exit", "tab_hidden", "window_blur"] * 4:
        assert client.post("/api/aluno/infracoes", json={"tipo": tipo}, headers=ha).json()["pausado"]
        assert client.post("/api/aluno/retomar", headers=ha).status_code == 200
    assert client.get("/api/aluno/estado", headers=ha).json()["bloqueado"] is False
    painel = client.get(f"/api/professor/salas/{sala['id']}/alunos", headers=h).json()[0]
    assert painel["total_infracoes"] == 12 and not painel["bloqueado"]


def test_captura_de_tela_e_infracao(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, q = preparar_sala(client, h)
    aluno = entrar(client, sala).json()
    ha = {"Authorization": f"Bearer {aluno['token']}"}
    r = client.post("/api/aluno/infracoes", json={"tipo": "screenshot", "detalhes": "Tecla Print Screen"}, headers=ha)
    assert r.status_code == 200 and r.json()["pausado"]
    infr = client.get(f"/api/professor/salas/{sala['id']}/infracoes", headers=h).json()
    assert infr[0]["tipo"] == "screenshot" and "Print Screen" in infr[0]["detalhes"]
    assert "Captura de tela" in client.get(f"/api/professor/salas/{sala['id']}/infracoes.csv", headers=h).text


def test_ra_so_aceita_6_digitos(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, _ = preparar_sala(client, h)
    base = {"codigo": sala["codigo"], "senha": sala["senha"], "nome_completo": "Ana", "curso": CURSO}
    for ruim in ["12345", "1234567", "12a456", "12.456", "ABCDEF", "１２３４５６", ""]:
        corpo = {**base, "ra": ruim, "periodo": 2, "faixa": "branca"}
        assert client.post("/api/salas/entrar", json=corpo).status_code == 422, ruim
    assert entrar(client, sala, ra=" 123456 ").status_code == 201  # espaços nas pontas são ignorados


def test_rate_limit_login(client):
    for _ in range(5):
        assert client.post("/api/auth/login", json={"email": "p1@x.com", "senha": "errada"}).status_code == 401
    # 6ª tentativa no mesmo e-mail é barrada, mesmo com a senha certa.
    r = client.post("/api/auth/login", json={"email": "p1@x.com", "senha": "senha-p1-segura"})
    assert r.status_code == 429


def test_rate_limit_codigo_de_sala(client):
    for _ in range(get_settings().entrar_max_falhas_ip):
        assert entrar(client, {"codigo": "ZZZZZZ", "senha": "AAAAAA"}).status_code == 404
    assert entrar(client, {"codigo": "ZZZZZZ", "senha": "AAAAAA"}).status_code == 429


def test_encerrar_sala(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, _ = preparar_sala(client, h)
    ha = {"Authorization": f"Bearer {entrar(client, sala).json()['token']}"}
    client.post(f"/api/professor/salas/{sala['id']}/encerrar", headers=h)
    assert client.get("/api/aluno/estado", headers=ha).json()["situacao"] == "encerrada"
    assert entrar(client, sala, ra="222").status_code == 404


def test_csv_neutraliza_formulas(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, q = preparar_sala(client, h)
    r = entrar(client, sala, ra="333", nome_completo="=HYPERLINK(evil)")
    ha = {"Authorization": f"Bearer {r.json()['token']}"}
    client.post(f"/api/aluno/questoes/{q['id']}/enviar", json={"codigo": "=1+1"}, headers=ha)
    texto = client.get(f"/api/professor/salas/{sala['id']}/relatorio.csv", headers=h).content.decode("utf-8-sig")
    assert '"\'=HYPERLINK(evil)"' in texto and '"\'=1+1"' in texto


def test_nao_exclui_questao_em_uso(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    _, q = preparar_sala(client, h)
    assert client.delete(f"/api/professor/questoes/{q['id']}", headers=h).status_code == 409


# ------------------------------------------------------------------ fim da prova para o aluno
def _aluno(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, _ = preparar_sala(client, h, n_questoes=3, max_tentativas=2)
    ha = {"Authorization": f"Bearer {entrar(client, sala).json()['token']}"}
    ids = [p["questao_id"] for p in client.get("/api/aluno/prova", headers=ha).json()["progresso"]]
    return h, sala, ha, ids


def test_navega_em_qualquer_ordem_e_conclui_ao_resolver_tudo(client):
    _, _, ha, (q1, q2, q3) = _aluno(client)
    enviar = lambda q: client.post(f"/api/aluno/questoes/{q}/enviar", json={"codigo": "CORRETO"}, headers=ha)  # noqa: E731
    assert enviar(q3).json()["prova_concluida"] is False  # começa pela C
    assert enviar(q1).json()["prova_concluida"] is False  # volta para a A
    assert enviar(q2).json()["prova_concluida"] is True  # a última => acabou para ele

    prova = client.get("/api/aluno/prova", headers=ha).json()
    assert prova["finalizado_em"] and prova["questoes"] == []  # enunciados não são mais servidos
    assert all(p["aceita"] for p in prova["progresso"])
    r = client.post(f"/api/aluno/questoes/{q1}/executar", json={"codigo": "x"}, headers=ha)
    assert r.status_code == 403 and "finalizou" in r.json()["detail"]


def test_conclui_quando_aceitas_ou_esgotadas(client):
    _, _, ha, (q1, q2, q3) = _aluno(client)
    env = lambda q, c: client.post(f"/api/aluno/questoes/{q}/enviar", json={"codigo": c}, headers=ha).json()  # noqa: E731
    env(q1, "CORRETO")
    env(q2, "x")
    env(q2, "x")  # esgotou a B (max 2)
    assert env(q3, "x")["prova_concluida"] is False  # C ainda tem 1 tentativa
    assert env(q3, "x")["prova_concluida"] is True  # C esgotada: nada mais a fazer


def test_entrega_antecipada(client):
    h, sala, ha, (q1, _, _) = _aluno(client)
    assert client.post("/api/aluno/finalizar", headers=ha).status_code == 200
    assert client.get("/api/aluno/estado", headers=ha).json()["finalizado"] is True
    r = client.post(f"/api/aluno/questoes/{q1}/enviar", json={"codigo": "CORRETO"}, headers=ha)
    assert r.status_code == 403
    # Sair da tela cheia depois de entregar NÃO é infração.
    r = client.post("/api/aluno/infracoes", json={"tipo": "fullscreen_exit"}, headers=ha).json()
    assert r["total_infracoes"] == 0 and r["pausado"] is False
    alunos = client.get(f"/api/professor/salas/{sala['id']}/alunos", headers=h).json()
    assert alunos[0]["finalizado_em"]


def test_tempo_esgotado_encerra_e_mostra_resumo(client):
    h, sala, ha, (q1, _, _) = _aluno(client)
    client.post(f"/api/aluno/questoes/{q1}/enviar", json={"codigo": "CORRETO"}, headers=ha)
    client.post(f"/api/professor/salas/{sala['id']}/encerrar", headers=h)  # equivale ao tempo acabar
    prova = client.get("/api/aluno/prova", headers=ha).json()
    assert prova["sala"]["situacao"] == "encerrada" and prova["questoes"] == []
    assert [p["aceita"] for p in prova["progresso"]] == [True, False, False]
    r = client.post("/api/aluno/infracoes", json={"tipo": "fullscreen_exit"}, headers=ha).json()
    assert r["total_infracoes"] == 0


# ------------------------------------------------------------------ senha, cursos, agendamento, nota
def test_senha_errada_tem_a_mesma_resposta_de_codigo_inexistente(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, _ = preparar_sala(client, h)
    errada = entrar(client, {"codigo": sala["codigo"], "senha": "AAAAAA" if sala["senha"] != "AAAAAA" else "BBBBBB"})
    inexistente = entrar(client, {"codigo": "ZZZZZZ", "senha": sala["senha"]})
    assert errada.status_code == inexistente.status_code == 404
    assert errada.json() == inexistente.json()
    # O professor pode trocar a senha: a antiga deixa de valer.
    nova = client.post(f"/api/professor/salas/{sala['id']}/nova-senha", headers=h).json()
    assert nova["senha"] != sala["senha"] and entrar(client, sala).status_code == 404
    assert entrar(client, nova).status_code == 201


def test_cursos_da_sala(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, _ = preparar_sala(client, h)
    assert sala["cursos"] == [
        "Análise e Desenvolvimento de Sistemas (ADS)",
        "Engenharia de Software",
        "Engenharia da Computação",
    ]
    assert entrar(client, sala, curso="Medicina").status_code == 422
    sala = client.patch(
        f"/api/professor/salas/{sala['id']}",
        json={"cursos": [*sala["cursos"], "  Sistemas  de Informação "]},
        headers=h,
    ).json()
    assert sala["cursos"][-1] == "Sistemas de Informação"
    publico = client.post("/api/salas/verificar", json={"codigo": sala["codigo"], "senha": sala["senha"]}).json()
    assert publico["cursos"] == sala["cursos"]
    assert entrar(client, sala, curso="Sistemas de Informação").status_code == 201


def test_maratona_agendada_so_abre_30_min_antes(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    daqui_2_dias = (datetime.now(UTC) + timedelta(days=2)).isoformat()
    sala = client.post(
        "/api/professor/salas",
        json={"nome": "Agendada", "inicio_em": daqui_2_dias, "duracao_minutos": 60, "ativa": True},
        headers=h,
    ).json()
    assert sala["situacao"] == "aguardando"
    info = client.post("/api/salas/verificar", json={"codigo": sala["codigo"], "senha": sala["senha"]}).json()
    assert info["aceita_entrada"] is False and info["abre_em"] < info["inicio_em"]
    assert entrar(client, sala).status_code == 403
    # Faltando 10 min, a sala de espera já está aberta.
    em_10_min = (datetime.now(UTC) + timedelta(minutes=10)).isoformat()
    client.patch(f"/api/professor/salas/{sala['id']}", json={"inicio_em": em_10_min}, headers=h)
    assert entrar(client, sala).status_code == 201


@pytest.mark.parametrize(
    ("resolvidas", "total", "nota"),
    [(0, 10, 0.0), (10, 10, 10.0), (7, 10, 7.0), (1, 3, 3.5), (2, 3, 7.0), (14, 15, 9.5), (29, 30, 10.0), (1, 4, 2.5)],
)
def test_nota_em_meios_pontos_arredondando_para_cima(resolvidas, total, nota):
    from app.core.nota import calcular_nota

    assert calcular_nota(resolvidas, total) == nota


def test_nota_na_tela_final_e_no_painel(client):
    h, sala, ha, (q1, q2, q3) = _aluno(client)
    client.post(f"/api/aluno/questoes/{q1}/enviar", json={"codigo": "CORRETO"}, headers=ha)
    client.post("/api/aluno/finalizar", headers=ha)
    assert client.get("/api/aluno/prova", headers=ha).json()["nota"] == 3.5  # 1/3 = 3,33 -> 3,5
    assert client.get(f"/api/professor/salas/{sala['id']}/alunos", headers=h).json()[0]["nota"] == 3.5
    csv = client.get(f"/api/professor/salas/{sala['id']}/notas.csv", headers=h).content.decode("utf-8-sig")
    assert '"3,5"' in csv


# ------------------------------------------------------------------ retomar a sessão
def test_sessao_permite_retomar_sem_novo_cadastro(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, q = preparar_sala(client, h)
    r = entrar(client, sala).json()
    ha = {"Authorization": f"Bearer {r['token']}"}
    client.post(f"/api/aluno/questoes/{q['id']}/enviar", json={"codigo": "CORRETO"}, headers=ha)

    # "Saiu sem querer" e voltou: o mesmo token (guardado no navegador) continua valendo.
    s = client.get("/api/aluno/sessao", headers=ha).json()
    assert s["nome_completo"] == "Ana" and s["situacao"] == "em_andamento" and s["finalizado"] is False
    prova = client.get("/api/aluno/prova", headers=ha).json()
    assert prova["aluno_id"] == r["aluno_id"] and prova["questoes"][0]["aceita"] is True  # progresso mantido

    # Um novo cadastro com o mesmo RA continua barrado, com orientação ao aluno.
    dup = entrar(client, sala)
    assert dup.status_code == 409 and "MESMO navegador" in dup.json()["detail"]
    assert client.get("/api/professor/salas/" + str(sala["id"]) + "/alunos", headers=h).json().__len__() == 1


def test_sessao_invalida_ou_de_aluno_finalizado(client):
    assert client.get("/api/aluno/sessao", headers={"Authorization": "Bearer lixo"}).status_code == 401
    _, _, ha, _ = _aluno(client)
    client.post("/api/aluno/finalizar", headers=ha)
    assert client.get("/api/aluno/sessao", headers=ha).json()["finalizado"] is True


# ------------------------------------------------------------------ professor: senha e duplicar
def test_professor_altera_a_propria_senha(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    assert (
        client.post(
            "/api/auth/senha", json={"senha_atual": "errada", "nova_senha": "nova-senha-123"}, headers=h
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/auth/senha", json={"senha_atual": "senha-p1-segura", "nova_senha": "curta"}, headers=h
        ).status_code
        == 422
    )
    r = client.post(
        "/api/auth/senha", json={"senha_atual": "senha-p1-segura", "nova_senha": "nova-senha-123"}, headers=h
    )
    assert r.status_code == 204
    assert client.post("/api/auth/login", json={"email": "p1@x.com", "senha": "senha-p1-segura"}).status_code == 401
    login(client, "p1@x.com", "nova-senha-123")


def test_duplicar_sala(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, _ = preparar_sala(client, h, n_questoes=3, max_tentativas=5)
    entrar(client, sala)
    copia = client.post(f"/api/professor/salas/{sala['id']}/duplicar", headers=h).json()
    assert copia["codigo"] != sala["codigo"] and copia["senha"] != sala["senha"]
    assert copia["rascunho"] is True and copia["situacao"] == "rascunho"
    assert copia["total_alunos"] == 0 and copia["max_tentativas"] == 5
    assert [q["questao_id"] for q in copia["questoes"]] == [q["questao_id"] for q in sala["questoes"]] or len(
        copia["questoes"]
    ) == 3
    h2 = login(client, "p2@x.com", "senha-p2-segura")
    assert client.post(f"/api/professor/salas/{sala['id']}/duplicar", headers=h2).status_code == 404


def test_corrida_de_envios_nunca_passa_do_limite(client):
    """Achado do teste de segurança: 20 envios simultâneos gravavam 4 com limite 3."""
    from concurrent.futures import ThreadPoolExecutor

    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, q = preparar_sala(client, h, max_tentativas=3)
    ha = {"Authorization": f"Bearer {entrar(client, sala).json()['token']}"}
    for _ in range(3):  # repete para aumentar a chance de pegar a corrida
        with ThreadPoolExecutor(max_workers=20) as ex:
            list(
                ex.map(
                    lambda _: client.post(f"/api/aluno/questoes/{q['id']}/enviar", json={"codigo": "x"}, headers=ha),
                    range(20),
                )
            )
    subs = client.get(f"/api/professor/salas/{sala['id']}/submissoes", headers=h).json()
    assert len(subs) == 3 and sorted(s["tentativa"] for s in subs) == [1, 2, 3]


def test_vaga_devolvida_pelo_juiz_e_reaproveitada(client):
    from app.db.session import SessionLocal
    from app.models import Submissao
    from app.services.tentativas import vaga_livre

    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, q = preparar_sala(client, h, max_tentativas=3)
    aluno = entrar(client, sala).json()
    ha = {"Authorization": f"Bearer {aluno['token']}"}
    for _ in range(3):
        client.post(f"/api/aluno/questoes/{q['id']}/enviar", json={"codigo": "x"}, headers=ha)
    with SessionLocal() as db:  # simula a 2ª tentativa devolvida (juiz caiu)
        db.query(Submissao).filter_by(aluno_id=aluno["aluno_id"], tentativa=2).delete()
        db.commit()
        assert vaga_livre(db, aluno["aluno_id"], q["id"], 3) == 2
    r = client.post(f"/api/aluno/questoes/{q['id']}/enviar", json={"codigo": "CORRETO"}, headers=ha)
    assert r.status_code == 200 and r.json()["tentativa"] == 2


def test_faixa_preta_e_marcada_junto_com_uma_das_tres(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, _ = preparar_sala(client, h)
    r = entrar(client, sala, ra="901", faixa="azul", faixa_preta=True)
    assert r.status_code == 201, r.text
    r2 = entrar(client, sala, ra="902", faixa="amarela")
    assert r2.status_code == 201
    # "preta" sozinha não é mais aceita: escolhe-se branca/amarela/azul e marca a preta à parte
    assert entrar(client, sala, ra="903", faixa="preta").status_code == 422
    alunos = {a["ra"]: a for a in client.get(f"/api/professor/salas/{sala['id']}/alunos", headers=h).json()}
    assert (alunos["000901"]["faixa"], alunos["000901"]["faixa_preta"]) == ("azul", True)
    assert (alunos["000902"]["faixa"], alunos["000902"]["faixa_preta"]) == ("amarela", False)
    csv = client.get(f"/api/professor/salas/{sala['id']}/notas.csv", headers=h).content.decode("utf-8-sig")
    assert "Azul + Preta" in csv and "Amarela" in csv


def _ordem(client, aluno):
    prova = client.get("/api/aluno/prova", headers={"Authorization": f"Bearer {aluno['token']}"}).json()
    return [(q["numero"], q["id"]) for q in prova["questoes"]]


def test_questoes_embaralhadas_por_aluno_com_a_primeira_fixa(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, _ = preparar_sala(client, h, n_questoes=6)
    canonica = [q["questao_id"] for q in client.get(f"/api/professor/salas/{sala['id']}", headers=h).json()["questoes"]]
    ordens = []
    for ra in ("801", "802", "803", "804", "805"):
        a = entrar(client, sala, ra=ra).json()
        ordem = _ordem(client, a)
        assert [n for n, _ in ordem] == [1, 2, 3, 4, 5, 6]  # o aluno vê 1..6 na ordem dele
        ids = [i for _, i in ordem]
        assert ids[0] == canonica[0]  # a de aquecimento é sempre a 1ª
        assert sorted(ids) == sorted(canonica)
        assert _ordem(client, a) == ordem  # estável ao recarregar
        ordens.append(ids)
    assert len({tuple(o) for o in ordens}) > 1  # colegas veem ordens diferentes
    # o professor continua com a numeração original da sala
    placar = client.get(f"/api/professor/salas/{sala['id']}", headers=h).json()["questoes"]
    assert [q["questao_id"] for q in placar] == canonica

    # depois que alunos entraram, a opção não muda (a ordem mudaria no meio da prova)
    r = client.patch(f"/api/professor/salas/{sala['id']}", json={"embaralhar_questoes": False}, headers=h)
    assert r.status_code == 409


def test_sem_embaralhar_todos_veem_a_ordem_da_sala(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, _ = preparar_sala(client, h, n_questoes=5, embaralhar_questoes=False)
    canonica = [q["questao_id"] for q in client.get(f"/api/professor/salas/{sala['id']}", headers=h).json()["questoes"]]
    for ra in ("811", "812"):
        assert [i for _, i in _ordem(client, entrar(client, sala, ra=ra).json())] == canonica


def test_primeira_questao_de_aquecimento_nao_conta_na_nota(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, q1 = preparar_sala(client, h, n_questoes=3, primeira_aquecimento=True)
    qs = [q["questao_id"] for q in client.get(f"/api/professor/salas/{sala['id']}", headers=h).json()["questoes"]]
    aluno = entrar(client, sala).json()
    ha = {"Authorization": f"Bearer {aluno['token']}"}

    # resolveu só a de aquecimento: nota 0, 0 resolvidas (de 2)
    client.post(f"/api/aluno/questoes/{qs[0]}/enviar", json={"codigo": "CORRETO"}, headers=ha)
    prova = client.get("/api/aluno/prova", headers=ha).json()
    assert prova["nota"] == 0 and prova["finalizado_em"] is None
    assert [p["aquecimento"] for p in prova["progresso"]][0] is True
    painel = client.get(f"/api/professor/salas/{sala['id']}/alunos", headers=h).json()[0]
    assert painel["resolvidas"] == 0 and painel["nota"] == 0
    linha = client.get(f"/api/professor/salas/{sala['id']}/placar", headers=h).json()[0]
    assert linha["resolvidas"] == 0 and linha["penalidade_s"] == 0
    assert linha["questoes"][0]["aquecimento"] is True and linha["questoes"][0]["aceita"] is True

    # resolveu as 2 que valem: nota 10 e a prova termina
    client.post(f"/api/aluno/questoes/{qs[1]}/enviar", json={"codigo": "CORRETO"}, headers=ha)
    r = client.post(f"/api/aluno/questoes/{qs[2]}/enviar", json={"codigo": "CORRETO"}, headers=ha).json()
    assert r["prova_concluida"] is True
    assert client.get(f"/api/professor/salas/{sala['id']}/alunos", headers=h).json()[0]["nota"] == 10
    notas = client.get(f"/api/professor/salas/{sala['id']}/notas.csv", headers=h).content.decode("utf-8-sig")
    assert '"2";"2";"10,0"' in notas  # 2 resolvidas de 2 que valem


def test_aquecimento_nao_segura_a_prova_aberta(client):
    """Resolveu todas as que valem e nem tocou na de aquecimento: a prova termina mesmo assim."""
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, _ = preparar_sala(client, h, n_questoes=2, primeira_aquecimento=True)
    qs = [q["questao_id"] for q in client.get(f"/api/professor/salas/{sala['id']}", headers=h).json()["questoes"]]
    ha = {"Authorization": f"Bearer {entrar(client, sala).json()['token']}"}
    r = client.post(f"/api/aluno/questoes/{qs[1]}/enviar", json={"codigo": "CORRETO"}, headers=ha).json()
    assert r["prova_concluida"] is True


def test_sala_criada_ja_com_questoes_e_validacao(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    h2 = login(client, "p2@x.com", "senha-p2-segura")
    q = [client.post("/api/professor/questoes", json=QUESTAO, headers=h).json()["id"] for _ in range(3)]
    base = {"nome": "Com questões", "inicio_em": "2030-01-01T10:00:00Z", "duracao_minutos": 60}
    r = client.post("/api/professor/salas", json={**base, "questao_ids": [q[2], q[0], q[1]]}, headers=h)
    assert r.status_code == 201
    assert [x["questao_id"] for x in r.json()["questoes"]] == [q[2], q[0], q[1]]
    assert r.json()["primeira_aquecimento"] is True and r.json()["embaralhar_questoes"] is True  # padrão
    # questão de outro professor, repetida ou em rascunho: recusado
    alheia = client.post("/api/professor/questoes", json={**QUESTAO, "privada": True}, headers=h2).json()["id"]
    assert client.post("/api/professor/salas", json={**base, "questao_ids": [alheia]}, headers=h).status_code == 404
    assert client.post("/api/professor/salas", json={**base, "questao_ids": [q[0], q[0]]}, headers=h).status_code == 422
    rasc = client.post("/api/professor/questoes", json={"titulo": "Meia", "rascunho": True}, headers=h).json()["id"]
    assert client.post("/api/professor/salas", json={**base, "questao_ids": [rasc]}, headers=h).status_code == 409


def test_aluno_bloqueado_fica_sabendo_que_a_maratona_foi_encerrada(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, q = preparar_sala(client, h, max_infracoes=1)
    aluno = entrar(client, sala).json()
    ha = {"Authorization": f"Bearer {aluno['token']}"}
    assert client.post("/api/aluno/infracoes", json={"tipo": "tab_hidden"}, headers=ha).json()["bloqueado"]

    # bloqueado com a prova valendo: consulta a situação, mas não vê enunciados nem envia
    e = client.get("/api/aluno/estado", headers=ha)
    assert e.status_code == 200 and e.json()["bloqueado"] and e.json()["situacao"] == "em_andamento"
    assert client.get("/api/aluno/prova", headers=ha).status_code == 403
    assert client.post(f"/api/aluno/questoes/{q['id']}/enviar", json={"codigo": "x"}, headers=ha).status_code == 403

    # o professor encerra a maratona: o aluno bloqueado vê que acabou (resultado, sem enunciados)
    client.post(f"/api/professor/salas/{sala['id']}/encerrar", headers=h)
    assert client.get("/api/aluno/estado", headers=ha).json()["situacao"] == "encerrada"
    prova = client.get("/api/aluno/prova", headers=ha)
    assert prova.status_code == 200 and prova.json()["sala"]["situacao"] == "encerrada"
    assert prova.json()["questoes"] == []


def test_depois_de_encerrada_as_acoes_sobre_alunos_ficam_bloqueadas(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    sala, _ = preparar_sala(client, h)
    aluno = entrar(client, sala).json()
    base = f"/api/professor/salas/{sala['id']}/alunos/{aluno['aluno_id']}"
    client.post(f"/api/professor/salas/{sala['id']}/encerrar", headers=h)
    for acao in ("liberar", "bloquear", "desbloquear", "reentrada", "encerrar"):
        r = client.post(f"{base}/{acao}", headers=h, json={"motivo": "Celular na mesa"})
        assert r.status_code == 409 and "encerrada" in r.json()["detail"], acao
    # reabrir libera as ações de novo
    client.post(f"/api/professor/salas/{sala['id']}/iniciar", headers=h)
    assert client.post(f"{base}/bloquear", headers=h, json={"motivo": "Celular na mesa"}).status_code == 200


def test_questao_com_nivel_e_temas(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    r = client.post(
        "/api/professor/questoes",
        json={**QUESTAO, "nivel": "medio", "temas": ["  Laços ", "laços", "Strings"]},
        headers=h,
    )
    assert r.status_code == 201
    assert r.json()["nivel"] == "medio" and r.json()["temas"] == ["laços", "strings"]  # normaliza e sem repetir
    resumo = client.get("/api/professor/questoes", headers=h).json()[0]
    assert resumo["nivel"] == "medio" and resumo["temas"] == ["laços", "strings"]
    assert client.post("/api/professor/questoes", json={**QUESTAO, "nivel": "impossivel"}, headers=h).status_code == 422
    assert client.post("/api/professor/questoes", json={**QUESTAO, "temas": ["x" * 41]}, headers=h).status_code == 422
    # sem informar: fácil e sem temas
    assert client.post("/api/professor/questoes", json=QUESTAO, headers=h).json()["nivel"] == "facil"


def test_testar_solucao_mostra_cada_caso(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    q = client.post(
        "/api/professor/questoes",
        json={
            **QUESTAO,
            "casos": [
                {"entrada": "1 2", "saida_esperada": "SOMA = 3", "eh_exemplo": True},
                {"entrada": "5 5", "saida_esperada": "SOMA = 10", "eh_exemplo": False},
                {"entrada": "0 0", "saida_esperada": "SOMA = 7", "eh_exemplo": False},  # gabarito errado
                {"entrada": "2 2", "saida_esperada": "SOMA = 4", "eh_exemplo": False},
            ],
        },
        headers=h,
    ).json()
    r = client.post(f"/api/professor/questoes/{q['id']}/testar", json={"codigo": "CORRETO"}, headers=h).json()
    # não para no primeiro erro: 3 de 4 passam e o caso 3 aparece com o que veio e o que se esperava
    assert r["casos_aprovados"] == 3 and r["casos_total"] == 4 and r["status"] == "wrong_answer"
    errado = [c for c in r["casos"] if c["status"] != "accepted"]
    assert len(errado) == 1 and errado[0]["numero"] == 3 and not errado[0]["exemplo"]
    assert errado[0]["entrada"].strip() == "0 0" and errado[0]["esperada"].strip() == "SOMA = 7"
    assert errado[0]["obtida"].strip() == "SOMA = 0"
