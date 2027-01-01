import { test } from "node:test";
import assert from "node:assert/strict";
import { jobOutcome } from "../src/lib/job-status.ts";

test("personal and central jobs distinguish completion and coverage", () => {
  const done = result => jobOutcome({status:"done", result});
  assert.equal(done({partial:true,ok:true}).label,"Teilweise abgeschlossen");
  assert.equal(done({partial:true,ok:false}).tone,"warning");
  assert.equal(done({ok:false}).tone,"bad");
  assert.equal(done({waiting_source:2}).label,"Wartet auf Quelle");
  assert.equal(done({ok:true}).tone,"good");
  assert.equal(jobOutcome({status:"failed", result:{partial:true}}).tone,"bad");
});
