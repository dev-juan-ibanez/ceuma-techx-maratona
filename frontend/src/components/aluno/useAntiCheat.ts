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
    travarEsc();
    return true;
  } catch {
    return false;
  }
}

/**
 * Chrome/Edge: com a tela cheia ligada, a "Keyboard Lock API" entrega o Esc à página em vez de
 * sair da tela cheia na hora. Assim a prova pergunta antes ("Deseja sair da tela cheia?") e um
 * Esc sem querer não pausa a prova. (Segurar o Esc por 2 s ainda sai: é regra do navegador.)
 * Firefox e Safari não têm essa API: lá o Esc sai direto, como antes.
 */
function travarEsc() {
  const teclado = (navigator as Navigator & { keyboard?: { lock?: (teclas: string[]) => Promise<void> } }).keyboard;
  void teclado?.lock?.(["Escape"]).catch(() => {});
}

/** Esc deve ficar com o editor quando ele está usando (fechar sugestões, busca etc.). */
function escDoEditor(): boolean {
  return !!document.querySelector(
    ".monaco-editor .suggest-widget.visible, .monaco-editor .parameter-hints-widget.visible, .monaco-editor .find-widget.visible",
  );
}

interface Opcoes {
  /** Monitorar? (só durante a prova, e não enquanto já está pausado) */
  ativo: boolean;
  onInfracao: (tipo: TipoInfracao, detalhes: string) => void;
  /** Esc em tela cheia (com o Esc travado): perguntar se quer mesmo sair. */
  onEsc?: () => void;
}

