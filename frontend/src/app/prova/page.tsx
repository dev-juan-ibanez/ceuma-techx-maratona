"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import Problema from "@/components/aluno/Problema";
import TelaFinal from "@/components/aluno/TelaFinal";
import Terminal, { type SaidaTerminal } from "@/components/aluno/Terminal";
import Tour, { type PassoTour } from "@/components/aluno/Tour";
import {
  entrarEmTelaCheia,
  suportaTelaCheia,
  useAntiCheat,
} from "@/components/aluno/useAntiCheat";
import Cronometro from "@/components/Cronometro";
import EditorCodigo from "@/components/EditorCodigo";
import { useConfirmar } from "@/components/Modal";
import { Botao, Carregando } from "@/components/ui";
import { api, ApiError, sessao } from "@/lib/api";
import { ehCelularOuTablet } from "@/lib/dispositivo";
import {
  baixarArquivoPendrive,
  esquecerOffline,
  eventosPendentes,
  guardarAncora,
  guardarCredenciaisOffline,
  limparFila,
  montarPacote,
  registrarEvento,
  uuid,
} from "@/lib/offline";
import {
  executarLocal,
  preCarregarPythonLocal,
  veredito,
} from "@/lib/pythonLocal";
import {
  chaveIniciou,
  gravarRascunhoLocal,
  lerRascunhoLocal,
  chaveTour,
  esquecerAluno,
  gravar,
  guardarProvaCache,
  ler,
  lerProvaCache,
} from "@/lib/sessaoAluno";
import { INFRACAO, plural, STATUS } from "@/lib/format";
import type {
  EstadoAluno,
  EstadoAntiCheat,
  Prova,
  QuestaoProva,
  RelatorioSincronizacao,
  ResultadoCaso,
  Submissao,
  TipoInfracao,
} from "@/lib/types";

const semRede = (err: unknown) => err instanceof ApiError && err.status === 0;

const MODELO = "# Python 3.11 — leia com input() e imprima com print()\n\n";
type Pausa = { motivo: string; aguardandoProfessor: boolean } | null;

/** Editor vazio ou só com comentários (o modelo inicial) não vira envio final. */
function temCodigo(texto: string): boolean {
  return texto.split("\n").some((l) => l.trim() && !l.trim().startsWith("#"));
}

function passosDoTour(maxTentativas: number, nQuestoes: number): PassoTour[] {
  return [
    {
      titulo: "Bem-vindo(a) à maratona! 👋",
      texto: (
        <>
          Em um minuto você vai conhecer cada parte da prova. Use <kbd>→</kbd>{" "}
          para avançar ou <kbd>Esc</kbd> para pular.
          <br />
          <strong>Atenção:</strong> o tempo da prova já está correndo.
        </>
      ),
    },
    {
      alvo: "abas",
      titulo: "As questões",
      texto: (
        <>
          São {nQuestoes} questões. Você pode ir e voltar entre elas{" "}
          <strong>na ordem que quiser</strong>: comece pelas mais fáceis! O{" "}
          <span className="text-emerald-600">✓</span> marca as aceitas e o
          número vermelho mostra os envios errados.
        </>
      ),
    },
    {
      alvo: "progresso",
      titulo: "Seu progresso",
      texto:
        "Quantas questões você já resolveu. Quando todas estiverem resolvidas (ou sem envios restantes), a prova termina para você.",
    },
    {
      alvo: "enunciado",
      titulo: "O enunciado",
      texto:
        "Leia com atenção o que o problema pede, o formato da entrada e o formato da saída.",
    },
    {
      alvo: "exemplos",
      titulo: "Testes abertos e testes fechados",
      texto: (
        <>
          Cada questão é corrigida por dois tipos de teste:
          <br />• <strong>Abertos</strong>: são estes exemplos. Você vê a
          entrada e a saída esperada, e o botão <strong>Executar</strong> usa
          esses testes.
          <br />• <strong>Fechados</strong>: são testes internos do juiz. Você{" "}
          <strong>não</strong> vê esses testes; eles só rodam quando você clica
          em <strong>Enviar</strong>.
          <br />A saída do seu programa precisa ser igual à esperada: espaços e
          pontuação contam (maiúsculas e minúsculas, não). Se passar em parte
          dos testes fechados, a questão já conta como acertada, com o
          percentual.
        </>
      ),
    },
    {
      alvo: "editor",
      titulo: "O editor de código",
      texto: (
        <>
          Escreva sua solução em Python aqui. Leia com <code>input()</code> e
          imprima com <code>print()</code>. Seu código fica salvo por questão:
          pode trocar de questão sem perder nada.
        </>
      ),
    },
    {
      alvo: "salvar",
      titulo: "💾 Salvar",
      texto: (
        <>
          Guarda o seu código <strong>no servidor</strong> sem enviar: não gasta
          envio e não vale nota. Serve para não perder nada se o computador
          travar ou se você precisar trocar de computador. O sistema também
          salva sozinho a cada 30 segundos, e o atalho é <kbd>Ctrl</kbd>+
          <kbd>S</kbd>. Quando o tempo acaba sem você entregar, é este código
          salvo que é enviado automaticamente.
        </>
      ),
    },
    {
      alvo: "executar",
      titulo: "▶ Executar (teste à vontade)",
      texto:
        "Roda o seu código nos testes abertos e mostra o resultado. É ilimitado e não gasta envio: use sempre antes de enviar.",
    },
    {
      alvo: "entrada",
      titulo: "Entrada personalizada",
      texto:
        "Marque esta opção para testar com uma entrada criada por você (casos difíceis, números negativos etc.).",
    },
    {
      alvo: "terminal",
      titulo: "O terminal",
      texto: (
        <>
          Aqui aparece o resultado:{" "}
          <span className="font-semibold text-emerald-600">Accepted</span>,{" "}
          <span className="font-semibold text-red-600">Wrong Answer</span> (com
          a saída esperada para comparar) ou o erro do Python.
        </>
      ),
    },
    {
      alvo: "enviar",
      titulo: "Enviar (resposta oficial)",
      texto: (
        <>
          Quando os testes abertos passarem, envie. O juiz roda os testes
          abertos <strong>e os fechados</strong>; a questão só é aceita se
          passar em todos. Você tem{" "}
          <strong>
            {plural(maxTentativas, "envio", "envios")} por questão
          </strong>
          ; o contador fica ao lado do botão.
        </>
      ),
    },
    {
      alvo: "tempo",
      titulo: "O tempo",
      texto: (
        <>
          Tempo restante da maratona. Quando zerar, a prova termina. Se você não
          tiver entregado, o último código de cada questão não resolvida é{" "}
          <strong>enviado automaticamente</strong> (usando um dos envios que
          sobraram).
        </>
      ),
    },
    {
      alvo: "entregar",
      titulo: "Entregar a prova",
      texto:
        "Terminou antes? Entregue aqui. Se resolver todas as questões, a prova é entregue sozinha.",
    },
    {
      titulo: "Regras da prova 🔒",
      texto: (
        <>
          Não troque de aba, não saia da tela cheia, não tire print da tela e
          não abra outros programas: se isso acontecer, a prova será{" "}
          <strong>pausada</strong> e o professor será avisado. Para rever este
          tutorial, clique em <strong>?</strong> no topo. Boa prova!
        </>
      ),
    },
  ];
}

