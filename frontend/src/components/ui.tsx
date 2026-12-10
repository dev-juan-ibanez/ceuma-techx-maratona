"use client";

import { type ComponentProps, type InputHTMLAttributes, type ReactNode, type TextareaHTMLAttributes, useState } from "react";

import { FAIXA, SITUACAO, STATUS } from "@/lib/format";
import type { Faixa, SituacaoSala, Status } from "@/lib/types";

const juntar = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");

type Variante = "primario" | "secundario" | "perigo" | "sucesso" | "fantasma";
const VARIANTES: Record<Variante, string> = {
  primario: "bg-sky-700 text-white hover:bg-sky-800",
  secundario: "bg-white text-slate-800 ring-1 ring-slate-300 hover:bg-slate-50",
  perigo: "bg-red-600 text-white hover:bg-red-700",
  sucesso: "bg-emerald-600 text-white hover:bg-emerald-700",
  fantasma: "text-slate-600 hover:bg-slate-100",
};

export function Botao({
  variante = "primario",
  carregando,
  className,
  children,
  disabled,
  ...props
}: ComponentProps<"button"> & { variante?: Variante; carregando?: boolean }) {
  return (
    <button
      {...props}
      disabled={disabled || carregando}
      className={juntar(
        "inline-flex items-center justify-center gap-2 rounded-md px-4 py-2 text-sm font-semibold transition",
        "disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-sky-500",
        VARIANTES[variante],
        className,
      )}
    >
      {carregando && <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-t-transparent" />}
      {children}
    </button>
  );
}

export function Campo({ rotulo, dica, children }: { rotulo: string; dica?: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block text-sm font-medium text-slate-700">{rotulo}</span>
      {children}
      {dica && <span className="mt-1 block text-xs text-slate-500">{dica}</span>}
    </label>
  );
}

const estiloEntrada =
  "w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm shadow-sm focus:border-sky-500 focus:outline-none focus:ring-2 focus:ring-sky-200";

export function Entrada({ className, ...props }: InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={juntar(estiloEntrada, className)} />;
}

/** Campo de senha com o "olhinho" para mostrar/ocultar o que foi digitado. */
export function EntradaSenha({ className, ...props }: Omit<InputHTMLAttributes<HTMLInputElement>, "type">) {
  const [visivel, setVisivel] = useState(false);
  return (
    <div className="relative">
      <input {...props} type={visivel ? "text" : "password"} className={juntar(estiloEntrada, "pr-10", className)} />
      <button
        type="button"
        onClick={() => setVisivel((v) => !v)}
        aria-label={visivel ? "Ocultar senha" : "Mostrar senha"}
        aria-pressed={visivel}
        title={visivel ? "Ocultar senha" : "Mostrar senha"}
        className="absolute inset-y-0 right-0 flex w-10 items-center justify-center rounded-r-md text-slate-400 hover:text-slate-700 focus-visible:text-sky-700 focus-visible:outline-none"
      >
        {visivel ? (
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="size-5" aria-hidden="true">
            <path d="M10.7 5.1A10.4 10.4 0 0 1 12 5c6.5 0 10 7 10 7a17.6 17.6 0 0 1-3.2 4.2" />
            <path d="M6.6 6.6C3.7 8.5 2 12 2 12s3.5 7 10 7a9.7 9.7 0 0 0 5.4-1.6" />
            <path d="M9.9 9.9a3 3 0 0 0 4.2 4.2" />
            <path d="m2 2 20 20" />
          </svg>
        ) : (
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="size-5" aria-hidden="true">
            <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z" />
            <circle cx="12" cy="12" r="3" />
          </svg>
        )}
      </button>
    </div>
  );
}

export function AreaTexto({ className, ...props }: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea {...props} className={juntar(estiloEntrada, "font-mono", className)} />;
}

export function Cartao({ className, children }: { className?: string; children: ReactNode }) {
  return <div className={juntar("rounded-lg border border-slate-200 bg-white p-5 shadow-sm", className)}>{children}</div>;
}

export function Selo({ className, children }: { className?: string; children: ReactNode }) {
  return (
    <span className={juntar("inline-flex items-center rounded px-2 py-0.5 text-xs font-semibold whitespace-nowrap", className)}>
      {children}
    </span>
  );
}

export const SeloStatus = ({ status, curto }: { status: Status; curto?: boolean }) => (
  <Selo className={STATUS[status].cor}>{curto ? STATUS[status].sigla : STATUS[status].rotulo}</Selo>
);
export const SeloSituacao = ({ situacao }: { situacao: SituacaoSala }) => (
  <Selo className={SITUACAO[situacao].cor}>{SITUACAO[situacao].rotulo}</Selo>
);
/** Faixa principal (branca/amarela/azul) e, se marcada, a preta junto. */
export const SeloFaixa = ({ faixa, preta }: { faixa: Faixa; preta?: boolean }) => (
  <span className="inline-flex gap-1">
    <Selo className={FAIXA[faixa].cor}>{FAIXA[faixa].rotulo}</Selo>
    {preta && faixa !== "preta" && <Selo className={FAIXA.preta.cor}>{FAIXA.preta.rotulo}</Selo>}
  </span>
);

export function Alerta({ tipo = "erro", children }: { tipo?: "erro" | "info" | "sucesso"; children: ReactNode }) {
  const cores = {
    erro: "border-red-200 bg-red-50 text-red-800",
    info: "border-sky-200 bg-sky-50 text-sky-800",
    sucesso: "border-emerald-200 bg-emerald-50 text-emerald-800",
  };
  return (
    <div role={tipo === "erro" ? "alert" : "status"} className={juntar("rounded-md border px-3 py-2 text-sm", cores[tipo])}>
      {children}
    </div>
  );
}

export function Carregando({ texto = "Carregando..." }: { texto?: string }) {
  return (
    <div className="flex flex-1 items-center justify-center gap-3 p-10 text-slate-500">
      <span className="h-5 w-5 animate-spin rounded-full border-2 border-sky-600 border-t-transparent" />
      {texto}
    </div>
  );
}

/** Selo do tipo da sala (a maratona individual, que é o padrão, não ganha selo). */
export function SeloTipo({ tipo }: { tipo?: "individual" | "equipe" | "classe" }) {
  if (!tipo || tipo === "individual") return null;
  return (
    <span
      className={`rounded-full px-2 py-0.5 text-xs font-medium whitespace-nowrap ring-1 ${
        tipo === "equipe" ? "bg-violet-50 text-violet-800 ring-violet-200" : "bg-teal-50 text-teal-800 ring-teal-200"
      }`}
    >
      {tipo === "equipe" ? "👥 Em equipe" : "📚 Classe"}
    </span>
  );
}