export function useAntiCheat({ ativo, onInfracao, onEsc }: Opcoes) {
  const [emTelaCheia, setEmTelaCheia] = useState(false);
  const ultimoEvento = useRef(0);
  const callback = useRef(onInfracao);
  const aoEsc = useRef(onEsc);
  useEffect(() => {
    callback.current = onInfracao;
    aoEsc.current = onEsc;
  }, [onInfracao, onEsc]);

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
      // Mac: Cmd+Shift ainda apertados e a janela perde o foco = Cmd+Shift+4/5 abriu a mira ou a
      // barra de captura do sistema (o "4"/"5" nunca chega à página).
      if (ehMac() && comboSuspeito()) {
        capturaMac("perdeu o foco");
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
    // O sistema operacional SEMPRE consegue tirar print; a página só percebe sinais e registra.
    // Windows: Print Screen chega como tecla (às vezes só no keyup). Win+Shift+S (Ferramenta de
    // Captura): a página recebe Win e Shift e logo perde o foco.
    // Mac: Cmd+Shift+3/4/5 é "engolido" pelo sistema: a página vê Cmd e Shift descerem e mais
    // nenhuma tecla. Com a mira (Cmd+Shift+4) ou a barra (Cmd+Shift+5) na tela, nem o "soltar"
    // do Cmd/Shift chega. Por isso, além do soltar, valem estes sinais com o combo armado:
    //   * a janela perde o foco;
    //   * chega um evento (mouse/tecla) já SEM Cmd ou Shift apertados (foram soltos "escondidos");
    //   * Cmd+Shift ficam parados por mais de 1,2 s (a pessoa está escolhendo a área do print).
    // Cmd+Shift+Z/K etc. no editor: chega a outra tecla, então não é captura.
    const combo = { armado: false, outraEntrada: false, em: 0, timer: 0 as ReturnType<typeof setTimeout> | 0 };
    let winShiftEm = 0;
    const captura = (detalhes: string) => {
      sobrescreverAreaDeTransferencia();
      reportar("screenshot", detalhes);
    };
    const desarmar = () => {
      combo.armado = false;
      if (combo.timer) clearTimeout(combo.timer);
      combo.timer = 0;
    };
    const comboSuspeito = () => combo.armado && !combo.outraEntrada;
    const capturaMac = (sinal: string) => {
      desarmar();
      captura(`Provável Cmd+Shift+3/4/5 (${sinal})`);
    };
    /** Evento que chegou sem Cmd/Shift enquanto o combo estava armado: soltaram fora da página. */
    const conferirModificadores = (e: KeyboardEvent | MouseEvent) => {
      if (!combo.armado) return;
      if (e.metaKey && e.shiftKey) return;
      if (comboSuspeito() && ehMac()) capturaMac("teclas soltas fora da página");
      else desarmar();
    };
    const naTeclaSolta = (e: KeyboardEvent) => {
      if (e.key === "PrintScreen") {
        captura("Tecla Print Screen");
        return;
      }
      // keyup de 3/4/5/6 com Cmd+Shift (alguns navegadores entregam só o soltar)
      if (ehMac() && e.metaKey && e.shiftKey && ["3", "4", "5", "6"].includes(e.key)) {
        capturaMac(`tecla ${e.key}`);
        return;
      }
      if ((e.key === "Meta" || e.key === "Shift") && combo.armado) {
        if (comboSuspeito() && ehMac()) capturaMac("Cmd+Shift soltos sem outra tecla");
        desarmar();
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
        if (ehMac()) capturaMac(`Cmd+Shift+${e.key}`);
        else captura(`Cmd+Shift+${e.key}`);
        return true;
      }
      if (e.key === "Meta" || e.key === "Shift") {
        if (e.metaKey && e.shiftKey && !combo.armado) {
          combo.armado = true;
          combo.outraEntrada = false;
          combo.em = Date.now();
          winShiftEm = Date.now();
          if (ehMac()) {
            if (combo.timer) clearTimeout(combo.timer);
            combo.timer = setTimeout(() => {
              combo.timer = 0;
              if (comboSuspeito()) capturaMac("Cmd+Shift segurados sem outra tecla");
            }, 1200);
          }
        }
      } else if (combo.armado) {
        if (e.metaKey && e.shiftKey) combo.outraEntrada = true; // Cmd+Shift+Z etc. no editor: não é captura
        else conferirModificadores(e);
      }
      return false;
    };
    const naEntradaDoMouse = (e: MouseEvent) => {
      if (!combo.armado) return;
      if (e.metaKey && e.shiftKey) combo.outraEntrada = true; // Cmd+Shift+clique: uso normal
      else conferirModificadores(e);
    };
    const noMovimentoDoMouse = (e: MouseEvent) => conferirModificadores(e);
    const naVolta = () => {
      // Voltou o foco com o combo ainda "armado" (o soltar nunca chegou): foi o print.
      if (comboSuspeito() && ehMac()) capturaMac("teclas soltas fora da página");
    };

    const naTecla = (e: KeyboardEvent) => {
      if (e.key === "Escape" && document.fullscreenElement) {
        // Com uma janela aberta, o Esc é dela (fecha/cancela); no editor, fecha as sugestões.
        if (document.querySelector('[role="dialog"]') || escDoEditor()) return;
        e.preventDefault();
        aoEsc.current?.();
        return;
      }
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
    window.addEventListener("mousemove", noMovimentoDoMouse, { capture: true, passive: true });
    window.addEventListener("focus", naVolta);
    document.addEventListener("contextmenu", semMenu);
    window.addEventListener("beforeunload", antesDeSair);
    return () => {
      document.removeEventListener("visibilitychange", naVisibilidade);
      document.removeEventListener("fullscreenchange", naTelaCheia);
      window.removeEventListener("blur", naPerdaDeFoco);
      window.removeEventListener("keydown", naTecla, { capture: true });
      window.removeEventListener("keyup", naTeclaSolta, { capture: true });
      window.removeEventListener("mousedown", naEntradaDoMouse, { capture: true });
      window.removeEventListener("mousemove", noMovimentoDoMouse, { capture: true });
      window.removeEventListener("focus", naVolta);
      desarmar();
      document.removeEventListener("contextmenu", semMenu);
      window.removeEventListener("beforeunload", antesDeSair);
    };
  }, [ativo, reportar]);

  return { emTelaCheia, reportar };
}
