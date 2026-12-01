"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";

import EditorCodigo from "@/components/EditorCodigo";
import Markdown from "@/components/Markdown";
import { useConfirmar } from "@/components/Modal";
import { Alerta, AreaTexto, Botao, Campo, Cartao, Carregando, Entrada, SeloStatus } from "@/components/ui";
import CampoTemas from "@/components/professor/CampoTemas";
import SeletorResponsavel, { responsavelPadrao } from "@/components/professor/SeletorResponsavel";
import { api, ApiError } from "@/lib/api";
import { useEquipe } from "@/lib/equipe";
import { NIVEIS, NIVEL, STATUS } from "@/lib/format";
import type { CasoTeste, Nivel, Questao, QuestaoResumo, Status } from "@/lib/types";
import { useDados } from "@/lib/useDados";

type Form = Omit<Questao, "id" | "criado_em">;

const VAZIA: Form = {
  titulo: "",
  descricao: "",
  formato_entrada: "",
  formato_saida: "",
  limite_tempo_ms: 1000,
  limite_memoria_mb: 128,
  rascunho: false,
  nivel: "facil",
  temas: [],
  privada: false,
  casos: [
    { entrada: "", saida_esperada: "", eh_exemplo: true },
    { entrada: "", saida_esperada: "", eh_exemplo: false },
  ],
};

/** Formulário limpo (cópia nova: o objeto VAZIA nunca é alterado). */
const formVazio = (): Form => structuredClone(VAZIA);

// Questão acabou de ser criada: a página dela mostra "Questão criada" com o botão de criar outra.
let recemCriada: number | null = null;

