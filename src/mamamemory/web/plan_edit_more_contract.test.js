// Contract tests of the slice plan-edit-more on message.js: `revives(reply, proposal)` (Seam п. 4, Seam 4).
// `planYes(text)` is tested by tests/test_plan_edit_more_web.py over the one table of phrases
// `tests/plan_yes_phrases.json`: a file here that reads outside web/ would not run from a copy of web/
// (tests/test_e2e_seam.py, Seam 3).
// Written by the slice tester from the sealed contract `.engine/slices/plan-edit-more.md`, without the code.
import { test } from "node:test";
import assert from "node:assert/strict";

import * as message from "./message.js";

const QUESTION = { kind: "plan", id: "p-1", fingerprint: "f-1" };
const PROPOSAL = {
  text: "Пропоную: четвер, 12 листопада, 11:00–12:00 — Зустріч з Ганною. Записати?",
  question: QUESTION,
  plan: { plan_id: "p-1", fingerprint: "f-1" },
};
const DECLINED = { text: "Добре, нічого не записую.", question: QUESTION, plan: null, state: "ideal" };
const GIVE_UP = { text: "Добре, нічого не записую. Скажіть усе заново.", question: QUESTION, plan: null, state: "ideal" };
const PLAN_SHOWN = { text: "План уже показано — натисніть «так» під ним.", question: QUESTION, plan: null };

function fn(name) {
  const found = message[name];
  assert.equal(typeof found, "function", `message.js has no ${name}`);
  return found;
}

test("revives_is_true_only_for_the_reply_to_no_of_the_same_proposal", () => {
  const revives = fn("revives");
  assert.equal(revives(DECLINED, PROPOSAL), true);
  assert.equal(revives(GIVE_UP, PROPOSAL), true);
  assert.equal(revives({ ...DECLINED, question: { kind: "plan", id: "p-1", fingerprint: "f-other" } }, PROPOSAL), true);
  // Not the reply to «ні»: no state, another state, another id, another kind, a plan, no proposal.
  assert.equal(revives(PLAN_SHOWN, PROPOSAL), false);
  assert.equal(revives({ ...DECLINED, state: undefined }, PROPOSAL), false);
  assert.equal(revives({ ...DECLINED, state: "error" }, PROPOSAL), false);
  assert.equal(revives({ ...DECLINED, question: { kind: "plan", id: "p-2", fingerprint: "f-1" } }, PROPOSAL), false);
  assert.equal(revives({ ...DECLINED, question: { kind: "duration", id: "p-1", fingerprint: null } }, PROPOSAL), false);
  assert.equal(revives({ ...DECLINED, question: null }, PROPOSAL), false);
  assert.equal(revives({ ...DECLINED, plan: { plan_id: "p-1", fingerprint: "f-2" } }, PROPOSAL), false);
  assert.equal(revives(DECLINED, null), false);
  assert.equal(revives(DECLINED, undefined), false);
});
