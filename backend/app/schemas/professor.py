from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.enums import Faixa, OrigemEnvio, SituacaoSala, StatusSubmissao, TipoInfracao
from app.models.sala import CURSOS_PADRAO

MAX_CASO = 1024 * 1024  # 1 MB por entrada/saída


# ------------------------------------------------------------------ questões
Nivel = Literal["facil", "medio", "dificil"]


class CasoTesteIn(BaseModel):
    entrada: str = Field(default="", max_length=MAX_CASO)
    saida_esperada: str = Field(max_length=MAX_CASO)
    eh_exemplo: bool = False


class CasoTesteOut(CasoTesteIn):
    id: int
    ordem: int


class QuestaoIn(BaseModel):
    titulo: str = Field(min_length=1, max_length=200)
    descricao: str = Field(default="", max_length=50_000)
    formato_entrada: str = Field(default="", max_length=10_000)
    formato_saida: str = Field(default="", max_length=10_000)
    limite_tempo_ms: int = Field(default=1000, ge=100, le=10_000)
    limite_memoria_mb: int = Field(default=128, ge=32, le=512)
    casos: list[CasoTesteIn] = Field(default_factory=list, max_length=100)
    # Rascunho: salva mesmo incompleta (sem descrição, casos ou exemplo). Publicar valida tudo.
    rascunho: bool = False
    # Professor responsável (admin e monitor de vários professores escolhem; senão é automático).
    professor_id: int | None = None
    nivel: Nivel = "facil"
    temas: list[str] = Field(default_factory=list, max_length=10)
    # Privada: só o dono vê (e seus monitores e o admin). Pública: toda a equipe vê e edita.
    privada: bool = False

    @field_validator("temas")
    @classmethod
    def _normalizar_temas(cls, v: list[str]) -> list[str]:
        """Minúsculas, sem espaços sobrando, sem repetir; cada tema com 1 a 40 caracteres."""
        saida: list[str] = []
        for t in v:
            t = " ".join(t.split()).lower()
            if not t:
                continue
            if len(t) > 40:
                raise ValueError("Cada tema pode ter no máximo 40 caracteres")
            if t not in saida:
                saida.append(t)
        return saida

    @model_validator(mode="after")
    def _completa_para_publicar(self) -> "QuestaoIn":
        if self.rascunho:
            return self
        if not self.descricao.strip():
            raise ValueError("Escreva a descrição (ou salve como rascunho)")
        if not self.casos:
            raise ValueError("Adicione ao menos um caso de teste (ou salve como rascunho)")
        if not any(c.eh_exemplo for c in self.casos):
            raise ValueError("Marque ao menos um caso como exemplo (visível ao aluno)")
        return self


class QuestaoResumoOut(BaseModel):
    id: int
    titulo: str
    limite_tempo_ms: int
    limite_memoria_mb: int
    total_casos: int
    total_exemplos: int
    rascunho: bool
    professor_nome: str
    criado_em: datetime
    nivel: Nivel = "facil"
    temas: list[str] = []
    privada: bool = False
    # A questão é de quem está vendo (ou de um professor que ele auxilia): pode excluir e mudar a privacidade.
    minha: bool = True


class QuestaoOut(BaseModel):
    id: int
    titulo: str
    descricao: str
    formato_entrada: str
    formato_saida: str
    limite_tempo_ms: int
    limite_memoria_mb: int
    casos: list[CasoTesteOut]
    rascunho: bool
    professor_id: int
    professor_nome: str
    criado_em: datetime
    nivel: Nivel = "facil"
    temas: list[str] = []
    privada: bool = False
    # A questão é de quem está vendo (ou de um professor que ele auxilia): pode excluir e mudar a privacidade.
    minha: bool = True


class TestarSolucaoIn(BaseModel):
    codigo: str = Field(min_length=1, max_length=64 * 1024)


class CasoTestadoOut(BaseModel):
    """Resultado de um caso na validação do gabarito (só o professor vê; inclui os ocultos)."""

    numero: int
    exemplo: bool
    status: StatusSubmissao
    entrada: str
    esperada: str
    obtida: str
    tempo_ms: int
    stderr: str | None


class TestarSolucaoOut(BaseModel):
    status: StatusSubmissao
    casos_aprovados: int
    casos_total: int
    tempo_max_ms: int
    stderr: str | None
    casos: list[CasoTestadoOut] = []  # todos os casos (não para no primeiro erro)


# ------------------------------------------------------------------ salas
def _validar_cursos(v: list[str] | None) -> list[str] | None:
    if v is None:
        return v
    limpos: list[str] = []
    for c in v:
        c = " ".join(c.split())
        if not 2 <= len(c) <= 120:
            raise ValueError("Cada curso deve ter entre 2 e 120 caracteres")
        if c.lower() not in {x.lower() for x in limpos}:
            limpos.append(c)
    if not limpos:
        raise ValueError("Informe ao menos um curso")
    return limpos


