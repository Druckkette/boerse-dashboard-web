import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import vm from "node:vm";

function worker() {
  const handlers = {}, notes = [], opened = [];
  const self = {
    registration: { showNotification: async (title, options) => notes.push({ title, options }) },
    addEventListener: (key, fn) => { handlers[key] = fn; },
    location: { origin: "https://test.invalid" },
    clients: { matchAll: async () => [], openWindow: async url => opened.push(url) }
  };
  vm.runInNewContext(readFileSync("public/sw.js", "utf8"), {
    self, URL, Response, fetch: async () => { throw Error("offline"); }
  });
  return { handlers, notes, opened };
}

test("installable standalone app ships the declared icon sizes", () => {
  const app = JSON.parse(readFileSync("public/manifest.webmanifest", "utf8"));
  assert.equal(app.start_url, "/");
  assert.equal(app.display, "standalone");
  assert.ok(app.icons.some(i => i.purpose === "maskable"));
  for (const icon of app.icons) {
    const png = readFileSync("public" + icon.src);
    assert.equal(icon.sizes, png.readUInt32BE(16) + "x" + png.readUInt32BE(20));
  }
});

test("offline page never handles APIs or stores account data", async () => {
  const { handlers } = worker();
  const url = "https://test.invalid";
  let result;
  const navigate = (path, mode="navigate") => handlers.fetch({request:{url:url+path,mode,method:"GET"},respondWith:p=>{result=p;}});
  navigate("/api/v1/account/me");
  navigate("/portfolio?_rsc=anything", "cors");
  assert.equal(result, undefined);
  navigate("/portfolio?private");
  const response = await result;
  assert.equal(response.status,503);
  assert.equal(response.headers.get("cache-control"), "no-store");
  assert.doesNotMatch(await response.text(), /private/);
});

test("push content and click destinations are fixed and private", async () => {
  const {handlers,notes,opened}=worker();
  let pending;
  const waitUntil = p=>{pending=p;};
  for (const kind of ["alert","test","summary","monitor","unknown"]) {
    handlers.push({data:{json:()=>({kind,body:"PRIVATE",url:"https://example.org/"})},waitUntil});
    await pending;
    const note = notes.at(-1);
    assert.doesNotMatch(JSON.stringify(note),/PRIVATE|example.org/);
    handlers.notificationclick({notification:{close(){},data:note.options.data},waitUntil});
    await pending;
  }
  assert.equal(opened[0],"https://test.invalid/alerts");
  assert.equal(opened[2],"https://test.invalid/settings#meldungen");
  handlers.notificationclick({notification:{close(){},data:{path:"https://example.org/"}},waitUntil});
  await pending;
  assert.equal(opened.at(-1),"https://test.invalid/");
});
