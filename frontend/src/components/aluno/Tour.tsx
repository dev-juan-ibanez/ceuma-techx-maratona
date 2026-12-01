"use client";

import { type ReactNode, useEffect, useLayoutEffect, useRef, useState } from "react";

export interface PassoTour {
  /** valor do atributo data-tour do elemento a destacar; sem alvo = cartão centralizado */
  alvo?: string;
  titulo: string;
  texto: ReactNode;
}

const MARGEM = 8; // folga do destaque em volta do elemento
const LARGURA = 380;

/**
 * Tour guiado: escurece a tela e "recorta" um buraco em volta do elemento do passo atual
 * (box-shadow gigante), com um cartão explicativo ao lado. Sem dependências externas.
 */
export default function Tour({ passos, onFim }: { passos: PassoTour[]; onFim: () => void }) {
  const [i, setI] = useState(0);
  const [rect, setRect] = useState<DOMRect | null>(null);
  const cartao = useRef<HTMLDivElement>(null);
  const [alturaCartao, setAlturaCartao] = useState(240);
  const passo = passos[i];
  const ultimo = i === passos.length - 1;

  useLayoutEffect(() => {
    const medir = () => {
      const el = passo.alvo ? document.querySelector<HTMLElement>(`[data-tour="${passo.alvo}"]`) : null;
      el?.scrollIntoView({ block: "nearest", inline: "nearest" });
      setRect(el ? el.getBoundingClientRect() : null);
    };
    // Mede o alvo do passo atual (layout real do DOM) para posicionar o destaque.
    medir();
    window.addEventListener("resize", medir);
    return () => window.removeEventListener("resize", medir);
  }, [passo]);

  // Altura real do cartão (muda com o texto de cada passo): usada para nunca sair da tela.
  useLayoutEffect(() => {
    if (cartao.current) setAlturaCartao(cartao.current.offsetHeight);
  }, [i, rect]);

  useEffect(() => {
    const tecla = (e: KeyboardEvent) => {
      if (!["Escape", "ArrowRight", "ArrowLeft", "Enter"].includes(e.key)) return;
      e.preventDefault();
      e.stopPropagation(); // não deixa a tecla chegar ao editor
      if (e.key === "Escape") onFim();
      else if (e.key === "ArrowLeft") setI((x) => Math.max(0, x - 1));
      else if (ultimo) onFim();
      else setI((x) => x + 1);
    };
    window.addEventListener("keydown", tecla, { capture: true });
    return () => window.removeEventListener("keydown", tecla, { capture: true });
  }, [ultimo, onFim]);

  // Posição do cartão: abaixo do alvo, acima, ao lado (alvos altos, como o enunciado) ou, em último
  // caso, por cima do alvo. Sempre dentro da tela.
  let estiloCartao: React.CSSProperties;
  if (rect) {
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const largura = Math.min(LARGURA, vw - 32);
    const folga = MARGEM + 10;
    const dentro = (v: number, min: number, max: number) => Math.min(Math.max(v, min), Math.max(min, max));
    const leftAlinhado = dentro(rect.left, 16, vw - largura - 16);
    const topLateral = dentro(rect.top, 16, vh - alturaCartao - 16);
    if (rect.bottom + folga + alturaCartao + 16 <= vh) {
      estiloCartao = { left: leftAlinhado, top: rect.bottom + folga, width: largura };
    } else if (rect.top - folga - alturaCartao >= 16) {
      estiloCartao = { left: leftAlinhado, top: rect.top - folga - alturaCartao, width: largura };
    } else if (rect.right + folga + largura + 16 <= vw) {
      estiloCartao = { left: rect.right + folga, top: topLateral, width: largura };
    } else if (rect.left - folga - largura >= 16) {
      estiloCartao = { left: rect.left - folga - largura, top: topLateral, width: largura };
    } else {
      estiloCartao = { left: leftAlinhado, top: dentro(rect.top + 16, 16, vh - alturaCartao - 16), width: largura };
    }
  } else {
    estiloCartao = { left: "50%", top: "50%", transform: "translate(-50%, -50%)", width: LARGURA + 60 };
  }

  return (
    <div role="dialog" aria-modal="true" aria-label="Tutorial da prova">
      {/* Bloqueia cliques na prova durante o tour. */}
      <div className={`fixed inset-0 z-[60] ${rect ? "" : "bg-slate-950/75"}`} />
      {rect && (
        <div
          className="pointer-events-none fixed z-[60] rounded-lg ring-2 ring-sky-400 transition-all duration-300"
          style={{
            left: rect.left - MARGEM,
            top: rect.top - MARGEM,
            width: rect.width + MARGEM * 2,
            height: rect.height + MARGEM * 2,
            boxShadow: "0 0 0 9999px rgba(2, 6, 23, 0.75)",
          }}
        />
      )}
      <div
        ref={cartao}
        className="fixed z-[61] max-h-[calc(100vh-32px)] overflow-y-auto rounded-xl bg-white p-5 text-slate-800 shadow-2xl transition-all duration-300"
        style={estiloCartao}
      >
        <div className="mb-1 flex items-center justify-between text-xs font-semibold text-sky-700">
          <span>
            Tutorial · {i + 1} de {passos.length}
          </span>
          <button type="button" onClick={onFim} className="text-slate-400 hover:text-slate-700">
            Pular tutorial
          </button>
        </div>
        <h3 className="text-lg font-bold">{passo.titulo}</h3>
        <div className="mt-1.5 text-sm leading-relaxed text-slate-600">{passo.texto}</div>
        <div className="mt-4 flex items-center justify-between">
          <div className="flex gap-1">
            {passos.map((_, j) => (
              <span key={j} className={`h-1.5 w-1.5 rounded-full ${j === i ? "bg-sky-600" : "bg-slate-300"}`} />
            ))}
          </div>
          <div className="flex gap-2">
            {i > 0 && (
              <button onClick={() => setI(i - 1)} className="rounded-md px-3 py-1.5 text-sm font-semibold text-slate-600 hover:bg-slate-100">
                ← Voltar
              </button>
            )}
            <button
              autoFocus
              onClick={() => (ultimo ? onFim() : setI(i + 1))}
              className="rounded-md bg-sky-700 px-4 py-1.5 text-sm font-semibold text-white hover:bg-sky-800"
            >
              {ultimo ? "Começar a prova!" : "Próximo →"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
