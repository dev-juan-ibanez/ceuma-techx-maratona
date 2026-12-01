"use client";

import { useEffect } from "react";

import { Botao } from "@/components/ui";
import { formatarNota, plural } from "@/lib/format";
import type { Prova } from "@/lib/types";

/** Tela de encerramento da prova PARA O ALUNO: tempo esgotado, tudo resolvido ou entrega antecipada. */
export default function TelaFinal({ prova, onSair }: { prova: Prova; onSair: () => void }) {
  const { progresso, sala } = prova;
  // A de aquecimento não vale nota: fica fora das contas.
  const valem = progresso.filter((p) => !p.aquecimento);
  const total = valem.length;
  const resolvidas = valem.filter((p) => p.aceita).length;
  const semTentativas = valem.every((p) => p.aceita || p.tentativas_usadas >= sala.max_tentativas);

  // A prova acabou: libera o navegador (sair da tela cheia não é mais infração).
  useEffect(() => {
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  }, []);

  const fezEnvios = progresso.some((p) => p.tentativas_usadas > 0);
  let icone = sala.encerrada_pelo_professor ? "🛑" : "⏰";
  let titulo = sala.encerrada_pelo_professor ? "Prova encerrada pelo professor" : "Tempo esgotado";
  let subtitulo = "A maratona foi encerrada.";
  if (prova.finalizado_em) {
    if (prova.encerrado_pela_equipe) {
      icone = "🛑";
      titulo = "Prova encerrada pelo professor";
      subtitulo = "O professor encerrou a sua prova. O último código salvo de cada questão foi enviado automaticamente.";
    } else if (total > 0 && resolvidas === total) {
      icone = "🏆";
      titulo = "Parabéns! Você resolveu todas as questões!";
      subtitulo = "Sua prova foi concluída.";
    } else if (semTentativas) {
      icone = "✅";
      titulo = "Prova concluída";
      subtitulo = "Você usou todas as tentativas disponíveis.";
    } else {
      icone = "📤";
      titulo = "Prova entregue";
      subtitulo = "Você finalizou a prova antes do tempo.";
    }
  }

  return (
    <main className="flex flex-1 flex-col items-center justify-center bg-linear-to-br from-slate-900 via-sky-950 to-slate-900 p-6 text-white">
      <div className="w-full max-w-xl text-center">
        <div className="text-6xl">{icone}</div>
        <h1 className="mt-4 text-3xl font-black">{titulo}</h1>
        <p className="mt-2 text-sky-100/80">
          {subtitulo}{" "}
          {prova.nome_aluno && !prova.encerrado_pela_equipe && (
            <>
              {resolvidas > 0 ? "Bom trabalho" : "Obrigado por participar"}, {prova.nome_aluno.split(" ")[0]}!
            </>
          )}
        </p>

        {total > 0 && (
          <div className="mt-8 rounded-xl bg-white/5 p-5 ring-1 ring-white/10">
            <div className="text-xs font-semibold tracking-widest text-slate-400 uppercase">Nota</div>
            <div className="text-6xl font-black text-white">{formatarNota(prova.nota)}</div>
            <div className="mt-1 text-sm text-slate-400">
              {resolvidas} de {total} questões resolvidas
            </div>
            <ul className="mt-5 divide-y divide-white/10 text-left text-sm">
              {progresso.map((p) => (
                <li key={p.questao_id} className="flex items-center gap-3 py-2">
                  <span className="w-6 font-black text-sky-300">{p.numero}</span>
                  <span className="flex-1">
                    {p.titulo}
                    {p.aquecimento && <span className="ml-2 text-xs text-slate-400">(aquecimento, não vale nota)</span>}
                  </span>
                  {p.aceita ? (
                    <span className="font-semibold text-emerald-400">✓ Aceita</span>
                  ) : p.tentativas_usadas > 0 ? (
                    <span className="text-red-300">✗ {plural(p.tentativas_usadas, "envio", "envios")}</span>
                  ) : (
                    <span className="text-slate-500">não tentada</span>
                  )}
                </li>
              ))}
            </ul>
          </div>
        )}

        <p className="mt-6 text-sm text-slate-400">
          {fezEnvios ? "Seus envios foram registrados e já estão com o professor." : "Você não fez envios nesta prova."}
        </p>
        <Botao variante="secundario" className="mt-4 px-8 py-3 text-base" onClick={onSair}>
          Sair da sala
        </Botao>
      </div>
    </main>
  );
}
