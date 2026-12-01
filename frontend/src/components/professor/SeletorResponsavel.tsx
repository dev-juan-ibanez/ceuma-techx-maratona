"use client";

import { Campo } from "@/components/ui";
import { useEquipe } from "@/lib/equipe";

/** Professor responsável por uma sala/questão nova. Só aparece quando há mais de uma opção
 *  (admin, ou monitor que auxilia vários professores). */
export default function SeletorResponsavel({ valor, onChange }: { valor: number | null; onChange: (id: number) => void }) {
  const eu = useEquipe();
  if (eu.responsaveis.length <= 1) return null;
  return (
    <Campo rotulo="Professor responsável" dica="A sala/questão aparece para ele e para os monitores dele.">
      <select
        aria-label="Professor responsável"
        required
        value={valor ?? ""}
        onChange={(e) => onChange(Number(e.target.value))}
        className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
      >
        <option value="" disabled>
          Selecione...
        </option>
        {eu.responsaveis.map((r) => (
          <option key={r.id} value={r.id}>
            {r.nome}
            {r.id === eu.id ? " (você)" : ""}
          </option>
        ))}
      </select>
    </Campo>
  );
}

/** Valor inicial: você mesmo (admin/professor) ou o único professor que o monitor auxilia. */
export function responsavelPadrao(eu: { id: number; papel: string; responsaveis: { id: number }[] }): number | null {
  if (eu.responsaveis.some((r) => r.id === eu.id)) return eu.id;
  return eu.responsaveis.length === 1 ? eu.responsaveis[0].id : null;
}
