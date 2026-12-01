"use client";

import { plural } from "@/lib/format";

/**
 * Paginação de listas. Só aparece quando há MAIS de uma página (com poucos itens, nada é mostrado).
 * Mostra a primeira, a última e as vizinhas da atual, com "…" nos saltos.
 */
export default function Paginacao({
  pagina,
  total,
  porPagina,
  onPagina,
  rotulo = ["item", "itens"],
}: {
  pagina: number;
  total: number; // quantidade de itens (já filtrados)
  porPagina: number;
  onPagina: (p: number) => void;
  rotulo?: [string, string];
}) {
  const totalPaginas = Math.max(1, Math.ceil(total / porPagina));
  if (totalPaginas <= 1) return null;
  const atual = Math.min(Math.max(1, pagina), totalPaginas);
  const numeros = Array.from({ length: totalPaginas }, (_, i) => i + 1).filter(
    (n) => n === 1 || n === totalPaginas || Math.abs(n - atual) <= 2,
  );
  const botao = "rounded-md px-3 py-1.5 ring-1 ring-slate-300 hover:bg-white disabled:opacity-40";
  return (
    <nav aria-label="Páginas" className="flex flex-wrap items-center justify-center gap-2 text-sm">
      <button type="button" className={botao} disabled={atual === 1} onClick={() => onPagina(atual - 1)}>
        ← Anterior
      </button>
      {numeros.map((n, i) => (
        <span key={n} className="flex items-center gap-2">
          {i > 0 && n - numeros[i - 1] > 1 && <span className="text-slate-400">…</span>}
          <button
            type="button"
            aria-current={n === atual ? "page" : undefined}
            className={`min-w-9 rounded-md px-2 py-1.5 ${n === atual ? "bg-sky-700 font-semibold text-white" : "ring-1 ring-slate-300 hover:bg-white"}`}
            onClick={() => onPagina(n)}
          >
            {n}
          </button>
        </span>
      ))}
      <button type="button" className={botao} disabled={atual === totalPaginas} onClick={() => onPagina(atual + 1)}>
        Próxima →
      </button>
      <span className="ml-2 text-slate-500">{plural(total, rotulo[0], rotulo[1])}</span>
    </nav>
  );
}

/** Página válida (a lista pode ter encolhido) e o recorte dos itens dela. */
export function recortar<T>(itens: T[], pagina: number, porPagina: number): { atual: number; visiveis: T[] } {
  const totalPaginas = Math.max(1, Math.ceil(itens.length / porPagina));
  const atual = Math.min(Math.max(1, pagina), totalPaginas);
  return { atual, visiveis: itens.slice((atual - 1) * porPagina, atual * porPagina) };
}
