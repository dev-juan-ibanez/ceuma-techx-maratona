"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { useConfirmar } from "@/components/Modal";
import Paginacao, { recortar } from "@/components/Paginacao";
import {
  Alerta,
  Botao,
  Cartao,
  Carregando,
  Entrada,
  SeloSituacao,
  SeloTipo,
} from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { dataHora, duracaoLegivel, plural, SITUACAO } from "@/lib/format";
import { useEquipe } from "@/lib/equipe";
import type { Sala, SituacaoSala } from "@/lib/types";
import { useDados } from "@/lib/useDados";

type Ordem =
  | "situacao"
  | "criacao_desc"
  | "criacao_asc"
  | "nome_asc"
  | "nome_desc"
  | "inicio_asc"
  | "inicio_desc";
const ORDENS: [Ordem, string][] = [
  ["situacao", "Situação (em andamento primeiro)"],
  ["criacao_desc", "Criação: mais recentes"],
  ["criacao_asc", "Criação: mais antigas"],
  ["nome_asc", "Nome: A → Z"],
  ["nome_desc", "Nome: Z → A"],
  ["inicio_asc", "Início: mais cedo"],
  ["inicio_desc", "Início: mais tarde"],
];
// Ordem das situações na ordenação padrão e nos filtros.
const SITUACOES: SituacaoSala[] = [
  "em_andamento",
  "aguardando",
  "rascunho",
  "encerrada",
  "inativa",
];

const PREFS = "salas:filtros";
type Prefs = {
  situacao: SituacaoSala | "todas";
  ordem: Ordem;
  responsavel: string;
};
const PADRAO: Prefs = { situacao: "todas", ordem: "situacao", responsavel: "" };

function lerPrefs(): Prefs {
  try {
    return {
      ...PADRAO,
      ...(JSON.parse(localStorage.getItem(PREFS) ?? "{}") as Partial<Prefs>),
    };
  } catch {
    return PADRAO;
  }
}

const tempo = (iso?: string | null) => (iso ? Date.parse(iso) : 0);
const POR_PAGINA = 12;

