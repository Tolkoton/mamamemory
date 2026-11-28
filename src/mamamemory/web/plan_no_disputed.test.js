// Disputed contract test of the slice plan-edit-exits on the page (Q3): the «ні» button under a proposal.
// Written by the slice tester from the sealed contract `.engine/slices/plan-edit-exits.md`, without the code.
// Q3: the contract fixes what pressing «ні» sends («POST /api/message з text: "ні", reply_to цієї
// пропозиції, новим message_id і поточним conversation — як sendMessage») but names no page function for it.
// Reading taken: message.js exports `noButton(reply, conversation)` beside `yesButton` and `clarifyButtons`,
// a target of the same shape as the clarify buttons: `{label: "ні", url: "/api/message", body: {text: "ні",
// reply_to, conversation}}` for a reply with `plan`, else null; the new `message_id` is added when pressed.
import { test } from "node:test";
import assert from "node:assert/strict";

import * as message from "./message.js";

const PROPOSAL = {
  text: "Пропоную: четвер, 12 листопада, 11:00–12:00 — Зустріч з Ганною. Записати?",
  question: { kind: "plan", id: "p-1", fingerprint: "f-1" },
  plan: { plan_id: "p-1", fingerprint: "f-1" },
};

test("q3_no_button_under_a_proposal_sends_the_word_no_to_the_message_route", () => {
  const noButton = message.noButton;
  assert.equal(typeof noButton, "function", "message.js has no noButton");
  assert.deepEqual(noButton(PROPOSAL, "conv-1"), {
    label: "ні",
    url: "/api/message",
    body: { text: "ні", reply_to: { kind: "plan", id: "p-1", fingerprint: "f-1" }, conversation: "conv-1" },
  });
  assert.equal(noButton({ text: "Добре, нічого не записую.", question: null, plan: null }, "conv-1"), null);
  assert.equal(noButton({ text: "Скільки часу це займе?", question: { kind: "duration", id: "p-1", fingerprint: null }, plan: null }, "conv-1"), null);
  // The «так» button stays as it is.
  assert.deepEqual(message.yesButton(PROPOSAL), { url: "/api/plan/confirm", body: { plan_id: "p-1", fingerprint: "f-1" } });
});