export default function EditorQuestao() {
  const { id } = useParams<{ id: string }>();
  const nova = id === "nova";
  const router = useRouter();
  const { dados: existente, erro: erroCarga } = useDados<Questao>(nova || !id ? null : `/professor/questoes/${id}`); // sem id: página escondida pelo Next
  const [f, setF] = useState<Form | null>(nova ? formVazio() : null);
  const [erro, setErro] = useState<string | null>(null);
  const [ok, setOk] = useState<string | null>(null);
  const [salvando, setSalvando] = useState(false);
  const [preview, setPreview] = useState(false);
  const eu = useEquipe();
  // Temas já usados no banco: viram sugestões no campo de temas.
  const { dados: banco } = useDados<QuestaoResumo[]>("/professor/questoes");
  const temasUsados = [...new Set((banco ?? []).flatMap((q) => q.temas ?? []))].sort((a, b) => a.localeCompare(b, "pt-BR"));
  const [responsavel, setResponsavel] = useState<number | null>(() => responsavelPadrao(eu));
  // Alterações ainda não salvas: avisa antes de sair (link do menu, fechar a aba).
  const [sujo, setSujo] = useState(false);
  const { confirmar, modalConfirmacao } = useConfirmar();
  useEffect(() => {
    if (!sujo) return;
    const antesDeSair = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    const cliqueEmLink = (e: MouseEvent) => {
      const link = (e.target as HTMLElement).closest("a[href]") as HTMLAnchorElement | null;
      if (!link || link.target === "_blank" || e.ctrlKey || e.metaKey) return;
      e.preventDefault();
      e.stopPropagation();
      void confirmar({
        titulo: "Sair sem salvar?",
        mensagem: "Há alterações não salvas nesta questão. Se sair agora, elas serão perdidas.",
        confirmar: "Sair sem salvar",
        cancelar: "Continuar editando",
        perigo: true,
      }).then((sair) => {
        if (!sair) return;
        setSujo(false);
        router.push(link.getAttribute("href")!);
      });
    };
    window.addEventListener("beforeunload", antesDeSair);
    document.addEventListener("click", cliqueEmLink, true);
    return () => {
      window.removeEventListener("beforeunload", antesDeSair);
      document.removeEventListener("click", cliqueEmLink, true);
    };
  }, [sujo, confirmar, router]);

  // "Nova questão": o Next guarda páginas já visitadas na memória e o formulário voltaria com os
  // campos da questão anterior. Cada vez que a página aparece, recomeça limpo.
  useEffect(() => {
    if (!nova) return;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- página reaparecendo: formulário limpo
    setF(formVazio());
    setErro(null);
    setOk(null);
    setSujo(false);
  }, [nova]);

  useEffect(() => {
    if (nova || recemCriada === null || recemCriada !== Number(id)) return;
    recemCriada = null;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- aviso único logo após criar
    setOk("Questão criada.");
  }, [nova, id]);

  useEffect(() => {
    // Preenche o formulário quando a questão existente chega do servidor.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (existente) setF(existente);
  }, [existente]);

  if (!f) return erroCarga ? <Alerta>{erroCarga}</Alerta> : <Carregando />;
  const alterar = (novo: Form) => {
    setF(novo);
    setSujo(true);
  };

  const caso = (i: number, campo: Partial<CasoTeste>) =>
    alterar({ ...f, casos: f.casos.map((c, j) => (i === j ? { ...c, ...campo } : c)) });

  /** rascunho=true: salva mesmo incompleta (sem validação do formulário). */
  async function salvarComo(rascunho: boolean) {
    if (!f!.titulo.trim()) return setErro("Dê ao menos um título para salvar.");
    setSalvando(true);
    setErro(null);
    setOk(null);
    const corpo = {
      ...f,
      rascunho,
      ...(nova ? { professor_id: responsavel } : {}),
      casos: f!.casos.map(({ entrada, saida_esperada, eh_exemplo }) => ({ entrada, saida_esperada, eh_exemplo })),
    };
    try {
      const q = nova
        ? await api<Questao>("professor", "/professor/questoes", { body: corpo })
        : await api<Questao>("professor", `/professor/questoes/${id}`, { method: "PUT", body: corpo });
      setSujo(false);
      if (nova) {
        recemCriada = q.id;
        router.replace(`/professor/questoes/${q.id}`);
      }
      else {
        setF(q);
        setOk(rascunho ? "Rascunho salvo. Publique quando estiver pronta para usar numa sala." : "Questão publicada e salva.");
      }
    } catch (err) {
      setErro(err instanceof ApiError ? err.message : "Erro ao salvar");
    } finally {
      setSalvando(false);
    }
  }

  async function excluir() {
    const ok = await confirmar({
      titulo: "Excluir questão?",
      mensagem: (
        <>
          A questão <b>{f!.titulo || "sem título"}</b> e seus casos de teste serão excluídos. <b>Isso não pode ser desfeito.</b>
        </>
      ),
      confirmar: "Excluir questão",
      perigo: true,
    });
    if (!ok) return;
    try {
      await api("professor", `/professor/questoes/${id}`, { method: "DELETE" });
      router.replace("/professor/questoes");
    } catch (err) {
      setErro(err instanceof ApiError ? err.message : "Erro ao excluir");
    }
  }

  return (
    <div className="space-y-6">
      <form
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          void salvarComo(false);
        }}
        className="space-y-6"
      >
        <div className="flex items-center justify-between">
          <h1 className="flex items-center gap-3 text-2xl font-bold">
            {nova ? "Nova questão" : `Questão #${id}`}
            {!nova && f.rascunho && <SeloRascunho />}
          </h1>
          <div className="flex gap-2">
            {!nova && (
              <Link
                href="/professor/questoes/nova"
                className="rounded-md px-3 py-2 text-sm font-semibold text-sky-700 ring-1 ring-sky-200 hover:bg-sky-50"
              >
                + Nova questão
              </Link>
            )}
            {!nova && eu.papel !== "monitor" && f.minha !== false && (
              <Botao type="button" variante="fantasma" className="text-red-600! hover:bg-red-50" onClick={excluir}>
                Excluir
              </Botao>
            )}
            <Botao
              type="button"
              variante="secundario"
              disabled={salvando}
              title="Salva mesmo incompleta. Rascunhos não podem ser usados numa sala."
              onClick={() => void salvarComo(true)}
            >
              Salvar rascunho
            </Botao>
            <Botao type="submit" carregando={salvando}>
              {f.rascunho || nova ? "Publicar" : "Salvar"}
            </Botao>
          </div>
        </div>
        {erro && <Alerta>{erro}</Alerta>}
        {ok && (
          <Alerta tipo="sucesso">
            <span className="flex flex-wrap items-center gap-3">
              {ok}
              {!nova && (
                <Link href="/professor/questoes/nova" className="font-semibold text-emerald-900 underline">
                  Criar nova questão
                </Link>
              )}
            </span>
          </Alerta>
        )}
        {!nova && f.rascunho && !ok && (
          <Alerta tipo="info">Esta questão é um rascunho: pode ficar incompleta, mas só entra numa sala depois de publicada.</Alerta>
        )}

        <Cartao className="space-y-4">
          {nova && <SeletorResponsavel valor={responsavel} onChange={setResponsavel} />}
          {!nova && f.professor_nome && (eu.papel !== "professor" || f.minha === false) && (
            <p className="text-xs text-slate-500">Professor responsável: {f.professor_nome}</p>
          )}
          {!nova && f.minha === false && (
            <Alerta tipo="info">
              Questão pública de {f.professor_nome}: você pode editar e usar nas suas salas. Só o responsável pode
              excluí-la ou torná-la privada.
            </Alerta>
          )}
          <Campo rotulo="Título">
            <Entrada required maxLength={200} value={f.titulo} onChange={(e) => alterar({ ...f, titulo: e.target.value })} />
          </Campo>
          <div className="grid gap-4 sm:grid-cols-[200px_1fr]">
            <Campo rotulo="Nível">
              <select
                aria-label="Nível"
                value={f.nivel ?? "facil"}
                onChange={(e) => alterar({ ...f, nivel: e.target.value as Nivel })}
                className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                {NIVEIS.map((n) => (
                  <option key={n} value={n}>
                    {NIVEL[n].rotulo}
                  </option>
                ))}
              </select>
            </Campo>
            <div>
              <span className="mb-1 block text-sm font-medium text-slate-700">Temas</span>
              <CampoTemas valor={f.temas ?? []} onChange={(temas) => alterar({ ...f, temas })} sugestoes={temasUsados} />
              <span className="mt-1 block text-xs text-slate-500">Ajuda a encontrar a questão no banco (até 10).</span>
            </div>
          </div>
          <label
            className={`flex items-start gap-3 rounded-lg p-3 ring-1 ${f.privada ? "bg-amber-50 ring-amber-200" : "bg-slate-50 ring-slate-200"} ${f.minha === false ? "opacity-60" : "cursor-pointer"}`}
          >
            <input
              type="checkbox"
              className="mt-0.5 size-4"
              checked={!!f.privada}
              disabled={f.minha === false}
              onChange={(e) => alterar({ ...f, privada: e.target.checked })}
            />
            <span className="text-sm">
              <span className="font-medium">🔒 Questão privada</span>
              <span className="block text-xs text-slate-500">
                {f.privada
                  ? "Só você (e seus monitores e o admin) vê e usa esta questão."
                  : "Pública: todos os professores e monitores veem, usam nas salas e podem modificá-la. Marque para deixá-la só sua."}
              </span>
            </span>
          </label>
          <div>
            <div className="mb-1 flex items-center justify-between">
              <span className="text-sm font-medium text-slate-700">Descrição (Markdown)</span>
              <button type="button" className="text-sm text-sky-700 hover:underline" onClick={() => setPreview(!preview)}>
                {preview ? "Editar" : "Pré-visualizar"}
              </button>
            </div>
            {preview ? (
              <div className="min-h-40 rounded-md border border-slate-200 p-3">
                <Markdown>{f.descricao || "_(vazio)_"}</Markdown>
              </div>
            ) : (
              <AreaTexto required rows={8} value={f.descricao} onChange={(e) => alterar({ ...f, descricao: e.target.value })} />
            )}
          </div>
          <div className="grid gap-4 md:grid-cols-2">
            <Campo rotulo="Formato da entrada">
              <AreaTexto rows={3} value={f.formato_entrada} onChange={(e) => alterar({ ...f, formato_entrada: e.target.value })} />
            </Campo>
            <Campo rotulo="Formato da saída">
              <AreaTexto rows={3} value={f.formato_saida} onChange={(e) => alterar({ ...f, formato_saida: e.target.value })} />
            </Campo>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <Campo rotulo="Limite de tempo (ms)" dica="Tempo de CPU por caso de teste (100–10000).">
              <Entrada
                type="number"
                min={100}
                max={10000}
                required
                value={f.limite_tempo_ms}
                onChange={(e) => alterar({ ...f, limite_tempo_ms: Number(e.target.value) })}
              />
            </Campo>
            <Campo rotulo="Limite de memória (MB)" dica="32–512.">
              <Entrada
                type="number"
                min={32}
                max={512}
                required
                value={f.limite_memoria_mb}
                onChange={(e) => alterar({ ...f, limite_memoria_mb: Number(e.target.value) })}
              />
            </Campo>
          </div>
        </Cartao>

        <div>
          <div className="mb-2 flex items-center justify-between">
            <h2 className="text-lg font-semibold">Casos de teste</h2>
            <Botao
              type="button"
              variante="secundario"
              onClick={() => alterar({ ...f, casos: [...f.casos, { entrada: "", saida_esperada: "", eh_exemplo: false }] })}
            >
              + Caso
            </Botao>
          </div>
          <p className="mb-3 text-sm text-slate-500">
            Casos marcados como <strong>exemplo</strong> aparecem no enunciado e no botão “Executar”. Os demais ficam ocultos e
            só são usados no “Enviar”.
          </p>
          <div className="space-y-3">
            {f.casos.map((c, i) => (
              <Cartao key={i} className={c.eh_exemplo ? "border-sky-300" : ""}>
                <div className="mb-2 flex items-center gap-4">
                  <span className="font-semibold">Caso {i + 1}</span>
                  <label className="flex items-center gap-1.5 text-sm">
                    <input type="checkbox" checked={c.eh_exemplo} onChange={(e) => caso(i, { eh_exemplo: e.target.checked })} />
                    Exemplo (visível ao aluno)
                  </label>
                  <div className="flex-1" />
                  <button
                    type="button"
                    className="text-sm text-red-600 hover:underline disabled:opacity-30"
                    disabled={f.casos.length <= 1}
                    onClick={() => alterar({ ...f, casos: f.casos.filter((_, j) => j !== i) })}
                  >
                    Remover
                  </button>
                </div>
                <div className="grid gap-3 md:grid-cols-2">
                  <Campo rotulo="Entrada (stdin)">
                    <AreaTexto rows={4} value={c.entrada} onChange={(e) => caso(i, { entrada: e.target.value })} />
                  </Campo>
                  <Campo rotulo="Saída esperada">
                    <AreaTexto rows={4} required value={c.saida_esperada} onChange={(e) => caso(i, { saida_esperada: e.target.value })} />
                  </Campo>
                </div>
              </Cartao>
            ))}
          </div>
        </div>
      </form>

      {!nova && <TestarSolucao questaoId={Number(id)} />}
      {modalConfirmacao}
    </div>
  );
}

