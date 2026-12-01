"use client";

import { type ReactNode, useCallback, useEffect, useRef, useState } from "react";

import { Botao } from "@/components/ui";

/**
 * Janela modal do sistema. Nunca use window.alert/confirm/prompt: use isto (ou useConfirmar).
 * Esc e clique fora fecham (quando `onFechar` é passado).
 */
export function Modal({
  titulo,
  onFechar,
  children,
  largura = "max-w-md",
}: {
  titulo: string;
  onFechar?: () => void;
  children: ReactNode;
  largura?: string;
}) {
  useEffect(() => {
    if (!onFechar) return;
    const tecla = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.stopPropagation();
        onFechar();
      }
    };
    window.addEventListener("keydown", tecla, true);
    return () => window.removeEventListener("keydown", tecla, true);
  }, [onFechar]);

  return (
    <div
      className="fixed inset-0 z-[60] flex items-center justify-center bg-black/60 p-4"
      onMouseDown={(e) => e.target === e.currentTarget && onFechar?.()}
    >
      <div role="dialog" aria-modal="true" aria-label={titulo} className={`max-h-[92vh] w-full overflow-y-auto ${largura} rounded-xl bg-white p-6 shadow-2xl`}>
        <h2 className="text-lg font-bold">{titulo}</h2>
        <div className="mt-3">{children}</div>
      </div>
    </div>
  );
}

export interface OpcoesConfirmacao {
  titulo: string;
  mensagem: ReactNode;
  /** Texto do botão de confirmar (ex.: "Excluir sala"). */
  confirmar?: string;
  cancelar?: string;
  /** Ação destrutiva/irreversível: botão vermelho e o foco começa em "Cancelar". */
  perigo?: boolean;
}

/**
 * Confirmação com Cancelar/Confirmar. Uso:
 *   const { confirmar, modalConfirmacao } = useConfirmar();
 *   if (!(await confirmar({ titulo, mensagem, perigo: true }))) return;
 *   ... e renderize {modalConfirmacao} no componente.
 */
export function useConfirmar() {
  const [pedido, setPedido] = useState<{ opcoes: OpcoesConfirmacao; responder: (ok: boolean) => void } | null>(null);

  const confirmar = useCallback(
    (opcoes: OpcoesConfirmacao) =>
      new Promise<boolean>((resolve) => {
        setPedido({
          opcoes,
          responder: (ok) => {
            setPedido(null);
            resolve(ok);
          },
        });
      }),
    [],
  );

  const modalConfirmacao = pedido ? <ModalConfirmacao {...pedido.opcoes} onResposta={pedido.responder} /> : null;
  return { confirmar, modalConfirmacao };
}

function ModalConfirmacao({
  titulo,
  mensagem,
  confirmar = "Confirmar",
  cancelar = "Cancelar",
  perigo = false,
  onResposta,
}: OpcoesConfirmacao & { onResposta: (ok: boolean) => void }) {
  const refCancelar = useRef<HTMLButtonElement>(null);
  const refConfirmar = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    (perigo ? refCancelar : refConfirmar).current?.focus();
  }, [perigo]);

  return (
    <Modal titulo={titulo} onFechar={() => onResposta(false)}>
      <div className="text-sm text-slate-600">{mensagem}</div>
      <div className="mt-6 flex justify-end gap-2">
        <Botao ref={refCancelar} type="button" variante="secundario" onClick={() => onResposta(false)}>
          {cancelar}
        </Botao>
        <Botao ref={refConfirmar} type="button" variante={perigo ? "perigo" : "primario"} onClick={() => onResposta(true)}>
          {confirmar}
        </Botao>
      </div>
    </Modal>
  );
}
