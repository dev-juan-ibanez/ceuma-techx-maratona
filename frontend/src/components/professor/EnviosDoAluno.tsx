"use client";

import { useState } from "react";

import { Modal } from "@/components/Modal";
import { Alerta, Carregando, SeloStatus } from "@/components/ui";
import { hms, plural } from "@/lib/format";
import type { Sala, SubmissaoProf } from "@/lib/types";
import { useDados } from "@/lib/useDados";

const ORIGEM: Record<
  SubmissaoProf["origem"],
  { rotulo: string; cor: string } | null
> = {
  online: null,
  offline: { rotulo: "sem internet", cor: "bg-amber-100 text-amber-800" },
  pendrive: { rotulo: "pendrive", cor: "bg-amber-100 text-amber-800" },
  automatico: { rotulo: "automático", cor: "bg-violet-100 text-violet-800" },
};

/**
 * Envios de UM aluno, organizados por questão (aberto ao clicar no placar).
 * À esquerda, as questões com a situação de cada uma; à direita, as tentativas da questão escolhida,
 * da primeira para a última, com o código e o erro.
 */
export default function EnviosDoAluno({
  sala,
  aluno,
  questaoInicial,
  onFechar,
}: {
  sala: Sala;
  aluno: { id: number; nome: string; ra: string };
  questaoInicial?: number; // questao_id
  onFechar: () => void;
}) {
  const { dados: envios, erro } = useDados<SubmissaoProf[]>(
    `/professor/salas/${sala.id}/submissoes?aluno_id=${aluno.id}`,
    10_000,
  );
  const [atual, setAtual] = useState<number>(
    questaoInicial ?? sala.questoes[0]?.questao_id ?? 0,
  );

  const porNumero = new Map<number, SubmissaoProf[]>();
  for (const e of envios ?? []) {
    const lista = porNumero.get(e.questao_numero) ?? [];
    lista.push(e);
    porNumero.set(e.questao_numero, lista);
  }
  for (const lista of porNumero.values())
    lista.sort((a, b) => a.tentativa - b.tentativa || a.id - b.id);
  const questaoAtual =
    sala.questoes.find((q) => q.questao_id === atual) ?? sala.questoes[0];
  const tentativas = questaoAtual
    ? (porNumero.get(questaoAtual.numero) ?? [])
    : [];
  const total = envios?.length ?? 0;
  const aquecimento = sala.primeira_aquecimento && sala.questoes.length > 1 ? 1 : null; // não vale nota
  const valem = sala.questoes.filter((q) => q.numero !== aquecimento);
  const aceitas = valem.filter((q) => porNumero.get(q.numero)?.some((e) => e.status === "accepted")).length;

  return (
    <Modal
      titulo={`Envios de ${aluno.nome}`}
      onFechar={onFechar}
      largura="max-w-6xl"
    >
      <p className="-mt-2 mb-4 text-sm text-slate-500">
        RA <span className="font-mono">{aluno.ra}</span> ·{" "}
        {plural(total, "envio", "envios")} ·{" "}
        {plural(aceitas, "questão resolvida", "questões resolvidas")} de{" "}
        {valem.length}
      </p>
      {erro && <Alerta>{erro}</Alerta>}
      {!envios ? (
        <Carregando />
      ) : (
        <div className="grid gap-4 md:grid-cols-[230px_1fr]">
          <nav aria-label="Questões do aluno" className="space-y-1">
            {sala.questoes.map((q) => {
              const lista = porNumero.get(q.numero) ?? [];
              const ok = lista.some((e) => e.status === "accepted");
              const ativo = q.questao_id === questaoAtual?.questao_id;
              return (
                <button
                  key={q.questao_id}
                  type="button"
                  onClick={() => setAtual(q.questao_id)}
                  aria-current={ativo}
                  className={`flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm ${
                    ativo
                      ? "bg-sky-50 ring-1 ring-sky-300"
                      : "hover:bg-slate-50"
                  }`}
                >
                  <span className="w-5 font-black text-sky-700">
                    {q.numero}
                  </span>
                  <span className="min-w-0 flex-1 truncate">
                    {q.titulo}
                    {q.numero === aquecimento && <span className="ml-1 text-[10px] text-amber-700">(aquec.)</span>}
                  </span>
                  {ok ? (
                    <span className="rounded bg-emerald-500 px-1.5 text-xs font-bold text-white">
                      ✓
                    </span>
                  ) : lista.length ? (
                    <span className="rounded bg-red-100 px-1.5 text-xs font-bold text-red-700">
                      -{lista.length}
                    </span>
                  ) : (
                    <span className="text-xs text-slate-300">·</span>
                  )}
                </button>
              );
            })}
          </nav>

          <section aria-label="Tentativas" className="min-w-0 space-y-3">
            <h3 className="font-semibold">
              {questaoAtual?.numero}. {questaoAtual?.titulo}
            </h3>
            {tentativas.length === 0 ? (
              <p className="rounded-lg bg-slate-50 p-6 text-center text-sm text-slate-500">
                Nenhum envio nesta questão.
              </p>
            ) : (
              tentativas.map((e) => {
                const origem = ORIGEM[e.origem];
                return (
                  <article
                    key={e.id}
                    className="rounded-lg border border-slate-200"
                  >
                    <header className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-slate-100 bg-slate-50 px-3 py-2 text-sm">
                      <strong>{e.tentativa}ª tentativa</strong>
                      <SeloStatus status={e.status} />
                      {origem && (
                        <span
                          className={`rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase ${origem.cor}`}
                        >
                          {origem.rotulo}
                        </span>
                      )}
                      <span className="text-slate-600">
                        {e.casos_aprovados}/{e.casos_total} testes
                      </span>
                      <span
                        className="text-slate-600"
                        title="Tempo desde o início da prova"
                      >
                        aos {hms(e.segundos_desde_inicio)} de prova
                      </span>
                      {e.tempo_execucao_ms != null && (
                        <span className="text-slate-500">
                          {e.tempo_execucao_ms} ms
                        </span>
                      )}
                    </header>
                    <pre className="max-h-80 overflow-auto bg-slate-950 p-3 font-mono text-[13px] leading-relaxed text-slate-100">
                      {e.codigo.split("\n").map((linha, i) => (
                        <div key={i} className="flex">
                          <span className="mr-4 inline-block w-6 shrink-0 text-right text-slate-500 select-none">
                            {i + 1}
                          </span>
                          <span className="whitespace-pre">{linha || " "}</span>
                        </div>
                      ))}
                    </pre>
                    {e.stderr && (
                      <pre className="max-h-40 overflow-auto border-t border-slate-200 bg-red-50 p-3 font-mono text-xs whitespace-pre-wrap text-red-800">
                        {e.stderr}
                      </pre>
                    )}
                  </article>
                );
              })
            )}
          </section>
        </div>
      )}
    </Modal>
  );
}
