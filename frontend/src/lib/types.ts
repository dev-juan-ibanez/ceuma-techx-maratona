export type Faixa = "branca" | "amarela" | "azul" | "preta";
export type SituacaoSala = "rascunho" | "inativa" | "aguardando" | "em_andamento" | "encerrada";
export type Status =
  | "pending"
  | "accepted"
  | "wrong_answer"
  | "presentation_error"
  | "compilation_error"
  | "runtime_error"
  | "time_limit_exceeded"
  | "memory_limit_exceeded"
  | "output_limit_exceeded";
export type TipoInfracao = "tab_hidden" | "fullscreen_exit" | "window_blur" | "paste" | "blocked_shortcut" | "screenshot";

/** individual: maratona individual · equipe: maratona em equipe (1 computador) · classe: aula sem penalidade. */
export type TipoSala = "individual" | "equipe" | "classe";
export const TIPOS_SALA: { valor: TipoSala; rotulo: string; icone: string; descricao: string }[] = [
  {
    valor: "individual",
    rotulo: "Maratona individual",
    icone: "🏃",
    descricao: "Cada aluno no seu computador. Placar, penalidade por erro e anti-cheat.",
  },
  {
    valor: "equipe",
    rotulo: "Maratona em equipe",
    icone: "👥",
    descricao: "Um computador por equipe: nome da equipe e nome e RA de cada membro.",
  },
  {
    valor: "classe",
    rotulo: "Classe",
    icone: "📚",
    descricao: "Atividades com começo e fim, individual. Sem penalidade, sem placar e sem anti-cheat.",
  },
];

export interface Membro {
  nome_completo: string;
  ra: string;
  curso: string;
  periodo: number;
}

// ------------------------------------------------------------- aluno
export interface SalaResumo {
  id: number;
  nome: string;
  inicio_em: string;
  fim_em: string;
  situacao: SituacaoSala;
  max_tentativas: number;
  exigir_liberacao_professor: boolean;
  encerrada_pelo_professor?: boolean;
  tipo?: TipoSala;
}

export interface SalaPublica {
  nome: string;
  situacao: SituacaoSala;
  inicio_em: string;
  fim_em: string;
  abre_em: string;
  aceita_entrada: boolean;
  cursos: string[];
  /** Só entra quem estiver no local da prova (o navegador pede a localização). */
  exige_localizacao?: boolean;
  geo_raio_m?: number | null;
  geo_descricao?: string | null;
  tipo?: TipoSala;
  equipe_min?: number | null;
  equipe_max?: number | null;
}

export interface SessaoAluno {
  aluno_id: number;
  nome_completo: string;
  ra: string;
  sala_nome: string;
  situacao: SituacaoSala;
  finalizado: boolean;
}

export interface EntrarSalaOut {
  token: string;
  aluno_id: number;
  sala: SalaResumo;
}

export interface QuestaoProva {
  id: number;
  numero: number;
  titulo: string;
  descricao: string;
  formato_entrada: string;
  formato_saida: string;
  limite_tempo_ms: number;
  limite_memoria_mb: number;
  exemplos: { entrada: string; saida: string }[];
  tentativas_usadas: number;
  aceita: boolean;
  /** Melhor aproveitamento (0 a 100). > 0 = acertou, mesmo que parcialmente. */
  percentual?: number;
  aquecimento?: boolean; // 1ª questão, só para aprender o sistema: não vale nota
  rascunho_servidor: { codigo: string; atualizado_em: string } | null;
}

export interface ProgressoQuestao {
  questao_id: number;
  numero: number;
  titulo: string;
  tentativas_usadas: number;
  aceita: boolean;
  /** Melhor aproveitamento (0 a 100). > 0 = acertou, mesmo que parcialmente. */
  percentual?: number;
  aquecimento?: boolean;
}

export interface Prova {
  sala: SalaResumo;
  pausado: boolean;
  agora: string;
  /** Vazia antes do início, depois do fim, ou se o aluno já finalizou. */
  questoes: QuestaoProva[];
  aluno_id: number;
  nome_aluno: string;
  ra: string;
  chave_offline: string;
  ancora: { em: string; assinatura: string };
  finalizado_em: string | null;
  encerrado_pela_equipe?: boolean;
  motivo_encerramento?: string | null;
  progresso: ProgressoQuestao[];
  nota: number;
}

export interface ResultadoCaso {
  entrada: string;
  stdout: string;
  stderr: string;
  tempo_ms: number;
  status: Status | null;
  saida_esperada: string | null;
}

export interface Submissao {
  id: number;
  tentativa: number;
  tentativas_restantes: number;
  status: Status;
  casos_aprovados: number;
  casos_total: number;
  tempo_execucao_ms: number | null;
  mensagem: string | null;
  prova_concluida: boolean;
  /** Aproveitamento deste envio (0 a 100); entre 1 e 99 = acerto parcial (pode reenviar). */
  percentual?: number;
  /** O melhor da questão até agora (é o que vale). */
  melhor_percentual?: number;
}

export interface EstadoAntiCheat {
  pausado: boolean;
  bloqueado: boolean;
  /** Por que foi bloqueado (justificativa da equipe ou resumo do bloqueio automático). */
  motivo_bloqueio?: string | null;
  total_infracoes: number;
}

