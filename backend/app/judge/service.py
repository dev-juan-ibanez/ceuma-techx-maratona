"""Juiz: transforma resultados crus do sandbox em vereditos de maratona."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from app.core.config import Settings
from app.judge.comparator import comparar
from app.judge.sandbox import CasoBruto, Limites
from app.models.enums import StatusSubmissao as S

_BRUTO_PARA_STATUS = {
    "tle": S.TIME_LIMIT_EXCEEDED,
    "mle": S.MEMORY_LIMIT_EXCEEDED,
    "ole": S.OUTPUT_LIMIT_EXCEEDED,
}
_ERROS_SINTAXE = ("SyntaxError", "IndentationError", "TabError")


def _eh_erro_sintaxe(stderr: str) -> bool:
    # Erro de sintaxe no script principal NÃO tem a linha "Traceback (most recent call last)";
    # um `eval("(")` em tempo de execução tem — e é Runtime Error.
    linhas = [ln for ln in stderr.strip().splitlines() if ln.strip()]
    return bool(linhas) and "Traceback (most recent call last)" not in stderr and linhas[-1].startswith(_ERROS_SINTAXE)


def _nome_excecao(stderr: str) -> str:
    """Só o NOME da exceção (ex.: 'ValueError'): a mensagem poderia vazar dados dos casos ocultos."""
    linhas = [ln for ln in stderr.strip().splitlines() if ln.strip()]
    if not linhas:
        return "Erro em tempo de execução"
    return linhas[-1].split(":", 1)[0].strip()[:80]


def classificar(bruto: CasoBruto, esperada: str | None) -> S | None:
    """None = executou sem erro e não há saída esperada (entrada personalizada)."""
    if bruto.status in _BRUTO_PARA_STATUS:
        return _BRUTO_PARA_STATUS[bruto.status]
    if bruto.status == "re":
        return S.COMPILATION_ERROR if _eh_erro_sintaxe(bruto.stderr) else S.RUNTIME_ERROR
    if esperada is None:
        return None
    return comparar(bruto.stdout, esperada)


@dataclass
class ResultadoCaso:
    entrada: str
    stdout: str
    stderr: str
    tempo_ms: int
    memoria_kb: int
    status: S | None
    saida_esperada: str | None = None


@dataclass
class ResultadoAvaliacao:
    status: S
    casos_aprovados: int
    casos_total: int
    tempo_max_ms: int
    memoria_max_kb: int
    mensagem_publica: str | None  # o que o aluno pode ver
    stderr_completo: str | None  # só para o professor
    detalhes: list[S] = field(default_factory=list)
    # Quanto do envio vale (0 a 1): 1 = Accepted; parcial = aprovados/total, mas só se passou em ao
    # menos 1 teste FECHADO (só acertar o exemplo visível, ex.: imprimindo a saída dele, não conta).
    aproveitamento: float = 0.0


class Sandbox(Protocol):
    """Implementado por DockerSandbox (local) e RemoteSandbox (serviço do juiz)."""

    def verificar(self) -> None: ...
    def limpar_orfaos(self) -> int: ...
    def executar(self, codigo: str, entradas: list[str], limites: Limites, parar_no_erro: bool) -> list[CasoBruto]: ...


class JudgeService:
    def __init__(self, sandbox: Sandbox, settings: Settings) -> None:
        self._sandbox = sandbox
        self._s = settings

    def _limites(self, tempo_ms: int, memoria_mb: int) -> Limites:
        return Limites(tempo_ms, memoria_mb, self._s.sandbox_output_limit_kb * 1024)

    def executar(
        self,
        codigo: str,
        casos: list[tuple[str, str | None]],
        tempo_ms: int,
        memoria_mb: int,
    ) -> list[ResultadoCaso]:
        """Botão "Executar": roda nos exemplos (ou entrada personalizada) e devolve tudo ao aluno."""
        brutos = self._sandbox.executar(
            codigo, [e for e, _ in casos], self._limites(tempo_ms, memoria_mb), parar_no_erro=False
        )
        return [
            ResultadoCaso(
                entrada=entrada,
                stdout=b.stdout,
                stderr=b.stderr,
                tempo_ms=b.tempo_ms,
                memoria_kb=b.memoria_kb,
                status=classificar(b, esperada),
                saida_esperada=esperada,
            )
            for (entrada, esperada), b in zip(casos, brutos, strict=False)
        ]

    def avaliar(
        self,
        codigo: str,
        casos: list[tuple[str, str]],
        tempo_ms: int,
        memoria_mb: int,
        ocultos: list[bool] | None = None,
    ) -> ResultadoAvaliacao:
        """Botão "Enviar": roda em TODOS os casos (acerto parcial). O veredito é o do 1º caso que
        falhou; `ocultos[i]` diz se o caso i é fechado (sem a lista, todos contam como fechados)."""
        if not casos:
            raise ValueError("Questão sem casos de teste")
        brutos = self._sandbox.executar(
            codigo, [e for e, _ in casos], self._limites(tempo_ms, memoria_mb), parar_no_erro=False
        )

        detalhes: list[S] = []
        for (_, esperada), b in zip(casos, brutos, strict=False):
            st = classificar(b, esperada)
            assert st is not None
            detalhes.append(st)
        # Casos que não rodaram (o runner para após 2 estouros de tempo) contam como não aprovados.

        aprovados = sum(1 for d in detalhes if d is S.ACCEPTED)
        indice_erro = next((i for i, d in enumerate(detalhes) if d is not S.ACCEPTED), None)
        if aprovados == len(casos):
            final = S.ACCEPTED
        elif indice_erro is not None:
            final = detalhes[indice_erro]
        else:
            final = S.TIME_LIMIT_EXCEEDED  # todos os que rodaram passaram, mas o resto não rodou
        ultimo = brutos[indice_erro if indice_erro is not None else len(brutos) - 1] if brutos else None
        fechados = ocultos if ocultos is not None else [True] * len(casos)
        passou_fechado = any(d is S.ACCEPTED and fechados[i] for i, d in enumerate(detalhes))
        if final is S.ACCEPTED:
            aproveitamento = 1.0
        elif final is S.COMPILATION_ERROR or not passou_fechado:
            aproveitamento = 0.0
        else:
            aproveitamento = aprovados / len(casos)

        mensagem = None
        if final is S.COMPILATION_ERROR and ultimo:
            mensagem = ultimo.stderr[-2000:]  # seguro: depende só do código do aluno
        elif final is S.RUNTIME_ERROR and ultimo:
            mensagem = _nome_excecao(ultimo.stderr)

        return ResultadoAvaliacao(
            status=final,
            casos_aprovados=aprovados,
            casos_total=len(casos),
            tempo_max_ms=max((b.tempo_ms for b in brutos), default=0),
            memoria_max_kb=max((b.memoria_kb for b in brutos), default=0),
            mensagem_publica=mensagem,
            stderr_completo=(ultimo.stderr or None) if ultimo else None,
            detalhes=detalhes,
            aproveitamento=aproveitamento,
        )
