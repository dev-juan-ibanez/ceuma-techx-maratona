"use client";

import { type MouseEvent, useEffect, useState } from "react";

import { copiarTexto } from "@/lib/copiar";

/** Botão que copia `texto` e mostra "Copiado!" por 2 s (ou "Não deu: copie à mão"). */
export default function BotaoCopiar({
  texto,
  rotulo = "copiar",
  className = "",
  titulo,
}: {
  texto: string;
  rotulo?: string;
  className?: string;
  titulo?: string;
}) {
  const [estado, setEstado] = useState<"ok" | "erro" | null>(null);
  useEffect(() => {
    if (!estado) return;
    const t = setTimeout(() => setEstado(null), 2000);
    return () => clearTimeout(t);
  }, [estado]);

  async function copiar(e: MouseEvent) {
    e.stopPropagation(); // dentro da projeção, o clique fora fecha a tela
    setEstado((await copiarTexto(texto)) ? "ok" : "erro");
  }

  return (
    <button type="button" onClick={copiar} className={className} title={titulo ?? `Copiar ${texto}`}>
      <span aria-live="polite">{estado === "ok" ? "✓ Copiado!" : estado === "erro" ? "Não deu: copie à mão" : rotulo}</span>
    </button>
  );
}
