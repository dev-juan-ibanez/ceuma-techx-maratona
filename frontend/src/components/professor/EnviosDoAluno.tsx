"use client";

import { type FormEvent, useEffect, useState } from "react";

import { Modal } from "@/components/Modal";
import { Alerta, AreaTexto, Botao, Carregando, SeloStatus } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { dataHora, formatarNota, hms, plural } from "@/lib/format";
import type { AlunoPainel, Sala, SubmissaoProf } from "@/lib/types";
import { useDados } from "@/lib/useDados";

/**
 * Avaliação da equipe (professor ou monitor): nota de 0 a 10 e observação, dada depois de revisar
 * os envios. Fica no topo da janela de envios do aluno.
 */
function Avaliacao({ sala, alunoId, onSalvo }: { sala: Sala; alunoId: number; onSalvo?: () => void }) {
  const { dados: alunos, recarregar } = useDados<AlunoPainel[]>(`/professor/salas/${sala.id}/alunos`);
  const atual = alunos?.find((x) => x.id === alunoId);
  const [nota, setNota] = useState("");
  const [obs, setObs] = useState("");
  const [salvando, setSalvando] = useState(false);
  const [msg, setMsg] = useState<{ tipo: "erro" | "sucesso"; texto: string } | null>(null);

  // Preenche com o que já está salvo quando os dados chegam.
  const chave = atual ? `${atual.id}:${atual.nota_professor}:${atual.nota_professor_obs}` : "";
  useEffect(() => {
    if (!atual) return;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- carrega a avaliação salva
    setNota(atual.nota_professor != null ? String(atual.nota_professor).replace(".", ",") : "");
    setObs(atual.nota_professor_obs ?? "");
    // eslint-disable-next-line react-hooks/exhaustive-deps -- só quando a avaliação salva muda
  }, [chave]);

  async function salvar(e: FormEvent, apagar = false) {
    e.preventDefault();
    const valor = apagar || nota.trim() === "" ? null : Number(nota.replace(",", "."));
    if (valor !== null && (Number.isNaN(valor) || valor < 0 || valor > 10)) {
      setMsg({ tipo: "erro", texto: "A nota vai de 0 a 10 (ex.: 7,5)." });
      return;
    }
    setSalvando(true);
    setMsg(null);
    try {
      await api("professor", `/professor/salas/${sala.id}/alunos/${alunoId}/nota`, {
        method: "PUT",
        body: { nota: valor, observacao: apagar ? "" : obs },
      });
      setMsg({ tipo: "sucesso", texto: valor === null ? "Nota apagada." : "Nota salva." });
      await recarregar();
      onSalvo?.();
    } catch (err) {
      setMsg({ tipo: "erro", texto: err instanceof ApiError ? err.message : "Erro ao salvar a nota" });
    } finally {
      setSalvando(false);
    }
  }

  if (!atual) return null;
  return (
    <form
      onSubmit={(e) => void salvar(e)}
      className={`mb-4 rounded-lg p-4 ring-1 ${atual.zerado ? "bg-red-50 ring-red-200" : "bg-emerald-50/60 ring-emerald-200"}`}
      aria-label="Avaliação do professor"
    >
      <div className="flex flex-wrap items-end gap-3">
        <label className="block">
          <span className="mb-1 block text-xs font-semibold tracking-wide text-slate-600 uppercase">Nota do professor</span>
          <input
            inputMode="decimal"
            aria-label="Nota do professor"
            placeholder="0 a 10"
            value={nota}
            onChange={(e) => setNota(e.target.value.replace(/[^0-9.,]/g, "").slice(0, 5))}
            className="w-24 rounded-md border border-slate-300 bg-white px-3 py-2 text-lg font-bold"
          />
        </label>
        <label className="block min-w-64 flex-1">
          <span className="mb-1 block text-xs font-semibold tracking-wide text-slate-600 uppercase">Observação</span>
          <AreaTexto
            rows={1}
            maxLength={1000}
            value={obs}
            onChange={(e) => setObs(e.target.value)}
            placeholder="Ex.: lógica correta na 5, faltou só o formato da saída"
            aria-label="Observação da avaliação"
            className="font-sans!"
          />
        </label>
        <Botao type="submit" carregando={salvando}>
          Salvar nota
        </Botao>
        {atual.nota_professor != null && (
          <Botao type="button" variante="fantasma" disabled={salvando} onClick={(e) => void salvar(e, true)}>
            Apagar nota
          </Botao>
        )}
      </div>
      <p className="mt-2 text-xs text-slate-500">
        Nota automática (questões aceitas): <strong>{formatarNota(atual.nota)}</strong>. A nota do professor é a que vai
        para a exportação.
        {atual.nota_professor_por && (
          <>
            {" "}
            Última avaliação: {atual.nota_professor_por}
            {atual.nota_professor_em ? `, ${dataHora(atual.nota_professor_em)}` : ""}.
          </>
        )}
        {atual.zerado && <strong className="ml-1 text-red-700">Zerado por falta grave.</strong>}
      </p>
      {msg && (
        <div className="mt-2">
          <Alerta tipo={msg.tipo}>{msg.texto}</Alerta>
        </div>
      )}
    </form>
  );
}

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
 * Envios de UM aluno, organizados por questão (aberto ao clicar no aluno, no painel ou no placar),
 * com a avaliação da equipe no topo.
 * À esquerda, as questões com a situação de cada uma; à direita, as tentativas da questão escolhida,
 * da primeira para a última, com o código e o erro.
 */
export default function EnviosDoAluno({
  sala,
  aluno,
  questaoInicial,
  onAvaliado,
  onFechar,
}: {
  sala: Sala;
  aluno: { id: number; nome: string; ra: string };
  questaoInicial?: number; // questao_id
  /** Depois de salvar a nota (ex.: recarregar a tabela do painel). */
  onAvaliado?: () => void;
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
  const melhor = (lista: SubmissaoProf[]) => Math.max(0, ...lista.map((e) => (e.status === "accepted" ? 100 : (e.percentual ?? 0))));
  const aceitas = valem.filter((q) => melhor(porNumero.get(q.numero) ?? []) > 0).length;

  return (
    <Modal
      titulo={`Envios de ${aluno.nome}`}
      onFechar={onFechar}
      largura="max-w-6xl"
    >
      <p className="-mt-2 mb-4 text-sm text-slate-500">
        RA <span className="font-mono">{aluno.ra}</span> ·{" "}
        {plural(total, "envio", "envios")} ·{" "}
        {plural(aceitas, "questão acertada", "questões acertadas")} de{" "}
        {valem.length}
      </p>
      <Avaliacao sala={sala} alunoId={aluno.id} onSalvo={onAvaliado} />
      {erro && <Alerta>{erro}</Alerta>}
      {!envios ? (
        <Carregando />
      ) : (
        <div className="grid gap-4 md:grid-cols-[230px_1fr]">
          <nav aria-label="Questões do aluno" className="space-y-1">
            {sala.questoes.map((q) => {
              const lista = porNumero.get(q.numero) ?? [];
              const pct = melhor(lista);
              const ok = pct >= 100;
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
                  ) : pct > 0 ? (
                    <span className="rounded bg-amber-100 px-1.5 text-xs font-bold text-amber-800" title="Acerto parcial (melhor envio)">
                      {pct}%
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
                        {e.status !== "accepted" && (e.percentual ?? 0) > 0 && (
                          <strong className="ml-1 text-amber-700">· acerto parcial {e.percentual}%</strong>
                        )}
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
