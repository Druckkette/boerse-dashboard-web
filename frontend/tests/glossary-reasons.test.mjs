import assert from "node:assert/strict";
import test from "node:test";
import labels from "./fixtures/glossary-reason-labels.json" with { type: "json" };
import { findReasonExplanation, splitAssessmentReason } from "../src/lib/glossary/index.ts";

test("every inventoried assessment driver and warning has a substantive explanation", () => {
  const missing = labels.filter(label => !findReasonExplanation(label)?.description || findReasonExplanation(label).description.length < 30);
  assert.deepEqual(missing, []);
});

test("numeric operators and expanded display wording resolve to the same explanation", () => {
  for (const label of ["RS-Bewertung >=80", "RS-Bewertung >=90", "EPS-Wachstum letzte 3 Quartale jeweils >=20% YoY", "ROE >=17% über letzte 3 Jahre"]) {
    assert.equal(findReasonExplanation(label.replace(/>=/g, " mindestens "))?.id, findReasonExplanation(label)?.id);
  }
});

test("measured values do not change the meaning and Bonus remains part of the criterion", () => {
  assert.equal(findReasonExplanation("CMF Rating A oder B: CMF: +0.25 -> A")?.label, "CMF Rating A oder B");
  assert.equal(findReasonExplanation("Summe EPS letzte 4 Quartale > 0: 4.83")?.label, "Summe EPS letzte 4 Quartale > 0");
  assert.deepEqual(splitAssessmentReason("Bonus: EPS-Beschleunigung letzte 3 Quartale: Ja"), { label: "Bonus: EPS-Beschleunigung letzte 3 Quartale", detail: "Ja" });
  assert.equal(findReasonExplanation("Abstand 21-EMA (<14%): +16.3%")?.label, "Abstand zum gleitenden Durchschnitt – Risikowarnung");
});

test("sentence warnings explain data gaps or reporting risk without inventing explanations", () => {
  assert.equal(findReasonExplanation("Nächste Quartalszahlen am 2026-11-20 (4 Handelstage): erhöhtes Einstiegsrisiko.")?.label, "Nahe Quartalszahlen / Earnings-Abstand");
  assert.equal(findReasonExplanation("Fundamentaldaten sind noch nicht im Cache; Fundamental-Score neutral mit 50/100.")?.label, "Fehlende Fundamentaldaten");
  assert.equal(findReasonExplanation("Unbekannte neue Fachregel: 17"), undefined);
});
