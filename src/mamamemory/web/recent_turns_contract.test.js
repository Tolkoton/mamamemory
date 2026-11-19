// Contract tests of the slice recent-turns on the page (Seam 4): `conversation` in the body of a message and of
// the buttons under an action question (web/message.js).
// Written by the slice tester from the sealed contract .engine/slices/recent-turns.md, without the code.
import { test } from "node:test";
import assert from "node:assert/strict";

import { clarifyButtons, sendMessage } from "./message.js";

const ACTION = {
  text: "Видалити задачу «Finanzamt Umsatzsteuer, Miete»?",
  question: { kind: "action", id: "p-7:0", fingerprint: null },
  choices: ["так", "ні"],
};
const CLARIFY = {
  text: "Не зовсім зрозуміла: записати нотаткою до справи чи поставити задачею в календар?",
  question: { kind: "clarify", id: "c-9", fingerprint: null },
  choices: ["записати нотаткою до справи", "поставити задачею в календар"],
};

function recording(failures) {
  const bodies = [];
  let broken = failures;
  const fetchFn = async (_url, init) => {
    bodies.push(JSON.parse(init.body));
    if (broken-- > 0) throw new TypeError("network");
    return { ok: true };
  };
  return { bodies, fetchFn };
}

test("send_message_with_conversation_carries_it_and_the_retry_after_a_network_failure_too", async () => {
  const { bodies, fetchFn } = recording(1);
  let n = 0;
  const newId = () => `id-${++n}`;
  await sendMessage(fetchFn, newId, "витри це завдання", null, "c-1");
  await sendMessage(fetchFn, newId, "видали його", null, "c-1");
  assert.deepEqual(bodies.map((b) => b.message_id), ["id-1", "id-1", "id-2"]);
  assert.deepEqual(bodies.map((b) => b.conversation), ["c-1", "c-1", "c-1"]);
  assert.equal(bodies[0].text, "витри це завдання");
  assert.equal(bodies[2].text, "видали його");
});

test("send_message_without_a_fifth_argument_has_no_conversation_key", async () => {
  const { bodies, fetchFn } = recording(0);
  await sendMessage(fetchFn, () => "id-1", "так", null);
  assert.equal(bodies.length, 1);
  assert.equal(Object.hasOwn(bodies[0], "conversation"), false);
  assert.equal(bodies[0].text, "так");
  assert.equal(bodies[0].message_id, "id-1");
});

test("action_question_buttons_with_conversation_carry_it_in_every_body", () => {
  assert.deepEqual(clarifyButtons(ACTION, "c-1"), [
    { label: "так", url: "/api/action/answer", body: { action_id: "p-7:0", answer: "так", conversation: "c-1" } },
    { label: "ні", url: "/api/action/answer", body: { action_id: "p-7:0", answer: "ні", conversation: "c-1" } },
  ]);
});

test("clarify_buttons_with_conversation_and_any_buttons_without_it_are_as_before", () => {
  const clarify = [
    { label: "записати нотаткою до справи", url: "/api/clarify", body: { clarify_id: "c-9", option: 1 } },
    { label: "поставити задачею в календар", url: "/api/clarify", body: { clarify_id: "c-9", option: 2 } },
  ];
  assert.deepEqual(clarifyButtons(CLARIFY, "c-1"), clarify);
  assert.deepEqual(clarifyButtons(CLARIFY), clarify);
  assert.deepEqual(clarifyButtons(ACTION), [
    { label: "так", url: "/api/action/answer", body: { action_id: "p-7:0", answer: "так" } },
    { label: "ні", url: "/api/action/answer", body: { action_id: "p-7:0", answer: "ні" } },
  ]);
});
