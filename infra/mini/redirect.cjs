// The former private listener never serves dashboard data or forwards credentials.
const http = require("node:http");
const origin = new URL(process.env.APP_PUBLIC_ORIGIN);
if (origin.protocol !== "https:") throw Error("HTTPS required");
const server = http.createServer((req, res) => {
  const headers = {"Cache-Control":"no-store", "Referrer-Policy":"no-referrer"};
  try {
    const {pathname}=new URL(req.url, origin);
    if (!["GET","HEAD"].includes(req.method) || pathname.startsWith("/api/")) {
      res.writeHead(410, headers).end();
      return;
    }
    const target = new URL(origin);
    target.pathname = pathname === "/jobs" || pathname === "/setup" ? "/admin"+pathname : pathname;
    res.writeHead(302,{...headers, Location: target.href}).end();
  } catch {res.writeHead(400,headers).end();}
}).listen(3000, "0.0.0.0");

// As container PID 1, close the listener explicitly on a Compose stop.
for (const signal of ["SIGTERM", "SIGINT"]) {
  process.once(signal, () => server.close());
}
