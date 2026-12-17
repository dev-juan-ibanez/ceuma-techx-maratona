"use client";

import { useEffect, useRef, useState } from "react";

import { tempoRestante } from "@/lib/format";

interface Props {
  alvo: string; // ISO
  /** relógio do servidor - relógio local (ms), para não depender do relógio do aluno */
  offsetMs: number;
  onFim?: () => void;
  className?: string;
}

export default function Cronometro({ alvo, offsetMs, onFim, className }: Props) {
  const calcular = () => Math.max(0, Math.round((Date.parse(alvo) - (Date.now() + offsetMs)) / 1000));
  const [restante, setRestante] = useState(calcular);
  const disparou = useRef(false);
  const fim = useRef(onFim);
  useEffect(() => {
    fim.current = onFim;
  }, [onFim]);

  useEffect(() => {
    disparou.current = false;
    const t = setInterval(() => {
      const r = Math.max(0, Math.round((Date.parse(alvo) - (Date.now() + offsetMs)) / 1000));
      setRestante(r);
      if (r === 0 && !disparou.current) {
        disparou.current = true;
        fim.current?.();
      }
    }, 500);
    return () => clearInterval(t);
  }, [alvo, offsetMs]);

  const critico = restante <= 300;
  return (
    <span className={`font-mono tabular-nums ${critico ? "text-red-400" : ""} ${className ?? ""}`} role="timer">
      {tempoRestante(restante)}
    </span>
  );
}
