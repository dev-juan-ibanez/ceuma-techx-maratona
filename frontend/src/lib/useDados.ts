"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { api, ApiError, sessao } from "./api";

/** GET autenticado do professor, com polling opcional e redirecionamento em 401. */
export function useDados<T>(caminho: string | null, intervaloMs?: number) {
  const router = useRouter();
  const [dados, setDados] = useState<T | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const vivo = useRef(true);

  const recarregar = useCallback(async () => {
    if (!caminho) return;
    try {
      const d = await api<T>("professor", caminho);
      if (vivo.current) {
        setDados(d);
        setErro(null);
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        sessao.limpar("professor");
        router.replace("/professor/login");
      } else if (vivo.current) setErro(err instanceof ApiError ? err.message : "Erro ao carregar");
    }
  }, [caminho, router]);

  useEffect(() => {
    vivo.current = true;
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void recarregar();
    if (!intervaloMs) return () => void (vivo.current = false);
    const t = setInterval(() => {
      if (document.visibilityState === "visible") void recarregar();
    }, intervaloMs);
    return () => {
      vivo.current = false;
      clearInterval(t);
    };
  }, [recarregar, intervaloMs]);

  return { dados, erro, recarregar, setDados };
}
