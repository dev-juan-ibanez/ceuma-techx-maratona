/**
 * "Executar" sem internet: roda o Python do aluno no próprio navegador (Pyodide, num Web Worker).
 *
 * Custo só quando necessário:
 *  - online, nada disto é usado (o Executar vai para o servidor);
 *  - os arquivos (~5,7 MB comprimidos) são baixados UMA vez, em segundo plano e com prioridade
 *    baixa, para estarem no cache se a internet cair (sem internet não daria para baixá-los);
 *  - o motor (WebAssembly) só é carregado na memória quando o aluno, offline, clica em Executar.
 */
import type { Status } from "./types";
import { VERSAO_PYODIDE, VERSAO_WORKER_PYTHON } from "./versoesMotores";

const BASE = `/pyodide/${VERSAO_PYODIDE}`;
const ARQUIVOS = ["pyodide.js", "pyodide.asm.js", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"];
const URL_WORKER = `/python-local-worker.js?v=${VERSAO_WORKER_PYTHON}`;
const CHAVE_BAIXADO = `pyodide-baixado:${VERSAO_PYODIDE}:${VERSAO_WORKER_PYTHON}`;
const LIMITE_SAIDA = 256 * 1024;

export type StatusLocal = "ok" | "re" | "ce" | "tle" | "ole" | "mle";
export interface ResultadoLocal {
  status: StatusLocal;
  stdout: string;
  stderr: string;
  tempo_ms: number;
}

let worker: Worker | null = null;
let pronto: Promise<void> | null = null;

/** Baixa os arquivos para o cache do navegador (uma vez). Não executa nada. */
export async function preCarregarPythonLocal(): Promise<void> {
  try {
    if (localStorage.getItem(CHAVE_BAIXADO)) return;
  } catch {
    /* segue */
  }
  try {
    // O worker também: sem ele em cache, nada roda offline.
    for (const url of [URL_WORKER, ...ARQUIVOS.map((a) => `${BASE}/${a}`)]) {
      const r = await fetch(url, { priority: "low" } as RequestInit);
      if (!r.ok) return;
      await r.arrayBuffer(); // garante o download completo para o cache
    }
    localStorage.setItem(CHAVE_BAIXADO, "1");
  } catch {
    /* sem rede/espaço: tenta de novo em outra prova */
  }
}

function iniciar(): Promise<void> {
  if (worker && pronto) return pronto;
  worker = new Worker(URL_WORKER);
  const w = worker;
  pronto = new Promise<void>((resolve, reject) => {
    const limite = setTimeout(() => reject(new Error("O Python local demorou demais para iniciar")), 60_000);
    w.onmessage = ({ data }) => {
      clearTimeout(limite);
      if (data.tipo === "pronto") resolve();
      else reject(new Error(data.mensagem ?? "Falha ao iniciar o Python local"));
    };
    w.onerror = () => {
      clearTimeout(limite);
      reject(new Error("Python local indisponível neste computador (os arquivos não foram baixados antes da queda)"));
    };
  });
  w.postMessage({ tipo: "iniciar", versao: VERSAO_PYODIDE });
  pronto.catch(() => descartar());
  return pronto;
}

function descartar() {
  worker?.terminate();
  worker = null;
  pronto = null;
}

/** Executa o código para cada entrada. Estourou o tempo => TLE e o worker é recriado. */
export async function executarLocal(codigo: string, entradas: string[], limiteTempoMs: number): Promise<ResultadoLocal[]> {
  await iniciar();
  const w = worker!;
  // WebAssembly é mais lento que o servidor: folga generosa, só para conter loops infinitos.
  const limitePorCaso = Math.max(3000, limiteTempoMs * 5);
  return new Promise((resolve) => {
    const resultados: ResultadoLocal[] = [];
    let timer = setTimeout(estourou, limitePorCaso);
    function estourou() {
      descartar(); // única forma de parar um loop infinito
      while (resultados.length < entradas.length) resultados.push({ status: "tle", stdout: "", stderr: "", tempo_ms: limitePorCaso });
      resolve(resultados);
    }
    w.onmessage = ({ data }) => {
      if (data.tipo === "caso") {
        resultados.push({ status: data.status, stdout: data.stdout, stderr: data.stderr, tempo_ms: data.tempo_ms });
        clearTimeout(timer);
        timer = setTimeout(estourou, limitePorCaso);
      } else if (data.tipo === "fim") {
        clearTimeout(timer);
        resolve(resultados);
      } else if (data.tipo === "erro") {
        clearTimeout(timer);
        descartar();
        while (resultados.length < entradas.length) resultados.push({ status: "re", stdout: "", stderr: data.mensagem, tempo_ms: 0 });
        resolve(resultados);
      }
    };
    w.postMessage({ tipo: "executar", codigo, entradas, limiteSaida: LIMITE_SAIDA });
  });
}

// ------------------------------------------------------------------ comparação (igual ao juiz do servidor)
function normalizar(t: string): string {
  const linhas = t.replace(/\r\n/g, "\n").replace(/\r/g, "\n").split("\n").map((l) => l.replace(/\s+$/, ""));
  while (linhas.length && linhas[linhas.length - 1] === "") linhas.pop();
  return linhas.join("\n");
}

export function veredito(r: ResultadoLocal, esperada: string | null): Status | null {
  if (r.status === "tle") return "time_limit_exceeded";
  if (r.status === "ole") return "output_limit_exceeded";
  if (r.status === "mle") return "memory_limit_exceeded";
  if (r.status === "ce") return "compilation_error";
  if (r.status === "re") return "runtime_error";
  if (esperada === null) return null;
  // Maiúsculas e minúsculas não importam (como no juiz do servidor).
  if (normalizar(r.stdout).toLowerCase() === normalizar(esperada).toLowerCase()) return "accepted";
  const tokens = (s: string) => s.toLowerCase().split(/\s+/).filter(Boolean).join(" ");
  return tokens(r.stdout) === tokens(esperada) ? "presentation_error" : "wrong_answer";
}
