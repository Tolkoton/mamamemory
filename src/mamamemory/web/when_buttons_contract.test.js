// Contract tests of the slice when-exits on `message.js` (Seam 4): the buttons under the `when` and `which_task`
// questions — `clarifyButtons` gives one target a label, each pressed as a phrase to POST /api/message with
// the label as `text` («Скасувати» lower-cased), `reply_to` of that question and the current `conversation`;
// the body is a factory `pressed` calls at the moment of the press, so every press has a new `message_id`.
// Written by the slice tester from the sealed contract `.engine/slices/when-exits.md`, without the code.
// The contract does not say where the factory takes `newId` from; the tests hand an id maker both to
// `clarifyButtons` and to the factory, and an implementation that takes neither is read the same way.
import { test } from "node:test";
import assert from "node:assert/strict";

import { clarifyButtons } from "./message.js";

const WHEN = { kind: "when", id: "p-1", fingerprint: null };
const WHICH = { kind: "which_task", id: "w-1", fingerprint: null };

function ids() {
  let n = 0;
  return () => `m-${++n}`;
}

function press(target, newId) {
  return typeof target.body === "function" ? target.body(newId) : target.body;
}

function pressedOnce(reply) {
  const newId = ids();
  return clarifyButtons(reply, "conv-1", newId).map((target) => ({
    label: target.label,
    url: target.url,
    body: press(target, newId),
  }));
}

function phrase(body, text, replyTo) {
  assert.equal(body.text, text);
  assert.deepEqual(body.reply_to, replyTo);
  assert.equal(body.conversation, "conv-1");
}

test("when_question_with_cancel_has_one_button_that_sends_skasuvaty_with_its_reply_to", () => {
  const reply = {
    text: "Коли «Подзвонити нотаріусу»? Скажіть день і годину.",
    question: WHEN,
    plan: null,
    choices: ["Скасувати"],
  };
  const targets = pressedOnce(reply);
  assert.equal(targets.length, 1);
  assert.equal(targets[0].label, "Скасувати");
  assert.equal(targets[0].url, "/api/message");
  phrase(targets[0].body, "скасувати", WHEN);
});

test("offer_without_time_has_two_buttons_that_send_tak_and_ni_with_its_reply_to", () => {
  const reply = { text: "Записати без часу, у список задач?", question: WHEN, plan: null, choices: ["так", "ні"] };
  const targets = pressedOnce(reply);
  assert.deepEqual(targets.map((t) => t.label), ["так", "ні"]);
  for (const t of targets) assert.equal(t.url, "/api/message");
  phrase(targets[0].body, "так", WHEN);
  phrase(targets[1].body, "ні", WHEN);
});

test("which_task_question_has_one_cancel_button_the_same_way", () => {
  const reply = { text: "Яку задачу додати?", question: WHICH, plan: null, choices: ["Скасувати"] };
  const targets = pressedOnce(reply);
  assert.equal(targets.length, 1);
  assert.equal(targets[0].label, "Скасувати");
  assert.equal(targets[0].url, "/api/message");
  phrase(targets[0].body, "скасувати", WHICH);
});

test("every_press_of_the_same_button_carries_a_new_message_id", () => {
  const reply = { text: "Коли «Подзвонити нотаріусу»? Скажіть день і годину.", question: WHEN, choices: ["Скасувати"] };
  const newId = ids();
  const [target] = clarifyButtons(reply, "conv-1", newId);
  assert.ok(target, "no button under the when question");
  assert.equal(typeof target.body, "function", "the body is not a factory called at the press");
  const first = target.body(newId);
  const second = target.body(newId);
  assert.equal(typeof first.message_id, "string");
  assert.ok(first.message_id.length > 0);
  assert.notEqual(first.message_id, second.message_id);
  phrase(second, "скасувати", WHEN);
});
