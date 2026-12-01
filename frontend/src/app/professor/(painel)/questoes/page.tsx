"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import Paginacao, { recortar } from "@/components/Paginacao";
import { Alerta, Cartao, Carregando, Entrada } from "@/components/ui";
import { useEquipe } from "@/lib/equipe";
import { dataHora, NIVEIS, NIVEL } from "@/lib/format";
import type { Nivel, QuestaoResumo } from "@/lib/types";
import { useDados } from "@/lib/useDados";

const POR_PAGINA = 15;
type Ordem = "criacao_desc" | "criacao_asc" | "titulo_asc" | "titulo_desc" | "nivel_asc" | "nivel_desc";
const ORDENS: [Ordem, string][] = [
  ["criacao_desc", "Criação: mais recentes"],
  ["criacao_asc", "Criação: mais antigas"],
  ["titulo_asc", "Título: A → Z"],
  ["titulo_desc", "Título: Z → A"],
  ["nivel_asc", "Nível: fácil → difícil"],
  ["nivel_desc", "Nível: difícil → fácil"],
];
const PESO: Record<Nivel, number> = { facil: 0, medio: 1, dificil: 2 };
const porTitulo = (a: QuestaoResumo, b: QuestaoResumo) => a.titulo.localeCompare(b.titulo, "pt-BR", { sensitivity: "base" });
const ORDENADORES: Record<Ordem, (a: QuestaoResumo, b: QuestaoResumo) => number> = {
  criacao_desc: (a, b) => Date.parse(b.criado_em) - Date.parse(a.criado_em) || b.id - a.id,
  criacao_asc: (a, b) => Date.parse(a.criado_em) - Date.parse(b.criado_em) || a.id - b.id,
  titulo_asc: porTitulo,
  titulo_desc: (a, b) => porTitulo(b, a),
  nivel_asc: (a, b) => PESO[a.nivel] - PESO[b.nivel] || porTitulo(a, b),
  nivel_desc: (a, b) => PESO[b.nivel] - PESO[a.nivel] || porTitulo(a, b),
};

type Filtros = { nivel: Nivel | "todos"; tema: string; situacao: "todas" | "publicadas" | "rascunhos"; responsavel: string; ordem: Ordem };
const PADRAO: Filtros = { nivel: "todos", tema: "", situacao: "todas", responsavel: "", ordem: "criacao_desc" };
const PREFS = "questoes:filtros";

function chip(ativo: boolean, rotulo: string, n: number, onClick: () => void, chave?: string) {
  return (
    <button
      key={chave ?? rotulo}
      type="button"
      aria-pressed={ativo}
      onClick={onClick}
      className={`rounded-full px-3 py-1 text-sm font-medium ring-1 transition ${
        ativo ? "bg-sky-700 text-white ring-sky-700" : "bg-white text-slate-700 ring-slate-300 hover:bg-slate-50"
      }`}
    >
      {rotulo} <span className={ativo ? "text-sky-100" : "text-slate-400"}>{n}</span>
    </button>
  );
}

