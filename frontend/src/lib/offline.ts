/**
 * Modo offline ("urna eletrônica" do aluno). Quando a internet cai, os envios e infrações viram
 * EVENTOS guardados neste navegador, encadeados por hash e assinados com a chave do aluno.
 * Quando a conexão volta, são sincronizados; se não voltar, viram um arquivo para o pendrive.
 * O formato é verificado pelo backend em app/core/offline.py (tem que ser idêntico).
 *
 * Usa @noble/hashes (e não crypto.subtle) porque o laboratório pode acessar por http://IP,
 * onde o navegador desativa o crypto.subtle.
 */
import { hmac } from "@noble/hashes/hmac";
import { sha256 } from "@noble/hashes/sha2";
import { bytesToHex, utf8ToBytes } from "@noble/hashes/utils";

export interface Ancora {
  em: string;
  assinatura: string;
}

export interface EventoOffline {
  seq: number;
  id: string;
  tipo: "envio" | "infracao";
  criado_em: string;
  ancora: Ancora;
  hash_anterior: string;
  hash: string;
  questao_id?: number;
  codigo?: string;
  infracao?: string;
  detalhes?: string;
}

interface Fila {
  sala_id: number;
  aluno_id: number;
  ra: string;
  eventos: EventoOffline[];
}

const HASH_INICIAL = "0".repeat(64);
const chaveFila = (alunoId: number) => `offline:${alunoId}`;
const chaveAncora = (alunoId: number) => `ancora:${alunoId}`;
const chaveSegredo = (alunoId: number) => `chave-offline:${alunoId}`;

/** JSON canônico: chaves ordenadas, sem espaços (igual ao json.dumps(sort_keys=True) do Python). */
export function canonico(valor: unknown): string {
  if (Array.isArray(valor)) return `[${valor.map(canonico).join(",")}]`;
  if (valor && typeof valor === "object") {
    const obj = valor as Record<string, unknown>;
    return `{${Object.keys(obj)
      .filter((k) => obj[k] !== undefined)
      .sort()
      .map((k) => `${JSON.stringify(k)}:${canonico(obj[k])}`)
      .join(",")}}`;
  }
  return JSON.stringify(valor);
}

const sha256Hex = (texto: string) => bytesToHex(sha256(utf8ToBytes(texto)));
const hmacHex = (chave: string, texto: string) => bytesToHex(hmac(sha256, utf8ToBytes(chave), utf8ToBytes(texto)));

export function uuid(): string {
  // crypto.randomUUID só existe em contexto seguro; getRandomValues existe sempre.
  const b = crypto.getRandomValues(new Uint8Array(16));
  b[6] = (b[6] & 0x0f) | 0x40;
  b[8] = (b[8] & 0x3f) | 0x80;
  const h = bytesToHex(b);
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}

function lerJSON<T>(chave: string): T | null {
  try {
    const v = localStorage.getItem(chave);
    return v ? (JSON.parse(v) as T) : null;
  } catch {
    return null;
  }
}
function gravarJSON(chave: string, valor: unknown) {
  try {
    localStorage.setItem(chave, JSON.stringify(valor));
  } catch {
    /* armazenamento cheio/bloqueado */
  }
}

/** Guarda a chave do aluno e a âncora mais recente (chegam do servidor a cada 5 s). */
export function guardarCredenciaisOffline(alunoId: number, chave: string, ancora: Ancora) {
  try {
    localStorage.setItem(chaveSegredo(alunoId), chave);
  } catch {
    /* ok */
  }
  gravarJSON(chaveAncora(alunoId), ancora);
}
export function guardarAncora(alunoId: number, ancora: Ancora) {
  gravarJSON(chaveAncora(alunoId), ancora);
}

export function eventosPendentes(alunoId: number): EventoOffline[] {
  return lerJSON<Fila>(chaveFila(alunoId))?.eventos ?? [];
}

/** Registra um evento na fila local (encadeado ao anterior). */
export function registrarEvento(
  ctx: { alunoId: number; salaId: number; ra: string },
  dados: Pick<EventoOffline, "tipo" | "questao_id" | "codigo" | "infracao" | "detalhes">,
  criadoEm: string,
): EventoOffline | null {
  const ancora = lerJSON<Ancora>(chaveAncora(ctx.alunoId));
  if (!ancora) return null; // nunca falou com o servidor: não há como provar nada
  const fila = lerJSON<Fila>(chaveFila(ctx.alunoId)) ?? { sala_id: ctx.salaId, aluno_id: ctx.alunoId, ra: ctx.ra, eventos: [] };
  const anterior = fila.eventos.at(-1)?.hash ?? HASH_INICIAL;
  const semHash = { ...dados, seq: fila.eventos.length + 1, id: uuid(), criado_em: criadoEm, ancora, hash_anterior: anterior };
  const evento = { ...semHash, hash: sha256Hex(anterior + canonico(semHash)) } as EventoOffline;
  fila.eventos.push(evento);
  gravarJSON(chaveFila(ctx.alunoId), fila);
  return evento;
}

/** Pacote assinado (o mesmo usado na sincronização automática e no arquivo do pendrive). */
export function montarPacote(alunoId: number): Record<string, unknown> | null {
  const fila = lerJSON<Fila>(chaveFila(alunoId));
  const chave = (() => {
    try {
      return localStorage.getItem(chaveSegredo(alunoId));
    } catch {
      return null;
    }
  })();
  if (!fila || !fila.eventos.length || !chave) return null;
  const pacote: Record<string, unknown> = {
    versao: 1,
    sala_id: fila.sala_id,
    aluno_id: fila.aluno_id,
    ra: fila.ra,
    gerado_em: new Date().toISOString(),
    eventos: fila.eventos,
  };
  pacote.assinatura = hmacHex(chave, canonico(pacote));
  return pacote;
}

export function limparFila(alunoId: number, quantos: number) {
  // Remove só os eventos já processados; se algo entrou na fila durante o envio, ele fica.
  const fila = lerJSON<Fila>(chaveFila(alunoId));
  if (!fila) return;
  const restantes = fila.eventos.slice(quantos);
  if (!restantes.length) {
    try {
      localStorage.removeItem(chaveFila(alunoId));
    } catch {
      /* ok */
    }
    return;
  }
  // Reencadeia o que sobrou a partir do início (cada pacote é uma cadeia independente).
  let anterior = HASH_INICIAL;
  fila.eventos = restantes.map((ev, i) => {
    const semHash = { ...ev, seq: i + 1, hash_anterior: anterior } as Partial<EventoOffline>;
    delete semHash.hash;
    const hash = sha256Hex(anterior + canonico(semHash));
    anterior = hash;
    return { ...(semHash as EventoOffline), hash };
  });
  gravarJSON(chaveFila(alunoId), fila);
}

/** Baixa o arquivo para o professor levar no pendrive. */
export function baixarArquivoPendrive(alunoId: number, nomeArquivo: string): boolean {
  const pacote = montarPacote(alunoId);
  if (!pacote) return false;
  const url = URL.createObjectURL(new Blob([JSON.stringify(pacote, null, 1)], { type: "application/json" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = nomeArquivo;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  return true;
}

export function esquecerOffline(alunoId: number) {
  for (const k of [chaveFila(alunoId), chaveAncora(alunoId), chaveSegredo(alunoId)]) {
    try {
      localStorage.removeItem(k);
    } catch {
      /* ok */
    }
  }
}
