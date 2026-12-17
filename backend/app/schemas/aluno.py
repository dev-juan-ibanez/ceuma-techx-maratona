from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.models.enums import Faixa, SituacaoSala, StatusSubmissao, TipoInfracao

MAX_CODIGO = 64 * 1024
MAX_ENTRADA = 64 * 1024


def _normalizar_codigo(v: str) -> str:
    v = v.strip().upper()
    if not v.isalnum():
        raise ValueError("Use apenas letras e números")
    return v


class CredenciaisSalaIn(BaseModel):
    codigo: str = Field(min_length=6, max_length=6)
    senha: str = Field(min_length=6, max_length=6)

    @field_validator("codigo", "senha")
    @classmethod
    def _maiusculo(cls, v: str) -> str:
        return _normalizar_codigo(v)


class SalaPublicaOut(BaseModel):
    """O que o aluno vê depois de digitar código + senha corretos (antes do cadastro)."""

    nome: str
    situacao: SituacaoSala
    inicio_em: datetime
    fim_em: datetime
    abre_em: datetime  # a entrada é liberada 30 min antes do início
    aceita_entrada: bool
    cursos: list[str]
    # A sala só aceita quem está no local da prova: o navegador pede a localização antes de entrar.
    exige_localizacao: bool = False
    geo_raio_m: int | None = None
    geo_descricao: str | None = None
    tipo: str = "individual"  # individual | equipe | classe
    equipe_min: int | None = None
    equipe_max: int | None = None


class MembroIn(BaseModel):
    """Outro integrante da equipe (o 1º é quem preenche os campos principais do cadastro)."""

    nome_completo: str = Field(min_length=3, max_length=150)
    ra: str = Field(pattern=r"^[0-9]{6}$")
    curso: str = Field(min_length=2, max_length=120)
    periodo: int = Field(ge=1, le=10)

    @field_validator("ra", mode="before")
    @classmethod
    def _aparar_ra(cls, v: object) -> object:
        return v.strip() if isinstance(v, str) else v

    @field_validator("nome_completo", "curso")
    @classmethod
    def _strip(cls, v: str) -> str:
        return " ".join(v.split())


class EquipeIn(BaseModel):
    nome: str = Field(min_length=2, max_length=120)
    membros: list[MembroIn] = Field(default_factory=list, max_length=9)  # além de quem cadastra

    @field_validator("nome")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 2:
            raise ValueError("Digite o nome da equipe")
        return v


