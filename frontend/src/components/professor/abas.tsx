"use client";

import Link from "next/link";
import { Fragment, useState } from "react";

import EnviosDoAluno from "@/components/professor/EnviosDoAluno";
import ExportacaoPersonalizada from "@/components/professor/ExportacaoPersonalizada";
import ModalJustificativa from "@/components/professor/ModalJustificativa";
import {
  Alerta,
  Botao,
  Carregando,
  SeloFaixa,
  SeloStatus,
} from "@/components/ui";
import { api, ApiError, baixarArquivo } from "@/lib/api";
import { dataHora, formatarNota, hms, INFRACAO, plural } from "@/lib/format";
import type {
  AlunoPainel,
  Infracao,
  Membro,
  PlacarLinha,
  QuestaoResumo,
  RelatorioSincronizacao,
  Sala,
  SubmissaoProf,
} from "@/lib/types";
import { useDados } from "@/lib/useDados";

const ORIGEM_TITULO = {
  online: "",
  offline: "Feito sem internet; sincronizado depois",
  pendrive: "Feito sem internet; importado do pendrive",
  automatico:
    "O aluno não entregou: o último código salvo foi enviado pelo sistema no fim do tempo",
} as const;

const th =
  "px-3 py-2 text-left text-xs font-semibold tracking-wide text-slate-500 uppercase";
const td = "px-3 py-2 text-sm";

function Tabela({ children }: { children: React.ReactNode }) {
  return (
    <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
      <table className="min-w-full divide-y divide-slate-200">{children}</table>
    </div>
  );
}

const Vazio = ({ texto }: { texto: string }) => (
  <p className="rounded-lg bg-white p-6 text-center text-slate-500">{texto}</p>
);

