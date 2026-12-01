/** Cliente HTTP. Todas as chamadas passam por /api (rewrite do Next para o FastAPI). */

export type Perfil = "aluno" | "professor";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

// localStorage nos dois perfis: a sessão sobrevive a fechar a aba, recarregar ou ir para a home
// (o aluno que sai sem querer volta sem novo cadastro). Em computador compartilhado, a home mostra
// "Continuar como FULANO" com a opção "Não sou eu", e "Sair da sala" apaga tudo.
const CHAVES: Record<Perfil, string> = { aluno: "maratona.aluno", professor: "maratona.professor" };
const armazenamento = (): Storage | null => {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage;
  } catch {
    return null;
  }
};

export const sessao = {
  get(p: Perfil): string | null {
    try {
      return armazenamento()?.getItem(CHAVES[p]) ?? null;
    } catch {
      return null;
    }
  },
  set(p: Perfil, token: string) {
    try {
      armazenamento()?.setItem(CHAVES[p], token);
    } catch {
      /* armazenamento bloqueado */
    }
  },
  limpar(p: Perfil) {
    try {
      armazenamento()?.removeItem(CHAVES[p]);
    } catch {
      /* armazenamento bloqueado */
    }
  },
};

function mensagemDeErro(dados: unknown, status: number): string {
  if (dados && typeof dados === "object" && "detail" in dados) {
    const d = (dados as { detail: unknown }).detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d)) {
      // Erro de validação do Pydantic: [{loc, msg}, ...]
      return d
        .map((e: { loc?: unknown[]; msg?: string }) => {
          const campo = Array.isArray(e.loc) ? e.loc.filter((x) => x !== "body").join(".") : "";
          const msg = (e.msg ?? "").replace(/^Value error, /, "");
          return campo && !msg.endsWith(")") ? `${campo}: ${msg}` : msg;
        })
        .join("; ");
    }
  }
  if (status === 502 || status === 504) return "Servidor indisponível. Tente novamente.";
  return `Erro ${status}`;
}

type Opcoes = { method?: string; body?: unknown; keepalive?: boolean };

export async function api<T>(perfil: Perfil | null, caminho: string, opcoes: Opcoes = {}): Promise<T> {
  const headers: Record<string, string> = {};
  if (opcoes.body !== undefined) headers["Content-Type"] = "application/json";
  const token = perfil ? sessao.get(perfil) : null;
  if (token) headers.Authorization = `Bearer ${token}`;

  let resp: Response;
  try {
    resp = await fetch(`/api${caminho}`, {
      method: opcoes.method ?? (opcoes.body !== undefined ? "POST" : "GET"),
      headers,
      body: opcoes.body !== undefined ? JSON.stringify(opcoes.body) : undefined,
      cache: "no-store",
      keepalive: opcoes.keepalive, // a requisição sobrevive ao fechamento da página
    });
  } catch {
    throw new ApiError(0, "Sem conexão com o servidor");
  }
  if (resp.status === 204) return undefined as T;
  const dados = await resp.json().catch(() => null);
  if (!resp.ok) throw new ApiError(resp.status, mensagemDeErro(dados, resp.status));
  return dados as T;
}

/** Baixa um arquivo autenticado (CSV/PDF) sem expor o token na URL. */
export async function baixarArquivo(caminho: string, nomeArquivo: string): Promise<void> {
  const token = sessao.get("professor");
  const resp = await fetch(`/api${caminho}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    cache: "no-store",
  });
  if (!resp.ok) throw new ApiError(resp.status, mensagemDeErro(await resp.json().catch(() => null), resp.status));
  const url = URL.createObjectURL(await resp.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = nomeArquivo;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
