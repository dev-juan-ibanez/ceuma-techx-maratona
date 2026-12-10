import type { NextConfig } from "next";

import pacote from "./package.json";

// Content-Security-Policy: só recursos do PRÓPRIO servidor (sem CDN). Bloqueia scripts, conexões e
// envio de dados para outros domínios mesmo se algum conteúdo malicioso entrar na página.
// 'unsafe-inline' (scripts do Next), 'unsafe-eval'/'wasm-unsafe-eval' (Monaco e Python/Pyodide) e
// blob: (workers do editor) são necessários para o editor e o Python offline funcionarem.
const CSP = [
  "default-src 'self'",
  "script-src 'self' 'unsafe-inline' 'unsafe-eval' 'wasm-unsafe-eval' blob:",
  "worker-src 'self' blob:",
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob:",
  "font-src 'self' data:",
  "connect-src 'self'",
  "frame-ancestors 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "object-src 'none'",
].join("; ");

// O navegador só fala com o Next.js; o Next repassa /api/* para o FastAPI.
// Assim não há CORS e o backend pode ficar inacessível pela internet.
// ATENÇÃO: o destino é fixado no BUILD (next build); no Docker, passe BACKEND_URL como build arg.
const BACKEND_URL = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";

// Versão do sistema (package.json), mostrada no menu do usuário e na tela de login.
const VERSAO = pacote.version;

const nextConfig: NextConfig = {
  env: { NEXT_PUBLIC_VERSAO: VERSAO },
  output: "standalone", // imagem Docker enxuta (node server.js)
  cacheComponents: true,
  partialPrefetching: true,
  poweredByHeader: false,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${BACKEND_URL}/api/:path*` }];
  },
  async headers() {
    return [
      {
        // Motores com a versão no caminho: cache de 1 ano (o aluno baixa uma única vez).
        source: "/:motor(monaco|pyodide)/:path*",
        headers: [{ key: "Cache-Control", value: "public, max-age=31536000, immutable" }],
      },
      {
        source: "/python-local-worker.js", // a URL leva ?v=<hash do conteúdo>
        headers: [{ key: "Cache-Control", value: "public, max-age=31536000, immutable" }],
      },
      {
        source: "/:path*",
        headers: [
          { key: "Content-Security-Policy", value: CSP },
          { key: "X-Frame-Options", value: "DENY" }, // impede "embutir" a prova em outro site
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "no-referrer" },
          // geolocation=(self): a sala pode exigir o local da prova (só este site pode pedir a localização).
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(self)" },
        ],
      },
    ];
  },
};

export default nextConfig;
