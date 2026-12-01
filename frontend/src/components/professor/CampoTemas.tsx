"use client";

import { type KeyboardEvent, useId, useState } from "react";

/** Temas da questão como etiquetas: digite e aperte Enter (ou vírgula); × remove. */
export default function CampoTemas({
  valor,
  onChange,
  sugestoes = [],
}: {
  valor: string[];
  onChange: (temas: string[]) => void;
  sugestoes?: string[];
}) {
  const [texto, setTexto] = useState("");
  const idLista = useId();

  function adicionar(t: string) {
    const tema = t.replace(/\s+/g, " ").trim().toLowerCase().slice(0, 40);
    if (tema && !valor.includes(tema) && valor.length < 10) onChange([...valor, tema]);
    setTexto("");
  }
  function tecla(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === "Enter" || e.key === ",") {
      e.preventDefault();
      adicionar(texto);
    } else if (e.key === "Backspace" && !texto && valor.length) {
      onChange(valor.slice(0, -1));
    }
  }

  return (
    <div className="flex min-h-[42px] flex-wrap items-center gap-1.5 rounded-md border border-slate-300 bg-white px-2 py-1.5 shadow-sm focus-within:border-sky-500 focus-within:ring-2 focus-within:ring-sky-200">
      {valor.map((t) => (
        <span key={t} className="inline-flex items-center gap-1 rounded-full bg-sky-50 px-2 py-0.5 text-sm text-sky-800 ring-1 ring-sky-200">
          {t}
          <button type="button" aria-label={`Tirar o tema ${t}`} className="text-sky-500 hover:text-sky-800" onClick={() => onChange(valor.filter((x) => x !== t))}>
            ×
          </button>
        </span>
      ))}
      <input
        aria-label="Adicionar tema"
        list={idLista}
        value={texto}
        onChange={(e) => setTexto(e.target.value)}
        onKeyDown={tecla}
        onBlur={() => texto.trim() && adicionar(texto)}
        placeholder={valor.length ? "" : "ex.: laços, condicionais (Enter para adicionar)"}
        className="min-w-40 flex-1 border-0 bg-transparent p-1 text-sm focus:outline-none"
      />
      <datalist id={idLista}>
        {sugestoes.filter((s) => !valor.includes(s)).map((s) => (
          <option key={s} value={s} />
        ))}
      </datalist>
    </div>
  );
}