export default function Salas() {
  const {
    dados: salas,
    erro,
    recarregar,
  } = useDados<Sala[]>("/professor/salas", 15_000);
  const eu = useEquipe();
  const { confirmar, modalConfirmacao } = useConfirmar();
  const [msg, setMsg] = useState<{
    tipo: "erro" | "sucesso";
    texto: string;
  } | null>(null);
  const [selecionando, setSelecionando] = useState(false);
  const [selecionadas, setSelecionadas] = useState<Set<number>>(new Set());
  const [excluindo, setExcluindo] = useState(false);
  // Admin exclui qualquer sala; professor, só em rascunho; monitor, nenhuma (o servidor confere de novo).
  const podeExcluir = (s: Sala) =>
    eu.papel === "admin" || (eu.papel === "professor" && s.rascunho);

  async function excluir(alvo: Sala[]) {
    if (!alvo.length) return;
    const alunos = alvo.reduce((n, s) => n + s.total_alunos, 0);
    const uma = alvo.length === 1;
    const ok = await confirmar({
      titulo: uma ? "Excluir maratona?" : `Excluir ${alvo.length} maratonas?`,
      mensagem: (
        <>
          {uma ? (
            <>
              A maratona <b>{alvo[0].nome}</b> ({alvo[0].codigo}) será excluída.
            </>
          ) : (
            <>
              Serão excluídas <b>{alvo.length} maratonas</b>
              {alvo.length <= 8 && <>: {alvo.map((s) => s.nome).join(", ")}</>}.
            </>
          )}{" "}
          <b>Isso não pode ser desfeito.</b> As questões continuam no banco de
          questões.
          {alunos > 0 && (
            <span className="mt-3 block rounded-md bg-red-50 p-3 text-red-800 ring-1 ring-red-200">
              {uma ? "Esta sala tem" : "Essas salas têm"}{" "}
              <b>{plural(alunos, "aluno", "alunos")}</b>: os cadastros, os
              envios, as notas e as infrações também serão apagados. Se precisar
              do histórico, baixe os relatórios antes.
            </span>
          )}
        </>
      ),
      confirmar: uma ? "Excluir maratona" : `Excluir ${alvo.length} maratonas`,
      perigo: true,
    });
    if (!ok) return;
    setExcluindo(true);
    setMsg(null);
    let feitas = 0;
    const falhas: string[] = [];
    for (const s of alvo) {
      try {
        await api("professor", `/professor/salas/${s.id}`, {
          method: "DELETE",
        });
        feitas += 1;
      } catch (err) {
        falhas.push(
          `${s.nome}: ${err instanceof ApiError ? err.message : "erro"}`,
        );
      }
    }
    setExcluindo(false);
    setSelecionadas(new Set());
    if (!falhas.length) setSelecionando(false);
    setMsg(
      falhas.length
        ? {
            tipo: "erro",
            texto: `${plural(feitas, "sala excluída", "salas excluídas")}. Não foi possível excluir: ${falhas.join("; ")}`,
          }
        : {
            tipo: "sucesso",
            texto: uma
              ? `"${alvo[0].nome}" foi excluída.`
              : `${plural(feitas, "sala excluída", "salas excluídas")}.`,
          },
    );
    await recarregar();
  }

  const alternar = (id: number) =>
    setSelecionadas((atual) => {
      const novo = new Set(atual);
      if (novo.has(id)) novo.delete(id);
      else novo.add(id);
      return novo;
    });
  const [busca, setBusca] = useState("");
  const [pagina, setPagina] = useState(1);
  const [prefs, setPrefs] = useState<Prefs>(PADRAO);
  // Preferências deste navegador (filtro e ordem), lidas depois de montar (sem localStorage no servidor).
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- carrega a preferência salva
    setPrefs(lerPrefs());
  }, []);
  const mudar = (p: Partial<Prefs>) => {
    const novo = { ...prefs, ...p };
    setPrefs(novo);
    setPagina(1);
    try {
      localStorage.setItem(PREFS, JSON.stringify(novo));
    } catch {
      /* navegador sem armazenamento: só não lembra */
    }
  };

  const filtrando =
    busca.trim() !== "" ||
    prefs.situacao !== PADRAO.situacao ||
    prefs.responsavel !== PADRAO.responsavel ||
    prefs.ordem !== PADRAO.ordem;
  function limparFiltros() {
    setBusca("");
    mudar(PADRAO);
  }

  const responsaveis = useMemo(
    () =>
      [...new Set((salas ?? []).map((s) => s.professor_nome))].sort((a, b) =>
        a.localeCompare(b, "pt-BR"),
      ),
    [salas],
  );

  // Busca e responsável primeiro (as contagens por situação respeitam esses dois filtros).
  const base = useMemo(() => {
    const termo = busca.trim().toLowerCase();
    return (salas ?? []).filter(
      (s) =>
        (!termo ||
          s.nome.toLowerCase().includes(termo) ||
          s.codigo.toLowerCase().includes(termo)) &&
        (!prefs.responsavel || s.professor_nome === prefs.responsavel),
    );
  }, [salas, busca, prefs.responsavel]);

  const contagem = useMemo(() => {
    const c = Object.fromEntries(SITUACOES.map((x) => [x, 0])) as Record<
      SituacaoSala,
      number
    >;
    for (const s of base) c[s.situacao] += 1;
    return c;
  }, [base]);

  const lista = useMemo(() => {
    const filtradas = base.filter(
      (s) => prefs.situacao === "todas" || s.situacao === prefs.situacao,
    );
    const porNome = (a: Sala, b: Sala) =>
      a.nome.localeCompare(b.nome, "pt-BR", { sensitivity: "base" });
    const cmp: Record<Ordem, (a: Sala, b: Sala) => number> = {
      situacao: (a, b) =>
        SITUACOES.indexOf(a.situacao) - SITUACOES.indexOf(b.situacao) ||
        // em andamento/agendada: a que começa antes primeiro; as demais: as mais recentes primeiro
        (["em_andamento", "aguardando"].includes(a.situacao)
          ? tempo(a.inicio_em) - tempo(b.inicio_em)
          : tempo(b.inicio_em) - tempo(a.inicio_em)),
      criacao_desc: (a, b) =>
        tempo(b.criado_em) - tempo(a.criado_em) || b.id - a.id,
      criacao_asc: (a, b) =>
        tempo(a.criado_em) - tempo(b.criado_em) || a.id - b.id,
      nome_asc: porNome,
      nome_desc: (a, b) => porNome(b, a),
      inicio_asc: (a, b) => tempo(a.inicio_em) - tempo(b.inicio_em),
      inicio_desc: (a, b) => tempo(b.inicio_em) - tempo(a.inicio_em),
    };
    return [...filtradas].sort(cmp[prefs.ordem]);
  }, [base, prefs.situacao, prefs.ordem]);
  const { atual: paginaAtual, visiveis } = recortar(lista, pagina, POR_PAGINA); // a lista pode ter encolhido

  const chip = (valor: SituacaoSala | "todas", rotulo: string, n: number) => (
    <button
      key={valor}
      type="button"
      aria-pressed={prefs.situacao === valor}
      onClick={() => mudar({ situacao: valor })}
      className={`rounded-full px-3 py-1 text-sm font-medium ring-1 transition ${
        prefs.situacao === valor
          ? "bg-sky-700 text-white ring-sky-700"
          : "bg-white text-slate-700 ring-slate-300 hover:bg-slate-50"
      }`}
    >
      {rotulo}{" "}
      <span
        className={prefs.situacao === valor ? "text-sky-100" : "text-slate-400"}
      >
        {n}
      </span>
    </button>
  );

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">Salas</h1>
        <div className="flex items-center gap-2">
          {eu.papel === "admin" && salas && salas.length > 0 && (
            <Botao
              variante="secundario"
              onClick={() => {
                setSelecionando(!selecionando);
                setSelecionadas(new Set());
              }}
            >
              {selecionando ? "Cancelar seleção" : "Selecionar para excluir"}
            </Botao>
          )}
          <Link
            href="/professor/salas/nova"
            className="rounded-md bg-sky-700 px-4 py-2 text-sm font-semibold text-white hover:bg-sky-800"
          >
            + Nova sala
          </Link>
        </div>
      </div>

      {erro && <Alerta>{erro}</Alerta>}
      {msg && <Alerta tipo={msg.tipo}>{msg.texto}</Alerta>}
      {selecionando && (
        <div className="sticky top-2 z-10 flex flex-wrap items-center gap-3 rounded-lg bg-slate-900 px-4 py-3 text-sm text-white shadow-lg">
          <span>
            <b>{selecionadas.size}</b> selecionada(s)
          </span>
          <button
            type="button"
            className="text-sky-300 hover:underline"
            onClick={() => setSelecionadas(new Set(visiveis.map((s) => s.id)))}
          >
            selecionar as desta página
          </button>
          <button
            type="button"
            className="text-sky-300 hover:underline"
            onClick={() => setSelecionadas(new Set(lista.map((s) => s.id)))}
          >
            selecionar todas as {lista.length} filtradas
          </button>
          {selecionadas.size > 0 && (
            <button
              type="button"
              className="text-slate-300 hover:underline"
              onClick={() => setSelecionadas(new Set())}
            >
              desmarcar
            </button>
          )}
          <Botao
            variante="perigo"
            className="ml-auto"
            disabled={!selecionadas.size}
            carregando={excluindo}
            onClick={() =>
              void excluir((salas ?? []).filter((s) => selecionadas.has(s.id)))
            }
          >
            Excluir selecionadas
          </Botao>
        </div>
      )}
      {!salas ? (
        <Carregando />
      ) : salas.length === 0 ? (
        <Cartao className="text-center text-slate-500">
          Nenhuma sala ainda. Comece cadastrando questões no{" "}
          <Link className="text-sky-700 underline" href="/professor/questoes">
            banco de questões
          </Link>{" "}
          e depois crie uma sala.
        </Cartao>
      ) : (
        <>
          <div className="space-y-3 rounded-lg border border-slate-200 bg-white p-4">
            <div className="grid gap-3 md:grid-cols-[1fr_auto_auto]">
              <Entrada
                placeholder="Buscar por nome ou código"
                aria-label="Buscar sala"
                value={busca}
                onChange={(e) => {
                  setBusca(e.target.value);
                  setPagina(1);
                }}
              />
              {eu.papel !== "professor" && responsaveis.length > 1 && (
                <select
                  aria-label="Responsável"
                  value={prefs.responsavel}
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
              )}
              <select
                aria-label="Ordenar por"
                value={prefs.ordem}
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
              <div
                className="flex flex-wrap gap-2"
                role="group"
                aria-label="Filtrar por situação"
              >
                {chip("todas", "Todas", base.length)}
                {SITUACOES.filter(
                  (x) => contagem[x] > 0 || prefs.situacao === x,
                ).map((x) => chip(x, SITUACAO[x].rotulo, contagem[x]))}
              </div>
              {filtrando && (
                <button
                  type="button"
                  onClick={limparFiltros}
                  className="ml-auto rounded-md px-3 py-1 text-sm font-medium text-sky-700 hover:bg-sky-50"
                >
                  ✕ Limpar filtros
                </button>
              )}
            </div>
          </div>

          {lista.length === 0 ? (
            <Cartao className="text-center text-slate-500">
              Nenhuma sala com esses filtros.
            </Cartao>
          ) : (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {visiveis.map((s) => (
                <div
                  key={s.id}
                  className={`relative flex flex-col ${selecionando && selecionadas.has(s.id) ? "rounded-lg ring-2 ring-red-500" : ""}`}
                >
                  {selecionando && (
                    <label className="absolute top-3 left-3 z-10 flex items-center rounded bg-white/90 p-1 shadow">
                      <input
                        type="checkbox"
                        className="h-4 w-4"
                        checked={selecionadas.has(s.id)}
                        onChange={() => alternar(s.id)}
                        aria-label={`Selecionar ${s.nome} (${s.codigo})`}
                      />
                    </label>
                  )}
                  <Link
                    href={`/professor/salas/${s.id}`}
                    className="group flex-1"
                    onClick={(e) => {
                      if (selecionando) {
                        e.preventDefault(); // no modo de seleção, clicar no cartão marca/desmarca
                        alternar(s.id);
                      }
                    }}
                  >
                    <Cartao
                      className={`h-full transition group-hover:border-sky-400 group-hover:shadow-md ${selecionando ? "pl-10" : ""}`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <h2 className="font-semibold">{s.nome}</h2>
                        <div className="flex flex-wrap justify-end gap-1">
                          <SeloTipo tipo={s.tipo} />
                          <SeloSituacao situacao={s.situacao} />
                        </div>
                      </div>
                      <div className="mt-3 font-mono text-3xl font-black tracking-[0.25em] text-sky-800">
                        {s.codigo}
                      </div>
                      <div className="mt-3 text-sm text-slate-500">
                        {s.situacao === "aguardando" ? "Agendada para " : ""}
                        {dataHora(s.inicio_em)} · {duracaoLegivel(s.duracao_minutos)}
                        <br />
                        {plural(
                          s.questoes.length,
                          "questão",
                          "questões",
                        )} · {plural(s.total_alunos, "aluno", "alunos")}
                        {eu.papel !== "professor" && (
                          <>
                            <br />
                            Responsável: {s.professor_nome}
                          </>
                        )}
                        {s.criado_em && (
                          <span className="mt-1 block text-xs text-slate-400">
                            Criada em {dataHora(s.criado_em)}
                          </span>
                        )}
                      </div>
                    </Cartao>
                  </Link>
                  {podeExcluir(s) && !selecionando && (
                    <button
                      type="button"
                      onClick={() => void excluir([s])}
                      className="absolute right-3 bottom-3 rounded px-2 py-1 text-xs font-medium text-red-600 hover:bg-red-50"
                      aria-label={`Excluir ${s.nome} (${s.codigo})`}
                    >
                      Excluir
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
          <Paginacao
            pagina={paginaAtual}
            total={lista.length}
            porPagina={POR_PAGINA}
            onPagina={setPagina}
            rotulo={["sala", "salas"]}
          />
        </>
      )}
      {modalConfirmacao}
    </div>
  );
}
