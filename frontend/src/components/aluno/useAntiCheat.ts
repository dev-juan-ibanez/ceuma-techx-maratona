"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import type { TipoInfracao } from "@/lib/types";

/**
 * Anti-cheat no navegador: Page Visibility API + Fullscreen API + foco + atalhos + captura de tela.
 *
 * IMPORTANTE: nada que roda no navegador é garantido (o aluno controla a máquina). Isto
 * dissuade e REGISTRA. O servidor é quem pausa/bloqueia, e o professor audita as infrações.
 */

// F12, Ctrl/Cmd+Shift+I/J/C (DevTools), Ctrl/Cmd+U (código-fonte), Ctrl/Cmd+S/P.
function ehAtalhoBloqueado(e: KeyboardEvent): string | null {
  const mod = e.ctrlKey || e.metaKey;
  const k = e.key.toLowerCase();
  if (e.key === "F12") return "F12";
  if (mod && e.shiftKey && ["i", "j", "c"].includes(k)) return `Ctrl+Shift+${k.toUpperCase()}`;
  if (mod && e.altKey && ["i", "j", "c"].includes(k)) return `Cmd+Alt+${k.toUpperCase()}`;
  if (mod && !e.shiftKey && k === "u") return "Ctrl+U";
  return null;
}

// Atalhos que só são bloqueados, sem registrar infração: salvar/imprimir e RECARREGAR
// (F5 / Ctrl+R sem querer tiraria o aluno da prova).
function ehAtalhoSilencioso(e: KeyboardEvent): boolean {
  const mod = e.ctrlKey || e.metaKey;
  const k = e.key.toLowerCase();
  return e.key === "F5" || (mod && (k === "s" || k === "p" || k === "r"));
}

const ehMac = () => typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);

/**
 * Print Screen guarda a imagem na área de transferência (Windows): troca por um texto.
 * Só funciona em HTTPS/localhost e com a página em foco; é um "melhor esforço".
 */
function sobrescreverAreaDeTransferencia() {
  try {
    if (navigator.clipboard && window.isSecureContext)
      void navigator.clipboard.writeText("Captura de tela não é permitida durante a prova.").catch(() => {});
  } catch {
    /* sem permissão: segue só com o registro */
  }
}

export const suportaTelaCheia = () =>
  typeof document !== "undefined" && !!document.documentElement.requestFullscreen && document.fullscreenEnabled;

export async function entrarEmTelaCheia(): Promise<boolean> {
  if (!suportaTelaCheia()) return false;
  try {
    await document.documentElement.requestFullscreen({ navigationUI: "hide" });
    return true;
  } catch {
    return false;
  }
}

interface Opcoes {
  /** Monitorar? (só durante a prova, e não enquanto já está pausado) */
  ativo: boolean;
  onInfracao: (tipo: TipoInfracao, detalhes: string) => void;
}

