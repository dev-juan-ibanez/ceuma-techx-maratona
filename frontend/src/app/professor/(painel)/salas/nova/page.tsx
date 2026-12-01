"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import FormSala from "@/components/professor/FormSala";
import SeletorQuestoes from "@/components/professor/SeletorQuestoes";
import { Cartao } from "@/components/ui";
import type { QuestaoResumo, Sala } from "@/lib/types";
import { useDados } from "@/lib/useDados";

const TITULO_BOAS_VINDAS = "Boas-vindas";

export default function NovaSala() {
  const router = useRouter();
  const { dados: salas } = useDados<Sala[]>("/professor/salas");
  const { dados: banco } = useDados<QuestaoResumo[]>("/professor/questoes");
  const [modelo, setModelo] = useState<Sala | null>(null);
  const [questoes, setQuestoes] = useState<number[]>([]);
  // Sala em branco já começa com a questão padrão "Boas-vindas" (aquecimento) em 1º lugar.
  const [comPadrao, setComPadrao] = useState(true);
  const boasVindas = banco?.find((q) => q.titulo === TITULO_BOAS_VINDAS && !q.rascunho)?.id;
  useEffect(() => {
    if (!comPadrao || boasVindas === undefined) return;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- preenche quando o banco chega
    setQuestoes((atual) => (atual.length === 0 ? [boasVindas] : atual));
    setComPadrao(false);
  }, [comPadrao, boasVindas]);
  // O Next guarda páginas já visitadas (escondidas) na memória: sem isto, voltar aqui depois de
  // criar uma sala mostraria o formulário preenchido com a anterior. Cada vez que a página
  // aparece, o efeito roda de novo e tudo recomeça vazio.
  const [chave, setChave] = useState(0);
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- reinicia o formulário ao reaparecer
    setChave((c) => c + 1);
    setModelo(null);
    setQuestoes([]);
    setComPadrao(true);
  }, []);

  function escolherModelo(id: string) {
    const m = salas?.find((s) => String(s.id) === id) ?? null;
    setModelo(m);
    setQuestoes(m ? m.questoes.map((q) => q.questao_id) : []);
    if (!m) setComPadrao(true);
  }

  return (
    <div className="mx-auto max-w-5xl space-y-4">
      <Link href="/professor" className="text-sm text-sky-700 hover:underline">
        ← Salas
      </Link>
      <h1 className="text-2xl font-bold">Nova sala</h1>

      <Cartao className="bg-slate-50">
        <label className="block">
          <span className="mb-1 block text-sm font-medium text-slate-700">Começar a partir de um modelo (opcional)</span>
          <select
            aria-label="Modelo"
            value={modelo ? String(modelo.id) : ""}
            onChange={(e) => escolherModelo(e.target.value)}
            className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
          >
            <option value="">Sala em branco</option>
            {salas?.map((s) => (
              <option key={s.id} value={s.id}>
                {s.nome} ({s.codigo}) · {s.questoes.length} questões
              </option>
            ))}
          </select>
        </label>
        <p className="mt-1 text-xs text-slate-500">
          Copia as regras, os cursos e as questões de uma sala já feita. Data e hora, código e senha são novos.
        </p>
      </Cartao>

      <Cartao>
        <FormSala
          key={`${chave}-${modelo?.id ?? "branco"}`}
          modelo={modelo ?? undefined}
          questaoIds={questoes}
          antesDosBotoes={
            <SeletorQuestoes valor={questoes} onChange={setQuestoes} aquecimento={modelo?.primeira_aquecimento ?? true} />
          }
          onSalvo={(s) => router.push(`/professor/salas/${s.id}`)}
          onCancelar={() => router.push("/professor")}
        />
      </Cartao>
    </div>
  );
}
