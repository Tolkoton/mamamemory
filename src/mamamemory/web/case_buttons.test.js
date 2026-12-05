// Feedback 011 (J-3 v3 S12, S14). Owner 2026-12-04: «Так, тут кнопки ні, немає. … Кнопку ні треба доробити.»
// J-3 S12 «Створити справу «X»?» — «так» і «ні»; J-3 S14 «У яку справу покласти?» — «Не треба» (no «так»: nothing to agree
// to). Each button goes to POST /api/case/answer, without the routing model; both leave the material without a case.
import { test } from "node:test";
import assert from "node:assert/strict";

import { caseButtons, yesButton } from "./message.js";

const CREATE = { text: "Створити справу «Павербанк»?", question: { kind: "case", id: "m1", fingerprint: null } };
const WHICH = { text: "У яку справу покласти?", question: { kind: "case", id: "m1", fingerprint: null } };

test("J-3 S12: «так» stays, «ні» is added", () => {
  assert.deepEqual(yesButton(CREATE), { url: "/api/case/confirm", body: { material_id: "m1" } });
  assert.deepEqual(caseButtons(CREATE), [
    { label: "ні", url: "/api/case/answer", body: { material_id: "m1", answer: "ні" } },
  ]);
});

test("J-3 S14: no «так», a «Не треба»", () => {
  assert.equal(yesButton(WHICH), null);
  assert.deepEqual(caseButtons(WHICH), [
    { label: "Не треба", url: "/api/case/answer", body: { material_id: "m1", answer: "не треба" } },
  ]);
});

test("other questions get no case buttons", () => {
  assert.deepEqual(caseButtons({ text: "Записати?", question: { kind: "plan", id: "p1" } }), []);
  assert.deepEqual(caseButtons({ text: "Привіт" }), []);
});