export function useAntiCheat({ ativo, onInfracao }: Opcoes) {
  const [emTelaCheia, setEmTelaCheia] = useState(false);
  const ultimoEvento = useRef(0);
  const callback = useRef(onInfracao);
  useEffect(() => {
    callback.current = onInfracao;
  }, [onInfracao]);

  // Trocar de aba dispara blur + visibilitychange (+ fullscreenchange): agrupa em 1 infração.
  const reportar = useCallback((tipo: TipoInfracao, detalhes: string) => {
    const agora = Date.now();
    if (agora - ultimoEvento.current < 1500) return;
    ultimoEvento.current = agora;
    callback.current(tipo, detalhes);
  }, []);

  useEffect(() => {
    const atualizar = () => setEmTelaCheia(!!document.fullscreenElement);
    atualizar();
    document.addEventListener("fullscreenchange", atualizar);
    return () => document.removeEventListener("fullscreenchange", atualizar);
  }, []);

  useEffect(() => {
    if (!ativo) return;
    // Monitoramento (re)ligado = nova "rodada": o agrupamento de eventos não pode engolir
    // uma infração cometida logo após a retomada.
    ultimoEvento.current = 0;

    const naVisibilidade = () => {
      if (document.visibilityState === "hidden") reportar("tab_hidden", "Página ficou oculta (aba/janela trocada)");
    };
    const naTelaCheia = () => {
      if (!document.fullscreenElement && suportaTelaCheia()) reportar("fullscreen_exit", "Saiu do modo tela cheia");
    };
    const naPerdaDeFoco = () => {
      // Win+Shift (Windows) e logo em seguida a janela perde o foco: Ferramenta de Captura.
      if (!ehMac() && Date.now() - winShiftEm < 1500) {
        captura("Win+Shift+S (Ferramenta de Captura)");
        return;
      }
      // Pequeno atraso: se for troca de aba, o visibilitychange chega e ganha a "disputa".
      setTimeout(() => {
        if (document.visibilityState === "visible" && !document.hasFocus()) {
          reportar("window_blur", "Janela perdeu o foco (outro aplicativo)");
        }
      }, 300);
    };
    // ---- captura de tela (o que o navegador consegue perceber) ----
    // Windows: Print Screen chega como tecla (às vezes só no keyup). Win+Shift+S (Ferramenta de
    // Captura): a página recebe Win e Shift e logo perde o foco. Mac: Cmd+Shift+3/4/5 é "engolido"
    // pelo sistema; a página vê Cmd+Shift apertados e soltos sem nenhuma outra tecla.
    const combo = { armado: false, outraEntrada: false };
    let winShiftEm = 0;
    const captura = (detalhes: string) => {
      sobrescreverAreaDeTransferencia();
      reportar("screenshot", detalhes);
    };
    const naTeclaSolta = (e: KeyboardEvent) => {
      if (e.key === "PrintScreen") {
        captura("Tecla Print Screen");
        return;
      }
      if ((e.key === "Meta" || e.key === "Shift") && combo.armado) {
        if (!combo.outraEntrada && ehMac()) captura("Cmd+Shift soltos sem outra tecla (provável Cmd+Shift+3/4/5)");
        combo.armado = false;
      }
    };
    const naTeclaCaptura = (e: KeyboardEvent): boolean => {
      if (e.key === "PrintScreen") {
        e.preventDefault();
        captura("Tecla Print Screen");
        return true;
      }
      if (e.metaKey && e.shiftKey && ["3", "4", "5", "6"].includes(e.key)) {
        e.preventDefault();
        captura(`Cmd+Shift+${e.key}`);
        return true;
      }
      if (e.key === "Meta" || e.key === "Shift") {
        if (e.metaKey && e.shiftKey) {
          combo.armado = true;
          combo.outraEntrada = false;
          winShiftEm = Date.now();
        }
      } else if (combo.armado) {
        combo.outraEntrada = true; // Cmd+Shift+Z etc. no editor: não é captura
      }
      return false;
    };
    const naEntradaDoMouse = () => {
      if (combo.armado) combo.outraEntrada = true;
    };

    const naTecla = (e: KeyboardEvent) => {
      if (naTeclaCaptura(e)) return;
      const atalho = ehAtalhoBloqueado(e);
      if (atalho) {
        e.preventDefault();
        e.stopPropagation();
        reportar("blocked_shortcut", `Tentou usar ${atalho}`);
      } else if (ehAtalhoSilencioso(e)) {
        e.preventDefault();
      }
    };
    const semMenu = (e: MouseEvent) => e.preventDefault();
    const antesDeSair = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = ""; // navegadores exibem o aviso padrão "Sair do site?"
    };

    document.addEventListener("visibilitychange", naVisibilidade);
    document.addEventListener("fullscreenchange", naTelaCheia);
    window.addEventListener("blur", naPerdaDeFoco);
    window.addEventListener("keydown", naTecla, { capture: true });
    window.addEventListener("keyup", naTeclaSolta, { capture: true });
    window.addEventListener("mousedown", naEntradaDoMouse, { capture: true });
    document.addEventListener("contextmenu", semMenu);
    window.addEventListener("beforeunload", antesDeSair);
    return () => {
      document.removeEventListener("visibilitychange", naVisibilidade);
      document.removeEventListener("fullscreenchange", naTelaCheia);
      window.removeEventListener("blur", naPerdaDeFoco);
      window.removeEventListener("keydown", naTecla, { capture: true });
      window.removeEventListener("keyup", naTeclaSolta, { capture: true });
      window.removeEventListener("mousedown", naEntradaDoMouse, { capture: true });
      document.removeEventListener("contextmenu", semMenu);
      window.removeEventListener("beforeunload", antesDeSair);
    };
  }, [ativo, reportar]);

  return { emTelaCheia, reportar };
}
