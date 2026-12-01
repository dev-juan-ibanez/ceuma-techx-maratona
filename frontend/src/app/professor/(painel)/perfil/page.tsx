"use client";

import Link from "next/link";

import { IconeUsuario } from "@/components/professor/MenuUsuario";
import { Cartao } from "@/components/ui";
import { PAPEL, useEquipe } from "@/lib/equipe";

const O_QUE_FAZ = {
  admin: "Tudo o que o professor faz, em todas as salas e questões. Também gerencia os usuários e vê a auditoria.",
  professor: "Cria e conduz as próprias maratonas e questões.",
  monitor: "Ajuda os professores vinculados: acompanha as provas, atende alunos e cria salas e questões. Não exclui nada.",
} as const;

export default function Perfil() {
  const eu = useEquipe();
  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <h1 className="text-2xl font-bold">Perfil</h1>
      <Cartao>
        <div className="flex items-center gap-4">
          <IconeUsuario className="h-14 w-14 text-slate-400" />
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xl font-semibold">{eu.nome}</span>
              <span className={`rounded px-1.5 py-0.5 text-[10px] font-bold uppercase ${PAPEL[eu.papel].cor}`}>{PAPEL[eu.papel].rotulo}</span>
            </div>
            <div className="truncate text-sm text-slate-500">{eu.email}</div>
          </div>
        </div>
        <dl className="mt-5 space-y-3 text-sm">
          <div>
            <dt className="font-medium text-slate-700">O que você pode fazer</dt>
            <dd className="text-slate-600">{O_QUE_FAZ[eu.papel]}</dd>
          </div>
          {eu.papel === "monitor" && (
            <div>
              <dt className="font-medium text-slate-700">Professores que você auxilia</dt>
              <dd className="text-slate-600">
                {eu.auxilia?.length ? eu.auxilia.map((p) => p.nome).join(", ") : "Nenhum ainda. Peça ao administrador para vincular você a um professor."}
              </dd>
            </div>
          )}
        </dl>
        <div className="mt-6 flex flex-wrap items-center gap-3 border-t border-slate-100 pt-4">
          <Link href="/professor/configuracoes" className="rounded-md bg-sky-700 px-4 py-2 text-sm font-medium text-white hover:bg-sky-800">
            Editar nome, e-mail ou senha
          </Link>
          <span className="text-xs text-slate-500">O papel só pode ser alterado por um administrador.</span>
        </div>
      </Cartao>
    </div>
  );
}
