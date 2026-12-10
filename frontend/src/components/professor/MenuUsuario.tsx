"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { PAPEL, type UsuarioEquipe } from "@/lib/equipe";

/** Ícone de pessoa (círculo com cabeça e ombros). */
export function IconeUsuario({ className = "h-7 w-7" }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} className={className} aria-hidden="true">
      <circle cx="12" cy="12" r="10" />
      <circle cx="12" cy="10" r="3.2" />
      <path d="M6.2 18.4a6.6 6.6 0 0 1 11.6 0" strokeLinecap="round" />
    </svg>
  );
}

function Seta({ aberto }: { aberto: boolean }) {
  return (
    <svg viewBox="0 0 20 20" fill="currentColor" aria-hidden="true" className={`h-4 w-4 transition-transform ${aberto ? "rotate-180" : ""}`}>
      <path d="M5.3 7.3a1 1 0 0 1 1.4 0L10 10.6l3.3-3.3a1 1 0 1 1 1.4 1.4l-4 4a1 1 0 0 1-1.4 0l-4-4a1 1 0 0 1 0-1.4Z" />
    </svg>
  );
}

/** Menu do usuário logado: ícone + nome + seta; abre Perfil, Configurações e Sair. */
export default function MenuUsuario({ eu, onSair }: { eu: UsuarioEquipe; onSair: () => void }) {
  const [aberto, setAberto] = useState(false);
  const raiz = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!aberto) return;
    const fora = (e: MouseEvent) => {
      if (raiz.current && !raiz.current.contains(e.target as Node)) setAberto(false);
    };
    const tecla = (e: KeyboardEvent) => e.key === "Escape" && setAberto(false);
    document.addEventListener("mousedown", fora);
    document.addEventListener("keydown", tecla);
    return () => {
      document.removeEventListener("mousedown", fora);
      document.removeEventListener("keydown", tecla);
    };
  }, [aberto]);

  const item = "flex w-full items-center gap-2 px-4 py-2 text-left text-sm text-slate-700 hover:bg-slate-100";

  return (
    <div ref={raiz} className="relative">
      <button
        type="button"
        onClick={() => setAberto(!aberto)}
        aria-haspopup="menu"
        aria-expanded={aberto}
        aria-label={`Menu de ${eu.nome}`}
        className="flex items-center gap-2 rounded-full py-1 pr-2 pl-1 text-slate-200 hover:bg-slate-800 hover:text-white"
      >
        <IconeUsuario />
        <span className="hidden max-w-40 truncate text-sm font-medium sm:inline">{eu.nome}</span>
        <Seta aberto={aberto} />
      </button>
      {aberto && (
        <div role="menu" className="absolute right-0 z-50 mt-2 w-64 overflow-hidden rounded-lg bg-white py-1 shadow-xl ring-1 ring-black/10">
          <div className="border-b border-slate-100 px-4 py-3">
            <div className="flex items-center gap-2">
              <span className="truncate font-semibold text-slate-900">{eu.nome}</span>
              <span className={`rounded px-1.5 py-0.5 text-[10px] font-bold uppercase ${PAPEL[eu.papel].cor}`}>{PAPEL[eu.papel].rotulo}</span>
            </div>
            <div className="truncate text-xs text-slate-500">{eu.email}</div>
          </div>
          <Link role="menuitem" href="/professor/perfil" className={item} onClick={() => setAberto(false)}>
            Perfil
          </Link>
          <Link role="menuitem" href="/professor/configuracoes" className={item} onClick={() => setAberto(false)}>
            Configurações
          </Link>
          <div className="my-1 border-t border-slate-100" />
          <button role="menuitem" type="button" className={`${item} text-red-600!`} onClick={onSair}>
            Sair
          </button>
          <div className="border-t border-slate-100 px-4 py-2 text-[11px] text-slate-400">
            Maratona Python · versão {process.env.NEXT_PUBLIC_VERSAO}
          </div>
        </div>
      )}
    </div>
  );
}