export default function PaginaProva() {
  const router = useRouter();
  const [prova, setProva] = useState<Prova | null>(null);
  const [bloqueado, setBloqueado] = useState(false);
  // Justificativa da equipe ou o motivo do bloqueio automático (vem do /aluno/estado).
  const [motivoBloqueio, setMotivoBloqueio] = useState<string | null>(null);
  const [erroFatal, setErroFatal] = useState<string | null>(null);
  const [offset, setOffset] = useState(0);
  const [iniciada, setIniciada] = useState(false);
  const [pausa, setPausa] = useState<Pausa>(null);
  const [infracoes, setInfracoes] = useState(0);
  const [atual, setAtual] = useState(0);
  const [codigos, setCodigos] = useState<Record<number, string>>({});
  const [terminais, setTerminais] = useState<Record<number, SaidaTerminal>>({});
  const [usarEntrada, setUsarEntrada] = useState(false);
  const [entrada, setEntrada] = useState("");
  const [ocupado, setOcupado] = useState(false);
  // Estado do rascunho de cada questão no servidor.
  const [rascunhos, setRascunhos] = useState<
    Record<number, { sujo?: boolean; salvoEm?: string; aviso?: string }>
  >({});
  // ---- modo offline
  const [online, setOnline] = useState(true);
  const [pendentes, setPendentes] = useState(0);
  const [fimLocal, setFimLocal] = useState(false); // o relógio (sincronizado) chegou ao fim
  const [sincronizado, setSincronizado] =
    useState<RelatorioSincronizacao | null>(null);
  const sincronizandoRef = useRef(false);
  const provaRef = useRef<Prova | null>(null);
  const offsetRef = useRef(0);
  const [modal, setModal] = useState<
    "enviar" | "entregar" | "concluida" | null
  >(null);
  const [tourAberto, setTourAberto] = useState(false);
  const { confirmar: confirmarSaida, modalConfirmacao: modalSairTelaCheia } = useConfirmar();
  const situacaoRef = useRef<string | null>(null);
  const versaoQuestoesRef = useRef<string | null>(null);
  const atualIdRef = useRef<number | null>(null);

  const tratarErroAuth = useCallback((err: unknown): boolean => {
    if (err instanceof ApiError && err.status === 401) {
      sessao.limpar("aluno");
      window.location.replace("/");
      return true;
    }
    if (
      err instanceof ApiError &&
      err.status === 403 &&
      /bloquead/i.test(err.message)
    ) {
      setBloqueado(true);
      return true;
    }
    return false;
  }, []);

  const carregar = useCallback(async () => {
    try {
      const p = await api<Prova>("aluno", "/aluno/prova");
      setOnline(true);
      guardarCredenciaisOffline(p.aluno_id, p.chave_offline, p.ancora);
      setPendentes(eventosPendentes(p.aluno_id).length);
      setOffset(Date.parse(p.agora) - Date.now());
      guardarProvaCache(
        sessao.get("aluno") ?? "",
        p,
        Date.parse(p.agora) - Date.now(),
      );
      situacaoRef.current = p.finalizado_em ? "finalizado" : p.sala.situacao;
      // Recarga (ex.: o professor mudou as questões): continua na MESMA questão, não no mesmo índice.
      const idAberta = atualIdRef.current;
      setProva(p);
      if (idAberta !== null) {
        const i = p.questoes.findIndex((q) => q.id === idAberta);
        setAtual(i >= 0 ? i : 0);
      }
      setCodigos((atuais) => {
        const novos = { ...atuais };
        // Vale o rascunho MAIS RECENTE: o deste navegador ou o salvo no servidor (outro computador).
        for (const q of p.questoes) {
          if (novos[q.id] !== undefined) continue;
          const local = lerRascunhoLocal(p.aluno_id, q.id);
          const servidor = q.rascunho_servidor;
          novos[q.id] =
            servidor && (!local || Date.parse(servidor.atualizado_em) > local.t)
              ? servidor.codigo
              : (local?.codigo ?? MODELO);
        }
        return novos;
      });
      if (p.pausado && !p.finalizado_em) {
        setPausa(
          (x) =>
            x ?? {
              motivo: "Prova pausada por infração",
              aguardandoProfessor: p.sala.exigir_liberacao_professor,
            },
        );
      }
    } catch (err) {
      if (semRede(err) && provaRef.current) {
        setOnline(false); // já temos a prova na tela: segue offline
        return;
      }
      if (semRede(err)) {
        // Reabriu a página sem internet: usa a última cópia da prova guardada neste navegador.
        const cache = lerProvaCache<Prova>(sessao.get("aluno"));
        if (cache) {
          setOnline(false);
          setOffset(cache.offsetMs);
          situacaoRef.current = cache.prova.sala.situacao;
          setProva(cache.prova);
          setPendentes(eventosPendentes(cache.prova.aluno_id).length);
          setCodigos(() => {
            const novos: Record<number, string> = {};
            for (const q of cache.prova.questoes)
              novos[q.id] =
                lerRascunhoLocal(cache.prova.aluno_id, q.id)?.codigo ?? MODELO;
            return novos;
          });
          return;
        }
      }
      if (!tratarErroAuth(err))
        setErroFatal(
          err instanceof ApiError ? err.message : "Erro ao carregar a prova",
        );
    }
  }, [tratarErroAuth]);

  useEffect(() => {
    provaRef.current = prova;
    offsetRef.current = offset;
  }, [prova, offset]);

  /** Envia a fila offline (assinada e encadeada). Idempotente: reenviar não duplica. */
  const sincronizar = useCallback(async () => {
    const p = provaRef.current;
    if (!p || sincronizandoRef.current) return;
    const pacote = montarPacote(p.aluno_id);
    if (!pacote) return;
    sincronizandoRef.current = true;
    try {
      const rel = await api<RelatorioSincronizacao>(
        "aluno",
        "/aluno/sincronizar",
        { body: pacote },
      );
      setOnline(true);
      if (!rel.interrompido)
        limparFila(p.aluno_id, (pacote.eventos as unknown[]).length);
      setSincronizado(rel);
      await carregar();
    } catch (err) {
      if (semRede(err)) setOnline(false);
      else tratarErroAuth(err);
    } finally {
      sincronizandoRef.current = false;
      setPendentes(eventosPendentes(p.aluno_id).length);
    }
  }, [carregar, tratarErroAuth]);

  useEffect(() => {
    const voltou = () => void sincronizar();
    const caiu = () => setOnline(false);
    window.addEventListener("online", voltou);
    window.addEventListener("offline", caiu);
    return () => {
      window.removeEventListener("online", voltou);
      window.removeEventListener("offline", caiu);
    };
  }, [sincronizar]);

  useEffect(() => {
    if (!sessao.get("aluno")) {
      router.replace("/");
      return;
    }
    // Carga inicial (fetch no cliente: o token fica no localStorage).

    void carregar();
  }, [carregar, router]);

  const finalizada =
    !!prova && (!!prova.finalizado_em || prova.sala.situacao === "encerrada");
  const emAndamento =
    prova?.sala.situacao === "em_andamento" && !prova.finalizado_em;

  // Polling leve: fim da prova, liberação pelo professor, sincronia do relógio.
  useEffect(() => {
    if (!prova || finalizada) return;
    const t = setInterval(async () => {
      try {
        const e = await api<EstadoAluno>("aluno", "/aluno/estado");
        setOnline(true);
        guardarAncora(prova.aluno_id, e.ancora);
        if (eventosPendentes(prova.aluno_id).length) {
          await sincronizar(); // a internet voltou: julga o que ficou guardado
          return;
        }
        setOffset(Date.parse(e.agora) - Date.now());
        setInfracoes(e.total_infracoes);
        // Bloqueado só enquanto a prova vale (encerrada: mostra o resultado).
        setBloqueado(
          e.bloqueado && !e.finalizado && e.situacao === "em_andamento",
        );
        setMotivoBloqueio(e.motivo_bloqueio ?? null);
        // O professor mudou a duração: o cronômetro acompanha (e sai do "tempo esgotado" se esticou).
        if (e.fim_em !== prova.sala.fim_em) {
          setProva((p) => p && { ...p, sala: { ...p.sala, fim_em: e.fim_em } });
          if (Date.parse(e.fim_em) > Date.parse(e.agora)) setFimLocal(false);
        }
        // O professor mudou as questões da prova: recarrega mantendo a questão aberta.
        if (
          versaoQuestoesRef.current !== null &&
          e.versao_questoes !== versaoQuestoesRef.current
        )
          void carregar();
        versaoQuestoesRef.current = e.versao_questoes;
        const situacao = e.finalizado ? "finalizado" : e.situacao;
        if (situacao !== situacaoRef.current) void carregar();
        if (!e.pausado) {
          setPausa((p) => {
            if (!p?.aguardandoProfessor) return p;
            return document.fullscreenElement || !suportaTelaCheia()
              ? null
              : {
                  motivo:
                    "Liberado pelo professor. Volte à tela cheia para continuar.",
                  aguardandoProfessor: false,
                };
          });
        }
      } catch (err) {
        if (semRede(err)) setOnline(false);
        else tratarErroAuth(err);
      }
    }, 5000);
    return () => clearInterval(t);
  }, [prova, finalizada, carregar, sincronizar, tratarErroAuth]);

  const aoInfringir = useCallback(
    async (tipo: TipoInfracao, detalhes: string) => {
      setPausa({
        motivo: INFRACAO[tipo],
        aguardandoProfessor:
          !!provaRef.current?.sala.exigir_liberacao_professor &&
          navigator.onLine,
      });
      setModal((m) => (m === "concluida" ? m : null));
      setTourAberto(false);
      try {
        // keepalive: se a infração for sair/recarregar a página, o registro chega mesmo assim.
        const r = await api<EstadoAntiCheat>("aluno", "/aluno/infracoes", {
          body: { tipo, detalhes },
          keepalive: true,
        });
        setInfracoes(r.total_infracoes);
        if (r.bloqueado) {
          setMotivoBloqueio(r.motivo_bloqueio ?? null);
          setBloqueado(true);
        }
      } catch (err) {
        const p = provaRef.current;
        if (semRede(err) && p) {
          // Sem internet: a infração vai para a fila e chega ao professor depois (pendrive/sincronização).
          registrarEvento(
            { alunoId: p.aluno_id, salaId: p.sala.id, ra: p.ra },
            { tipo: "infracao", infracao: tipo, detalhes },
            new Date(Date.now() + offsetRef.current).toISOString(),
          );
          setPendentes(eventosPendentes(p.aluno_id).length);
          setOnline(false);
        } else tratarErroAuth(err);
      }
    },
    [tratarErroAuth],
  );

  // Python offline: baixa os arquivos UMA vez, em segundo plano (só download para o cache; o motor
  // só é carregado se o aluno ficar sem internet). Início sorteado entre 15 e 60 s: com a turma
  // inteira começando junto, os downloads se espalham e não congestionam a rede do laboratório.
  useEffect(() => {
    if (!iniciada || !online) return;
    const atraso = 15_000 + Math.floor(Math.random() * 45_000); // no navegador, nunca na pré-renderização
    const t = setTimeout(() => {
      const ocioso = (
        window as Window & { requestIdleCallback?: (cb: () => void) => number }
      ).requestIdleCallback;
      if (ocioso) ocioso(() => void preCarregarPythonLocal());
      else void preCarregarPythonLocal();
    }, atraso);
    return () => clearTimeout(t);
  }, [iniciada, online]);

  useEffect(() => {
    atualIdRef.current = prova?.questoes[atual]?.id ?? null;
  }, [prova, atual]);

  // Saiu do bloqueio (por qualquer um dos pollings): SEMPRE volta pela tela "Continuar prova em
  // tela cheia". Antes, dependendo de qual consulta chegava primeiro, o aluno voltava direto para a
  // prova fora da tela cheia (achado do teste no navegador).
  const estavaBloqueado = useRef(false);
  useEffect(() => {
    if (estavaBloqueado.current && !bloqueado) setIniciada(false);
    estavaBloqueado.current = bloqueado;
  }, [bloqueado]);

  useEffect(() => {
    if (bloqueado && document.fullscreenElement)
      document.exitFullscreen().catch(() => {});
    if (!bloqueado) return;
    // Bloqueado: continua perguntando; quando o professor desbloquear, volta para a prova.
    const verificar = async () => {
      try {
        const e = await api<EstadoAluno>("aluno", "/aluno/estado");
        // Ainda bloqueado com a prova valendo: continua esperando o professor.
        if (e.bloqueado && !e.finalizado && e.situacao === "em_andamento") {
          setMotivoBloqueio(e.motivo_bloqueio ?? null);
          return;
        }
        // Desbloqueado, prova dele encerrada pelo professor ou maratona encerrada: sai daqui
        // (recarrega e mostra a prova ou a tela de resultado).
        setBloqueado(false);
        setIniciada(false); // volta pela tela "Continuar prova em tela cheia"
        void carregar();
      } catch {
        /* ainda bloqueado (403) ou sem rede */
      }
    };
    void verificar(); // já busca a justificativa ao bloquear
    const t = setInterval(verificar, 5000);
    return () => clearInterval(t);
  }, [bloqueado, carregar]);

  // Botão "Voltar" do navegador durante a prova: não sai, e conta como tentativa de sair.
  const provaAtiva = iniciada && emAndamento && !fimLocal && !bloqueado;
  useEffect(() => {
    if (!provaAtiva) return;
    history.pushState({ prova: true }, "", location.href);
    const voltar = () => {
      history.pushState({ prova: true }, "", location.href);
      void aoInfringirRef.current(
        "tab_hidden",
        "Tentou sair da prova pelo botão Voltar do navegador",
      );
    };
    window.addEventListener("popstate", voltar);
    return () => window.removeEventListener("popstate", voltar);
  }, [provaAtiva]);

  // A mesma prova aberta em DUAS abas: a mais nova vale; as outras são desativadas.
  const [outraAba, setOutraAba] = useState(false);
  const canalRef = useRef<BroadcastChannel | null>(null);
  const alunoIdCanal = prova?.aluno_id;
  useEffect(() => {
    if (alunoIdCanal === undefined || typeof BroadcastChannel === "undefined")
      return;
    const canal = new BroadcastChannel(`maratona-prova-${alunoIdCanal}`);
    canalRef.current = canal;
    canal.onmessage = ({ data }) => data === "assumi" && setOutraAba(true);
    canal.postMessage("assumi");
    return () => canal.close();
  }, [alunoIdCanal]);
  function usarEstaAba() {
    canalRef.current?.postMessage("assumi");
    setOutraAba(false);
    void carregar(); // pega o que foi feito na outra aba
  }

  // Ctrl/Cmd+S salva o rascunho no servidor (o navegador não abre "Salvar página").
  const questaoAtualId = prova?.questoes[atual]?.id;
  useEffect(() => {
    const tecla = (e: KeyboardEvent) => {
      if (
        (e.ctrlKey || e.metaKey) &&
        e.key.toLowerCase() === "s" &&
        questaoAtualId !== undefined
      ) {
        e.preventDefault();
        void salvarRef.current(questaoAtualId, true);
      }
    };
    window.addEventListener("keydown", tecla);
    return () => window.removeEventListener("keydown", tecla);
  }, [questaoAtualId]);

  // Salvamento automático no servidor a cada 30 s, só se houve alteração.
  useEffect(() => {
    if (!iniciada || questaoAtualId === undefined) return;
    const t = setInterval(
      () => void salvarRef.current(questaoAtualId, false),
      30_000,
    );
    return () => clearInterval(t);
  }, [iniciada, questaoAtualId]);

  const aoInfringirRef = useRef(aoInfringir);
  useEffect(() => {
    aoInfringirRef.current = aoInfringir;
  }, [aoInfringir]);

  // Classe (aula): sem anti-cheat e sem tela cheia; o aluno pode consultar material.
  const classe = prova?.sala.tipo === "classe";
  const { emTelaCheia } = useAntiCheat({
    ativo:
      !classe &&
      iniciada &&
      emAndamento &&
      !fimLocal &&
      !pausa &&
      !bloqueado &&
      !outraAba &&
      modal !== "concluida",
    onInfracao: aoInfringir,
    onEsc: () => void perguntarSairTelaCheia(),
  });

  // Esc em tela cheia: confirma antes de sair (evita a pausa por um Esc sem querer).
  async function perguntarSairTelaCheia() {
    const sair = await confirmarSaida({
      titulo: "Deseja sair da tela cheia?",
      mensagem: "Se você sair da tela cheia, a prova será pausada e o professor será avisado.",
      confirmar: "Sim, sair",
      cancelar: "Cancelar",
      perigo: true,
    });
    if (sair && document.fullscreenElement) await document.exitFullscreen().catch(() => {});
  }

  async function iniciar() {
    if (!classe) await entrarEmTelaCheia();
    setIniciada(true);
    const jaTinhaIniciado = !!prova && !!ler(chaveIniciou(prova.aluno_id));
    if (prova) gravar(chaveIniciou(prova.aluno_id), "1");
    if (prova && !jaTinhaIniciado && !ler(chaveTour(prova.aluno_id))) {
      gravar(chaveTour(prova.aluno_id), "1"); // recarregar no meio do tutorial não o reabre
      setTourAberto(true);
    }
    if (prova?.pausado) await retomar();
  }

  const fecharTour = useCallback(() => {
    setTourAberto(false);
    if (prova) gravar(chaveTour(prova.aluno_id), "1");
  }, [prova]);

  async function retomar() {
    const ok = await entrarEmTelaCheia();
    if (!ok && suportaTelaCheia()) return;
    try {
      await api<EstadoAntiCheat>("aluno", "/aluno/retomar", { method: "POST" });
      setPausa(null);
    } catch (err) {
      if (semRede(err)) {
        // Sem internet não dá para pedir liberação ao servidor/professor. O aluno não pode ficar
        // travado até o fim: retoma localmente, e a infração já está na fila assinada (vai para o professor).
        setOnline(false);
        setPausa(null);
        return;
      }
      if (err instanceof ApiError && err.status === 423) {
        setPausa((p) => ({
          motivo: p?.motivo ?? "Prova pausada",
          aguardandoProfessor: true,
        }));
      } else tratarErroAuth(err);
    }
  }

  function sair() {
    // Limpa rascunhos/tutorial deste aluno e a sessão (laboratório compartilhado).
    esquecerAluno(prova?.aluno_id ?? null);
    if (prova && !eventosPendentes(prova.aluno_id).length)
      esquecerOffline(prova.aluno_id);
    // Navegação COMPLETA (não a do roteador): o Next preserva o estado de páginas visitadas, e a
    // tela inicial voltaria com o formulário do aluno anterior. Num laboratório, isso vaza dados.
    window.location.replace("/");
  }

  const questao: QuestaoProva | undefined = prova?.questoes[atual];
  const codigo = questao ? (codigos[questao.id] ?? MODELO) : "";
  const terminal = questao ? (terminais[questao.id] ?? null) : null;
  const setTerminal = (questaoId: number, saida: SaidaTerminal) =>
    setTerminais((t) => ({ ...t, [questaoId]: saida }));

  // Só as que valem nota (a de aquecimento fica de fora da conta).
  const resolvidas = useMemo(
    () => prova?.questoes.filter((q) => (q.aceita || (q.percentual ?? 0) > 0) && !q.aquecimento).length ?? 0,
    [prova],
  );
  const totalQueVale =
    prova?.questoes.filter((q) => !q.aquecimento).length ?? 0;
  // Questões com envio guardado offline (aguardando julgamento).
  const questoesPendentes = useMemo(
    () =>
      new Set(
        prova && pendentes
          ? eventosPendentes(prova.aluno_id)
              .filter((e) => e.tipo === "envio")
              .map((e) => e.questao_id)
          : [],
      ),
    [prova, pendentes],
  );
  const passos = useMemo(
    () =>
      prova
        ? passosDoTour(prova.sala.max_tentativas, prova.questoes.length)
        : [],
    [prova],
  );

  function alterarCodigo(v: string) {
    if (!questao || !prova) return;
    setCodigos((c) => ({ ...c, [questao.id]: v }));
    gravarRascunhoLocal(prova.aluno_id, questao.id, v, Date.now() + offset);
    setRascunhos((r) => ({
      ...r,
      [questao.id]: { ...r[questao.id], sujo: true },
    }));
  }

  /** Salva o código no SERVIDOR (botão, Ctrl+S, automático a cada 30 s e ao trocar de questão). */
  async function salvarRascunho(qid: number, manual: boolean) {
    const texto = codigos[qid];
    if (texto === undefined) return;
    if (!manual && !rascunhos[qid]?.sujo) return; // automático: só se houve alteração
    if (!online) {
      if (manual)
        setRascunhos((r) => ({
          ...r,
          [qid]: {
            ...r[qid],
            aviso: "sem internet: salvo só neste computador",
          },
        }));
      return;
    }
    try {
      const r = await api<{ atualizado_em: string }>(
        "aluno",
        `/aluno/questoes/${qid}/rascunho`,
        {
          method: "PUT",
          body: { codigo: texto },
        },
      );
      setRascunhos((x) => ({
        ...x,
        [qid]: {
          sujo: codigos[qid] !== texto,
          salvoEm: r.atualizado_em,
          aviso: undefined,
        },
      }));
    } catch (err) {
      if (semRede(err)) setOnline(false);
      // Salvou duas vezes em menos de 1 s: o servidor pede para aguardar. Não descarta — tenta de novo.
      if (err instanceof ApiError && err.status === 429) {
        setTimeout(() => void salvarRef.current(qid, true), 1100);
        return;
      }
      if (manual && err instanceof ApiError) {
        setRascunhos((x) => ({
          ...x,
          [qid]: { ...x[qid], aviso: err.message },
        }));
      }
    }
  }
  /**
   * Fim do tempo: o código de cada questão não resolvida vale como envio final (para quem não
   * entregou). Online: salva tudo no servidor de uma vez (ele faz o envio automático). Sem
   * internet: guarda o envio final na fila offline, que vai pela sincronização ou pelo pendrive.
   */
  async function salvarFinal() {
    if (!prova) return;
    const lista = prova.questoes
      .filter((q) => !q.aceita && codigos[q.id] !== undefined)
      .map((q) => ({ questao_id: q.id, codigo: codigos[q.id] }));
    if (!lista.length) return;
    if (online) {
      try {
        await api("aluno", "/aluno/rascunhos/final", {
          method: "PUT",
          body: { rascunhos: lista },
        });
        return;
      } catch (err) {
        if (!semRede(err)) return; // fora do prazo etc.: o servidor usa o último rascunho salvo
        setOnline(false);
      }
    }
    const fim = Math.min(
      Date.now() + offset,
      new Date(prova.sala.fim_em).getTime(),
    );
    for (const { questao_id, codigo: texto } of lista) {
      const q = prova.questoes.find((x) => x.id === questao_id)!;
      if (q.tentativas_usadas >= prova.sala.max_tentativas || !temCodigo(texto))
        continue;
      const ultimoNaFila = eventosPendentes(prova.aluno_id)
        .filter((e) => e.tipo === "envio" && e.questao_id === questao_id)
        .at(-1);
      if (ultimoNaFila?.codigo?.trim() === texto.trim()) continue; // já está na fila exatamente este código
      registrarEvento(
        { alunoId: prova.aluno_id, salaId: prova.sala.id, ra: prova.ra },
        { tipo: "envio", questao_id, codigo: texto, detalhes: "envio_final" },
        new Date(fim).toISOString(),
      );
    }
    setPendentes(eventosPendentes(prova.aluno_id).length);
  }

  const salvarRef = useRef(salvarRascunho);
  useEffect(() => {
    salvarRef.current = salvarRascunho;
  });

  function irPara(indice: number) {
    if (questao && rascunhos[questao.id]?.sujo)
      void salvarRascunho(questao.id, false);
    setAtual(indice);
  }

  function erroNoTerminal(questaoId: number, err: unknown) {
    if (tratarErroAuth(err)) return;
    if (err instanceof ApiError && err.status === 423)
      setPausa({ motivo: err.message, aguardandoProfessor: false });
    if (err instanceof ApiError && err.status === 403) void carregar(); // tempo acabou / já finalizou
    setTerminal(questaoId, {
      tipo: "erro",
      mensagem: err instanceof ApiError ? err.message : "Erro inesperado",
    });
  }

  const MSG_EXECUTAR_OFFLINE =
    "Sem internet e o Python local não está disponível neste computador. Você pode continuar programando e ENVIAR: o envio fica guardado e é julgado quando a conexão voltar.";

  /** Sem internet: roda no navegador (Pyodide). O motor só é carregado agora, nunca online. */
  async function executarSemInternet(q: QuestaoProva) {
    const id = q.id;
    const casos: [string, string | null][] = usarEntrada
      ? [[entrada, null]]
      : q.exemplos.map((e) => [e.entrada, e.saida]);
    if (!casos.length) casos.push(["", null]);
    setOcupado(true);
    setTerminal(id, { tipo: "executando", acao: "executar-local" });
    try {
      const res = await executarLocal(
        codigo,
        casos.map(([e]) => e),
        q.limite_tempo_ms,
      );
      setTerminal(id, {
        tipo: "execucao",
        local: true,
        resultados: res.map((r, i) => ({
          entrada: casos[i][0],
          stdout: r.stdout,
          stderr: r.stderr,
          tempo_ms: r.tempo_ms,
          status: veredito(r, casos[i][1]),
          saida_esperada: casos[i][1],
        })),
      });
    } catch (erro) {
      console.warn("Python local indisponível:", erro);
      setTerminal(id, { tipo: "offline", mensagem: MSG_EXECUTAR_OFFLINE });
    } finally {
      setOcupado(false);
    }
  }

  async function executar() {
    if (!questao) return;
    const id = questao.id;
    if (!online) {
      await executarSemInternet(questao);
      return;
    }
    setOcupado(true);
    setTerminal(id, { tipo: "executando", acao: "executar" });
    try {
      const r = await api<{ resultados: ResultadoCaso[] }>(
        "aluno",
        `/aluno/questoes/${id}/executar`,
        {
          body: { codigo, entrada: usarEntrada ? entrada : null },
        },
      );
      setTerminal(id, { tipo: "execucao", resultados: r.resultados });
    } catch (err) {
      if (semRede(err)) {
        setOnline(false);
        setOcupado(false);
        await executarSemInternet(questao);
        return;
      }
      erroNoTerminal(id, err);
    } finally {
      setOcupado(false);
    }
  }

  async function enviar() {
    if (!questao || !prova) return;
    const id = questao.id;
    setModal(null);
    setOcupado(true);
    const guardarOffline = () => {
      const ev = registrarEvento(
        { alunoId: prova.aluno_id, salaId: prova.sala.id, ra: prova.ra },
        { tipo: "envio", questao_id: id, codigo },
        new Date(Date.now() + offset).toISOString(),
      );
      if (!ev) {
        setTerminal(id, {
          tipo: "erro",
          mensagem:
            "Sem internet e sem registro de conexão anterior. Chame o professor.",
        });
        return;
      }
      setOnline(false);
      setPendentes(eventosPendentes(prova.aluno_id).length);
      setProva(
        (p) =>
          p && {
            ...p,
            questoes: p.questoes.map((q) =>
              q.id === id
                ? { ...q, tentativas_usadas: q.tentativas_usadas + 1 }
                : q,
            ),
          },
      );
      setTerminal(id, {
        tipo: "offline",
        mensagem:
          "⏳ Envio GUARDADO neste computador (sem internet). Ele será julgado assim que a conexão voltar — não precisa enviar de novo.",
      });
    };
    if (!online) {
      guardarOffline();
      setOcupado(false);
      return;
    }
    setTerminal(id, { tipo: "executando", acao: "enviar" });
    try {
      // Juiz lotado (503) NÃO gasta tentativa: tenta de novo sozinho, com espera crescente.
      // A mesma chave em todas as tentativas: se o servidor já tiver gravado o envio, devolve o mesmo.
      const idEnvio = uuid();
      let sub: Submissao | null = null;
      for (let tentativa = 1; ; tentativa++) {
        try {
          sub = await api<Submissao>("aluno", `/aluno/questoes/${id}/enviar`, {
            body: { codigo, id_envio: idEnvio },
          });
          break;
        } catch (err) {
          const temporario =
            err instanceof ApiError &&
            (err.status === 503 || (err.status === 500 && tentativa <= 2));
          if (!temporario || tentativa >= 6) throw err;
          setTerminal(id, {
            tipo: "offline",
            mensagem: `Muitos envios ao mesmo tempo: seu envio está na fila (nova tentativa ${tentativa}/5). Não precisa clicar de novo — isto não gasta tentativa.`,
          });
          await new Promise((r) => setTimeout(r, 1500 * tentativa));
        }
      }
      setTerminal(id, { tipo: "envio", sub });
      setProva(
        (p) =>
          p && {
            ...p,
            questoes: p.questoes.map((q) =>
              q.id === id
                ? {
                    ...q,
                    tentativas_usadas: q.tentativas_usadas + 1,
                    aceita: q.aceita || sub.status === "accepted",
                    percentual: Math.max(q.percentual ?? 0, sub.melhor_percentual ?? sub.percentual ?? 0),
                  }
                : q,
            ),
          },
      );
      if (sub.prova_concluida) setModal("concluida");
    } catch (err) {
      if (semRede(err)) {
        guardarOffline();
        return;
      }
      erroNoTerminal(id, err);
    } finally {
      setOcupado(false);
    }
  }

  async function entregar() {
    setModal(null);
    try {
      await api("aluno", "/aluno/finalizar", { method: "POST" });
    } catch (err) {
      if (semRede(err)) {
        setOnline(false);
        return;
      }
      if (tratarErroAuth(err)) return;
    }
    await carregar();
  }

  // ------------------------------------------------------------------ telas de estado
  if (bloqueado) {
    return (
      <TelaCentral titulo="Prova bloqueada" cor="bg-red-950">
        <p>Você foi bloqueado nesta prova. Procure o professor ou o monitor.</p>
        {motivoBloqueio && (
          <div className="mx-auto mt-4 max-w-xl rounded-lg bg-red-900/60 p-3 text-left ring-1 ring-red-400/40">
            <p className="text-xs font-semibold tracking-wide text-red-200 uppercase">
              Motivo
            </p>
            <p className="mt-1 text-sm">{motivoBloqueio}</p>
          </div>
        )}
        {prova &&
        Date.now() + offset >= new Date(prova.sala.fim_em).getTime() ? (
          <p className="mt-3 text-sm text-red-200/80">
            O tempo da maratona acabou. O último código salvo de cada questão
            foi enviado automaticamente.
          </p>
        ) : (
          <p className="mt-3 text-sm text-red-200/80">
            Se o professor desbloquear, a prova volta sozinha nesta tela. Se ele
            encerrar a sua prova, o último código salvo de cada questão é
            enviado e o resultado aparece aqui. Se ninguém fizer nada, isso
            acontece automaticamente no fim do tempo.
          </p>
        )}
      </TelaCentral>
    );
  }
  if (erroFatal)
    return (
      <TelaCentral titulo="Não foi possível carregar a prova">
        {erroFatal}
      </TelaCentral>
    );
  if (!prova) return <Carregando texto="Carregando prova..." />;

  const { sala } = prova;
  if (finalizada && !pendentes)
    return <TelaFinal prova={prova} onSair={sair} />;
  if (fimLocal || finalizada) {
    return (
      <TelaOffline
        prova={prova}
        online={online}
        pendentes={pendentes}
        onArquivo={() =>
          baixarArquivoPendrive(
            prova.aluno_id,
            `maratona-sala${sala.id}-RA${prova.ra}.json`,
          )
        }
      />
    );
  }
  if (sala.situacao !== "em_andamento") {
    return (
      <TelaCentral titulo={sala.nome}>
        <p>A prova ainda não começou. Esta página atualiza sozinha.</p>
        <p className="mt-6 text-sm text-slate-400">Começa em</p>
        <Cronometro
          alvo={sala.inicio_em}
          offsetMs={offset}
          onFim={carregar}
          className="text-5xl font-bold text-white"
        />
      </TelaCentral>
    );
  }
  // Maratona só em computador/notebook (a entrada já barra; isto cobre quem abriu a sessão no celular).
  if (prova.sala.tipo !== "classe" && ehCelularOuTablet() && prova.sala.situacao === "em_andamento") {
    return (
      <TelaCentral titulo="📵 Só em computador ou notebook">
        <p className="mx-auto max-w-md text-sm text-slate-300">
          A maratona não pode ser feita no celular nem no tablet. Abra a prova num computador do laboratório ou no seu
          notebook e peça ao professor um código de reentrada.
        </p>
      </TelaCentral>
    );
  }
  if (!iniciada) {
    const retomando =
      !!ler(chaveIniciou(prova.aluno_id)) ||
      prova.questoes.some((q) => q.tentativas_usadas > 0);
    // Voltando (recarregou a página, voltou de uma infração ou de um bloqueio): sem boas-vindas,
    // sem regras e sem tutorial. O clique só existe porque o navegador exige um gesto para a tela cheia.
    if (retomando)
      return (
        <TelaCentral titulo={sala.nome}>
          <p className="text-sm text-slate-300">
            Sua prova continua de onde parou. O tempo continua correndo.
          </p>
          <Botao className="mt-6 px-8 py-3 text-base" onClick={iniciar}>
            {classe ? "Continuar" : "Continuar prova em tela cheia"}
          </Botao>
        </TelaCentral>
      );
    return (
      <TelaCentral titulo={sala.nome}>
        <ul className="mx-auto max-w-lg list-disc space-y-2 pl-5 text-left text-sm leading-relaxed marker:text-sky-400">
          <li>
            A prova tem{" "}
            <strong>
              {plural(prova.questoes.length, "questão", "questões")}
            </strong>
            {prova.questoes.some((q) => q.aquecimento) &&
              " (a 1ª é de aquecimento, para conhecer o sistema, e não vale nota)"}
            . Você pode enviar cada uma até{" "}
            <strong>{plural(sala.max_tentativas, "vez", "vezes")}</strong> e
            testar com o botão <strong>Executar</strong> quantas vezes quiser.
          </li>
          <li>
            Resolva as questões na ordem que preferir. A prova termina quando o
            tempo acabar ou quando você resolver todas.
          </li>
          <li>
            Se o tempo acabar e você não tiver entregado, o último código de
            cada questão não resolvida é enviado automaticamente.
          </li>
          {classe ? (
            <li>
              Esta é uma <strong>classe</strong>: não precisa de tela cheia, não
              há penalidade por erro e você pode consultar o seu material.
            </li>
          ) : (
            <li>
              A prova é feita em <strong>tela cheia</strong>. Se você trocar de
              aba, minimizar a janela, sair da tela cheia, tirar print da tela
              ou abrir as ferramentas do desenvolvedor, a prova será pausada e o
              professor será avisado.
            </li>
          )}
          {!classe && sala.exigir_liberacao_professor && (
            <li>
              Depois de uma infração, apenas o professor poderá liberar a sua
              prova.
            </li>
          )}
        </ul>
        {!classe && !suportaTelaCheia() && (
          <p className="mt-4 text-sm text-amber-300">
            Seu navegador não suporta tela cheia; o professor será informado das
            trocas de aba.
          </p>
        )}
        <Botao className="mt-8 px-8 py-3 text-base" onClick={iniciar}>
          {classe ? "Começar" : "Iniciar prova em tela cheia"}
        </Botao>
      </TelaCentral>
    );
  }

  // ------------------------------------------------------------------ prova
  const tentativasRestantes = questao
    ? sala.max_tentativas - questao.tentativas_usadas
    : 0;
  const podeEnviar =
    !!questao && !questao.aceita && tentativasRestantes > 0 && !ocupado;
  const questoesAbertas = prova.questoes.filter(
    (q) => !q.aceita && q.tentativas_usadas < sala.max_tentativas,
  );
  // Próxima questão ainda aberta depois da atual (dando a volta), para o botão após um Accepted.
  const aberta = (q: (typeof prova.questoes)[number]) =>
    !q.aceita && q.tentativas_usadas < sala.max_tentativas;
  const proximaAberta = (() => {
    const n = prova.questoes.length;
    for (let k = 1; k < n; k++) {
      const j = (atual + k) % n;
      if (aberta(prova.questoes[j])) return j;
    }
    return -1;
  })();

  return (
    <div className="sem-selecao flex min-h-screen flex-col bg-slate-100 lg:h-screen lg:overflow-hidden">
      <header className="flex flex-wrap items-center gap-x-3 gap-y-2 bg-slate-900 px-4 py-2 text-white">
        <span className="font-bold whitespace-nowrap">
          Maratona <span className="text-sky-400">Python</span>
        </span>
        <nav
          data-tour="abas"
          className="order-last flex w-full gap-1 overflow-x-auto py-0.5 sm:order-none sm:w-auto sm:min-w-0 sm:flex-1"
          aria-label="Questões"
        >
          {prova.questoes.map((q, i) => {
            const esgotada =
              !q.aceita && q.tentativas_usadas >= sala.max_tentativas;
            return (
              <button
                key={q.id}
                onClick={() => irPara(i)}
                aria-current={i === atual}
                title={`${q.titulo}${q.aquecimento ? " (aquecimento, não vale nota)" : ""}${q.aceita ? " (aceita)" : (q.percentual ?? 0) > 0 ? ` (acertou ${q.percentual}%)` : esgotada ? " (sem tentativas)" : ""}`}
                className={`flex shrink-0 items-center gap-1 rounded px-3 py-1.5 text-sm font-semibold transition ${
                  i === atual
                    ? "bg-sky-600"
                    : q.aceita
                      ? "bg-emerald-800/70 hover:bg-emerald-700"
                      : (q.percentual ?? 0) > 0
                        ? "bg-amber-800/60 hover:bg-amber-700/70"
                        : esgotada
                        ? "bg-slate-800 text-slate-500"
                        : "bg-slate-800 hover:bg-slate-700"
                }`}
              >
                {q.numero}
                {questoesPendentes.has(q.id) ? (
                  <span
                    className="text-amber-300"
                    title="envio guardado offline"
                  >
                    ⏳
                  </span>
                ) : q.aceita ? (
                  <span className="text-emerald-300">✓</span>
                ) : (q.percentual ?? 0) > 0 ? (
                  <span className="text-xs text-amber-200">{q.percentual}%</span>
                ) : q.tentativas_usadas > 0 ? (
                  <span className="text-xs text-red-300">
                    {q.tentativas_usadas}✗
                  </span>
                ) : null}
              </button>
            );
          })}
        </nav>
        <span
          data-tour="progresso"
          className="text-sm whitespace-nowrap text-slate-300"
        >
          <strong className="text-white">{resolvidas}</strong>/{totalQueVale}{" "}
          resolvidas
        </span>
        {infracoes > 0 && (
          <span className="rounded bg-red-900 px-2 py-1 text-xs whitespace-nowrap">
            {plural(infracoes, "infração", "infrações")}
          </span>
        )}
        <div data-tour="tempo" className="text-right">
          <div className="text-[10px] tracking-wider text-slate-400 uppercase">
            Tempo restante
          </div>
          <Cronometro
            alvo={sala.fim_em}
            offsetMs={offset}
            onFim={() => {
              setFimLocal(true);
              void salvarFinal().then(() =>
                eventosPendentes(prova.aluno_id).length
                  ? sincronizar()
                  : carregar(),
              );
            }}
            className="text-lg font-bold"
          />
        </div>
        <button
          data-tour="entregar"
          onClick={() => setModal("entregar")}
          className="rounded-md bg-slate-700 px-3 py-1.5 text-sm font-semibold whitespace-nowrap hover:bg-slate-600"
        >
          Entregar
        </button>
        <button
          onClick={() => setTourAberto(true)}
          title="Ver o tutorial"
          aria-label="Ver o tutorial"
          className="h-8 w-8 shrink-0 rounded-full bg-slate-700 text-sm font-bold hover:bg-slate-600"
        >
          ?
        </button>
      </header>

      {(!online || pendentes > 0) && (
        <div
          role="status"
          className={`flex flex-wrap items-center gap-3 px-4 py-2 text-sm ${online ? "bg-sky-100 text-sky-900" : "bg-amber-400 text-amber-950"}`}
        >
          {online ? (
            <span>
              Conexão restabelecida. Enviando{" "}
              {plural(pendentes, "registro feito", "registros feitos")} sem
              internet...
            </span>
          ) : (
            <>
              <strong>⚠ Sem internet.</strong>
              <span>
                Continue resolvendo: seu código está salvo e o botão Enviar
                guarda os envios neste computador
                {pendentes > 0 ? ` (${pendentes} guardado(s))` : ""}. Tudo é
                enviado quando a conexão voltar.
              </span>
              {pendentes > 0 && (
                <button
                  onClick={() =>
                    baixarArquivoPendrive(
                      prova.aluno_id,
                      `maratona-sala${sala.id}-RA${prova.ra}.json`,
                    )
                  }
                  className="rounded bg-amber-950 px-2 py-1 text-xs font-semibold text-amber-50 hover:bg-amber-900"
                >
                  Salvar arquivo para o professor
                </button>
              )}
            </>
          )}
        </div>
      )}

      {questao ? (
        <main className="grid flex-1 grid-cols-1 lg:min-h-0 lg:grid-cols-2">
          <section
            data-tour="enunciado"
            className="border-r border-slate-200 bg-white p-6 lg:min-h-0 lg:overflow-y-auto"
          >
            <Problema q={questao} />
            <div className="mt-8 flex justify-between border-t border-slate-100 pt-4 text-sm">
              <button
                disabled={atual === 0}
                onClick={() => irPara(atual - 1)}
                className="text-sky-700 hover:underline disabled:invisible"
              >
                ← Questão {prova.questoes[atual - 1]?.numero}
              </button>
              <button
                disabled={atual === prova.questoes.length - 1}
                onClick={() => irPara(atual + 1)}
                className="text-sky-700 hover:underline disabled:invisible"
              >
                Questão {prova.questoes[atual + 1]?.numero} →
              </button>
            </div>
          </section>

          <section className="flex min-h-0 flex-col">
            <div data-tour="editor" className="min-h-[55vh] flex-1 lg:min-h-0">
              <EditorCodigo
                key={questao.id}
                valor={codigo}
                onChange={alterarCodigo}
                onColagemExterna={(n) =>
                  aoInfringir(
                    "paste",
                    `Colou ${n} caracteres de fora do editor`,
                  )
                }
              />
            </div>

            {/* Dois blocos: se faltar espaço, o bloco de botões desce INTEIRO (não quebra no meio). */}
            <div className="flex flex-wrap items-center justify-end gap-x-3 gap-y-2 border-t border-slate-700 bg-slate-800 px-3 py-2">
              <div className="flex min-w-0 flex-1 items-center gap-3">
                <label
                  data-tour="entrada"
                  className="flex items-center gap-2 text-sm whitespace-nowrap text-slate-200"
                >
                  <input
                    type="checkbox"
                    checked={usarEntrada}
                    onChange={(e) => setUsarEntrada(e.target.checked)}
                  />
                  Entrada personalizada
                </label>
                <span
                  className="hidden truncate text-xs text-slate-400 xl:inline"
                  aria-live="polite"
                >
                  {rascunhos[questao.id]?.aviso
                    ? rascunhos[questao.id]?.aviso
                    : rascunhos[questao.id]?.sujo
                      ? "alterações não salvas no servidor"
                      : rascunhos[questao.id]?.salvoEm
                        ? `salvo às ${new Date(rascunhos[questao.id]!.salvoEm!).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" })}`
                        : questao.rascunho_servidor
                          ? "rascunho do servidor"
                          : ""}
                </span>
              </div>
              <div className="flex items-center gap-2">
                <Botao
                  variante="secundario"
                  data-tour="salvar"
                  title="Salva o código no servidor sem enviar (não gasta tentativa). Atalho: Ctrl+S"
                  onClick={() => void salvarRascunho(questao.id, true)}
                >
                  💾 Salvar
                </Botao>
                <Botao
                  data-tour="executar"
                  variante="secundario"
                  onClick={executar}
                  carregando={
                    ocupado &&
                    terminal?.tipo === "executando" &&
                    terminal.acao === "executar"
                  }
                  disabled={ocupado}
                >
                  ▶ Executar
                </Botao>
                <div data-tour="enviar" className="flex items-center gap-2">
                  <span className="text-xs text-slate-400">
                    {questao.aceita
                      ? "Questão aceita ✓"
                      : (questao.percentual ?? 0) > 0
                        ? `Acertou ${questao.percentual}% · ${tentativasRestantes > 0 ? `${tentativasRestantes} de ${sala.max_tentativas} envios para melhorar` : "sem envios restantes"}`
                        : tentativasRestantes > 0
                        ? `${tentativasRestantes} de ${sala.max_tentativas} envios`
                        : "Sem envios restantes"}
                  </span>
                  <Botao
                    variante="sucesso"
                    onClick={() => setModal("enviar")}
                    disabled={!podeEnviar}
                  >
                    Enviar
                  </Botao>
                </div>
                {/* Resolvida (ou sem envios): avança. Ainda aberta: pula e pode voltar depois pelas abas. */}
                {proximaAberta >= 0 &&
                  (questao.aceita || tentativasRestantes <= 0 ? (
                    <Botao
                      className="px-3"
                      onClick={() => irPara(proximaAberta)}
                      title={`Ir para a questão ${proximaAberta + 1}`}
                    >
                      Próxima →
                    </Botao>
                  ) : (
                    <Botao
                      variante="secundario"
                      className="px-3"
                      onClick={() => irPara(proximaAberta)}
                      aria-label="Pular questão"
                      title={`Pular para a questão ${proximaAberta + 1}. Esta continua aberta: volte quando quiser pelas abas no topo.`}
                    >
                      Pular →
                    </Botao>
                  ))}
              </div>
            </div>
            {usarEntrada && (
              <textarea
                aria-label="Entrada personalizada"
                value={entrada}
                onChange={(e) => setEntrada(e.target.value)}
                placeholder="Digite a entrada (stdin) para o Executar"
                className="h-20 resize-none border-t border-slate-700 bg-slate-900 p-2 font-mono text-sm text-slate-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-sky-500"
              />
            )}
            <div
              data-tour="terminal"
              className="h-56 shrink-0 border-t border-slate-700"
            >
              <Terminal
                saida={terminal}
                proxima={
                  proximaAberta >= 0
                    ? {
                        rotulo: `Próxima questão (${proximaAberta + 1})`,
                        ir: () => irPara(proximaAberta),
                      }
                    : undefined
                }
              />
            </div>
          </section>
        </main>
      ) : (
        <Carregando texto="Nenhuma questão nesta sala." />
      )}

      {modal === "enviar" && questao && (
        <Modal rotulo="Confirmar envio" onFechar={() => setModal(null)}>
          <h2 className="text-lg font-bold">
            Enviar solução da questão {questao.numero}?
          </h2>
          <p className="mt-2 text-sm text-slate-600">
            Este é um envio oficial. Depois dele{" "}
            {tentativasRestantes - 1 === 1 ? "restará" : "restarão"}{" "}
            {plural(tentativasRestantes - 1, "tentativa", "tentativas")} para
            esta questão.
          </p>
          <div className="mt-5 flex justify-end gap-2">
            <Botao variante="secundario" onClick={() => setModal(null)}>
              Cancelar
            </Botao>
            <Botao variante="sucesso" onClick={enviar}>
              Confirmar envio
            </Botao>
          </div>
        </Modal>
      )}

      {modal === "entregar" && (
        <Modal rotulo="Entregar a prova" onFechar={() => setModal(null)}>
          <h2 className="text-lg font-bold">Entregar a prova agora?</h2>
          <p className="mt-2 text-sm text-slate-600">
            Você resolveu <strong>{resolvidas}</strong> de {totalQueVale}{" "}
            questões que valem nota.
            {questoesAbertas.length > 0 && (
              <>
                {" "}
                Ainda dá para tentar:{" "}
                <strong>
                  {questoesAbertas.map((q) => q.numero).join(", ")}
                </strong>
                .
              </>
            )}
          </p>
          <p className="mt-2 text-sm text-slate-600">
            Ao entregar, só vale o que você já <strong>enviou</strong>: o código
            que está no editor e não foi enviado não será avaliado.
          </p>
          <p className="mt-2 text-sm font-semibold text-red-700">
            Depois de entregar não é possível voltar.
          </p>
          <div className="mt-5 flex justify-end gap-2">
            <Botao variante="secundario" onClick={() => setModal(null)}>
              Continuar a prova
            </Botao>
            <Botao variante="perigo" onClick={entregar}>
              Entregar
            </Botao>
          </div>
        </Modal>
      )}

      {modal === "concluida" && (
        <Modal>
          <div className="text-center">
            <div className="text-5xl">
              {resolvidas === totalQueVale ? "🏆" : "✅"}
            </div>
            <h2 className="mt-3 text-xl font-black">
              {resolvidas === totalQueVale
                ? "Você resolveu todas as questões!"
                : "Você concluiu a prova!"}
            </h2>
            <p className="mt-2 text-sm text-slate-600">
              Não há mais nada a enviar. Sua prova foi entregue automaticamente.
            </p>
            <Botao className="mt-5" onClick={carregar}>
              Ver meu resultado
            </Botao>
          </div>
        </Modal>
      )}

      {sincronizado && sincronizado.itens.some((i) => i.tipo === "envio") && (
        <Modal>
          <h2 className="text-lg font-bold">
            ✅ Internet de volta: envios sincronizados
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            O que você enviou sem internet foi julgado agora:
          </p>
          <ul className="mt-3 space-y-1 text-sm">
            {sincronizado.itens
              .filter((i) => i.tipo === "envio")
              .map((i) => (
                <li key={i.seq} className="flex justify-between gap-3">
                  <span>Questão {i.questao_numero ?? "?"}</span>
                  <span className="font-semibold">
                    {i.status
                      ? STATUS[i.status].rotulo
                      : i.resultado === "duplicado"
                        ? "já recebido"
                        : `não aceito (${i.motivo})`}
                  </span>
                </li>
              ))}
          </ul>
          <div className="mt-5 text-right">
            <Botao onClick={() => setSincronizado(null)}>Continuar</Botao>
          </div>
        </Modal>
      )}

      {outraAba && (
        <div
          className="fixed inset-0 z-[70] flex items-center justify-center bg-slate-950/95 p-6 text-center text-white"
          role="alertdialog"
        >
          <div className="max-w-md">
            <h2 className="text-2xl font-black">Prova aberta em outra aba</h2>
            <p className="mt-3 text-slate-300">
              Você abriu esta prova em outra aba ou janela. Para não misturar
              códigos, use apenas uma.
            </p>
            <Botao className="mt-6" variante="secundario" onClick={usarEstaAba}>
              Usar esta aba
            </Botao>
          </div>
        </div>
      )}

      {tourAberto && !pausa && <Tour passos={passos} onFim={fecharTour} />}
      {modalSairTelaCheia}

      {pausa && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-red-950/95 p-6 text-center text-white"
          role="alertdialog"
        >
          <div className="max-w-lg">
            <div className="text-6xl">⚠</div>
            <h2 className="mt-4 text-3xl font-black">Prova pausada</h2>
            <p className="mt-3 text-red-100">
              Infração registrada: <strong>{pausa.motivo}</strong>
            </p>
            <p className="mt-1 text-sm text-red-200/80">
              O professor pode ver este registro. O tempo da prova continua
              correndo.
            </p>
            {pausa.aguardandoProfessor ? (
              <p className="mt-8 animate-pulse rounded-md bg-red-900 px-4 py-3">
                Aguardando liberação do professor...
              </p>
            ) : (
              <Botao
                className="mt-8 px-6 py-3 text-base"
                variante="secundario"
                onClick={retomar}
              >
                Voltar à tela cheia e continuar
              </Botao>
            )}
            {!emTelaCheia && pausa.aguardandoProfessor && (
              <button
                className="mt-3 block w-full text-sm text-red-200 underline"
                onClick={() => entrarEmTelaCheia()}
              >
                Entrar em tela cheia enquanto aguarda
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

function TelaCentral({
  titulo,
  cor = "bg-slate-900",
  children,
}: {
  titulo: string;
  cor?: string;
  children: React.ReactNode;
}) {
  return (
    <main
      className={`flex flex-1 flex-col items-center justify-center p-6 text-center text-slate-200 ${cor}`}
    >
      <h1 className="mb-4 text-3xl font-black text-white">{titulo}</h1>
      <div>{children}</div>
    </main>
  );
}

function Modal({
  children,
  rotulo,
  onFechar,
}: {
  children: React.ReactNode;
  rotulo?: string;
  onFechar?: () => void;
}) {
  useEffect(() => {
    if (!onFechar) return;
    const tecla = (e: KeyboardEvent) => e.key === "Escape" && onFechar();
    window.addEventListener("keydown", tecla);
    return () => window.removeEventListener("keydown", tecla);
  }, [onFechar]);
  return (
    <div
      className="fixed inset-0 z-40 flex items-center justify-center bg-black/60 p-4"
      role="dialog"
      aria-modal="true"
      aria-label={rotulo}
    >
      <div className="w-full max-w-md rounded-lg bg-white p-6 shadow-xl">
        {children}
      </div>
    </div>
  );
}

/** Tempo acabou (ou a prova terminou) mas há envios feitos sem internet ainda não entregues. */
function TelaOffline({
  prova,
  online,
  pendentes,
  onArquivo,
}: {
  prova: Prova;
  online: boolean;
  pendentes: number;
  onArquivo: () => void;
}) {
  useEffect(() => {
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  }, []);
  return (
    <main className="flex flex-1 flex-col items-center justify-center bg-slate-900 p-6 text-center text-slate-200">
      <div className="text-6xl">⏰</div>
      <h1 className="mt-4 text-3xl font-black text-white">Tempo esgotado</h1>
      {pendentes > 0 ? (
        <>
          <p className="mt-3 max-w-lg">
            {online ? "Enviando" : "Você está sem internet. "}{" "}
            {plural(pendentes, "registro feito", "registros feitos")} sem
            internet {online ? "..." : "estão guardados neste computador."}
          </p>
          <p className="mt-2 max-w-lg text-sm text-slate-400">
            <strong className="text-slate-200">Não feche esta janela.</strong>{" "}
            Quando a internet voltar, tudo é enviado automaticamente. Se não
            voltar, chame o professor: ele copia o arquivo abaixo num pendrive e
            importa no painel.
          </p>
          <Botao className="mt-6 px-6 py-3 text-base" onClick={onArquivo}>
            Gerar arquivo para o professor (pendrive)
          </Botao>
          <p className="mt-3 text-xs text-slate-500">
            {prova.nome_aluno} · RA {prova.ra} · o arquivo é assinado: se for
            alterado, o sistema rejeita.
          </p>
        </>
      ) : (
        <p className="mt-3 animate-pulse">
          {online
            ? "Conferindo o horário com o servidor..."
            : "Sem conexão com o servidor. Tentando novamente..."}
        </p>
      )}
    </main>
  );
}
