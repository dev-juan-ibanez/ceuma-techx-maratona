"use client";

import { useState } from "react";

import { Modal } from "@/components/Modal";
import { Alerta, AreaTexto, Botao } from "@/components/ui";

const SUGESTOES = [
  "Usando o celular durante a prova",
  "Conversando com colega",
  "Consultando material não permitido",
  "Usando outro site ou programa",
];

/**
 * Bloqueio manual de um aluno: a justificativa é obrigatória.
 * Ela aparece na tela do aluno, no painel e na auditoria.
 */
export default function ModalBloquear({
  nome,
  onCancelar,
  onConfirmar,
}: {
  nome: string;
  onCancelar: () => void;
  onConfirmar: (motivo: string) => Promise<void>;
}) {
  const [motivo, setMotivo] = useState("");
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const valido = motivo.trim().length >= 3;

  async function confirmar() {
    if (!valido) return;
    setEnviando(true);
    setErro(null);
    try {
      await onConfirmar(motivo.trim());
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Erro ao bloquear");
      setEnviando(false);
    }
  }

  return (
    <Modal titulo={`Bloquear ${nome}`} onFechar={enviando ? undefined : onCancelar}>
      <p className="text-sm text-slate-600">
        O aluno sai da prova até alguém desbloquear. Se ninguém desbloquear, a prova dele é enviada e fechada no fim
        do tempo. <strong>A justificativa aparece para o aluno</strong> e fica registrada na auditoria.
      </p>
      <label className="mt-4 block">
        <span className="mb-1 block text-sm font-medium text-slate-700">Justificativa (obrigatória)</span>
        <AreaTexto
          autoFocus
          rows={3}
          maxLength={300}
          value={motivo}
          onChange={(e) => setMotivo(e.target.value)}
          placeholder="Ex.: usando o celular durante a prova"
          aria-label="Justificativa do bloqueio"
          className="font-sans!"
        />
      </label>
      <div className="mt-2 flex flex-wrap gap-1.5">
        {SUGESTOES.map((s) => (
          <button
            key={s}
            type="button"
            onClick={() => setMotivo(s)}
            className="rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-700 hover:bg-slate-200"
          >
            {s}
          </button>
        ))}
      </div>
      {erro && (
        <div className="mt-3">
          <Alerta>{erro}</Alerta>
        </div>
      )}
      <div className="mt-6 flex justify-end gap-2">
        <Botao type="button" variante="secundario" onClick={onCancelar} disabled={enviando}>
          Cancelar
        </Botao>
        <Botao type="button" variante="perigo" onClick={confirmar} disabled={!valido || enviando}>
          {enviando ? "Bloqueando..." : "Bloquear aluno"}
        </Botao>
      </div>
    </Modal>
  );
}
