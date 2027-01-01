// Only the static offline page lives here. Never persist HTML, API responses or account data.
self.addEventListener("install", event => event.waitUntil(self.skipWaiting()));
self.addEventListener("activate", event => event.waitUntil(self.clients.claim()));
self.addEventListener("fetch", event => {
  const request = event.request;
  if (request.method !== "GET" || request.mode !== "navigate") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin || url.pathname.startsWith("/api/")) return;
  event.respondWith(fetch(request).catch(() => new Response(`<!doctype html>
    <html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>Offline · Börse ohne Bauchgefühl</title>
    <style>body{display:grid;min-height:100dvh;margin:0;place-items:center;background:#f5f7f7;color:#103d36;font:16px/1.5 system-ui}main{max-width:28rem;padding:2rem}a{display:inline-block;color:white;background:#11675d;padding:.8rem 1rem;border-radius:.6rem;text-decoration:none}</style>
    <main><strong>Börse ohne Bauchgefühl</strong><h1>Du bist offline</h1>
    <p>Für aktuelle Kurse und dein Depot brauchst du eine Internetverbindung.</p>
    <a href="">Erneut versuchen</a></main></html>`, {
    status: 503, headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store",
      "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'" }
  })));
});

const messages = new Map([
  ["test", ["Web-Push ist aktiv", "Dieses Gerät kann Benachrichtigungen empfangen.", "/settings#app"]],
  ["alert", ["Neuer Alarm", "Öffne die Alarmzentrale für Details.", "/alerts"]],
  ["monitor", ["Positionsmonitor", "Ein neuer Hinweis ist verfügbar.", "/settings#meldungen"]],
  ["summary", ["Tagesübersicht", "Deine Zusammenfassung ist verfügbar.", "/settings#meldungen"]]
]);

self.addEventListener("push", event => {
  let kind;
  try { kind = event.data?.json()?.kind; } catch { /* Use a fixed, private message. */ }
  const [title, body, path] = messages.get(kind) || ["Börse ohne Bauchgefühl", "Ein neuer Hinweis ist verfügbar.", "/"];
  event.waitUntil(self.registration.showNotification(title, {
    body, icon: "/app-192.png", badge: "/app-badge.png", data: { path }, lang: "de"
  }));
});

self.addEventListener("notificationclick", event => {
  event.notification.close();
  const path = event.notification.data?.path;
  const safe = [...messages.values()].some(item => item[2] === path) ? path : "/";
  const url = new URL(safe, self.location.origin).href;
  event.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(windows => {
    const current = windows.find(client => client.url === url);
    return current ? current.focus() : self.clients.openWindow(url);
  }));
});