// ================================================================== alunos (ao vivo)
export function AbaAlunos({ sala }: { sala: Sala }) {
  const {
    dados: alunos,
    erro,
    recarregar,
  } = useDados<AlunoPainel[]>(`/professor/salas/${sala.id}/alunos`, 5000);
  const [acaoErro, setAcaoErro] = useState<string | null>(null);
  const [acaoOk, setAcaoOk] = useState<string | null>(null);
  const [reentrada, setReentrada] = useState<{
    codigo_reentrada: string;
    expira_em: string;
    aluno: string;
  } | null>(null);
  // Ação com justificativa em andamento (bloquear ou encerrar a prova de um aluno).
  const [justificando, setJustificando] = useState<{ aluno: AlunoPainel; acao: "bloquear" | "encerrar" } | null>(null);
  // Envios do aluno (com o código de cada tentativa) e a avaliação da equipe.
  const [vendo, setVendo] = useState<AlunoPainel | null>(null);
  // Maratona encerrada: as ações sobre os alunos ficam bloqueadas (reabrir a prova libera).
  const encerrada = sala.situacao === "encerrada";

  async function encerrarDoAluno(a: AlunoPainel, motivo: string, zerar: boolean) {
    const r = await api<{ enviados: number }>("professor", `/professor/salas/${sala.id}/alunos/${a.id}/encerrar`, {
      method: "POST",
      body: { motivo, zerar },
    });
    setJustificando(null);
    setAcaoErro(null);
    setAcaoOk(
      `Prova de ${a.nome_completo} encerrada${zerar ? " e nota zerada" : ""}. ${plural(r.enviados, "código enviado", "códigos enviados")} automaticamente.`,
    );
    await recarregar();
  }

  async function bloquear(a: AlunoPainel, motivo: string, zerar: boolean) {
    await api("professor", `/professor/salas/${sala.id}/alunos/${a.id}/bloquear`, {
      method: "POST",
      body: { motivo, zerar },
    });
    setJustificando(null);
    setAcaoErro(null);
    setAcaoOk(
      `${a.nome_completo} foi bloqueado${zerar ? " e teve a nota zerada" : ""}. A tela dele muda em até 5 s e mostra a justificativa.`,
    );
    await recarregar();
  }

  async function acao(alunoId: number, nome: string) {
    setAcaoErro(null);
    try {
      const r = await api<{
        codigo_reentrada?: string;
        expira_em?: string;
        aluno?: string;
      }>("professor", `/professor/salas/${sala.id}/alunos/${alunoId}/${nome}`, {
        method: "POST",
      });
      if (r?.codigo_reentrada)
        setReentrada(
          r as { codigo_reentrada: string; expira_em: string; aluno: string },
        );
      const quem =
        alunos?.find((x) => x.id === alunoId)?.nome_completo ?? "Aluno";
      const msgs: Record<string, string> = {
        liberar: `${quem} foi liberado. A prova volta assim que ele clicar em "continuar" (em até 5 s, se a sala exige sua liberação).`,
        desbloquear: `${quem} foi desbloqueado. A prova dele volta sozinha em até 5 s.`,
      };
      setAcaoOk(msgs[nome] ?? null);
      await recarregar();
    } catch (err) {
      setAcaoErro(err instanceof ApiError ? err.message : "Erro");
    }
  }

  if (!alunos) return erro ? <Alerta>{erro}</Alerta> : <Carregando />;
  if (alunos.length === 0)
    return (
      <Vazio texto="Nenhum aluno entrou ainda. Projete o código da sala para a turma." />
    );

  const pausados = alunos.filter((a) => a.pausado && !a.bloqueado).length;

  return (
    <div className="space-y-3">
      {reentrada && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-md rounded-xl bg-white p-6 text-center shadow-2xl">
            <h3 className="text-lg font-bold">Código de reentrada</h3>
            <p className="mt-1 text-sm text-slate-600">
              Entregue <strong>pessoalmente</strong> a {reentrada.aluno}. Vale
              uma vez, até{" "}
              {new Date(reentrada.expira_em).toLocaleTimeString("pt-BR", {
                hour: "2-digit",
                minute: "2-digit",
              })}
              .
            </p>
            <div className="my-5 font-mono text-5xl font-black tracking-[0.3em] text-sky-800">
              {reentrada.codigo_reentrada}
            </div>
            <p className="text-xs text-slate-500">
              O aluno entra normalmente (código, senha e mesmo RA) e digita este
              código. O outro computador dele é desconectado.
            </p>
            <Botao className="mt-5" onClick={() => setReentrada(null)}>
              Fechar
            </Botao>
          </div>
        </div>
      )}
      {acaoErro && <Alerta>{acaoErro}</Alerta>}
      {acaoOk && <Alerta tipo="sucesso">{acaoOk}</Alerta>}
      {pausados > 0 && (
        <Alerta tipo="info">
          {plural(
            pausados,
            "aluno com a prova pausada",
            "alunos com a prova pausada",
          )}{" "}
          por infração
          {sala.exigir_liberacao_professor ? " aguardando sua liberação." : "."}
        </Alerta>
      )}
      {encerrada && (
        <Alerta tipo="info">
          A maratona foi encerrada: as ações sobre os alunos estão bloqueadas. Para liberar, use{" "}
          <strong>Reabrir prova</strong>.
        </Alerta>
      )}
      <Tabela>
        <thead className="bg-slate-50">
          <tr>
            <th className={th}>{sala.tipo === "equipe" ? "Equipe" : "Aluno"}</th>
            <th className={th}>RA</th>
            <th className={th}>Curso / Período</th>
            <th className={th}>Faixa</th>
            <th className={th}>Resolvidas</th>
            <th className={th} title="Calculada pelas questões aceitas">Nota auto.</th>
            <th className={th} title="Nota dada pela equipe depois de revisar os envios">Nota prof.</th>
            <th className={th}>Envios</th>
            <th className={th}>Infrações</th>
            <th className={th}>Situação</th>
            <th className={th}>Ações</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {alunos.map((a) => (
            <tr
              key={a.id}
              className={
                a.bloqueado ? "bg-red-50" : a.pausado ? "bg-amber-50" : ""
              }
            >
              <td className={td}>
                <span
                  className={`mr-2 inline-block h-2 w-2 rounded-full ${a.online ? "bg-emerald-500" : "bg-slate-300"}`}
                  title={a.online ? "online" : "offline"}
                />
                <button
                  type="button"
                  onClick={() => setVendo(a)}
                  title="Ver os envios (com o código de cada tentativa) e avaliar"
                  className="text-left font-medium text-sky-800 hover:underline"
                >
                  {a.nome_completo}
                </button>
                {!!a.membros?.length && <ListaMembros membros={a.membros} comRa={false} />}
              </td>
              <td className={`${td} font-mono`}>
                {a.membros?.length ? a.membros.map((m) => <span key={m.ra} className="block">{m.ra}</span>) : a.ra}
              </td>
              <td className={td}>
                {a.membros?.length
                  ? a.membros.map((m) => (
                      <span key={m.ra} className="block whitespace-nowrap">
                        {m.curso} · {m.periodo}º
                      </span>
                    ))
                  : `${a.curso} · ${a.periodo}º`}
              </td>
              <td className={td}>
                <SeloFaixa faixa={a.faixa} preta={a.faixa_preta} />
              </td>
              <td className={`${td} font-semibold`}>{a.resolvidas}</td>
              <td className={`${td} font-bold`}>{formatarNota(a.nota)}</td>
              <td className={td}>
                <button
                  type="button"
                  onClick={() => setVendo(a)}
                  title={a.nota_professor_obs ?? "Avaliar os envios deste aluno"}
                  className={`rounded px-2 py-0.5 text-sm font-bold ring-1 ${
                    a.zerado
                      ? "bg-red-100 text-red-800 ring-red-300"
                      : a.nota_professor != null
                        ? "bg-emerald-50 text-emerald-800 ring-emerald-200"
                        : "font-normal text-slate-400 ring-slate-200 hover:bg-slate-50"
                  }`}
                >
                  {a.nota_professor != null ? formatarNota(a.nota_professor) : "avaliar"}
                  {a.zerado && <span className="ml-1 text-[10px] uppercase">zerado</span>}
                </button>
              </td>
              <td className={td}>{a.tentativas}</td>
              <td
                className={`${td} ${a.total_infracoes ? "font-bold text-red-700" : ""}`}
              >
                {a.total_infracoes}
              </td>
              <td className={td}>
                {a.encerrado_pela_equipe ? (
                  <>
                    <span className="font-semibold text-red-700">Encerrada pela equipe</span>
                    {a.motivo_encerramento && (
                      <span className="block max-w-56 text-xs whitespace-normal text-slate-500" title={a.motivo_encerramento}>
                        {a.motivo_encerramento}
                      </span>
                    )}
                  </>
                ) : a.bloqueado ? (
                  <>
                    <span className="font-semibold text-red-700">{encerrada ? "Bloqueado até o fim" : "Bloqueado"}</span>
                    {a.motivo_bloqueio && (
                      <span className="block max-w-56 text-xs whitespace-normal text-slate-500" title={a.motivo_bloqueio}>
                        {a.motivo_bloqueio}
                      </span>
                    )}
                  </>
                ) : a.finalizado_em ? (
                  <span
                    className="font-semibold text-emerald-700"
                    title={dataHora(a.finalizado_em)}
                  >
                    Finalizou ✓
                  </span>
                ) : encerrada ? (
                  // A maratona acabou e ele não entregou: a prova foi fechada no fim do tempo
                  // (o último código salvo de cada questão é enviado automaticamente).
                  <span className="font-semibold text-slate-600" title="O último código salvo de cada questão foi enviado automaticamente">
                    Encerrada no fim do tempo
                  </span>
                ) : a.pausado ? (
                  "Pausado"
                ) : (
                  "Fazendo a prova"
                )}
                {a.reentrada_liberada && (
                  <span className="block text-xs text-sky-700">
                    código de reentrada ativo
                  </span>
                )}
              </td>
              <td className={`${td} whitespace-nowrap`}>
                <div className="flex gap-1">
                  {a.pausado && !a.bloqueado && (
                    <Botao
                      variante="sucesso"
                      className="px-2 py-1 text-xs"
                      disabled={encerrada || !!a.finalizado_em}
                      title={encerrada ? MOTIVO_ENCERRADA : a.finalizado_em ? "O aluno já finalizou a prova" : undefined}
                      onClick={() => acao(a.id, "liberar")}
                    >
                      Liberar
                    </Botao>
                  )}
                  {a.bloqueado ? (
                    <Botao
                      variante="secundario"
                      className="px-2 py-1 text-xs"
                      disabled={encerrada}
                      title={encerrada ? MOTIVO_ENCERRADA : undefined}
                      onClick={() => acao(a.id, "desbloquear")}
                    >
                      Desbloquear
                    </Botao>
                  ) : (
                    <Botao
                      variante="perigo"
                      className="px-2 py-1 text-xs"
                      disabled={encerrada || !!a.finalizado_em}
                      title={encerrada ? MOTIVO_ENCERRADA : a.finalizado_em ? "O aluno já finalizou a prova" : undefined}
                      onClick={() => setJustificando({ aluno: a, acao: "bloquear" })}
                    >
                      Bloquear
                    </Botao>
                  )}
                  <Botao
                    variante="fantasma"
                    className="px-2 py-1 text-xs"
                    disabled={encerrada}
                    title={
                      encerrada
                        ? MOTIVO_ENCERRADA
                        : "Aluno trocou de computador/navegador: gera um código de uso único para ele entrar de novo"
                    }
                    onClick={() => acao(a.id, "reentrada")}
                  >
                    Reentrada
                  </Botao>
                  {!a.finalizado_em && sala.situacao === "em_andamento" && (
                    <Botao
                      variante="fantasma"
                      className="px-2 py-1 text-xs text-red-600! hover:bg-red-50"
                      title="Termina a prova só deste aluno, enviando o último código salvo de cada questão"
                      onClick={() => setJustificando({ aluno: a, acao: "encerrar" })}
                    >
                      Encerrar prova
                    </Botao>
                  )}
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </Tabela>
      {justificando?.acao === "bloquear" && (
        <ModalJustificativa
          titulo={`Bloquear ${justificando.aluno.nome_completo}`}
          descricao={
            <>
              O aluno sai da prova até alguém desbloquear. Se ninguém desbloquear, a prova dele é enviada e fechada no
              fim do tempo. <strong>A justificativa aparece para o aluno</strong> e fica registrada na auditoria.
            </>
          }
          rotuloConfirmar="Bloquear aluno"
          onCancelar={() => setJustificando(null)}
          onConfirmar={(motivo, zerar) => bloquear(justificando.aluno, motivo, zerar)}
        />
      )}
      {justificando?.acao === "encerrar" && (
        <ModalJustificativa
          titulo={`Encerrar a prova de ${justificando.aluno.nome_completo}`}
          descricao={
            <>
              A prova deste aluno termina agora. O <b>último código salvo</b> de cada questão não resolvida é enviado
              automaticamente{justificando.aluno.bloqueado ? " e ele sai do bloqueio para ver o resultado" : ""}.{" "}
              <b>Isso não pode ser desfeito.</b> A justificativa aparece para o aluno e fica na auditoria.
            </>
          }
          rotuloConfirmar="Encerrar prova do aluno"
          onCancelar={() => setJustificando(null)}
          onConfirmar={(motivo, zerar) => encerrarDoAluno(justificando.aluno, motivo, zerar)}
        />
      )}
      {vendo && (
        <EnviosDoAluno
          sala={sala}
          aluno={{ id: vendo.id, nome: vendo.nome_completo, ra: vendo.ra }}
          onAvaliado={() => void recarregar()}
          onFechar={() => setVendo(null)}
        />
      )}
    </div>
  );
}

const MOTIVO_ENCERRADA = "A maratona foi encerrada: as ações estão bloqueadas. Reabra a prova para liberar.";

// ================================================================== placar
/** Integrantes de uma equipe, embaixo do nome dela. */
function ListaMembros({ membros, comRa = true }: { membros: Membro[]; comRa?: boolean }) {
  return (
    <ul className="mt-0.5 text-xs font-normal text-slate-500">
      {membros.map((m) => (
        <li key={m.ra}>
          {m.nome_completo} {comRa && <span className="font-mono text-slate-400">{m.ra}</span>}
        </li>
      ))}
    </ul>
  );
}

export function AbaPlacar({ sala }: { sala: Sala }) {
  const { dados: placar, erro } = useDados<PlacarLinha[]>(
    `/professor/salas/${sala.id}/placar`,
    10_000,
  );
  const [vendo, setVendo] = useState<{
    aluno: PlacarLinha;
    questaoId?: number;
  } | null>(null);
  const aquecimento = sala.primeira_aquecimento && sala.questoes.length > 1 ? 1 : null; // não vale nota
  const classe = sala.tipo === "classe"; // classe: sem classificação nem penalidade
  if (!placar) return erro ? <Alerta>{erro}</Alerta> : <Carregando />;
  if (placar.length === 0) return <Vazio texto="Sem participantes ainda." />;
  return (
    <>
      <p className="mb-2 text-xs text-slate-500">
        Clique numa célula ou no nome do aluno para ver os envios dele.
      </p>
      <Tabela>
        <thead className="bg-slate-50">
          <tr>
            {!classe && <th className={th}>#</th>}
            <th className={th}>{sala.tipo === "equipe" ? "Equipe" : "Aluno"}</th>
            <th className={th}>Faixa</th>
            {sala.questoes.map((q) => (
              <th
                key={q.questao_id}
                className={`${th} text-center`}
                title={aquecimento === q.numero ? `${q.titulo} (aquecimento: não vale nota)` : q.titulo}
              >
                {q.numero}
                {aquecimento === q.numero && <span className="block text-[9px] font-normal normal-case">aquec.</span>}
              </th>
            ))}
            <th className={`${th} text-center`}>Resolvidas</th>
            <th className={`${th} text-center`}>Nota</th>
            {!classe && <th className={th}>Penalidade</th>}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {placar.map((l) => (
            <tr key={l.aluno_id}>
              {!classe && <td className={`${td} font-bold`}>{l.posicao}º</td>}
              <td className={td}>
                <button
                  type="button"
                  className="text-left hover:text-sky-700 hover:underline"
                  onClick={() => setVendo({ aluno: l })}
                  title={`Ver os envios de ${l.nome_completo}`}
                >
                  {l.nome_completo}
                </button>{" "}
                {l.membros?.length ? (
                  <ListaMembros membros={l.membros} />
                ) : (
                  <span className="font-mono text-xs text-slate-400">{l.ra}</span>
                )}
              </td>
              <td className={td}>
                <SeloFaixa faixa={l.faixa} preta={l.faixa_preta} />
              </td>
              {l.questoes.map((q) => (
                <td key={q.numero} className="px-1 py-1 text-center">
                  <button
                    type="button"
                    className="w-full rounded hover:ring-2 hover:ring-sky-400"
                    aria-label={`Envios de ${l.nome_completo} na questão ${q.numero}`}
                    onClick={() =>
                      setVendo({
                        aluno: l,
                        questaoId: sala.questoes.find(
                          (x) => x.numero === q.numero,
                        )?.questao_id,
                      })
                    }
                  >
                    {!q.aceita && (q.percentual ?? 0) > 0 ? (
                      <div
                        className="rounded bg-amber-400 px-2 py-1 text-xs font-bold text-amber-950"
                        title="Acerto parcial (melhor envio)"
                      >
                        {q.percentual}%
                        <div className="font-normal">{q.tentativas} env.</div>
                      </div>
                    ) : q.aceita ? (
                      <div className="rounded bg-emerald-500 px-2 py-1 text-xs font-bold text-white">
                        {hms(q.segundos)}
                        <div className="font-normal">{q.tentativas} env.</div>
                      </div>
                    ) : q.tentativas ? (
                      <div className="rounded bg-red-100 px-2 py-1 text-xs font-bold text-red-700">
                        -{q.tentativas}
                      </div>
                    ) : (
                      <span className="text-slate-300">·</span>
                    )}
                  </button>
                </td>
              ))}
              <td className={`${td} text-center text-lg font-black`}>
                {l.resolvidas}
              </td>
              <td
                className={`${td} text-center text-lg font-black text-sky-800`}
              >
                {formatarNota(l.nota)}
              </td>
              {!classe && <td className={`${td} font-mono`}>{hms(l.penalidade_s)}</td>}
            </tr>
          ))}
        </tbody>
      </Tabela>
      {vendo && (
        <EnviosDoAluno
          sala={sala}
          aluno={{
            id: vendo.aluno.aluno_id,
            nome: vendo.aluno.nome_completo,
            ra: vendo.aluno.ra,
          }}
          questaoInicial={vendo.questaoId}
          onFechar={() => setVendo(null)}
        />
      )}
    </>
  );
}

// ================================================================== envios
export function AbaEnvios({ sala }: { sala: Sala }) {
  const { dados: envios, erro } = useDados<SubmissaoProf[]>(
    `/professor/salas/${sala.id}/submissoes`,
    10_000,
  );
  const [aberto, setAberto] = useState<number | null>(null);
  if (!envios) return erro ? <Alerta>{erro}</Alerta> : <Carregando />;
  if (envios.length === 0) return <Vazio texto="Nenhum envio ainda." />;
  return (
    <Tabela>
      <thead className="bg-slate-50">
        <tr>
          <th className={th}>Quando</th>
          <th className={th}>Aluno</th>
          <th className={th}>Questão</th>
          <th className={th}>Tentativa</th>
          <th className={th}>Status</th>
          <th className={th}>Casos</th>
          <th className={th}>Tempo gasto</th>
          <th className={th}>Execução</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-slate-100">
        {envios.map((s) => (
          <Fragment key={s.id}>
            <tr
              className="cursor-pointer hover:bg-slate-50 focus:bg-sky-50 focus:outline-none"
              tabIndex={0}
              aria-expanded={aberto === s.id}
              onClick={() => setAberto(aberto === s.id ? null : s.id)}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  setAberto(aberto === s.id ? null : s.id);
                }
              }}
            >
              <td className={td}>{dataHora(s.criado_em)}</td>
              <td className={td}>{s.aluno_nome}</td>
              <td className={td}>
                {s.questao_numero} · {s.questao_titulo}
              </td>
              <td className={td}>{s.tentativa}ª</td>
              <td className={td}>
                <SeloStatus status={s.status} />
                {s.origem !== "online" && (
                  <span
                    className={`ml-1 rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase ${
                      s.origem === "automatico"
                        ? "bg-violet-100 text-violet-800"
                        : "bg-amber-100 text-amber-800"
                    }`}
                    title={ORIGEM_TITULO[s.origem]}
                  >
                    {s.origem === "automatico" ? "automático" : s.origem}
                  </span>
                )}
              </td>
              <td className={td}>
                {s.casos_aprovados}/{s.casos_total}
              </td>
              <td className={`${td} font-mono`}>
                {hms(s.segundos_desde_inicio)}
              </td>
              <td className={td}>{s.tempo_execucao_ms ?? "—"} ms</td>
            </tr>
            {aberto === s.id && (
              <tr>
                <td colSpan={8} className="bg-slate-50 p-3">
                  <pre className="max-h-96 overflow-auto rounded bg-slate-900 p-3 font-mono text-xs text-slate-100">
                    {s.codigo}
                  </pre>
                  {s.stderr && (
                    <pre className="mt-2 max-h-48 overflow-auto rounded bg-red-950 p-3 font-mono text-xs text-red-200">
                      {s.stderr}
                    </pre>
                  )}
                </td>
              </tr>
            )}
          </Fragment>
        ))}
      </tbody>
    </Tabela>
  );
}

