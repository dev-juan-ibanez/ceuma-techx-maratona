"use client";

import { Fragment, useCallback, useEffect, useRef, useState } from "react";

import { Alerta, Botao, Carregando, Entrada } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useEquipe } from "@/lib/equipe";
import { dataHora } from "@/lib/format";

interface RegistroLog {
  id: number;
  quando: string;
  nivel: string;
  origem: string;
  mensagem: string;
  excecao: string | null;
}

const NIVEIS: [string, string][] = [
  ["INFO", "Tudo (informações, avisos e erros)"],
  ["WARNING", "Avisos e erros"],
  ["ERROR", "Só erros"],
];
const COR: Record<string, string> = {
  INFO: "bg-slate-100 text-slate-700",
  WARNING: "bg-amber-100 text-amber-800",
  ERROR: "bg-red-100 text-red-800",
  CRITICAL: "bg-red-600 text-white",
};

export default function Logs() {
  const eu = useEquipe();
  const [nivel, setNivel] = useState("WARNING");
  const [busca, setBusca] = useState("");
  const [registros, setRegistros] = useState<RegistroLog[] | null>(null);
  const [proximo, setProximo] = useState<number | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [aberto, setAberto] = useState<number | null>(null);
  const [aoVivo, setAoVivo] = useState(true);
  const filtroAtual = useRef("");

  const caminho = `/admin/logs?nivel=${nivel}&busca=${encodeURIComponent(busca.trim())}`;
  const buscar = useCallback(
    async (antesDe?: number) => {
      try {
        const p = await api<{ registros: RegistroLog[]; proximo: number | null }>(
          "professor",
          `${caminho}${antesDe ? `&antes_de=${antesDe}` : ""}`,
        );
        if (filtroAtual.current !== caminho) return;
        setRegistros((r) => (antesDe && r ? [...r, ...p.registros] : p.registros));
        setProximo(p.proximo);
        setErro(null);
      } catch (err) {
        setErro(err instanceof ApiError ? err.message : "Erro ao carregar os logs");
      }
    },
    [caminho],
  );

  useEffect(() => {
    if (eu.papel !== "admin") return;
    filtroAtual.current = caminho;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- filtro novo: recomeça a lista
    setRegistros(null);
    void buscar();
  }, [caminho, buscar, eu.papel]);

  // "Ao vivo": atualiza a primeira página a cada 10 s (só enquanto não carregou páginas antigas).
  useEffect(() => {
    if (!aoVivo || eu.papel !== "admin") return;
    const t = setInterval(() => {
      if ((registros?.length ?? 0) <= 200) void buscar();
    }, 10_000);
    return () => clearInterval(t);
  }, [aoVivo, buscar, registros?.length, eu.papel]);

  if (eu.papel !== "admin") return <Alerta>Apenas administradores podem ver os logs do sistema.</Alerta>;

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold">Logs do sistema</h1>
        <p className="text-sm text-slate-600">
          O que o servidor registrou: avisos, erros (com o detalhe técnico) e eventos de funcionamento, como o envio
          final automático e a limpeza de envios travados. Ficam os últimos 2.000 registros; ao reiniciar o servidor,
          a lista recomeça (o histórico completo continua em <code>docker compose logs api</code>).
        </p>
      </div>
      <div className="grid gap-3 rounded-lg border border-slate-200 bg-white p-4 sm:grid-cols-[auto_1fr_auto] sm:items-end">
        <label className="block">
          <span className="mb-1 block text-sm font-medium text-slate-700">Nível</span>
          <select
            aria-label="Nível"
            value={nivel}
            onChange={(e) => setNivel(e.target.value)}
            className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
          >
            {NIVEIS.map(([v, r]) => (
              <option key={v} value={v}>
                {r}
              </option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className="mb-1 block text-sm font-medium text-slate-700">Buscar</span>
          <Entrada aria-label="Buscar nos logs" placeholder="Texto da mensagem ou origem" value={busca} onChange={(e) => setBusca(e.target.value)} />
        </label>
        <label className="flex items-center gap-2 pb-2 text-sm">
          <input type="checkbox" checked={aoVivo} onChange={(e) => setAoVivo(e.target.checked)} />
          Atualizar sozinho (10 s)
        </label>
      </div>
      {erro && <Alerta>{erro}</Alerta>}
      {!registros ? (
        <Carregando />
      ) : registros.length === 0 ? (
        <p className="rounded-lg bg-white p-6 text-center text-slate-500">Nenhum registro com esses filtros. Bom sinal!</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="bg-slate-50 text-left text-xs font-semibold tracking-wide text-slate-500 uppercase">
              <tr>
                <th className="px-3 py-2">Quando</th>
                <th className="px-3 py-2">Nível</th>
                <th className="px-3 py-2">Origem</th>
                <th className="px-3 py-2">Mensagem</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {registros.map((r) => (
                <Fragment key={r.id}>
                  <tr className={r.nivel === "ERROR" || r.nivel === "CRITICAL" ? "bg-red-50/50" : ""}>
                    <td className="px-3 py-2 align-top whitespace-nowrap text-slate-600">{dataHora(r.quando)}</td>
                    <td className="px-3 py-2 align-top">
                      <span className={`rounded px-1.5 py-0.5 text-[11px] font-bold ${COR[r.nivel] ?? COR.INFO}`}>{r.nivel}</span>
                    </td>
                    <td className="px-3 py-2 align-top font-mono text-xs text-slate-500">{r.origem}</td>
                    <td className="px-3 py-2 align-top">
                      <span className="break-words">{r.mensagem}</span>
                      {r.excecao && (
                        <button
                          type="button"
                          className="ml-2 text-xs text-sky-700 hover:underline"
                          aria-expanded={aberto === r.id}
                          onClick={() => setAberto(aberto === r.id ? null : r.id)}
                        >
                          {aberto === r.id ? "ocultar detalhe" : "ver detalhe técnico"}
                        </button>
                      )}
                    </td>
                  </tr>
                  {aberto === r.id && r.excecao && (
                    <tr>
                      <td colSpan={4} className="bg-slate-950 p-3">
                        <pre className="max-h-80 overflow-auto font-mono text-xs whitespace-pre-wrap text-red-200">{r.excecao}</pre>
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
          <Botao variante="secundario" onClick={() => void buscar(proximo)}>
            Carregar mais antigos
          </Botao>
        </div>
      )}
    </div>
  );
}