class LocalizacaoIn(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    precisao_m: float = Field(default=0, ge=0, le=1_000_000)  # raio de incerteza informado pelo navegador


class EntrarSalaIn(BaseModel):
    codigo: str = Field(min_length=6, max_length=6)
    senha: str = Field(min_length=6, max_length=6)
    nome_completo: str = Field(min_length=3, max_length=150)
    # RA: exatamente 6 dígitos (só números).
    ra: str = Field(pattern=r"^[0-9]{6}$")
    curso: str = Field(min_length=2, max_length=120)
    periodo: int = Field(ge=1, le=10)
    faixa: Faixa  # branca, amarela ou azul (exatamente uma)
    faixa_preta: bool = False  # adicional, marcada junto com uma das três
    # Maratona em equipe: nome da equipe e os demais membros (quem cadastra é o 1º membro).
    equipe: EquipeIn | None = None
    # O navegador diz se é celular/tablet (tela de toque sem mouse). A maratona só aceita computador.
    dispositivo_movel: bool = False
    localizacao: LocalizacaoIn | None = None  # obrigatória quando a sala exige o local da prova
    # Só para quem já está cadastrado e trocou de computador: código de uso único dado pelo professor.
    codigo_reentrada: str | None = Field(default=None, min_length=6, max_length=6)

    @field_validator("codigo", "senha")
    @classmethod
    def _maiusculo(cls, v: str) -> str:
        return _normalizar_codigo(v)

    @field_validator("ra", mode="before")
    @classmethod
    def _aparar_ra(cls, v: object) -> object:
        return v.strip() if isinstance(v, str) else v

    @field_validator("faixa")
    @classmethod
    def _faixa_principal(cls, v: Faixa) -> Faixa:
        if v is Faixa.PRETA:
            raise ValueError("Escolha branca, amarela ou azul; a faixa preta é marcada à parte")
        return v

    @field_validator("codigo_reentrada")
    @classmethod
    def _reentrada_maiusculo(cls, v: str | None) -> str | None:
        return _normalizar_codigo(v) if v else None

    @field_validator("nome_completo", "curso")
    @classmethod
    def _strip(cls, v: str) -> str:
        return " ".join(v.split())


class SalaResumo(BaseModel):
    id: int
    nome: str
    inicio_em: datetime
    fim_em: datetime
    situacao: SituacaoSala
    max_tentativas: int
    exigir_liberacao_professor: bool
    encerrada_pelo_professor: bool = False
    tipo: str = "individual"  # "classe": sem anti-cheat (o navegador não exige tela cheia)


class AncoraOut(BaseModel):
    """'O aluno X estava online no instante T', assinado pelo servidor (modo offline)."""

    em: str
    assinatura: str


class EntrarSalaOut(BaseModel):
    token: str
    aluno_id: int
    sala: SalaResumo
    chave_offline: str  # assina o arquivo de envios feitos sem internet
    ancora: AncoraOut


class ExemploOut(BaseModel):
    entrada: str
    saida: str


class RascunhoOut(BaseModel):
    codigo: str
    atualizado_em: datetime


class QuestaoProvaOut(BaseModel):
    id: int
    numero: int
    titulo: str
    aquecimento: bool = False
    descricao: str
    formato_entrada: str
    formato_saida: str
    limite_tempo_ms: int
    limite_memoria_mb: int
    exemplos: list[ExemploOut]
    tentativas_usadas: int
    aceita: bool  # 100% (Accepted): não aceita mais envios
    percentual: int = 0  # melhor aproveitamento (0 a 100); > 0 = acertou (mesmo parcial)
    rascunho_servidor: RascunhoOut | None = None  # último código salvo no servidor (troca de computador)


class ProgressoQuestaoOut(BaseModel):
    questao_id: int
    numero: int
    titulo: str
    tentativas_usadas: int
    aceita: bool  # 100% (Accepted)
    percentual: int = 0  # melhor aproveitamento (0 a 100); > 0 = acertou (mesmo parcial)
    aquecimento: bool = False  # 1ª questão, só para aprender o sistema: não vale nota
    rascunho_servidor: RascunhoOut | None = None  # último código salvo no servidor


class ProvaOut(BaseModel):
    sala: SalaResumo
    pausado: bool
    agora: datetime
    questoes: list[QuestaoProvaOut]  # vazia antes do início, depois do fim ou se o aluno finalizou
    aluno_id: int
    nome_aluno: str
    ra: str
    finalizado_em: datetime | None  # o aluno terminou (resolveu tudo / esgotou / entregou)
    encerrado_pela_equipe: bool = False  # a prova dele foi encerrada pelo professor/monitor
    motivo_encerramento: str | None = None
    progresso: list[ProgressoQuestaoOut]  # resumo por questão (também após o fim)
    nota: float  # 0 a 10, passos de 0,5, arredondada para cima
    chave_offline: str
    ancora: AncoraOut


class SessaoAlunoOut(BaseModel):
    """Quem é o dono do token guardado no navegador (para a home oferecer "Continuar prova")."""

    aluno_id: int
    nome_completo: str
    ra: str
    sala_nome: str
    situacao: SituacaoSala
    finalizado: bool


class FinalizarOut(BaseModel):
    finalizado_em: datetime


class CodigoIn(BaseModel):
    codigo: str = Field(min_length=1, max_length=MAX_CODIGO)


class EnviarIn(CodigoIn):
    # Chave de idempotência gerada pelo navegador a cada clique em "Enviar": se a requisição for
    # repetida (rede instável, reenvio automático), o servidor devolve o MESMO envio em vez de
    # gastar outra tentativa.
    id_envio: str | None = Field(default=None, min_length=8, max_length=36, pattern=r"^[A-Za-z0-9-]+$")


class ExecutarIn(CodigoIn):
    # Se informado, roda só com esta entrada; senão, roda nos exemplos da questão.
    entrada: str | None = Field(default=None, max_length=MAX_ENTRADA)


class ResultadoCasoOut(BaseModel):
    entrada: str
    stdout: str
    stderr: str
    tempo_ms: int
    status: StatusSubmissao | None
    saida_esperada: str | None


class ExecutarOut(BaseModel):
    resultados: list[ResultadoCasoOut]


class SubmissaoOut(BaseModel):
    id: int
    tentativa: int
    tentativas_restantes: int
    status: StatusSubmissao
    casos_aprovados: int
    casos_total: int
    tempo_execucao_ms: int | None
    mensagem: str | None
    prova_concluida: bool  # este envio encerrou a prova do aluno (nada mais a fazer)
    # Aproveitamento deste envio (0 a 100). Entre 1 e 99 = acerto parcial: a questão conta como
    # acertada com esse percentual, e o aluno pode reenviar para melhorar.
    percentual: int = 0
    melhor_percentual: int = (
        0  # o melhor da questão até agora (é o que vale)
    )


class InfracaoIn(BaseModel):
    tipo: TipoInfracao
    detalhes: str | None = Field(default=None, max_length=500)


class EstadoAntiCheatOut(BaseModel):
    pausado: bool
    bloqueado: bool
    motivo_bloqueio: str | None = None
    total_infracoes: int


class EstadoAlunoOut(EstadoAntiCheatOut):
    versao_questoes: str  # muda quando o professor altera as questões da prova (o aluno recarrega)
    ancora: AncoraOut
    finalizado: bool
    situacao: SituacaoSala
    agora: datetime
    fim_em: datetime
    exigir_liberacao_professor: bool


class ItemSincronizacaoOut(BaseModel):
    seq: int
    tipo: str
    resultado: str  # aceito | duplicado | rejeitado
    motivo: str | None
    questao_numero: int | None
    status: StatusSubmissao | None


class RelatorioSincronizacaoOut(BaseModel):
    aluno_id: int
    aluno_nome: str
    aceitos: int
    interrompido: str | None
    itens: list[ItemSincronizacaoOut]


class SalvarRascunhoIn(BaseModel):
    codigo: str = Field(max_length=MAX_CODIGO)


class RascunhoFinalIn(BaseModel):
    questao_id: int = Field(ge=1, lt=2**31)
    codigo: str = Field(max_length=MAX_CODIGO)


class RascunhosFinaisIn(BaseModel):
    """No fim do tempo, o navegador manda de uma vez o código de todas as questões."""

    rascunhos: list[RascunhoFinalIn] = Field(max_length=50)