// ================================================================== infrações
export function AbaInfracoes({ sala }: { sala: Sala }) {
  const { dados: infr, erro } = useDados<Infracao[]>(
    `/professor/salas/${sala.id}/infracoes`,
    10_000,
  );
  if (!infr) return erro ? <Alerta>{erro}</Alerta> : <Carregando />;
  if (infr.length === 0) return <Vazio texto="Nenhuma infração registrada." />;
  return (
    <Tabela>
      <thead className="bg-slate-50">
        <tr>
          <th className={th}>Quando</th>
          <th className={th}>Aluno</th>
          <th className={th}>RA</th>
          <th className={th}>Tipo</th>
          <th className={th}>Detalhes</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-slate-100">
        {infr.map((i) => (
          <tr key={i.id}>
            <td className={`${td} whitespace-nowrap`}>
              {new Date(i.criado_em).toLocaleTimeString("pt-BR")}
            </td>
            <td className={td}>{i.aluno_nome}</td>
            <td className={`${td} font-mono`}>{i.aluno_ra}</td>
            <td className={`${td} font-semibold text-red-700`}>
              {INFRACAO[i.tipo]}
            </td>
            <td className={`${td} text-slate-500`}>{i.detalhes}</td>
          </tr>
        ))}
      </tbody>
    </Tabela>
  );
}

