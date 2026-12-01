import Markdown from "@/components/Markdown";
import type { QuestaoProva } from "@/lib/types";

export default function Problema({ q }: { q: QuestaoProva }) {
  return (
    <article className="space-y-5">
      <header className="border-b border-slate-200 pb-4">
        <p className="text-xs font-semibold tracking-wider text-sky-700 uppercase">
          Questão {q.numero}
          {q.aquecimento && (
            <span className="ml-2 rounded bg-amber-100 px-1.5 py-0.5 tracking-normal text-amber-800 normal-case">
              aquecimento · não vale nota
            </span>
          )}
        </p>
        <h2 className="mt-1 text-2xl font-bold text-slate-900">{q.titulo}</h2>
        <p className="mt-2 text-xs text-slate-500">
          Limite de tempo: {(q.limite_tempo_ms / 1000).toLocaleString("pt-BR")} s · Memória: {q.limite_memoria_mb} MB · Python
          3.11
        </p>
      </header>

      <Markdown>{q.descricao}</Markdown>

      {q.formato_entrada && (
        <section>
          <h3 className="mb-1 text-base font-bold text-slate-800">Entrada</h3>
          <Markdown>{q.formato_entrada}</Markdown>
        </section>
      )}
      {q.formato_saida && (
        <section>
          <h3 className="mb-1 text-base font-bold text-slate-800">Saída</h3>
          <Markdown>{q.formato_saida}</Markdown>
        </section>
      )}

      {q.exemplos.length > 0 && (
        <section data-tour="exemplos">
          <h3 className="mb-2 text-base font-bold text-slate-800">Exemplos</h3>
          <div className="overflow-hidden rounded-md border border-slate-200">
            <div className="grid grid-cols-2 bg-slate-100 text-xs font-semibold text-slate-600 uppercase">
              <div className="border-r border-slate-200 px-3 py-2">Exemplo de entrada</div>
              <div className="px-3 py-2">Exemplo de saída</div>
            </div>
            {q.exemplos.map((ex, i) => (
              <div key={i} className="grid grid-cols-2 border-t border-slate-200">
                <pre className="overflow-x-auto border-r border-slate-200 px-3 py-2 font-mono text-sm whitespace-pre">
                  {ex.entrada}
                </pre>
                <pre className="overflow-x-auto px-3 py-2 font-mono text-sm whitespace-pre">{ex.saida}</pre>
              </div>
            ))}
          </div>
        </section>
      )}
    </article>
  );
}