TipoSala = Literal["individual", "equipe", "classe"]
MAX_DURACAO_MARATONA = 24 * 60  # maratona: até 24 h
MAX_DURACAO_CLASSE = 180 * 24 * 60  # classe fica aberta por semanas ou meses: até 180 dias
MSG_DURACAO = "A maratona dura no máximo 24 horas. Para deixar aberta por dias ou semanas, use o tipo Classe."


def _validar_tipo(dados):
    """Equipe: tamanho mínimo e máximo coerentes (padrão 2 a 3). Outros tipos: sem tamanho."""
    if dados.tipo not in (None, "classe") and (dados.duracao_minutos or 0) > MAX_DURACAO_MARATONA:
        raise ValueError(MSG_DURACAO)
    if dados.tipo == "equipe":
        dados.equipe_min = dados.equipe_min or 2
        dados.equipe_max = dados.equipe_max or max(3, dados.equipe_min)
        if dados.equipe_min > dados.equipe_max:
            raise ValueError("O mínimo de membros da equipe não pode passar do máximo")
    elif dados.tipo is not None:
        dados.equipe_min = dados.equipe_max = None
    return dados


def _validar_geo(dados):
    """Local da prova: latitude, longitude e raio vêm juntos (ou nenhum, para desligar)."""
    trio = (dados.geo_lat, dados.geo_lng, dados.geo_raio_m)
    informados = [v is not None for v in trio]
    if any(informados) and not all(informados):
        raise ValueError("Para limitar pelo local, informe latitude, longitude e raio")
    return dados


