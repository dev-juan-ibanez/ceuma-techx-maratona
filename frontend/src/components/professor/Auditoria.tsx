"use client";

import { Fragment, useCallback, useEffect, useRef, useState } from "react";

import { Alerta, Botao, Carregando, Selo } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { PAPEL, type Papel } from "@/lib/equipe";
import { dataHora } from "@/lib/format";

export interface RegistroAuditoria {
  id: number;
  criado_em: string;
  usuario_id: number | null;
  usuario_nome: string;
  papel: Papel | null;
  acao: string;
  descricao: string;
  sala_id: number | null;
  sala_nome: string | null;
  alvo_tipo: string | null;
  alvo_id: number | null;
  detalhes: Record<string, unknown> | null;
  ip: string | null;
}

interface Pagina {
  registros: RegistroAuditoria[];
  proximo: number | null;
}

/** Grupos de ação usados no filtro (o backend aceita o grupo, ex. "aluno", ou a ação exata). */
export const GRUPOS_ACAO: [string, string][] = [
  ["", "Todas as ações"],
  ["sala", "Salas"],
  ["questao", "Questões"],
  ["aluno", "Atendimento de alunos"],
  ["relatorio", "Relatórios baixados"],
  ["pendrive", "Pendrive"],
  ["usuario", "Usuários"],
  ["login", "Logins"],
  ["senha", "Troca de senha"],
  ["auditoria", "Exportação da auditoria"],
];

// Ações que merecem destaque visual (sensíveis ou suspeitas).
const DESTAQUE: Record<string, string> = {
  "login.falha": "bg-red-50",
  "aluno.bloquear": "bg-amber-50",
  "sala.excluir": "bg-red-50",
  "questao.excluir": "bg-red-50",
  "usuario.redefinir_senha": "bg-amber-50",
  "pendrive.rejeitado": "bg-red-50",
};

const CAMPOS: Record<string, string> = {
  nome: "Nome",
  inicio_em: "Início",
  duracao_minutos: "Duração (min)",
  ativa: "Ativa",
  rascunho: "Rascunho",
  max_tentativas: "Máx. de envios",
  max_infracoes: "Máx. de infrações",
  exigir_liberacao_professor: "Liberação pelo professor",
  cursos: "Cursos",
  papel: "Papel",
};

function valor(v: unknown): string {
  if (v === null || v === undefined) return "—";
  if (typeof v === "boolean") return v ? "sim" : "não";
  if (Array.isArray(v)) return v.join(", ") || "—";
  if (typeof v === "string" && /^\d{4}-\d{2}-\d{2}T/.test(v)) return dataHora(v);
  return String(v);
}

/** Mostra "campo: antes → depois" quando os detalhes são uma lista de mudanças; senão, o JSON. */
function Detalhes({ d }: { d: Record<string, unknown> }) {
  const mudancas = Object.entries(d).filter(
    ([, v]) => v && typeof v === "object" && !Array.isArray(v) && "de" in v && "para" in v,
  ) as [string, { de: unknown; para: unknown }][];
  if (mudancas.length && mudancas.length === Object.keys(d).length) {
    return (
      <ul className="space-y-0.5">
        {mudancas.map(([campo, m]) => (
          <li key={campo}>
            <span className="font-medium">{CAMPOS[campo] ?? campo}:</span> {valor(m.de)} → <b>{valor(m.para)}</b>
          </li>
        ))}
      </ul>
    );
  }
  return <pre className="font-mono whitespace-pre-wrap">{JSON.stringify(d, null, 2)}</pre>;
}

const th = "px-3 py-2 text-left text-xs font-semibold tracking-wide text-slate-500 uppercase";
const td = "px-3 py-2 text-sm align-top";

/**
 * Lista paginada do registro de auditoria (mais recentes primeiro).
 * `caminho` é a rota base com os filtros já aplicados (ex.: "/admin/auditoria?acao=aluno").
 */
