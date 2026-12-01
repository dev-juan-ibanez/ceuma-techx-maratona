"use client";

import { createContext, useContext } from "react";

export type Papel = "admin" | "professor" | "monitor";

export interface UsuarioEquipe {
  id: number;
  nome: string;
  email: string;
  papel: Papel;
  /** Em nome de quem pode criar salas/questões (seletor aparece se houver mais de um). */
  responsaveis: { id: number; nome: string }[];
  /** Para monitores: os professores que auxilia. */
  auxilia?: { id: number; nome: string }[];
}

export const PAPEL: Record<Papel, { rotulo: string; cor: string }> = {
  admin: { rotulo: "Admin", cor: "bg-rose-600 text-white" },
  professor: { rotulo: "Professor", cor: "bg-sky-600 text-white" },
  monitor: { rotulo: "Monitor", cor: "bg-amber-400 text-amber-950" },
};

export const EquipeContext = createContext<UsuarioEquipe | null>(null);
/** Atualiza o usuário logado no painel (ex.: depois de mudar nome/e-mail nas Configurações). */
export const AtualizarEquipeContext = createContext<(u: UsuarioEquipe) => void>(() => {});

/** Usuário logado no painel (admin, professor ou monitor). */
export function useEquipe(): UsuarioEquipe {
  const eu = useContext(EquipeContext);
  if (!eu) throw new Error("useEquipe fora do painel");
  return eu;
}