// ================================================================== questões da prova
export function AbaQuestoes({
  sala,
  onAlterada,
}: {
  sala: Sala;
  onAlterada: (s: Sala) => void;
}) {
  const { dados: banco } = useDados<QuestaoResumo[]>("/professor/questoes");
  const [selecionadas, setSelecionadas] = useState<number[]>(
    sala.questoes.map((q) => q.questao_id),
  );
  const [msg, setMsg] = useState<{
    tipo: "erro" | "sucesso";
    texto: string;
  } | null>(null);
  const [salvando, setSalvando] = useState(false);

  if (!banco) return <Carregando />;
  const porId = new Map(banco.map((q) => [q.id, q]));
  const disponiveis = banco.filter((q) => !selecionadas.includes(q.id));
  const mover = (i: number, d: number) => {
    const n = [...selecionadas];
    [n[i], n[i + d]] = [n[i + d], n[i]];
    setSelecionadas(n);
  };

  async function salvar() {
    setSalvando(true);
    setMsg(null);
    try {
      const s = await api<Sala>(
        "professor",
        `/professor/salas/${sala.id}/questoes`,
        {
          method: "PUT",
          body: { questao_ids: selecionadas },
        },
      );
      onAlterada(s);
      setMsg({ tipo: "sucesso", texto: "Prova atualizada." });
    } catch (err) {
      setMsg({
        tipo: "erro",
        texto: err instanceof ApiError ? err.message : "Erro",
      });
    } finally {
      setSalvando(false);
    }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <div>
        <h3 className="mb-2 font-semibold">Na prova (na ordem: 1, 2, 3...)</h3>
        {sala.primeira_aquecimento && selecionadas.length > 1 && (
          <p className="mb-2 text-xs text-amber-700">A 1ª questão é de aquecimento: não entra na nota nem nas resolvidas.</p>
        )}
        {sala.embaralhar_questoes && (
          <p className="mb-2 text-xs text-slate-500">
            Questões embaralhadas: a 1ª é sempre a primeira para todos; as
            demais aparecem numa ordem diferente para cada aluno. O placar e os
            relatórios usam a numeração desta lista.
          </p>
        )}
        {selecionadas.length === 0 && (
          <Vazio texto="Nenhuma questão selecionada." />
        )}
        <ol className="space-y-2">
          {selecionadas.map((id, i) => (
            <li
              key={id}
              className="flex items-center gap-2 rounded-md border border-slate-200 bg-white px-3 py-2"
            >
              <span className="w-6 font-black text-sky-700">{i + 1}</span>
              <span className="flex-1 text-sm">
                {porId.get(id)?.titulo ?? `#${id}`}
              </span>
              <button
                className="px-1 text-slate-400 hover:text-slate-800 disabled:opacity-30"
                disabled={i === 0}
                onClick={() => mover(i, -1)}
                aria-label="Subir"
              >
                ↑
              </button>
              <button
                className="px-1 text-slate-400 hover:text-slate-800 disabled:opacity-30"
                disabled={i === selecionadas.length - 1}
                onClick={() => mover(i, 1)}
                aria-label="Descer"
              >
                ↓
              </button>
              <button
                className="px-1 text-red-500 hover:text-red-700"
                onClick={() =>
                  setSelecionadas(selecionadas.filter((x) => x !== id))
                }
                aria-label="Remover"
              >
                ✕
              </button>
            </li>
          ))}
        </ol>
        <div className="mt-4 flex items-center gap-3">
          <Botao onClick={salvar} carregando={salvando}>
            Salvar prova
          </Botao>
          {msg && <Alerta tipo={msg.tipo}>{msg.texto}</Alerta>}
        </div>
        {sala.situacao === "em_andamento" && (
          <p className="mt-3 text-xs text-amber-700">
            Atenção: a prova está em andamento; mudanças aparecem para os alunos
            imediatamente.
          </p>
        )}
      </div>
      <div>
        <h3 className="mb-2 font-semibold">Banco de questões</h3>
        {banco.length === 0 && <Vazio texto="Seu banco está vazio." />}
        <ul className="space-y-2">
          {disponiveis.map((q) => (
            <li
              key={q.id}
              className="flex items-center gap-2 rounded-md border border-dashed border-slate-300 bg-white px-3 py-2"
            >
              <span className="flex-1 text-sm">
                {q.titulo}
                <span className="ml-2 text-xs text-slate-400">
                  {q.total_casos} casos · {q.limite_tempo_ms} ms
                </span>
              </span>
              {q.rascunho ? (
                <span
                  className="text-xs text-violet-700"
                  title="Publique a questão no banco de questões para usá-la numa sala"
                >
                  rascunho
                </span>
              ) : (
                <Botao
                  variante="secundario"
                  className="px-2 py-1 text-xs"
                  disabled={selecionadas.length >= 50}
                  onClick={() => setSelecionadas([...selecionadas, q.id])}
                >
                  + Adicionar
                </Botao>
              )}
            </li>
          ))}
        </ul>
        <Link
          href="/professor/questoes/nova"
          className="mt-3 inline-block text-sm text-sky-700 hover:underline"
        >
          + Criar nova questão
        </Link>
      </div>
    </div>
  );
}

