import assert from "node:assert/strict";
import { registerHooks } from "node:module";
import test from "node:test";

registerHooks({
  resolve(specifier, context, next) {
    if (specifier === "@/lib/beta/request-limiter") {
      return { url: new URL("../src/lib/beta/request-limiter.ts", import.meta.url).href, shortCircuit: true };
    }
    return next(specifier, context);
  }
});
const { api } = await import("../src/lib/api/client.ts");

for (const [from, to, target] of [
  ["/settings", "/admin/sources", "/api/v1/settings"],
  ["/admin", "/settings", "/api/v1/admin/settings"],
  ["/admin/operations", "/settings", "/api/v1/admin/settings"],
]) {
  test(`queued settings stay in their original scope when moving from ${from} to ${to}`, async t => {
    const dataset = { member: "first" };
    globalThis.document = { documentElement: { dataset } };
    globalThis.window = { location: { pathname: from } };
    t.after(() => { delete globalThis.window; delete globalThis.document; });
    const calls = [];
    const gate = Promise.withResolvers();
    t.mock.method(globalThis, "fetch", async (url, init) => {
      calls.push([url, init.headers.get("x-member-context"), init.method]);
      await gate.promise;
      return Response.json({});
    });
    const reads = Array.from({ length: 5 }, () => api.settings());
    const write = api.patchSettings({});
    assert.equal(calls.length, 5);
    window.location.pathname = to;
    dataset.member = "second";
    gate.resolve();
    await Promise.all([...reads, write]);
    assert.deepEqual(calls[5], [target, "first", "PATCH"]);
  });
}
