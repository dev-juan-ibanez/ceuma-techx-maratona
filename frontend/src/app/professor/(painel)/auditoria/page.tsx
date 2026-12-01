"use client";

import { useState } from "react";

import { GRUPOS_ACAO, ListaAuditoria } from "@/components/professor/Auditoria";
import { Alerta, Botao } from "@/components/ui";
import { ApiError, baixarArquivo } from "@/lib/api";
import { useEquipe } from "@/lib/equipe";
import type { Sala } from "@/lib/types";
import { useDados } from "@/lib/useDados";

const estiloSelect = "w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm";

export default function Auditoria() {
  const eu = useEquipe();
  const admin = eu.papel === "admin";
  const { dados: usuarios } = useDados<{ id: number; nome: string; email: string }[]>(admin ? "/admin/usuarios" : null);
  const { dados: salas } = useDados<Sala[]>(admin ? "/professor/salas" : null);
  const [filtro, setFiltro] = useState({ usuario_id: "", sala_id: "", acao: "" });
  const [erro, setErro] = useState<string | null>(null);
  const [baixando, setBaixando] = useState(false);

  if (!admin) return <Alerta>Apenas administradores podem ver a auditoria geral.</Alerta>;

  const qs = new URLSearchParams(Object.entries(filtro).filter(([, v]) => v)).toString();
  const caminho = `/admin/auditoria${qs ? `?${qs}` : ""}`;

  async function exportar() {
    setErro(null);
    setBaixando(true);
    try {
      await baixarArquivo(`/admin/auditoria.csv${qs ? `?${qs}` : ""}`, "auditoria.csv");
    } catch (err) {
      setErro(err instanceof ApiError ? err.message : "Erro ao exportar");
    } finally {
      setBaixando(false);
    }
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold">Auditoria</h1>
        <p className="text-sm text-slate-600">
          Registro de tudo o que a equipe fez: salas, questões, atendimento de alunos, relatórios baixados, usuários e
          logins (inclusive tentativas recusadas). Só de inclusão: ninguém edita nem apaga, nem o admin.
        </p>
      </div>
      <div className="grid gap-3 rounded-lg border border-slate-200 bg-white p-4 sm:grid-cols-4 sm:items-end">
        <label className="block">
          <span className="mb-1 block text-sm font-medium text-slate-700">Quem</span>
          <select
            className={estiloSelect}
            value={filtro.usuario_id}
            onChange={(e) => setFiltro({ ...filtro, usuario_id: e.target.value })}
          >
            <option value="">Todos</option>
            {usuarios?.map((u) => (
              <option key={u.id} value={u.id}>
                {u.nome} ({u.email})
              </option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className="mb-1 block text-sm font-medium text-slate-700">Sala</span>
          <select className={estiloSelect} value={filtro.sala_id} onChange={(e) => setFiltro({ ...filtro, sala_id: e.target.value })}>
            <option value="">Todas</option>
            {salas?.map((s) => (
              <option key={s.id} value={s.id}>
                {s.nome} ({s.codigo})
              </option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className="mb-1 block text-sm font-medium text-slate-700">Tipo de ação</span>
          <select className={estiloSelect} value={filtro.acao} onChange={(e) => setFiltro({ ...filtro, acao: e.target.value })}>
            {GRUPOS_ACAO.map(([v, r]) => (
              <option key={v} value={v}>
                {r}
              </option>
            ))}
          </select>
        </label>
        <Botao variante="secundario" onClick={exportar} carregando={baixando}>
          Exportar CSV
        </Botao>
      </div>
      {erro && <Alerta>{erro}</Alerta>}
      <ListaAuditoria caminho={caminho} mostrarSala />
    </div>
  );
}
