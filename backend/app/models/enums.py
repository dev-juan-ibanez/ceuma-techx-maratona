import enum


class Papel(str, enum.Enum):
    """Papéis da EQUIPE (quem entra pelo login). Alunos não têm conta: entram com código + senha da sala."""

    ADMIN = "admin"  # tudo, em todas as salas/questões + gerencia usuários
    PROFESSOR = "professor"  # suas próprias salas e questões
    MONITOR = "monitor"  # ajuda nas salas/questões dos professores a que está vinculado; não exclui nada


class Faixa(str, enum.Enum):
    BRANCA = "branca"
    AMARELA = "amarela"
    AZUL = "azul"
    # Legado: a faixa preta agora é um ADICIONAL (Aluno.faixa_preta), marcado junto com uma das
    # três acima. "preta" só existe em cadastros antigos e não é mais aceita na entrada.
    PRETA = "preta"


FAIXAS_PRINCIPAIS = (Faixa.BRANCA, Faixa.AMARELA, Faixa.AZUL)


def rotulo_faixa(faixa: Faixa, faixa_preta: bool) -> str:
    """Ex.: "Azul", "Azul + Preta"; cadastros antigos só com preta: "Preta"."""
    base = faixa.value.capitalize()
    return f"{base} + Preta" if faixa_preta and faixa is not Faixa.PRETA else base


class SituacaoSala(str, enum.Enum):
    RASCUNHO = "rascunho"  # em preparação: invisível para os alunos até ser publicada
    INATIVA = "inativa"
    AGUARDANDO = "aguardando"
    EM_ANDAMENTO = "em_andamento"
    ENCERRADA = "encerrada"


class StatusSubmissao(str, enum.Enum):
    PENDENTE = "pending"
    ACCEPTED = "accepted"
    WRONG_ANSWER = "wrong_answer"
    PRESENTATION_ERROR = "presentation_error"
    COMPILATION_ERROR = "compilation_error"  # SyntaxError/IndentationError
    RUNTIME_ERROR = "runtime_error"
    TIME_LIMIT_EXCEEDED = "time_limit_exceeded"
    MEMORY_LIMIT_EXCEEDED = "memory_limit_exceeded"
    OUTPUT_LIMIT_EXCEEDED = "output_limit_exceeded"


class OrigemEnvio(str, enum.Enum):
    ONLINE = "online"  # julgado na hora
    OFFLINE = "offline"  # feito sem internet, sincronizado pelo próprio aluno quando a conexão voltou
    PENDRIVE = "pendrive"  # arquivo do aluno importado pelo professor
    AUTOMATICO = "automatico"  # fim do tempo sem entregar: o último código salvo foi enviado pelo sistema


class TipoInfracao(str, enum.Enum):
    ABA_OCULTA = "tab_hidden"  # visibilitychange -> hidden
    SAIU_TELA_CHEIA = "fullscreen_exit"  # fullscreenchange sem fullscreenElement
    PERDEU_FOCO = "window_blur"  # alt+tab para outra janela
    COLAR_EXTERNO = "paste"  # colagem de conteúdo externo no editor
    ATALHO_BLOQUEADO = "blocked_shortcut"  # F12, Ctrl+Shift+I etc.
    CAPTURA_TELA = "screenshot"  # Print Screen, Win+Shift+S, Cmd+Shift+3/4/5 (o que o navegador consegue ver)
