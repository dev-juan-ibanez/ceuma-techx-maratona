"""Acerto parcial (vale o percentual dos testes) e comparação sem diferenciar maiúsculas."""

from app.api.deps import get_judge
from app.core.config import get_settings
from app.core.nota import calcular_nota
from app.judge.comparator import comparar
from app.judge.service import CasoBruto, JudgeService, Limites  # noqa: F401
from app.main import app
from app.models.enums import StatusSubmissao as S
from tests.test_api import client, entrar, login, preparar_sala  # noqa: F401


class SandboxDeTabela:
    """Responde por entrada: {entrada: saída}; entrada ausente = "errado"."""

    def __init__(self, tabela: dict[str, str], tle: set[str] = frozenset()):
        self.tabela, self.tle, self.rodadas = tabela, tle, []

    def verificar(self): ...

    def limpar_orfaos(self):
        return 0

    def executar(self, codigo, entradas, limites, parar_no_erro):
        self.rodadas.append(list(entradas))
        out = []
        for e in entradas:
            if e in self.tle:
                out.append(CasoBruto("tle", "", "", 1000, 2000, 0, -9))
            else:
                out.append(CasoBruto("ok", self.tabela.get(e, "errado") + "\n", "", 5, 5, 1000, 0))
            if parar_no_erro and out[-1].status != "ok":
                break
        return out


CASOS = [("1", "um"), ("2", "dois"), ("3", "tres"), ("4", "quatro")]
OCULTOS = [False, True, True, True]  # o 1º é o exemplo visível


def _judge(tabela, tle=frozenset()):
    return JudgeService(SandboxDeTabela(tabela, set(tle)), get_settings())


def test_maiusculas_e_minusculas_nao_importam():
    assert comparar("Ola, ANA!\n", "ola, ana!") is S.ACCEPTED
    assert comparar("SOMA  =  3", "soma = 3") is S.PRESENTATION_ERROR
    assert comparar("Olá", "Ola") is S.WRONG_ANSWER  # acento continua contando


def test_avalia_todos_os_casos_e_calcula_o_aproveitamento():
    r = _judge({"1": "um", "3": "TRES"}).avaliar("x", CASOS, 1000, 64, OCULTOS)
    assert (r.status, r.casos_aprovados, r.casos_total, r.aproveitamento) == (S.WRONG_ANSWER, 2, 4, 0.5)
    r = _judge({"1": "um", "2": "dois", "3": "tres", "4": "quatro"}).avaliar("x", CASOS, 1000, 64, OCULTOS)
    assert r.status is S.ACCEPTED and r.aproveitamento == 1.0


def test_so_acertar_o_exemplo_visivel_nao_conta():
    r = _judge({"1": "um"}).avaliar("print('um')", CASOS, 1000, 64, OCULTOS)
    assert r.casos_aprovados == 1 and r.aproveitamento == 0.0


def test_para_depois_de_dois_estouros_de_tempo():
    j = _judge({"1": "um"}, tle={"2", "3"})
    r = j.avaliar("x", CASOS, 1000, 64, OCULTOS)
    # o sandbox de verdade (runner) para após 2 TLE; aqui todos rodam, mas o veredito é TLE
    assert r.status is S.TIME_LIMIT_EXCEEDED and r.aproveitamento == 0.0


def test_nota_com_percentual():
    assert calcular_nota(1.5, 2) == 7.5
    assert calcular_nota(0.1 + 0.2, 1) == 3.0  # sem erro de ponto flutuante
    assert calcular_nota(1, 3) == 3.5  # 3,33 -> 3,5 (para cima)


QUESTAO = {
    "titulo": "Números por extenso",
    "descricao": "x",
    "limite_tempo_ms": 1000,
    "limite_memoria_mb": 64,
    "casos": [
        {"entrada": "1", "saida_esperada": "um", "eh_exemplo": True},
        {"entrada": "2", "saida_esperada": "dois"},
        {"entrada": "3", "saida_esperada": "tres"},
        {"entrada": "4", "saida_esperada": "quatro"},
        {"entrada": "5", "saida_esperada": "cinco"},
    ],
}


def test_fluxo_parcial_reenvia_e_vale_o_melhor(client):
    h = login(client, "p1@x.com", "senha-p1-segura")
    q = client.post("/api/professor/questoes", json=QUESTAO, headers=h).json()
    sala, _ = preparar_sala(client, h, n_questoes=1, max_tentativas=3)
    client.put(f"/api/professor/salas/{sala['id']}/questoes", json={"questao_ids": [q["id"]]}, headers=h)
    ha = {"Authorization": f"Bearer {entrar(client, sala).json()['token']}"}
    enviar = lambda cod: client.post(f"/api/aluno/questoes/{q['id']}/enviar", json={"codigo": cod}, headers=ha)  # noqa: E731

    tabelas = {
        "v1": {"1": "um", "2": "dois", "3": "TRES"},  # 3/5 = 60%
        "v2": {"1": "um", "2": "dois"},  # 40%: pior, não derruba o melhor
        "v3": {"1": "um", "2": "dois", "3": "tres", "4": "quatro", "5": "cinco"},
    }

    class Roteador(SandboxDeTabela):
        def executar(self, codigo, entradas, limites, parar_no_erro):
            self.tabela = tabelas[codigo]
            return super().executar(codigo, entradas, limites, parar_no_erro)

    app.dependency_overrides[get_judge] = lambda: JudgeService(Roteador({}), get_settings())

    r = enviar("v1").json()
    assert r["status"] == "wrong_answer" and r["percentual"] == 60 and r["melhor_percentual"] == 60
    assert not r["prova_concluida"]
    prova = client.get("/api/aluno/prova", headers=ha).json()
    assert prova["questoes"][0]["percentual"] == 60 and not prova["questoes"][0]["aceita"]
    assert prova["nota"] == 6.0
    painel = client.get(f"/api/professor/salas/{sala['id']}/alunos", headers=h).json()[0]
    assert painel["resolvidas"] == 1 and painel["nota"] == 6.0
    placar = client.get(f"/api/professor/salas/{sala['id']}/placar", headers=h).json()[0]
    assert placar["questoes"][0]["percentual"] == 60 and placar["pontos"] == 0.6 and placar["resolvidas"] == 1

    r = enviar("v2").json()
    assert r["percentual"] == 40 and r["melhor_percentual"] == 60
    assert client.get("/api/aluno/prova", headers=ha).json()["nota"] == 6.0

    r = enviar("v3").json()
    assert r["status"] == "accepted" and r["percentual"] == 100 and r["prova_concluida"]
    assert client.get(f"/api/professor/salas/{sala['id']}/placar", headers=h).json()[0]["nota"] == 10.0
