import { plural, STATUS } from "@/lib/format";
import type { ResultadoCaso, Status, Submissao } from "@/lib/types";

export type SaidaTerminal =
  | { tipo: "executando"; acao: "executar" | "executar-local" | "enviar" }
  | { tipo: "execucao"; resultados: ResultadoCaso[]; local?: boolean }
  | { tipo: "envio"; sub: Submissao }
  | { tipo: "erro"; mensagem: string }
  | { tipo: "offline"; mensagem: string }
  | null;

const COR_TERMINAL: Partial<Record<Status, string>> = {
  accepted: "text-emerald-400",
  wrong_answer: "text-red-400",
  presentation_error: "text-amber-300",
  compilation_error: "text-purple-300",
  runtime_error: "text-orange-300",
};
const cor = (s: Status | null) => (s ? (COR_TERMINAL[s] ?? "text-sky-300") : "text-slate-300");

function Bloco({ titulo, texto, classe = "" }: { titulo: string; texto: string; classe?: string }) {
  return (
    <div>
      <div className="text-[11px] tracking-wider text-slate-500 uppercase">{titulo}</div>
      <pre className={`mt-0.5 max-h-40 overflow-auto whitespace-pre-wrap ${classe}`}>{texto || "(vazio)"}</pre>
    </div>
  );
}

export default function Terminal({
  saida,
  proxima,
}: {
  saida: SaidaTerminal;
  /** Depois de um Accepted: leva à próxima questão ainda aberta (ausente se não houver). */
  proxima?: { rotulo: string; ir: () => void };
}) {
  return (
    <div className="h-full overflow-auto bg-slate-950 p-3 font-mono text-[13px] text-slate-200" aria-live="polite">
      {saida === null && <p className="text-slate-500">Use “Executar” para rodar os testes abertos (ilimitado) ou para testar com uma entrada sua.</p>}

      {saida?.tipo === "executando" && (
        <p className="animate-pulse text-sky-300">
          {saida.acao === "enviar"
            ? "Julgando sua solução nos testes abertos e fechados..."
            : saida.acao === "executar-local"
              ? "Sem internet: executando no seu computador (na primeira vez o Python leva alguns segundos para iniciar)..."
              : "Executando..."}
        </p>
      )}

      {saida?.tipo === "erro" && <p className="text-red-400">✖ {saida.mensagem}</p>}
      {saida?.tipo === "offline" && <p className="text-amber-300">{saida.mensagem}</p>}

      {saida?.tipo === "execucao" && saida.local && (
        <p className="mb-3 rounded bg-amber-900/40 px-2 py-1 text-amber-200">
          💻 Executado no SEU computador (sem internet). É só um teste: o resultado oficial vem do servidor quando você enviar.
        </p>
      )}
      {saida?.tipo === "execucao" &&
        saida.resultados.map((r, i) => (
          <div key={i} className="mb-3 space-y-1.5 border-b border-slate-800 pb-3 last:border-0">
            <div className={`font-bold ${cor(r.status)}`}>
              {saida.resultados.length > 1 ? `Exemplo ${i + 1}: ` : ""}
              {r.status ? STATUS[r.status].rotulo : "Executado"}
              <span className="ml-2 font-normal text-slate-500">{r.tempo_ms} ms</span>
            </div>
            <Bloco titulo="Entrada" texto={r.entrada} classe="text-slate-400" />
            <Bloco titulo="Sua saída (stdout)" texto={r.stdout} />
            {r.saida_esperada !== null && r.status !== "accepted" && (
              <Bloco titulo="Saída esperada" texto={r.saida_esperada} classe="text-emerald-300" />
            )}
            {r.stderr && <Bloco titulo="Erros (stderr)" texto={r.stderr} classe="text-red-300" />}
          </div>
        ))}

      {saida?.tipo === "envio" && (
        <div className="space-y-2">
          {saida.sub.status !== "accepted" && (saida.sub.percentual ?? 0) > 0 ? (
            // Acerto parcial: não dizer que errou. A questão conta como acertada com o percentual.
            <div>
              <div className="text-xl font-black text-amber-300">✓ Acertou {saida.sub.percentual}% dos testes</div>
              <div className="font-sans text-sm text-slate-300">
                A questão já conta como acertada. Se quiser, envie de novo para chegar a 100%: vale o seu melhor envio
                {(saida.sub.melhor_percentual ?? 0) > (saida.sub.percentual ?? 0)
                  ? ` (até agora, ${saida.sub.melhor_percentual}%)`
                  : ""}
                .
              </div>
            </div>
          ) : (
            <div className={`text-xl font-black ${cor(saida.sub.status)}`}>{STATUS[saida.sub.status].rotulo}</div>
          )}
          <div className="text-slate-400">
            Tentativa {saida.sub.tentativa} · {saida.sub.casos_aprovados}/{saida.sub.casos_total} casos ·{" "}
            {saida.sub.tempo_execucao_ms ?? 0} ms · {plural(saida.sub.tentativas_restantes, "tentativa restante", "tentativas restantes")}
          </div>
          {saida.sub.mensagem && <pre className="whitespace-pre-wrap text-red-300">{saida.sub.mensagem}</pre>}
          {saida.sub.status === "accepted" && proxima && (
            <button
              type="button"
              autoFocus
              onClick={proxima.ir}
              className="mt-1 rounded-md bg-emerald-600 px-4 py-2 font-sans text-sm font-semibold text-white hover:bg-emerald-500"
            >
              {proxima.rotulo} →
            </button>
          )}
        </div>
      )}
    </div>
  );
}
