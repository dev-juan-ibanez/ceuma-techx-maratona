/* Service worker da prova: permite REABRIR a prova sem internet.
 *
 * - Arquivos estáticos (/_next/static, /monaco): cache-first (têm hash no nome / versão fixa).
 * - Páginas do aluno ("/" e "/prova"): network-first, com a última versão em cache como reserva.
 * - /api/* e /professor/*: NUNCA passam pelo cache (dados sempre do servidor).
 *
 * Só funciona em contexto seguro (HTTPS ou localhost) — limitação do navegador.
 */
const VERSAO = "maratona-v2";
const PAGINAS = ["/", "/prova"];

self.addEventListener("install", () => self.skipWaiting());

self.addEventListener("activate", (evento) => {
  evento.waitUntil(
    (async () => {
      for (const nome of await caches.keys()) if (nome !== VERSAO) await caches.delete(nome);
      await self.clients.claim();
    })(),
  );
});

async function cacheFirst(req) {
  const cache = await caches.open(VERSAO);
  const salvo = await cache.match(req);
  if (salvo) return salvo;
  const resp = await fetch(req);
  if (resp.ok) cache.put(req, resp.clone());
  return resp;
}

async function networkFirst(req, chave) {
  const cache = await caches.open(VERSAO);
  try {
    const resp = await fetch(req);
    if (resp.ok) cache.put(chave, resp.clone());
    return resp;
  } catch (erro) {
    const salvo = (await cache.match(chave)) || (await cache.match("/prova"));
    if (salvo) return salvo;
    throw erro;
  }
}

self.addEventListener("fetch", (evento) => {
  const req = evento.request;
  const url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/professor")) return;

  const estatico = ["/_next/static/", "/monaco/", "/pyodide/", "/python-local-worker.js"];
  if (estatico.some((p) => url.pathname.startsWith(p))) {
    evento.respondWith(cacheFirst(req));
    return;
  }
  if (req.mode === "navigate" && PAGINAS.includes(url.pathname)) {
    evento.respondWith(networkFirst(req, url.pathname));
  }
});