export function ListaAuditoria({ caminho, mostrarSala = false }: { caminho: string; mostrarSala?: boolean }) {
  const [registros, setRegistros] = useState<RegistroAuditoria[] | null>(null);
  const [proximo, setProximo] = useState<number | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [carregando, setCarregando] = useState(false);
  const [aberto, setAberto] = useState<number | null>(null);
  const atual = useRef(caminho);

  const buscar = useCallback(
    async (antesDe?: number) => {
      const sep = caminho.includes("?") ? "&" : "?";
      setCarregando(true);
      try {
        const p = await api<Pagina>("professor", `${caminho}${antesDe ? `${sep}antes_de=${antesDe}` : ""}`);
        if (atual.current !== caminho) return; // filtro mudou enquanto carregava
        setRegistros((r) => (antesDe && r ? [...r, ...p.registros] : p.registros));
        setProximo(p.proximo);
        setErro(null);
      } catch (err) {
        setErro(err instanceof ApiError ? err.message : "Erro ao carregar o histórico");
      } finally {
        setCarregando(false);
      }
    },
    [caminho],
  );

  useEffect(() => {
    atual.current = caminho;
    // Filtro novo: não deixa na tela os registros do filtro anterior enquanto carrega.
    // eslint-disable-next-line react-hooks/set-state-in-effect -- busca inicial ao trocar o filtro
    setRegistros(null);
    setProximo(null);
    void buscar();
  }, [caminho, buscar]);

  if (erro && !registros) return <Alerta>{erro}</Alerta>;
  if (!registros) return <Carregando />;

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-3">
        <p className="text-sm text-slate-500">
          {registros.length ? `${registros.length}${proximo ? "+" : ""} registro(s), mais recentes primeiro.` : ""}
        </p>
        <Botao variante="secundario" onClick={() => void buscar()} carregando={carregando && !proximo}>
          Atualizar
        </Botao>
      </div>
      {erro && <Alerta>{erro}</Alerta>}
      {registros.length === 0 ? (
        <p className="rounded-lg bg-white p-6 text-center text-slate-500">Nenhum registro ainda.</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="min-w-full divide-y divide-slate-200">
            <thead className="bg-slate-50">
              <tr>
                <th className={th}>Quando</th>
                <th className={th}>Quem</th>
                <th className={th}>O que fez</th>
                {mostrarSala && <th className={th}>Sala</th>}
                <th className={th}>IP</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {registros.map((r) => (
                <Fragment key={r.id}>
                  <tr className={DESTAQUE[r.acao] ?? ""}>
                    <td className={`${td} whitespace-nowrap text-slate-600`}>{dataHora(r.criado_em)}</td>
                    <td className={td}>
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-medium">{r.usuario_nome}</span>
                        {r.papel && <Selo className={PAPEL[r.papel]?.cor ?? "bg-slate-200"}>{PAPEL[r.papel]?.rotulo ?? r.papel}</Selo>}
                      </div>
                    </td>
                    <td className={td}>
                      <span>{r.descricao}</span>
                      {r.detalhes && (
                        <button
                          type="button"
                          onClick={() => setAberto(aberto === r.id ? null : r.id)}
                          className="ml-2 text-xs text-sky-700 hover:underline"
                          aria-expanded={aberto === r.id}
                        >
                          {aberto === r.id ? "ocultar detalhes" : "detalhes"}
                        </button>
                      )}
                      <div className="font-mono text-[11px] text-slate-400">{r.acao}</div>
                    </td>
                    {mostrarSala && <td className={`${td} text-slate-600`}>{r.sala_nome ?? "—"}</td>}
                    <td className={`${td} font-mono text-xs whitespace-nowrap text-slate-500`}>{r.ip ?? "—"}</td>
                  </tr>
                  {aberto === r.id && r.detalhes && (
                    <tr className="bg-slate-50">
                      <td colSpan={mostrarSala ? 5 : 4} className="px-6 py-2 text-xs text-slate-700">
                        <Detalhes d={r.detalhes} />
                      </td>
                    </tr>
                  )}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {proximo && (
        <div className="text-center">
          <Botao variante="secundario" onClick={() => void buscar(proximo)} carregando={carregando}>
            Carregar mais antigos
          </Botao>
        </div>
      )}
    </div>
  );
}
