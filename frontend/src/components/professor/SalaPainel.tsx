"use client";

import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import BotaoCopiar from "@/components/BotaoCopiar";
import Cronometro from "@/components/Cronometro";
import { ListaAuditoria } from "@/components/professor/Auditoria";
import { AbaAlunos, AbaEnvios, AbaInfracoes, AbaPendrive, AbaPlacar, AbaQuestoes, AbaRelatorios } from "@/components/professor/abas";
import { useConfirmar } from "@/components/Modal";
import FormSala from "@/components/professor/FormSala";
import { Alerta, Botao, Carregando, SeloSituacao, SeloTipo } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useEquipe } from "@/lib/equipe";
import { dataHora, duracaoLegivel, plural } from "@/lib/format";
import type { Sala } from "@/lib/types";
import { useDados } from "@/lib/useDados";

const ABAS = [
  ["alunos", "Alunos ao vivo"],
  ["placar", "Placar"],
  ["envios", "Envios"],
  ["infracoes", "Infrações"],
  ["questoes", "Questões da prova"],
  ["config", "Configuração"],
  ["relatorios", "Relatórios"],
  ["pendrive", "Importar pendrive"],
  ["historico", "Histórico"],
] as const;
type Aba = (typeof ABAS)[number][0];

// Projeção: cada valor num cartão claro com borda (destaca no projetor), para a turma não confundir onde acaba o código e começa a senha.
const CAIXA_PROJECAO =
  "flex flex-col items-center rounded-2xl border-4 border-sky-400 bg-white text-slate-900 px-[clamp(1rem,3vw,2.5rem)] pt-3 pb-5 shadow-2xl shadow-black/40";
const BOTAO_COPIAR_PROJECAO = "mt-3 rounded-md px-3 py-1 text-base font-medium text-sky-700 ring-1 ring-sky-300 hover:bg-sky-50";
const TEXTO_PROJECAO =
  "mt-1 pl-[0.12em] font-mono text-[clamp(2.5rem,9vw,7rem)] leading-none font-black tracking-[0.12em]";

/** Texto pronto para divulgar (WhatsApp, e-mail, Teams). */
function convite(s: Sala): string {
  const endereco = typeof window !== "undefined" ? window.location.origin : "";
  return [
    `Maratona: ${s.nome}`,
    `Acesse: ${endereco}`,
    `Código: ${s.codigo}`,
    `Senha: ${s.senha}`,
    `Início: ${dataHora(s.inicio_em)} (duração: ${duracaoLegivel(s.duracao_minutos)})`,
  ].join("\n");
}

