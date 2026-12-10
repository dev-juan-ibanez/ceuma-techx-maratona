"use client";

import { useEffect, useState } from "react";

import { Alerta, Botao, Carregando } from "@/components/ui";
import { ApiError, baixarArquivo } from "@/lib/api";
import type { Sala } from "@/lib/types";
import { useDados } from "@/lib/useDados";

type Coluna = { chave: string; rotulo: string };

// Atalhos para as exportações mais comuns.
const PRESETS: { nome: string; colunas: string[]; ordem: "nome" | "classificacao" }[] = [
  { nome: "Lançar notas: nome, RA e nota do professor", colunas: ["nome", "ra", "nota_professor"], ordem: "nome" },
  {
    nome: "Conferência: notas + observações",
    colunas: ["nome", "ra", "resolvidas", "nota_automatica", "nota_professor", "observacao", "avaliado_por", "zerado", "situacao", "motivo"],
    ordem: "nome",
  },
  { nome: "Classificação", colunas: ["posicao", "nome", "ra", "resolvidas", "nota_automatica", "penalidade"], ordem: "classificacao" },
];
const PADRAO = PRESETS[0];

/** Colunas que não fazem sentido no tipo da sala (ex.: classe não tem classificação). */
function naoSeAplica(sala: Sala): Set<string> {
  const fora = new Set<string>();
  if (sala.tipo !== "equipe") fora.add("equipe");
  if (sala.tipo === "classe") ["posicao", "penalidade", "infracoes"].forEach((c) => fora.add(c));
  return fora;
}
const PREFS = "exportacao:colunas";

/**
 * Planilha (CSV, abre no Excel) com uma linha por aluno e SÓ as colunas escolhidas.
 * A escolha fica lembrada neste navegador.
 */
export default function ExportacaoPersonalizada({ sala }: { sala: Sala }) {
  const { dados: colunas, erro: erroColunas } = useDados<Coluna[]>("/professor/relatorios/colunas");
  const [marcadas, setMarcadas] = useState<string[]>(PADRAO.colunas);
  const [ordem, setOrdem] = useState<"nome" | "classificacao">(PADRAO.ordem);
  const [baixando, setBaixando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => {
    try {
      const salvo = JSON.parse(localStorage.getItem(PREFS) ?? "null") as { colunas: string[]; ordem: "nome" | "classificacao" } | null;
      if (salvo?.colunas?.length) {
        // eslint-disable-next-line react-hooks/set-state-in-effect -- carrega a preferência salva
        setMarcadas(salvo.colunas);
        setOrdem(salvo.ordem === "classificacao" ? "classificacao" : "nome");
      }
    } catch {
      /* sem armazenamento: usa o padrão */
    }
  }, []);

  function lembrar(c: string[], o: "nome" | "classificacao") {
    try {
      localStorage.setItem(PREFS, JSON.stringify({ colunas: c, ordem: o }));
    } catch {
      /* só não lembra */
    }
  }
  function alternar(chave: string) {
    const novo = marcadas.includes(chave) ? marcadas.filter((c) => c !== chave) : [...marcadas, chave];
    setMarcadas(novo);
    lembrar(novo, ordem);
  }
  function aplicar(p: (typeof PRESETS)[number]) {
    setMarcadas(p.colunas);
    setOrdem(p.ordem);
    lembrar(p.colunas, p.ordem);
  }

  const fora = naoSeAplica(sala);
  const classe = sala.tipo === "classe";
  const efetivas = marcadas.filter((c) => !fora.has(c));
  const ordemEfetiva = classe ? "nome" : ordem;

  async function baixar() {
    setErro(null);
    setBaixando(true);
    try {
      const q = new URLSearchParams({ colunas: efetivas.join(","), ordem: ordemEfetiva });
      await baixarArquivo(`/professor/salas/${sala.id}/exportar.csv?${q}`, `alunos-${sala.codigo}.csv`);
    } catch (err) {
      setErro(err instanceof ApiError ? err.message : "Erro ao exportar");
    } finally {
      setBaixando(false);
    }
  }

  return (
    <section className="rounded-lg border border-sky-200 bg-white p-4" aria-label="Planilha personalizada">
      <h3 className="font-semibold">Planilha personalizada (CSV)</h3>
      <p className="mt-1 text-sm text-slate-500">
        {sala.tipo === "equipe"
          ? "Uma linha por membro de cada equipe (todos com a nota da equipe), "
          : "Uma linha por aluno, "}
        só com as colunas que você marcar. Abre no Excel. Para lançar as notas no sistema da faculdade, use o primeiro
        atalho.
      </p>
      <div className="mt-3 flex flex-wrap gap-2">
        {PRESETS.filter((p) => !(classe && p.ordem === "classificacao")).map((p) => (
          <button
            key={p.nome}
            type="button"
            onClick={() => aplicar(p)}
            className="cursor-pointer rounded-full bg-sky-50 px-3 py-1 text-xs font-medium text-sky-800 ring-1 ring-sky-200 hover:bg-sky-100"
          >
            {p.nome}
          </button>
        ))}
      </div>
      {erroColunas && <Alerta>{erroColunas}</Alerta>}
      {!colunas ? (
        <Carregando />
      ) : (
        <fieldset className="mt-4">
          <legend className="text-sm font-medium text-slate-700">Colunas</legend>
          <div className="mt-2 grid gap-x-4 gap-y-1.5 sm:grid-cols-2 lg:grid-cols-3">
            {colunas.filter((c) => !fora.has(c.chave)).map((c) => (
              <label key={c.chave} className="flex cursor-pointer items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  className="size-4"
                  checked={marcadas.includes(c.chave)}
                  onChange={() => alternar(c.chave)}
                />
                {c.rotulo}
              </label>
            ))}
          </div>
        </fieldset>
      )}
      <div className="mt-4 flex flex-wrap items-center gap-4">
        <label className={`flex items-center gap-2 text-sm ${classe ? "hidden" : ""}`}>
          Ordem:
          <select
            aria-label="Ordem das linhas"
            value={ordem}
            onChange={(e) => {
              const o = e.target.value as "nome" | "classificacao";
              setOrdem(o);
              lembrar(marcadas, o);
            }}
            className="rounded-md border border-slate-300 bg-white px-2 py-1.5 text-sm"
          >
            <option value="nome">Nome (A → Z)</option>
            <option value="classificacao">Classificação</option>
          </select>
        </label>
        <Botao onClick={() => void baixar()} carregando={baixando} disabled={efetivas.length === 0}>
          Baixar planilha ({efetivas.length} {efetivas.length === 1 ? "coluna" : "colunas"})
        </Botao>
      </div>
      {erro && (
        <div className="mt-3">
          <Alerta>{erro}</Alerta>
        </div>
      )}
    </section>
  );
}
