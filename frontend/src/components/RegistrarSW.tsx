"use client";

import { useEffect } from "react";

/** Registra o service worker que permite reabrir a prova sem internet (só em produção). */
export default function RegistrarSW() {
  useEffect(() => {
    if (process.env.NODE_ENV !== "production") return;
    if (!("serviceWorker" in navigator) || !window.isSecureContext) return;
    navigator.serviceWorker.register("/sw.js").catch(() => {
      /* sem SW: o resto do modo offline continua funcionando */
    });
  }, []);
  return null;
}
