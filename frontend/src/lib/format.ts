import type { Faixa, Nivel, SituacaoSala, Status, TipoInfracao } from "./types";

export const STATUS: Record<Status, { rotulo: string; sigla: string; cor: string }> = {
  pending: { rotulo: "Em julgamento", sigla: "...", cor: "bg-slate-200 text-slate-700" },
  accepted: { rotulo: "Accepted", sigla: "AC", cor: "bg-emerald-100 text-emerald-800" },
  wrong_answer: { rotulo: "Wrong Answer", sigla: "WA", cor: "bg-red-100 text-red-800" },
  presentation_error: { rotulo: "Presentation Error", sigla: "PE", cor: "bg-amber-100 text-amber-800" },
  compilation_error: { rotulo: "Compilation Error", sigla: "CE", cor: "bg-purple-100 text-purple-800" },
  runtime_error: { rotulo: "Runtime Error", sigla: "RE", cor: "bg-orange-100 text-orange-800" },
  time_limit_exceeded: { rotulo: "Time Limit Exceeded", sigla: "TLE", cor: "bg-sky-100 text-sky-800" },
  memory_limit_exceeded: { rotulo: "Memory Limit Exceeded", sigla: "MLE", cor: "bg-sky-100 text-sky-800" },
  output_limit_exceeded: { rotulo: "Output Limit Exceeded", sigla: "OLE", cor: "bg-sky-100 text-sky-800" },
};

export const SITUACAO: Record<SituacaoSala, { rotulo: string; cor: string }> = {
  rascunho: { rotulo: "Rascunho", cor: "bg-violet-100 text-violet-800 ring-1 ring-violet-300" },
  inativa: { rotulo: "Inativa", cor: "bg-slate-200 text-slate-700" },
  aguardando: { rotulo: "Agendada", cor: "bg-amber-100 text-amber-800" },
  em_andamento: { rotulo: "Em andamento", cor: "bg-emerald-100 text-emerald-800" },
  encerrada: { rotulo: "Encerrada", cor: "bg-slate-800 text-white" },
};

export const FAIXA: Record<Faixa, { rotulo: string; cor: string }> = {
  branca: { rotulo: "Branca", cor: "bg-white text-slate-800 ring-1 ring-slate-300" },
  amarela: { rotulo: "Amarela", cor: "bg-yellow-300 text-yellow-950" },
  azul: { rotulo: "Azul", cor: "bg-blue-600 text-white" },
  preta: { rotulo: "Preta", cor: "bg-slate-900 text-white" },
};

export const INFRACAO: Record<TipoInfracao, string> = {
  tab_hidden: "Trocou de aba / minimizou",
  fullscreen_exit: "Saiu da tela cheia",
  window_blur: "Mudou para outra janela",
  paste: "Colou conteúdo externo",
  blocked_shortcut: "Atalho bloqueado (DevTools etc.)",
  screenshot: "Captura de tela",
};

/** plural(1, "questão", "questões") -> "1 questão"; plural(3, ...) -> "3 questões" */
export const plural = (n: number, singular: string, pluralTexto: string) => `${n} ${n === 1 ? singular : pluralTexto}`;

/** 9.5 -> "9,5" */
export const formatarNota = (n: number) => n.toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

export function hms(segundos: number | null | undefined): string {
  if (segundos == null) return "";
  const s = Math.max(0, Math.floor(segundos));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const ss = s % 60;
  return [h, m, ss].map((n) => String(n).padStart(2, "0")).join(":");
}

export function dataHora(iso: string | null | undefined): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
}

/** Converte ISO para o valor de <input type="datetime-local"> no fuso local. */
/** Duração em minutos, legível: 120 -> "120 min"; 10080 -> "7 dias"; 1500 -> "1 dia e 1 h". */
export function duracaoLegivel(minutos: number): string {
  if (minutos < 24 * 60) return `${minutos} min`;
  const dias = Math.floor(minutos / 1440);
  const horas = Math.floor((minutos % 1440) / 60);
  return `${dias} ${dias === 1 ? "dia" : "dias"}${horas ? ` e ${horas} h` : ""}`;
}

/** Tempo restante: até 24 h "HH:MM:SS"; acima disso "3 dias 04:12:09". */
export function tempoRestante(segundos: number): string {
  if (segundos < 86_400) return hms(segundos);
  const dias = Math.floor(segundos / 86_400);
  return `${dias} ${dias === 1 ? "dia" : "dias"} ${hms(segundos % 86_400)}`;
}

export function paraInputLocal(iso: string): string {
  const d = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** <input type="datetime-local"> (fuso local) -> ISO com fuso (o backend exige). */
export function deInputLocal(valor: string): string {
  return new Date(valor).toISOString();
}

export const NIVEL: Record<Nivel, { rotulo: string; cor: string }> = {
  facil: { rotulo: "Fácil", cor: "bg-emerald-100 text-emerald-800 ring-1 ring-emerald-300" },
  medio: { rotulo: "Médio", cor: "bg-amber-100 text-amber-800 ring-1 ring-amber-300" },
  dificil: { rotulo: "Difícil", cor: "bg-red-100 text-red-800 ring-1 ring-red-300" },
};
export const NIVEIS: Nivel[] = ["facil", "medio", "dificil"];
