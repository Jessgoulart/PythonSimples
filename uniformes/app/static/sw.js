/* Service worker: mantém a interface disponível quando o Wi-Fi da ala cai.
   Estratégia: cache-first para o shell (não muda entre versões), network-only
   para a API (dado de estoque nunca pode vir velho do cache). */

const VERSAO = "rouparia-v1";
const SHELL = [
  "/",
  "/app/",
  "/app/estilos.css",
  "/app/app.js",
  "/app/icone.svg",
  "/manifest.webmanifest",
];

self.addEventListener("install", (evento) => {
  evento.waitUntil(
    caches.open(VERSAO).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (evento) => {
  evento.waitUntil(
    caches.keys()
      .then((chaves) => Promise.all(chaves.filter((c) => c !== VERSAO).map((c) => caches.delete(c))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (evento) => {
  const requisicao = evento.request;
  if (requisicao.method !== "GET") return;

  const url = new URL(requisicao.url);
  if (url.origin !== self.location.origin) return;

  // A API nunca é servida do cache — estoque e alertas precisam ser atuais.
  if (url.pathname.startsWith("/api/")) return;

  evento.respondWith(
    caches.match(requisicao).then((emCache) => {
      if (emCache) return emCache;
      return fetch(requisicao)
        .then((resposta) => {
          if (resposta.ok && resposta.type === "basic") {
            const copia = resposta.clone();
            caches.open(VERSAO).then((cache) => cache.put(requisicao, copia));
          }
          return resposta;
        })
        .catch(() => caches.match("/"));  // navegação offline cai no shell
    })
  );
});
