/** Dados do aluno guardados NESTE navegador (localStorage), sempre separados por aluno. */
import { sessao } from "./api";

export const chaveRascunho = (alunoId: number, questaoId: number) => `rascunho:${alunoId}:${questaoId}`;
export const chaveTour = (alunoId: number) => `tour:${alunoId}`;
export const chaveIniciou = (alunoId: number) => `iniciou:${alunoId}`;
const CHAVE_PROVA_CACHE = "prova-cache";

/** Rascunho local do código: { c: código, t: instante (relógio do servidor, ms) }.
 *  Formato antigo (só o texto) continua sendo lido, com t = 0. */
export function lerRascunhoLocal(alunoId: number, questaoId: number): { codigo: string; t: number } | null {
  const bruto = ler(chaveRascunho(alunoId, questaoId));
  if (bruto === null) return null;
  try {
    const v = JSON.parse(bruto);
    if (v && typeof v.c === "string") return { codigo: v.c, t: Number(v.t) || 0 };
  } catch {
    /* formato antigo */
  }
  return { codigo: bruto, t: 0 };
}
export function gravarRascunhoLocal(alunoId: number, questaoId: number, codigo: string, t: number) {
  gravar(chaveRascunho(alunoId, questaoId), JSON.stringify({ c: codigo, t }));
}

/** Última cópia da prova recebida do servidor: permite REABRIR a prova sem internet. */
export function guardarProvaCache(token: string, prova: unknown, offsetMs: number) {
  gravar(CHAVE_PROVA_CACHE, JSON.stringify({ token, prova, offsetMs }));
}
export function lerProvaCache<T>(token: string | null): { prova: T; offsetMs: number } | null {
  try {
    const c = JSON.parse(ler(CHAVE_PROVA_CACHE) ?? "null");
    return c && token && c.token === token ? { prova: c.prova as T, offsetMs: c.offsetMs ?? 0 } : null;
  } catch {
    return null;
  }
}

export function ler(chave: string): string | null {
  try {
    return localStorage.getItem(chave);
  } catch {
    return null;
  }
}

export function gravar(chave: string, valor: string) {
  try {
    localStorage.setItem(chave, valor);
  } catch {
    /* sem armazenamento: segue sem persistir */
  }
}

/** Esquece a sessão e (se informado) os rascunhos/tutorial deste aluno neste navegador. */
export function esquecerAluno(alunoId: number | null) {
  try {
    if (alunoId !== null) {
      for (const k of Object.keys(localStorage)) {
        if (k.startsWith(`rascunho:${alunoId}:`) || k === chaveTour(alunoId) || k === chaveIniciou(alunoId)) {
          localStorage.removeItem(k);
        }
      }
    }
    localStorage.removeItem(CHAVE_PROVA_CACHE);
  } catch {
    /* ok */
  }
  sessao.limpar("aluno");
}
