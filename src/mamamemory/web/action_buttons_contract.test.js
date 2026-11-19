// Contract tests of the slice confirm-core: the «так» «ні» buttons under an action question (web/message.js).
// Written by the slice tester from the sealed contract .engine/slices/confirm-core.md, without the code.
import { test } from "node:test";
import assert from "node:assert/strict";

import { clarifyButtons } from "./message.js";

test("action_question_buttons_post_action_answer_with_its_id", () => {
  const reply = {
    text: "Видалити «тест 2» (2 з 3)?",
    question: { kind: "action", id: "p-7:1", fingerprint: null },
    choices: ["так", "ні"],
  };
  assert.deepEqual(clarifyButtons(reply), [
    { label: "так", url: "/api/action/answer", body: { action_id: "p-7:1", answer: "так" } },
    { label: "ні", url: "/api/action/answer", body: { action_id: "p-7:1", answer: "ні" } },
  ]);
  const clarify = {
    question: { kind: "clarify", id: "c-1", fingerprint: null },
    choices: ["записати нотаткою до справи", "поставити задачею в календар"],
  };
  assert.deepEqual(clarifyButtons(clarify), [
    { label: "записати нотаткою до справи", url: "/api/clarify", body: { clarify_id: "c-1", option: 1 } },
    { label: "поставити задачею в календар", url: "/api/clarify", body: { clarify_id: "c-1", option: 2 } },
  ]);
});
