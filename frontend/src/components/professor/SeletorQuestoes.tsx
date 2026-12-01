"use client";

import { useState } from "react";

import { Alerta, Carregando, Entrada } from "@/components/ui";
import { NIVEIS, NIVEL } from "@/lib/format";
import type { Nivel, QuestaoResumo } from "@/lib/types";
import { useDados } from "@/lib/useDados";

/**
 * Escolha das questões da prova (na ordem) ao criar uma sala.
 * À esquerda, as escolhidas (subir, descer, tirar); à direita, o banco de questões publicadas.
 */
export default function SeletorQuestoes({
  valor,
  onChange,
  aquecimento,
}: {
  valor: number[];
  onChange: (ids: number[]) => void;
  /** A 1ª questão é de aquecimento (só para mostrar o aviso). */
  aquecimento: boolean;
}) {
  const { dados: banco, erro } = useDados<QuestaoResumo[]>("/professor/questoes");
  const [busca, setBusca] = useState("");
  const [nivel, setNivel] = useState<Nivel | "">("");
  if (!banco) return erro ? <Alerta>{erro}</Alerta> : <Carregando />;

  const porId = new Map(banco.map((q) => [q.id, q]));
  const publicadas = banco.filter((q) => !q.rascunho);
  const termo = busca.trim().toLowerCase();
  const disponiveis = publicadas.filter(
    (q) =>
      !valor.includes(q.id) &&
      (!nivel || q.nivel === nivel) &&
      (!termo || q.titulo.toLowerCase().includes(termo) || (q.temas ?? []).some((t) => t.includes(termo))),
  );
  const rascunhos = banco.length - publicadas.length;

  const mover = (i: number, d: -1 | 1) => {
    const novo = [...valor];
    [novo[i], novo[i + d]] = [novo[i + d], novo[i]];
    onChange(novo);
  };

  return (
    <fieldset className="space-y-2">
      <legend className="text-sm font-medium text-slate-700">Questões da prova</legend>
      <p className="text-xs text-slate-500">
        Escolha no banco à direita; a ordem da esquerda é a da prova.
        {aquecimento && " A 1ª é a de aquecimento: não vale nota."}
      </p>
      <div className="grid gap-4 md:grid-cols-2">
        <div className="rounded-lg border border-slate-200 p-3">
          <h3 className="mb-2 text-sm font-semibold">Na prova ({valor.length})</h3>
          {valor.length === 0 ? (
            <p className="rounded bg-slate-50 p-4 text-center text-sm text-slate-500">Nenhuma questão escolhida ainda.</p>
          ) : (
            <ol className="space-y-1.5">
              {valor.map((id, i) => (
                <li key={id} className="flex items-center gap-2 rounded-md border border-slate-200 bg-white px-2 py-1.5 text-sm">
                  <span className="w-6 font-black text-sky-700">{i + 1}</span>
                  <span className="min-w-0 flex-1 truncate">
                    {porId.get(id)?.titulo ?? `#${id}`}
                    {aquecimento && i === 0 && valor.length > 1 && (
                      <span className="ml-1 text-[10px] text-amber-700">(aquecimento)</span>
                    )}
                  </span>
                  <button type="button" className="px-1 text-slate-400 hover:text-slate-800 disabled:opacity-30" disabled={i === 0} onClick={() => mover(i, -1)} aria-label={`Subir ${porId.get(id)?.titulo}`}>
                    ↑
                  </button>
                  <button type="button" className="px-1 text-slate-400 hover:text-slate-800 disabled:opacity-30" disabled={i === valor.length - 1} onClick={() => mover(i, 1)} aria-label={`Descer ${porId.get(id)?.titulo}`}>
                    ↓
                  </button>
                  <button type="button" className="px-1 text-red-500 hover:text-red-700" onClick={() => onChange(valor.filter((x) => x !== id))} aria-label={`Tirar ${porId.get(id)?.titulo}`}>
                    ✕
                  </button>
                </li>
              ))}
            </ol>
          )}
        </div>
        <div className="rounded-lg border border-slate-200 p-3">
          <h3 className="mb-2 text-sm font-semibold">Banco de questões</h3>
          <div className="flex gap-2">
            <Entrada placeholder="Buscar por título ou tema" value={busca} onChange={(e) => setBusca(e.target.value)} aria-label="Buscar questão" />
            <select
              aria-label="Filtrar por nível"
              value={nivel}
              onChange={(e) => setNivel(e.target.value as Nivel | "")}
              className="rounded-md border border-slate-300 bg-white px-2 py-2 text-sm"
            >
              <option value="">Todos os níveis</option>
              {NIVEIS.map((n) => (
                <option key={n} value={n}>
                  {NIVEL[n].rotulo}
                </option>
              ))}
            </select>
          </div>
          <ul className="mt-2 max-h-72 space-y-1 overflow-y-auto">
            {disponiveis.map((q) => (
              <li key={q.id} className="flex items-center gap-2 rounded-md px-2 py-1.5 text-sm hover:bg-slate-50">
                <span className="min-w-0 flex-1 truncate" title={`${q.titulo} · ${q.professor_nome}${q.temas?.length ? ` · ${q.temas.join(", ")}` : ""}`}>
                  {q.titulo}
                  <span className={`ml-2 rounded px-1.5 py-0.5 text-[10px] font-semibold ${NIVEL[q.nivel ?? "facil"].cor}`}>
                    {NIVEL[q.nivel ?? "facil"].rotulo}
                  </span>
                  {(q.temas ?? []).slice(0, 2).map((t) => (
                    <span key={t} className="ml-1 text-[11px] text-slate-400">
                      #{t}
                    </span>
                  ))}
                </span>
                <button type="button" className="rounded px-2 py-0.5 text-xs font-semibold text-sky-700 hover:bg-sky-50" onClick={() => onChange([...valor, q.id])}>
                  + Adicionar
                </button>
              </li>
            ))}
            {disponiveis.length === 0 && <li className="p-3 text-center text-xs text-slate-500">Nenhuma questão disponível.</li>}
          </ul>
          {rascunhos > 0 && (
            <p className="mt-2 text-xs text-slate-500">
              {rascunhos} questão(ões) em rascunho não aparecem aqui: publique-as no banco de questões.
            </p>
          )}
        </div>
      </div>
    </fieldset>
  );
}
