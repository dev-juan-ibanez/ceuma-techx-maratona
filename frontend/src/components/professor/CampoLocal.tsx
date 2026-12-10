"use client";

import { useState } from "react";

import { Entrada } from "@/components/ui";

export interface Local {
  ativo: boolean;
  lat: string;
  lng: string;
  raio: string;
  descricao: string;
}

export const localDaSala = (s?: {
  geo_lat?: number | null;
  geo_lng?: number | null;
  geo_raio_m?: number | null;
  geo_descricao?: string | null;
}): Local => ({
  ativo: s?.geo_raio_m != null,
  lat: s?.geo_lat != null ? String(s.geo_lat) : "",
  lng: s?.geo_lng != null ? String(s.geo_lng) : "",
  raio: String(s?.geo_raio_m ?? 100),
  descricao: s?.geo_descricao ?? "",
});

const numero = (v: string) => Number(v.trim().replace(",", "."));

/** Converte para o corpo da API. Erro (texto) se estiver ativo e incompleto. */
export function localParaApi(l: Local):
  | { geo_lat: number | null; geo_lng: number | null; geo_raio_m: number | null; geo_descricao: string | null }
  | string {
  if (!l.ativo) return { geo_lat: null, geo_lng: null, geo_raio_m: null, geo_descricao: null };
  const lat = numero(l.lat);
  const lng = numero(l.lng);
  const raio = Math.round(numero(l.raio));
  if (!l.lat.trim() || !l.lng.trim() || Number.isNaN(lat) || Number.isNaN(lng) || Math.abs(lat) > 90 || Math.abs(lng) > 180)
    return 'Local da prova: use "Usar minha localização atual" ou informe latitude e longitude válidas.';
  if (Number.isNaN(raio) || raio < 20 || raio > 5000) return "Local da prova: o raio vai de 20 a 5000 metros.";
  return { geo_lat: lat, geo_lng: lng, geo_raio_m: raio, geo_descricao: l.descricao.trim() || null };
}

/**
 * Local da prova: só entra quem estiver a até N metros deste ponto (o navegador do aluno informa
 * a posição). O jeito mais fácil é abrir esta tela NO LOCAL e clicar em "Usar minha localização atual".
 */
export default function CampoLocal({ valor, onChange }: { valor: Local; onChange: (l: Local) => void }) {
  const [buscando, setBuscando] = useState(false);
  const [aviso, setAviso] = useState<string | null>(null);

  function usarAtual() {
    if (!navigator.geolocation) {
      setAviso("Este navegador não informa a localização.");
      return;
    }
    setBuscando(true);
    setAviso(null);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setBuscando(false);
        onChange({
          ...valor,
          ativo: true,
          lat: pos.coords.latitude.toFixed(6),
          lng: pos.coords.longitude.toFixed(6),
        });
        const precisao = Math.round(pos.coords.accuracy);
        setAviso(
          precisao > 100
            ? `Localização obtida, mas imprecisa (±${precisao} m). Confira no mapa e, se precisar, ajuste ou aumente o raio.`
            : `Localização obtida (±${precisao} m). Confira no mapa.`,
        );
      },
      (err) => {
        setBuscando(false);
        setAviso(
          err.code === err.PERMISSION_DENIED
            ? "O navegador não deu permissão para a localização. Libere no cadeado ao lado do endereço e tente de novo."
            : "Não foi possível obter a localização agora. Tente de novo ou informe latitude e longitude.",
        );
      },
      { enableHighAccuracy: true, timeout: 15_000, maximumAge: 0 },
    );
  }

  const lat = numero(valor.lat);
  const lng = numero(valor.lng);
  const temPonto = valor.lat.trim() && valor.lng.trim() && !Number.isNaN(lat) && !Number.isNaN(lng);

  return (
    <fieldset className="rounded-lg border border-slate-200 p-4">
      <legend className="px-1 text-sm font-medium text-slate-700">Local da prova</legend>
      <label className="flex cursor-pointer items-start gap-2 text-sm">
        <input
          type="checkbox"
          className="mt-0.5"
          checked={valor.ativo}
          onChange={(e) => onChange({ ...valor, ativo: e.target.checked })}
        />
        <span>
          Só aceitar alunos que estejam no local da prova
          <span className="block text-xs text-slate-500">
            Ao entrar, o navegador do aluno pede a localização. Quem estiver fora do raio não entra. Se algum aluno não
            conseguir (ex.: computador sem Wi-Fi), desmarque esta opção em Configuração durante a prova.
          </span>
        </span>
      </label>
      {valor.ativo && (
        <div className="mt-3 space-y-3">
          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={usarAtual}
              disabled={buscando}
              className="rounded-md bg-sky-700 px-3 py-2 text-sm font-semibold text-white hover:bg-sky-800 disabled:opacity-60"
            >
              {buscando ? "Obtendo localização..." : "📍 Usar minha localização atual"}
            </button>
            {temPonto && (
              <a
                href={`https://www.google.com/maps?q=${lat},${lng}`}
                target="_blank"
                rel="noopener noreferrer"
                className="text-sm text-sky-700 hover:underline"
              >
                Ver no mapa ↗
              </a>
            )}
          </div>
          {aviso && <p className="text-xs text-slate-600">{aviso}</p>}
          <div className="grid gap-3 sm:grid-cols-[1fr_1fr_140px]">
            <label className="block text-sm">
              <span className="mb-1 block text-slate-700">Latitude</span>
              <Entrada inputMode="decimal" placeholder="-2.4965" value={valor.lat} onChange={(e) => onChange({ ...valor, lat: e.target.value })} />
            </label>
            <label className="block text-sm">
              <span className="mb-1 block text-slate-700">Longitude</span>
              <Entrada inputMode="decimal" placeholder="-44.2833" value={valor.lng} onChange={(e) => onChange({ ...valor, lng: e.target.value })} />
            </label>
            <label className="block text-sm">
              <span className="mb-1 block text-slate-700">Raio (metros)</span>
              <Entrada type="number" min={20} max={5000} value={valor.raio} onChange={(e) => onChange({ ...valor, raio: e.target.value })} />
            </label>
          </div>
          <label className="block text-sm">
            <span className="mb-1 block text-slate-700">Descrição do local (aparece para o aluno)</span>
            <Entrada
              maxLength={200}
              placeholder="Ex.: Ceuma Renascença, São Luís - MA"
              value={valor.descricao}
              onChange={(e) => onChange({ ...valor, descricao: e.target.value })}
            />
          </label>
        </div>
      )}
    </fieldset>
  );
}