// ================================================================== relatórios
export function AbaRelatorios({ sala }: { sala: Sala }) {
  const [erro, setErro] = useState<string | null>(null);
  const [baixando, setBaixando] = useState<string | null>(null);
  async function baixar(caminho: string, nome: string) {
    setErro(null);
    setBaixando(nome);
    try {
      await baixarArquivo(`/professor/salas/${sala.id}/${caminho}`, nome);
    } catch (err) {
      setErro(err instanceof ApiError ? err.message : "Erro ao baixar");
    } finally {
      setBaixando(null);
    }
  }
  const itens = [
    {
      caminho: "notas.csv",
      nome: `notas-${sala.codigo}.csv`,
      titulo: "Notas finais (CSV)",
      desc: "Uma linha por aluno, na ordem da classificação: resolvidas, nota automática, nota do professor e situação.",
    },
    {
      caminho: "relatorio.csv",
      nome: `relatorio-${sala.codigo}.csv`,
      titulo: "Histórico completo (CSV)",
      desc: "Todas as tentativas: nome, RA, curso, período, faixa, código, status e tempo gasto. Abre no Excel.",
    },
    {
      caminho: "relatorio.pdf",
      nome: `relatorio-${sala.codigo}.pdf`,
      titulo: "Relatório (PDF)",
      desc: "Classificação + histórico de cada aluno com o código de cada tentativa e as infrações.",
    },
    {
      caminho: "infracoes.csv",
      nome: `infracoes-${sala.codigo}.csv`,
      titulo: "Infrações (CSV)",
      desc: "Registro do anti-cheat: quem, quando e o quê.",
    },
  ];
  return (
    <div className="space-y-3">
      {erro && <Alerta>{erro}</Alerta>}
      {sala.situacao !== "encerrada" && (
        <Alerta tipo="info">
          A prova ainda não terminou: os relatórios mostram os dados até agora.
        </Alerta>
      )}
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {itens.map((i) => (
          <div
            key={i.caminho}
            className="flex flex-col rounded-lg border border-slate-200 bg-white p-4"
          >
            <h3 className="font-semibold">{i.titulo}</h3>
            <p className="mt-1 flex-1 text-sm text-slate-500">{i.desc}</p>
            <Botao
              className="mt-4"
              variante="secundario"
              carregando={baixando === i.nome}
              onClick={() => baixar(i.caminho, i.nome)}
            >
              Baixar
            </Botao>
          </div>
        ))}
      </div>
      <ExportacaoPersonalizada sala={sala} />
    </div>
  );
}