export default function SalaPainel() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { dados: sala, erro, setDados } = useDados<Sala>(`/professor/salas/${id}`, 10_000);
  const [aba, setAba] = useState<Aba>("alunos");
  const [projetando, setProjetando] = useState(false);
  useEffect(() => {
    if (!projetando) return;
    const tecla = (e: KeyboardEvent) => e.key === "Escape" && setProjetando(false);
    window.addEventListener("keydown", tecla);
    return () => window.removeEventListener("keydown", tecla);
  }, [projetando]);
  const [senhaVisivel, setSenhaVisivel] = useState(false);
  const [erroAcao, setErroAcao] = useState<string | null>(null);
  const { confirmar, modalConfirmacao } = useConfirmar();
  const eu = useEquipe();

  if (!sala) return erro ? <Alerta>{erro}</Alerta> : <Carregando />;

  async function duplicar() {
    const ok = await confirmar({
      titulo: "Duplicar maratona",
      mensagem: "Cria uma cópia desta maratona (mesmas questões e regras) com novo código e nova senha. A cópia nasce como rascunho, agendada para amanhã.",
      confirmar: "Duplicar",
    });
    if (!ok) return;
    try {
      const copia = await api<Sala>("professor", `/professor/salas/${id}/duplicar`, { method: "POST" });
      router.push(`/professor/salas/${copia.id}`);
    } catch (err) {
      setErroAcao(err instanceof ApiError ? err.message : "Erro");
    }
  }

  async function excluirSala() {
    const ok = await confirmar({
      titulo: "Excluir maratona?",
      mensagem: (
        <>
          A maratona <b>{sala!.nome}</b> ({sala!.codigo}) será excluída. <b>Isso não pode ser desfeito.</b> As questões continuam no
          banco de questões.
          {sala!.total_alunos > 0 && (
            <span className="mt-3 block rounded-md bg-red-50 p-3 text-red-800 ring-1 ring-red-200">
              Esta sala tem <b>{sala!.total_alunos} aluno(s)</b>: os cadastros, os envios, as notas e as infrações deles também
              serão apagados. Se precisar do histórico, baixe os relatórios antes.
            </span>
          )}
        </>
      ),
      confirmar: "Excluir maratona",
      perigo: true,
    });
    if (!ok) return;
    try {
      await api("professor", `/professor/salas/${id}`, { method: "DELETE" });
      router.replace("/professor");
    } catch (err) {
      setErroAcao(err instanceof ApiError ? err.message : "Erro ao excluir");
    }
  }

  async function acao(caminho: "iniciar" | "encerrar" | "nova-senha" | "publicar") {
    const pergunta =
      caminho === "encerrar"
        ? { titulo: "Encerrar a prova?", mensagem: "A prova termina agora para todos os alunos: ninguém mais consegue enviar.", confirmar: "Encerrar prova", perigo: true }
        : caminho === "iniciar" && sala?.situacao === "encerrada"
          ? {
              titulo: "Reabrir a prova?",
              mensagem: `Ela volta a valer por ${duracaoLegivel(sala.duracao_minutos)} a partir de agora, e quem não entregou poderá continuar.`,
              confirmar: "Reabrir",
            }
          : caminho === "iniciar" && sala?.situacao === "aguardando"
            ? { titulo: "Começar agora?", mensagem: "A prova começa agora, antes do horário marcado.", confirmar: "Começar agora" }
            : caminho === "nova-senha"
              ? {
                  titulo: "Gerar nova senha?",
                  mensagem: "A senha atual deixa de funcionar e não pode ser recuperada. Quem já entrou continua na prova.",
                  confirmar: "Gerar nova senha",
                  perigo: true,
                }
              : null;
    if (pergunta && !(await confirmar(pergunta))) return;
    setErroAcao(null);
    try {
      setDados(await api<Sala>("professor", `/professor/salas/${id}/${caminho}`, { method: "POST" }));
    } catch (err) {
      setErroAcao(err instanceof ApiError ? err.message : "Erro");
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start gap-6 rounded-lg bg-white p-5 shadow-sm ring-1 ring-slate-200">
        <div className="flex-1">
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-bold">{sala.nome}</h1>
            <SeloSituacao situacao={sala.situacao} />
            <SeloTipo tipo={sala.tipo} />
          </div>
          <p className="mt-1 text-sm text-slate-500">
            Início {dataHora(sala.inicio_em)} · {duracaoLegivel(sala.duracao_minutos)} · {sala.max_tentativas} envios/questão ·{" "}
            {plural(sala.questoes.length, "questão", "questões")} · {plural(sala.total_alunos, "aluno", "alunos")}
          </p>
          {sala.rascunho && (
            <p className="mt-2 text-sm text-violet-800">
              <strong>Rascunho:</strong> os alunos ainda não conseguem entrar (código e senha não funcionam). Publique quando a
              prova estiver pronta.
            </p>
          )}
          {sala.situacao === "aguardando" && (
            <p className="mt-2 text-sm text-amber-800">
              Agendada: a entrada dos alunos abre em <strong>{dataHora(sala.abre_em)}</strong> (30 min antes do início).
            </p>
          )}
          {sala.situacao === "em_andamento" && (
            <p className="mt-2 text-sm">
              Termina em <Cronometro alvo={sala.fim_em} offsetMs={0} className="font-bold" />
            </p>
          )}
          {erroAcao && (
            <div className="mt-2">
              <Alerta>{erroAcao}</Alerta>
            </div>
          )}
        </div>
        <div className="flex items-stretch gap-2 rounded-lg bg-slate-900 p-2 text-white">
          <div className="flex flex-col items-center px-2">
            <button onClick={() => setProjetando(true)} className="rounded-md px-2 py-1 text-center hover:bg-slate-800" title="Projetar para a turma">
              <div className="text-[10px] tracking-widest text-slate-400 uppercase">Código</div>
              <div className="font-mono text-2xl font-black tracking-[0.2em] sm:text-3xl sm:tracking-[0.25em]">{sala.codigo}</div>
            </button>
            <BotaoCopiar texto={sala.codigo} titulo="Copiar o código" className="text-[11px] text-sky-300 hover:underline" />
          </div>
          <div className="w-px bg-slate-700" />
          <div className="px-4 py-1 text-center">
            <div className="flex items-center justify-center gap-2 text-[10px] tracking-widest text-slate-400 uppercase">
              Senha
              <button onClick={() => setSenhaVisivel(!senhaVisivel)} className="text-sky-300 normal-case hover:underline">
                {senhaVisivel ? "ocultar" : "mostrar"}
              </button>
            </div>
            <div className="font-mono text-2xl font-black tracking-[0.2em] sm:text-3xl sm:tracking-[0.25em]">
              {senhaVisivel ? sala.senha : "••••••"}
            </div>
            <div className="flex justify-center gap-3">
              <BotaoCopiar texto={sala.senha} titulo="Copiar a senha" className="text-[11px] text-sky-300 hover:underline" />
              <button onClick={() => acao("nova-senha")} className="text-[11px] text-slate-400 hover:text-white">
                gerar nova senha
              </button>
            </div>
          </div>
        </div>
        <div className="flex flex-col gap-2">
          <BotaoCopiar
            texto={convite(sala)}
            rotulo="📋 Copiar convite"
            titulo="Copia endereço, código, senha e horário, prontos para colar no WhatsApp, e-mail ou Teams"
            className="rounded-md bg-white px-4 py-2 text-sm font-medium text-slate-800 ring-1 ring-slate-300 hover:bg-slate-50"
          />
          {sala.situacao !== "em_andamento" && (
            <Botao variante="sucesso" onClick={() => acao("iniciar")}>
              {sala.situacao === "encerrada" ? "↺ Reabrir prova" : "▶ Iniciar agora"}
            </Botao>
          )}
          {sala.rascunho && (
            <Botao onClick={() => acao("publicar")} title="Libera a entrada dos alunos no horário marcado">
              Publicar
            </Botao>
          )}
          <Botao variante="secundario" onClick={duplicar} title="Mesma prova para outra turma">
            Duplicar
          </Botao>
          {(sala.situacao === "em_andamento" || sala.situacao === "aguardando") && (
            <Botao variante="perigo" onClick={() => acao("encerrar")}>
              ■ Encerrar
            </Botao>
          )}
          {/* Admin exclui qualquer sala; professor, só em rascunho; monitor, nenhuma. */}
          {(eu.papel === "admin" || (eu.papel === "professor" && sala.rascunho)) && (
            <Botao variante="fantasma" className="text-red-600! hover:bg-red-50" onClick={excluirSala}>
              Excluir
            </Botao>
          )}
        </div>
      </div>

      <nav className="flex gap-1 overflow-x-auto border-b border-slate-200">
        {ABAS.filter(
          ([chave]) =>
            (chave !== "historico" || eu.papel === "admin") && !(sala.tipo === "classe" && chave === "infracoes"),
        ).map(([chave, rotulo]) => (
          <button
            key={chave}
            onClick={() => setAba(chave)}
            className={`border-b-2 px-4 py-2 text-sm font-medium whitespace-nowrap ${
              aba === chave ? "border-sky-600 text-sky-700" : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            {sala.tipo === "classe" && chave === "placar" ? "Progresso" : rotulo}
          </button>
        ))}
      </nav>

      {aba === "alunos" && <AbaAlunos sala={sala} />}
      {aba === "placar" && <AbaPlacar sala={sala} />}
      {aba === "envios" && <AbaEnvios sala={sala} />}
      {aba === "infracoes" && <AbaInfracoes sala={sala} />}
      {aba === "questoes" && <AbaQuestoes sala={sala} onAlterada={setDados} />}
      {aba === "config" && (
        <div className="rounded-lg bg-white p-5 ring-1 ring-slate-200">
          <FormSala key={sala.id} sala={sala} onSalvo={setDados} />
        </div>
      )}
      {aba === "relatorios" && <AbaRelatorios sala={sala} />}
      {aba === "pendrive" && <AbaPendrive sala={sala} />}
      {aba === "historico" && eu.papel === "admin" && (
        <div className="space-y-3">
          <p className="text-sm text-slate-600">
            Tudo o que a equipe fez nesta sala: quem, quando e de onde. Visível só para administradores; não pode ser editado
            nem apagado.
          </p>
          <ListaAuditoria caminho={`/admin/auditoria?sala_id=${sala.id}`} />
        </div>
      )}

      {modalConfirmacao}

      {projetando && (
        <div
          role="dialog"
          aria-label="Projeção do código e da senha"
          className="fixed inset-0 z-50 flex cursor-pointer flex-col items-center justify-center bg-linear-to-br from-slate-900 via-sky-900 to-slate-900 text-white"
          onClick={() => setProjetando(false)}
        >
          <div className="text-2xl text-sky-200">Acesse</div>
          <div className="mt-2 font-mono text-3xl font-semibold">{typeof window !== "undefined" ? window.location.host : ""}</div>
          <div className="mt-10 text-2xl text-sky-200">e digite</div>
          <div className="mt-6 flex flex-wrap justify-center gap-x-10 gap-y-6 px-4">
            <div className={CAIXA_PROJECAO}>
              <div className="text-xl font-semibold tracking-widest text-sky-700 uppercase">Código</div>
              <div className={TEXTO_PROJECAO}>{sala.codigo}</div>
              <BotaoCopiar texto={sala.codigo} titulo="Copiar o código" className={BOTAO_COPIAR_PROJECAO} />
            </div>
            <div className={CAIXA_PROJECAO}>
              <div className="text-xl font-semibold tracking-widest text-sky-700 uppercase">Senha</div>
              <div className={TEXTO_PROJECAO}>
                {senhaVisivel ? sala.senha : "••••••"}
              </div>
              <BotaoCopiar texto={sala.senha} titulo="Copiar a senha" className={BOTAO_COPIAR_PROJECAO} />
            </div>
          </div>
          <div className="mt-12 text-lg text-sky-200">
            {plural(sala.total_alunos, "aluno", "alunos")} na sala ·{" "}
            {senhaVisivel ? "" : "senha oculta (mostre-a no painel ou dite à turma) · "}clique ou Esc para fechar
          </div>
        </div>
      )}
    </div>
  );
}