export interface EstadoAluno extends EstadoAntiCheat {
  versao_questoes: string;
  ancora: { em: string; assinatura: string };
  finalizado: boolean;
  situacao: SituacaoSala;
  agora: string;
  fim_em: string;
  exigir_liberacao_professor: boolean;
}

// ------------------------------------------------------------- professor
export interface CasoTeste {
  id?: number;
  entrada: string;
  saida_esperada: string;
  eh_exemplo: boolean;
}

export type Nivel = "facil" | "medio" | "dificil";

export interface QuestaoResumo {
  id: number;
  titulo: string;
  nivel: Nivel;
  temas: string[];
  limite_tempo_ms: number;
  limite_memoria_mb: number;
  total_casos: number;
  total_exemplos: number;
  rascunho: boolean;
  /** Privada: só o dono (e seus monitores e o admin) vê. Pública: a equipe toda vê e edita. */
  privada?: boolean;
  /** É de quem está vendo: pode excluir e mudar a privacidade. */
  minha?: boolean;
  professor_nome: string;
  criado_em: string;
}

export interface Questao {
  id: number;
  titulo: string;
  descricao: string;
  formato_entrada: string;
  formato_saida: string;
  limite_tempo_ms: number;
  limite_memoria_mb: number;
  casos: CasoTeste[];
  rascunho: boolean;
  nivel: Nivel;
  temas: string[];
  privada?: boolean;
  minha?: boolean;
  professor_id?: number;
  professor_nome?: string;
  criado_em: string;
}

export interface Sala {
  id: number;
  codigo: string;
  senha: string;
  nome: string;
  inicio_em: string;
  abre_em: string;
  fim_em: string;
  duracao_minutos: number;
  ativa: boolean;
  situacao: SituacaoSala;
  max_tentativas: number;
  max_infracoes: number | null;
  exigir_liberacao_professor: boolean;
  embaralhar_questoes: boolean;
  primeira_aquecimento: boolean;
  encerrada_em: string | null;
  cursos: string[];
  rascunho: boolean;
  /** Local da prova (todos null = sem restrição). */
  geo_lat?: number | null;
  geo_lng?: number | null;
  geo_raio_m?: number | null;
  geo_descricao?: string | null;
  tipo?: TipoSala;
  equipe_min?: number | null;
  equipe_max?: number | null;
  professor_id: number;
  professor_nome: string;
  criado_em?: string | null;
  total_alunos: number;
  questoes: { questao_id: number; numero: number; titulo: string }[];
}

export interface AlunoPainel {
  id: number;
  nome_completo: string;
  ra: string;
  curso: string;
  periodo: number;
  faixa: Faixa;
  faixa_preta?: boolean;
  pausado: boolean;
  bloqueado: boolean;
  motivo_bloqueio?: string | null;
  encerrado_pela_equipe?: boolean;
  motivo_encerramento?: string | null;
  /** Zerado por falta grave (nota do professor = 0). */
  zerado?: boolean;
  /** Nota da equipe após revisar os envios (0 a 10). null = ainda não avaliado. */
  nota_professor?: number | null;
  nota_professor_obs?: string | null;
  nota_professor_por?: string | null;
  nota_professor_em?: string | null;
  reentrada_liberada: boolean;
  total_infracoes: number;
  resolvidas: number;
  nota: number;
  tentativas: number;
  ultimo_acesso_em: string | null;
  finalizado_em: string | null;
  online: boolean;
  criado_em: string;
  /** Maratona em equipe: os integrantes (o 1º é quem cadastrou). */
  membros?: Membro[];
}

export interface Infracao {
  id: number;
  aluno_id: number;
  aluno_nome: string;
  aluno_ra: string;
  tipo: TipoInfracao;
  detalhes: string | null;
  criado_em: string;
}

export interface PlacarLinha {
  posicao: number;
  aluno_id: number;
  nome_completo: string;
  ra: string;
  faixa: Faixa;
  faixa_preta?: boolean;
  resolvidas: number;
  nota: number;
  nota_professor?: number | null;
  zerado?: boolean;
  penalidade_s: number;
  membros?: Membro[];
  /** Soma dos percentuais (100% + 60% = 1,6). */
  pontos?: number;
  questoes: {
    numero: number;
    aquecimento?: boolean;
    aceita: boolean;
    /** 0 a 100; entre 1 e 99 = acerto parcial */
    percentual?: number;
    tentativas: number;
    segundos: number | null;
  }[];
}

export interface SubmissaoProf {
  id: number;
  aluno_id: number;
  aluno_nome: string;
  questao_numero: number;
  questao_titulo: string;
  tentativa: number;
  status: Status;
  casos_aprovados: number;
  casos_total: number;
  /** Aproveitamento do envio (0 a 100). */
  percentual?: number;
  tempo_execucao_ms: number | null;
  segundos_desde_inicio: number;
  criado_em: string;
  codigo: string;
  stderr: string | null;
  origem: "online" | "offline" | "pendrive" | "automatico";
}

export interface RelatorioSincronizacao {
  aluno_id: number;
  aluno_nome: string;
  aceitos: number;
  interrompido: string | null;
  itens: {
    seq: number;
    tipo: string;
    resultado: "aceito" | "duplicado" | "rejeitado";
    motivo: string | null;
    questao_numero: number | null;
    status: Status | null;
  }[];
}
