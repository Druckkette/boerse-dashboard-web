import test from "node:test";
import assert from "node:assert/strict";
import { currentArea, menuGroups, settingsHash } from "../src/features/settings/settings-menu.ts";

const ids = (admin, text) => menuGroups(admin, text).flatMap(group => group.items.map(item => item.id));

test("members see only personal settings, even when searching for admin functions", () => {
  assert.deepEqual(ids(false, "admin"), []);
  assert.deepEqual(ids(false, "API"), ["keys"]);
  assert.deepEqual(ids(true, "admin"), ["system", "sources", "operations", "setup", "jobs", "users"]);
  assert.deepEqual(ids(true, "alpaca schlussel"), ["sources"]);
  assert.deepEqual(ids(true, "neustart"), ["operations"]);
  assert.deepEqual(ids(true, "FMP"), ["sources"]);
  assert.deepEqual(ids(false, "FMP"), ["keys"]);
  assert.deepEqual(ids(true, "risiko"), ["risk"]);
  assert.deepEqual(ids(false, "PUSHOVER"), ["keys", "notifications"]);
});

test("personal anchors and protected routes resolve to the right menu item", () => {
  for (const {items} of menuGroups(true, "")) {
    for (const item of items) {
      const url = new URL(item.href, "https://example.invalid");
      if (url.pathname === "/settings" || url.pathname.startsWith("/admin"))
        assert.equal(currentArea(url.pathname, url.hash).id, item.id);
    }
  }
  assert.equal(currentArea("/settings", "#assessment-weights").id, "investment");
  assert.equal(currentArea("/settings", "#admin").id, "design");
  assert.equal(currentArea("/admin/jobs", "#data-quality").id, "jobs");
});

test("PWA and Web Push are personal settings for both roles", () => {
  for (const admin of [true,false]) {
    assert.deepEqual(ids(admin, "web push"), ["app"]);
    assert.deepEqual(ids(admin, "PWA"), ["app"]);
    assert.equal(currentArea("/settings", "#app").id, "app");
    assert.equal(currentArea("/settings", "#meldungen").id, "notifications");
  }
});

test("returning from administration restores the requested settings section", () => {
  for (const hash of ["#konto", "#app", "#meldungen", "#sell-strategy", "#assessment-weights"]) {
    assert.equal(settingsHash(hash.repeat(2)), hash);
    assert.equal(settingsHash(hash), hash);
  }
  assert.equal(settingsHash("#konto#app"), "#konto#app");
  assert.equal(currentArea("/settings", settingsHash("#konto#konto")).id, "account");
});
