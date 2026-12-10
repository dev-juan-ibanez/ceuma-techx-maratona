"use client";

import { type ReactNode, useState } from "react";

import { Modal } from "@/components/Modal";
import { Alerta, AreaTexto, Botao } from "@/components/ui";

export const SUGESTOES_MOTIVO = [
  "Usando o celular durante a prova",
  "Conversando com colega",
  "Consultando material não permitido",
  "Usando outro site ou programa",
  "Excesso de infrações",
];

/**
 * Ação da equipe sobre um aluno que exige justificativa (bloquear, encerrar a prova).
 * A justificativa aparece para o aluno, no painel e na auditoria. Se a falta for grave, a equipe
 * pode zerar a nota (a nota do professor vira 0, com a justificativa como observação).
 */
export default function ModalJustificativa({
  titulo,
  descricao,
  rotuloConfirmar,
  onCancelar,
  onConfirmar,
}: {
  titulo: string;
  descricao: ReactNode;
  rotuloConfirmar: string;
  onCancelar: () => void;
  onConfirmar: (motivo: string, zerar: boolean) => Promise<void>;
}) {
  const [motivo, setMotivo] = useState("");
  const [zerar, setZerar] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const valido = motivo.trim().length >= 3;

  async function confirmar() {
    if (!valido) return;
    setEnviando(true);
    setErro(null);
    try {
      await onConfirmar(motivo.trim(), zerar);
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Não foi possível concluir");
      setEnviando(false);
    }
  }

  return (
    <Modal titulo={titulo} onFechar={enviando ? undefined : onCancelar}>
      <div className="text-sm text-slate-600">{descricao}</div>
      <label className="mt-4 block">
        <span className="mb-1 block text-sm font-medium text-slate-700">Justificativa (obrigatória)</span>
        <AreaTexto
          autoFocus
          rows={3}
          maxLength={300}
          value={motivo}
          onChange={(e) => setMotivo(e.target.value)}
          placeholder="Ex.: usando o celular durante a prova"
          aria-label="Justificativa"
          className="font-sans!"
        />
      </label>
      <div className="mt-2 flex flex-wrap gap-1.5">
        {SUGESTOES_MOTIVO.map((s) => (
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
      <label
        className={`mt-4 flex cursor-pointer items-start gap-3 rounded-lg p-3 ring-1 ${
          zerar ? "bg-red-50 ring-red-300" : "bg-slate-50 ring-slate-200"
        }`}
      >
        <input
          type="checkbox"
          className="mt-0.5 size-4 accent-red-600"
          checked={zerar}
          onChange={(e) => setZerar(e.target.checked)}
        />
        <span className="text-sm">
          <span className="font-semibold text-red-800">Falta grave: zerar a nota</span>
          <span className="block text-xs text-slate-500">
            A nota do professor vira 0, com esta justificativa como observação. Dá para mudar depois na avaliação do
            aluno.
          </span>
        </span>
      </label>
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
          {enviando ? "Aguarde..." : zerar ? `${rotuloConfirmar} e zerar` : rotuloConfirmar}
        </Botao>
      </div>
    </Modal>
  );
}