function TestarSolucao({ questaoId }: { questaoId: number }) {
  const [codigo, setCodigo] = useState("# Solução de referência\n");
  const [r, setR] = useState<{
    status: Status;
    casos_aprovados: number;
    casos_total: number;
    tempo_max_ms: number;
    stderr: string | null;
    casos?: CasoTestado[];
  } | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [rodando, setRodando] = useState(false);

  async function testar() {
    setRodando(true);
    setErro(null);
    setR(null);
    try {
      setR(await api("professor", `/professor/questoes/${questaoId}/testar`, { body: { codigo } }));
    } catch (err) {
      setErro(err instanceof ApiError ? err.message : "Erro");
    } finally {
      setRodando(false);
    }
  }

  return (
    <Cartao className="space-y-3">
      <div>
        <h2 className="text-lg font-semibold">Validar com a solução de referência</h2>
        <p className="text-sm text-slate-500">
          Roda seu código em todos os casos salvos, no mesmo sandbox dos alunos. Use para conferir as saídas esperadas e o
          limite de tempo.
        </p>
      </div>
      <div className="h-64 overflow-hidden rounded-md">
        <EditorCodigo valor={codigo} onChange={setCodigo} />
      </div>
      <div className="flex items-center gap-3">
        <Botao onClick={testar} carregando={rodando}>
          Testar
        </Botao>
        {r && (
          <span className="flex items-center gap-2 text-sm">
            <SeloStatus status={r.status} /> {r.casos_aprovados}/{r.casos_total} casos · {r.tempo_max_ms} ms
          </span>
        )}
      </div>
      {erro && <Alerta>{erro}</Alerta>}
      {r?.casos && r.casos.length > 0 && (
        <div className="space-y-3">
          <div className="flex flex-wrap gap-1.5" aria-label="Resultado por caso">
            {r.casos.map((c) => (
              <span
                key={c.numero}
                title={`Caso ${c.numero}${c.exemplo ? " (exemplo)" : " (oculto)"}: ${STATUS[c.status].rotulo}`}
                className={`rounded px-2 py-0.5 font-mono text-xs font-semibold ${
                  c.status === "accepted" ? "bg-emerald-100 text-emerald-800" : "bg-red-100 text-red-800"
                }`}
              >
                {c.status === "accepted" ? "✓" : "✗"} {c.numero}
              </span>
            ))}
          </div>
          {r.casos
            .filter((c) => c.status !== "accepted")
            .map((c) => (
              <div key={c.numero} className="rounded-lg border border-red-200">
                <div className="flex flex-wrap items-center gap-2 border-b border-red-100 bg-red-50 px-3 py-2 text-sm">
                  <strong>Caso {c.numero}</strong>
                  <span className="text-slate-500">({c.exemplo ? "exemplo" : "oculto"})</span>
                  <SeloStatus status={c.status} />
                  {dica(c) && <span className="text-red-800">{dica(c)}</span>}
                </div>
                <div className="grid gap-px bg-slate-200 text-xs sm:grid-cols-3">
                  {(
                    [
                      ["Entrada", c.entrada],
                      ["Saída esperada (cadastrada)", c.esperada],
                      ["Saída da sua solução", c.obtida],
                    ] as const
                  ).map(([rotulo, texto]) => (
                    <div key={rotulo} className="bg-white p-2">
                      <div className="mb-1 font-semibold text-slate-500">{rotulo}</div>
                      <pre className="max-h-40 overflow-auto font-mono whitespace-pre-wrap">{texto || "(vazio)"}</pre>
                    </div>
                  ))}
                </div>
                {c.stderr && (
                  <pre className="max-h-40 overflow-auto border-t border-red-100 bg-red-950 p-3 font-mono text-xs text-red-200">
                    {c.stderr}
                  </pre>
                )}
              </div>
            ))}
          {r.casos_aprovados < r.casos_total && (
            <p className="text-xs text-slate-500">
              Se a sua solução está certa, o erro está no caso cadastrado: corrija a entrada ou a saída esperada acima, salve e
              teste de novo.
            </p>
          )}
        </div>
      )}
    </Cartao>
  );
}

interface CasoTestado {
  numero: number;
  exemplo: boolean;
  status: Status;
  entrada: string;
  esperada: string;
  obtida: string;
  tempo_ms: number;
  stderr: string | null;
}

/** Dica para os erros mais comuns ao cadastrar a saída esperada. */
function dica(c: CasoTestado): string | null {
  if (c.status !== "wrong_answer" && c.status !== "presentation_error") return null;
  const a = c.obtida.trim();
  const b = c.esperada.trim();
  if (a.toLowerCase() === b.toLowerCase()) return "Difere só em maiúsculas/minúsculas.";
  if (a.replace(/\s+/g, "") === b.replace(/\s+/g, "")) return "Difere só em espaços ou quebras de linha.";
  return null;
}

const SeloRascunho = () => (
  <span className="rounded bg-violet-100 px-2 py-0.5 text-xs font-semibold text-violet-800 ring-1 ring-violet-300">Rascunho</span>
);