export default function BancoDeQuestoes() {
  const { dados: questoes, erro } = useDados<QuestaoResumo[]>("/professor/questoes");
  const eu = useEquipe();
  const [busca, setBusca] = useState("");
  const [f, setF] = useState<Filtros>(PADRAO);
  const [pagina, setPagina] = useState(1);
  // Filtros lembrados neste navegador (lidos depois de montar).
  useEffect(() => {
    try {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- carrega a preferência salva
      setF({ ...PADRAO, ...(JSON.parse(localStorage.getItem(PREFS) ?? "{}") as Partial<Filtros>) });
    } catch {
      /* sem armazenamento: usa o padrão */
    }
  }, []);
  const mudar = (p: Partial<Filtros>) => {
    const novo = { ...f, ...p };
    setF(novo);
    setPagina(1);
    try {
      localStorage.setItem(PREFS, JSON.stringify(novo));
    } catch {
      /* só não lembra */
    }
  };

  const todos = useMemo(() => questoes ?? [], [questoes]);
  const temas = useMemo(
    () => [...new Set(todos.flatMap((q) => q.temas ?? []))].sort((a, b) => a.localeCompare(b, "pt-BR")),
    [todos],
  );
  const responsaveis = useMemo(
    () => [...new Set(todos.map((q) => q.professor_nome))].sort((a, b) => a.localeCompare(b, "pt-BR")),
    [todos],
  );

  const termo = busca.trim().toLowerCase();
  // Cada grupo de chips conta respeitando os OUTROS filtros (o próprio grupo fica de fora da conta).
  const passa = (q: QuestaoResumo, ignorar?: "nivel" | "situacao") =>
    (!termo || q.titulo.toLowerCase().includes(termo) || (q.temas ?? []).some((t) => t.includes(termo))) &&
    (!f.tema || (q.temas ?? []).includes(f.tema)) &&
    (!f.responsavel || q.professor_nome === f.responsavel) &&
    (ignorar === "nivel" || f.nivel === "todos" || q.nivel === f.nivel) &&
    (ignorar === "situacao" ||
      f.situacao === "todas" ||
      (f.situacao === "rascunhos" ? q.rascunho : !q.rascunho));
  const lista = todos.filter((q) => passa(q)).sort(ORDENADORES[f.ordem]);
  const { atual: paginaAtual, visiveis } = recortar(lista, pagina, POR_PAGINA);
  const filtrando =
    !!termo || f.nivel !== "todos" || !!f.tema || f.situacao !== "todas" || !!f.responsavel || f.ordem !== PADRAO.ordem;
  const baseNivel = todos.filter((q) => passa(q, "nivel"));
  const baseSituacao = todos.filter((q) => passa(q, "situacao"));

  function limpar() {
    setBusca("");
    mudar(PADRAO);
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">Banco de questões</h1>
        <Link href="/professor/questoes/nova" className="rounded-md bg-sky-700 px-4 py-2 text-sm font-semibold text-white hover:bg-sky-800">
          + Nova questão
        </Link>
      </div>
      {erro && <Alerta>{erro}</Alerta>}
      {!questoes ? (
        <Carregando />
      ) : questoes.length === 0 ? (
        <Cartao className="text-center text-slate-500">Nenhuma questão cadastrada.</Cartao>
      ) : (
        <>
          <div className="space-y-3 rounded-lg border border-slate-200 bg-white p-4">
            <div className="grid gap-3 md:grid-cols-[1fr_auto_auto_auto]">
              <Entrada
                placeholder="Buscar por título ou tema"
                aria-label="Buscar questão"
                value={busca}
                onChange={(e) => {
                  setBusca(e.target.value);
                  setPagina(1);
                }}
              />
              <select
                aria-label="Tema"
                value={f.tema}
                onChange={(e) => mudar({ tema: e.target.value })}
                className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                <option value="">Todos os temas</option>
                {temas.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
              {responsaveis.length > 1 ? (
                <select
                  aria-label="Responsável"
                  value={f.responsavel}
                  onChange={(e) => mudar({ responsavel: e.target.value })}
                  className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
                >
                  <option value="">Todos os responsáveis</option>
                  {responsaveis.map((r) => (
                    <option key={r} value={r}>
                      {r}
                    </option>
                  ))}
                </select>
              ) : (
                <span className="hidden md:block" />
              )}
              <select
                aria-label="Ordenar questões"
                value={f.ordem}
                onChange={(e) => mudar({ ordem: e.target.value as Ordem })}
                className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                {ORDENS.map(([v, r]) => (
                  <option key={v} value={v}>
                    Ordenar: {r}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <div className="flex flex-wrap gap-2" role="group" aria-label="Filtrar por nível">
                {chip(f.nivel === "todos", "Todos os níveis", baseNivel.length, () => mudar({ nivel: "todos" }))}
                {NIVEIS.map((n) =>
                  chip(f.nivel === n, NIVEL[n].rotulo, baseNivel.filter((q) => q.nivel === n).length, () => mudar({ nivel: n }), n),
                )}
              </div>
              <span className="mx-1 h-5 w-px bg-slate-200" />
              <div className="flex flex-wrap gap-2" role="group" aria-label="Filtrar por situação">
                {chip(f.situacao === "todas", "Todas", baseSituacao.length, () => mudar({ situacao: "todas" }))}
                {chip(f.situacao === "publicadas", "Publicadas", baseSituacao.filter((q) => !q.rascunho).length, () => mudar({ situacao: "publicadas" }))}
                {chip(f.situacao === "rascunhos", "Rascunhos", baseSituacao.filter((q) => q.rascunho).length, () => mudar({ situacao: "rascunhos" }))}
              </div>
              {filtrando && (
                <button type="button" onClick={limpar} className="ml-auto rounded-md px-3 py-1 text-sm font-medium text-sky-700 hover:bg-sky-50">
                  ✕ Limpar filtros
                </button>
              )}
            </div>
          </div>

          {lista.length === 0 ? (
            <Cartao className="text-center text-slate-500">Nenhuma questão com esses filtros.</Cartao>
          ) : (
            <div className="divide-y divide-slate-100 overflow-hidden rounded-lg border border-slate-200 bg-white">
              {visiveis.map((q) => (
                <Link key={q.id} href={`/professor/questoes/${q.id}`} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-3 hover:bg-slate-50">
                  <span className="font-mono text-xs text-slate-400">#{q.id}</span>
                  <span className="flex min-w-0 flex-1 flex-wrap items-center gap-2 font-medium">
                    {q.titulo}
                    <span className={`rounded px-2 py-0.5 text-xs font-semibold ${NIVEL[q.nivel ?? "facil"].cor}`}>
                      {NIVEL[q.nivel ?? "facil"].rotulo}
                    </span>
                    {q.rascunho && (
                      <span className="rounded bg-violet-100 px-2 py-0.5 text-xs font-semibold text-violet-800 ring-1 ring-violet-300">
                        Rascunho
                      </span>
                    )}
                    {q.privada && (
                      <span className="rounded bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-800 ring-1 ring-amber-300" title="Só o responsável vê">
                        🔒 Privada
                      </span>
                    )}
                    {(q.temas ?? []).map((t) => (
                      <button
                        key={t}
                        type="button"
                        title={`Filtrar pelo tema "${t}"`}
                        onClick={(e) => {
                          e.preventDefault(); // não abre a questão: filtra pelo tema
                          mudar({ tema: t });
                        }}
                        className="rounded-full bg-sky-50 px-2 py-0.5 text-xs font-normal text-sky-800 ring-1 ring-sky-200 hover:bg-sky-100"
                      >
                        {t}
                      </button>
                    ))}
                  </span>
                  {(eu.papel !== "professor" || q.minha === false) && (
                    <span className="text-xs text-slate-400">{q.professor_nome}</span>
                  )}
                  <span className="text-sm text-slate-500">
                    {q.total_casos} casos ({q.total_exemplos} visíveis) · {q.limite_tempo_ms} ms · {q.limite_memoria_mb} MB
                  </span>
                  <span className="hidden text-xs text-slate-400 md:inline">{dataHora(q.criado_em)}</span>
                </Link>
              ))}
            </div>
          )}
          <Paginacao pagina={paginaAtual} total={lista.length} porPagina={POR_PAGINA} onPagina={setPagina} rotulo={["questão", "questões"]} />
        </>
      )}
    </div>
  );
}