class SalaIn(BaseModel):
    nome: str = Field(min_length=1, max_length=120)
    inicio_em: datetime
    duracao_minutos: int = Field(ge=1, le=MAX_DURACAO_CLASSE)
    ativa: bool = False
    max_tentativas: int = Field(default=3, ge=1, le=10)
    max_infracoes: int | None = Field(default=None, ge=1, le=100)
    exigir_liberacao_professor: bool = False
    embaralhar_questoes: bool = True
    primeira_aquecimento: bool = True
    cursos: list[str] = Field(default_factory=lambda: list(CURSOS_PADRAO), max_length=30)
    rascunho: bool = False  # em preparação: invisível para os alunos até publicar
    tipo: TipoSala = "individual"
    equipe_min: int | None = Field(default=None, ge=1, le=10)
    equipe_max: int | None = Field(default=None, ge=1, le=10)
    # Local da prova (opcional): latitude, longitude e raio em metros. Os três juntos ou nenhum.
    geo_lat: float | None = Field(default=None, ge=-90, le=90)
    geo_lng: float | None = Field(default=None, ge=-180, le=180)
    geo_raio_m: int | None = Field(default=None, ge=20, le=5000)
    geo_descricao: str | None = Field(default=None, max_length=200)
    professor_id: int | None = None  # responsável (admin/monitor de vários professores escolhem)
    # Questões da prova já na criação (na ordem). Vazio = escolher depois, na página da sala.
    questao_ids: list[int] = Field(default_factory=list, max_length=50)

    _cursos = field_validator("cursos")(classmethod(lambda cls, v: _validar_cursos(v)))
    _geo = model_validator(mode="after")(lambda self: _validar_tipo(_validar_geo(self)))

    @field_validator("inicio_em")
    @classmethod
    def _exigir_fuso(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("Informe o fuso horário (ex.: 2026-11-23T19:00:00-03:00)")
        return v


class SalaPatch(BaseModel):
    nome: str | None = Field(default=None, min_length=1, max_length=120)
    inicio_em: datetime | None = None
    duracao_minutos: int | None = Field(default=None, ge=1, le=MAX_DURACAO_CLASSE)
    ativa: bool | None = None
    max_tentativas: int | None = Field(default=None, ge=1, le=10)
    max_infracoes: int | None = Field(default=None, ge=1, le=100)
    exigir_liberacao_professor: bool | None = None
    embaralhar_questoes: bool | None = None
    primeira_aquecimento: bool | None = None
    cursos: list[str] | None = Field(default=None, max_length=30)
    rascunho: bool | None = None
    tipo: TipoSala | None = None
    equipe_min: int | None = Field(default=None, ge=1, le=10)
    equipe_max: int | None = Field(default=None, ge=1, le=10)
    # Local da prova (opcional): latitude, longitude e raio em metros. Os três juntos ou nenhum.
    geo_lat: float | None = Field(default=None, ge=-90, le=90)
    geo_lng: float | None = Field(default=None, ge=-180, le=180)
    geo_raio_m: int | None = Field(default=None, ge=20, le=5000)
    geo_descricao: str | None = Field(default=None, max_length=200)

    _cursos = field_validator("cursos")(classmethod(lambda cls, v: _validar_cursos(v)))

    @field_validator("inicio_em")
    @classmethod
    def _exigir_fuso(cls, v: datetime | None) -> datetime | None:
        if v is not None and v.tzinfo is None:
            raise ValueError("Informe o fuso horário")
        return v


class SalaQuestaoOut(BaseModel):
    questao_id: int
    numero: int
    titulo: str


class SalaOut(BaseModel):
    id: int
    codigo: str
    senha: str
    nome: str
    inicio_em: datetime
    abre_em: datetime  # entrada liberada (sala de espera) a partir daqui
    fim_em: datetime
    duracao_minutos: int
    ativa: bool
    situacao: SituacaoSala
    max_tentativas: int
    max_infracoes: int | None
    exigir_liberacao_professor: bool
    embaralhar_questoes: bool
    primeira_aquecimento: bool
    encerrada_em: datetime | None
    cursos: list[str]
    rascunho: bool
    tipo: TipoSala = "individual"
    equipe_min: int | None = None
    equipe_max: int | None = None
    geo_lat: float | None = None
    geo_lng: float | None = None
    geo_raio_m: int | None = None
    geo_descricao: str | None = None
    professor_id: int
    professor_nome: str
    criado_em: datetime | None = None
    total_alunos: int
    questoes: list[SalaQuestaoOut]


class DefinirQuestoesIn(BaseModel):
    questao_ids: list[int] = Field(max_length=50)

    @field_validator("questao_ids")
    @classmethod
    def _sem_repeticao(cls, v: list[int]) -> list[int]:
        if len(set(v)) != len(v):
            raise ValueError("Questões repetidas")
        return v


# ------------------------------------------------------------------ acompanhamento
class MembroOut(BaseModel):
    nome_completo: str
    ra: str
    curso: str
    periodo: int


class AlunoPainelOut(BaseModel):
    id: int
    nome_completo: str
    ra: str
    curso: str
    periodo: int
    faixa: Faixa
    faixa_preta: bool = False
    pausado: bool
    bloqueado: bool
    motivo_bloqueio: str | None = None
    encerrado_pela_equipe: bool = False
    motivo_encerramento: str | None = None
    zerado: bool = False
    nota_professor: float | None = None
    nota_professor_obs: str | None = None
    nota_professor_por: str | None = None
    nota_professor_em: datetime | None = None
    reentrada_liberada: bool
    total_infracoes: int
    resolvidas: int
    nota: float
    tentativas: int
    ultimo_acesso_em: datetime | None
    finalizado_em: datetime | None
    online: bool  # acessou nos últimos 20 s (o front do aluno faz polling a cada 5 s)
    criado_em: datetime
    membros: list[MembroOut] = []  # maratona em equipe: os integrantes (o 1º é quem cadastrou)


class InfracaoOut(BaseModel):
    id: int
    aluno_id: int
    aluno_nome: str
    aluno_ra: str
    tipo: TipoInfracao
    detalhes: str | None
    criado_em: datetime


class PlacarQuestaoOut(BaseModel):
    numero: int
    aquecimento: bool = False
    aceita: bool  # 100%
    percentual: int = 0  # melhor aproveitamento (0 a 100); entre 1 e 99 = acerto parcial
    tentativas: int
    segundos: int | None  # momento do melhor envio (desde o início)


class PlacarLinhaOut(BaseModel):
    posicao: int
    aluno_id: int
    nome_completo: str
    ra: str
    faixa: Faixa
    faixa_preta: bool = False
    resolvidas: int  # questões acertadas (mesmo parcialmente)
    pontos: float = 0.0  # soma dos percentuais (ex.: 100% + 60% = 1,6)
    nota: float
    nota_professor: float | None = None
    zerado: bool = False
    penalidade_s: int
    questoes: list[PlacarQuestaoOut]
    membros: list[MembroOut] = []


class SubmissaoProfOut(BaseModel):
    id: int
    aluno_id: int
    aluno_nome: str
    questao_numero: int
    questao_titulo: str
    tentativa: int
    status: StatusSubmissao
    casos_aprovados: int
    casos_total: int
    percentual: int = 0  # aproveitamento do envio (acerto parcial = entre 1 e 99)
    tempo_execucao_ms: int | None
    segundos_desde_inicio: int
    criado_em: datetime
    codigo: str
    stderr: str | None
    origem: OrigemEnvio  # online | offline | pendrive


class BloquearAlunoIn(BaseModel):
    """Justificativa obrigatória do bloqueio manual (aparece para o aluno, no painel e na auditoria).

    `zerar`: falta grave, a nota do professor vira 0 (com a justificativa como observação)."""

    motivo: str = Field(min_length=3, max_length=300)
    zerar: bool = False

    @field_validator("motivo")
    @classmethod
    def _limpar(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 3:
            raise ValueError("Escreva a justificativa do bloqueio")
        return v


class EncerrarAlunoIn(BloquearAlunoIn):
    """Encerrar a prova de um aluno: justificativa obrigatória e, se grave, zerar a nota."""


class NotaProfessorIn(BaseModel):
    """Nota dada pela equipe depois de revisar os envios. None apaga a nota (volta a "não avaliado")."""

    nota: float | None = Field(default=None, ge=0, le=10)
    observacao: str = Field(default="", max_length=1000)

    @field_validator("nota")
    @classmethod
    def _uma_casa(cls, v: float | None) -> float | None:
        return None if v is None else round(v, 2)