// ================================================================== pendrive (alunos que ficaram sem internet)
export function AbaPendrive({ sala }: { sala: Sala }) {
  const [relatorios, setRelatorios] = useState<
    { arquivo: string; rel?: RelatorioSincronizacao; erro?: string }[]
  >([]);
  const [importando, setImportando] = useState(false);

  async function importar(arquivos: FileList | null) {
    if (!arquivos?.length) return;
    setImportando(true);
    for (const arquivo of Array.from(arquivos)) {
      try {
        if (arquivo.size > 8 * 1024 * 1024)
          throw new Error("Arquivo grande demais");
        const pacote = JSON.parse(await arquivo.text());
        if (
          !pacote ||
          typeof pacote !== "object" ||
          Array.isArray(pacote) ||
          !("eventos" in pacote)
        ) {
          throw new SyntaxError("não é um arquivo da maratona");
        }
        const rel = await api<RelatorioSincronizacao>(
          "professor",
          `/professor/salas/${sala.id}/importar`,
          { body: pacote },
        );
        setRelatorios((r) => [{ arquivo: arquivo.name, rel }, ...r]);
      } catch (err) {
        const erro =
          err instanceof ApiError
            ? err.message
            : err instanceof SyntaxError
              ? "Não é um arquivo da maratona"
              : String(err);
        setRelatorios((r) => [{ arquivo: arquivo.name, erro }, ...r]);
      }
    }
    setImportando(false);
  }

  return (
    <div className="space-y-4">
      <div className="rounded-lg border border-slate-200 bg-white p-5">
        <h3 className="font-semibold">
          Importar dados de aluno que ficou sem internet
        </h3>
        <ol className="mt-2 list-decimal space-y-1 pl-5 text-sm text-slate-600">
          <li>
            No computador do aluno, clique em{" "}
            <strong>“Gerar arquivo para o professor (pendrive)”</strong>.
          </li>
          <li>
            Copie o arquivo <code>maratona-sala…-RA….json</code> para o
            pendrive.
          </li>
          <li>
            Selecione o(s) arquivo(s) abaixo. Cada envio é julgado no servidor e
            entra no placar como <em>pendrive</em>.
          </li>
        </ol>
        <p className="mt-2 text-xs text-slate-500">
          Seguro: o arquivo é assinado com a chave do aluno e encadeado por
          hash. Arquivo alterado, de outro aluno ou com envios feitos depois do
          fim da prova é rejeitado. Importar o mesmo arquivo de novo não duplica
          nada.
        </p>
        <label className="mt-4 inline-flex cursor-pointer items-center gap-2 rounded-md bg-sky-700 px-4 py-2 text-sm font-semibold text-white hover:bg-sky-800">
          {importando
            ? "Importando e julgando..."
            : "Selecionar arquivo(s) do pendrive"}
          <input
            type="file"
            accept=".json,application/json"
            multiple
            className="hidden"
            disabled={importando}
            aria-label="Arquivos do pendrive"
            onChange={(e) => {
              void importar(e.target.files);
              e.target.value = "";
            }}
          />
        </label>
      </div>

      {relatorios.map(({ arquivo, rel, erro }, i) => (
        <div
          key={i}
          className={`rounded-lg border p-4 ${erro ? "border-red-200 bg-red-50" : "border-emerald-200 bg-white"}`}
        >
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <span className="font-mono text-sm">{arquivo}</span>
            {rel && (
              <span className="text-sm">
                <strong>{rel.aluno_nome}</strong> ·{" "}
                {plural(
                  rel.aceitos,
                  "registro importado",
                  "registros importados",
                )}
              </span>
            )}
          </div>
          {erro && (
            <p className="mt-1 text-sm font-semibold text-red-700">
              Rejeitado: {erro}
            </p>
          )}
          {rel?.interrompido && <Alerta>{rel.interrompido}</Alerta>}
          {rel && (
            <table className="mt-3 min-w-full text-sm">
              <tbody className="divide-y divide-slate-100">
                {rel.itens.map((it) => (
                  <tr key={it.seq}>
                    <td className="py-1 pr-3 text-slate-400">#{it.seq}</td>
                    <td className="py-1 pr-3">
                      {it.tipo === "envio"
                        ? `Envio · questão ${it.questao_numero ?? "?"}`
                        : "Infração"}
                    </td>
                    <td className="py-1 pr-3">
                      {it.resultado === "aceito" ? (
                        it.status ? (
                          <SeloStatus status={it.status} />
                        ) : (
                          <span className="text-emerald-700">registrada</span>
                        )
                      ) : it.resultado === "duplicado" ? (
                        <span className="text-slate-500">já importado</span>
                      ) : (
                        <span className="text-red-700">
                          rejeitado: {it.motivo}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      ))}
    </div>
  );
}
