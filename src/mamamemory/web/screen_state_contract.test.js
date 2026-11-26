// Contract tests of web/screen_state.js (slice e2e-seam-2, Seam 1 and I1), written by the slice tester from the
// sealed contract `.engine/slices/e2e-seam-2.md` («Seam (contract)», «Hardest seams», «Invariants»), without the
// code. Events are fed in the order `app.js` gives them (a phrase: `retire` from `renderMine`, when it greyed
// something, before `request_start`; `show(NOT_SENT)` sends no event). The kind is observed through `kindOf`;
// every expected kind is written by hand from the table of `next` and the order of `kindOf`.
import { test } from "node:test";
import assert from "node:assert/strict";

import { initialFacts, kindOf, next } from "./screen_state.js";

/** The kinds of the column «Вид» J-1 / J-2, copied by hand from the contract (`KINDS`). */
const KINDS_BY_HAND = ["ideal", "processing", "question", "no-match", "error", "listening", "no-input", "offline", "empty"];

const voice = (phase) => ({ type: "voice", phase });
const RECORDING = voice("recording");
const TRANSCRIBING = voice("transcribing");
const READY = voice("ready");
const SILENCE = voice("silence");
const REQUEST_START = { type: "request_start" };
const EXECUTE_START = { type: "execute_start" };
const REQUEST_END = { type: "request_end" };
const OFFLINE = { type: "offline" };
const HTTP_FAILED = { type: "http_failed" };
const MIC_REFUSED = { type: "mic_refused" };
const NOT_HEARD = { type: "not_heard" };
const TRANSCRIBE_FAILED = { type: "transcribe_failed" };
const RETIRE = { type: "retire" };

const ACTION = { kind: "action", id: "p-1:0", fingerprint: null };
const WHEN = { kind: "action", id: "p-2:1", fingerprint: null };

/** A reply of the server, as `show` gets it from `/api/message` or `/api/action/answer`. */
const reply = (fields) => ({ type: "reply", reply: { text: "відповідь", question: null, plan: null, ...fields } });
const CARD = reply({
  text: "На сьогодні",
  card: { title: "На сьогодні", sections: [{ heading: null, items: [{ time: "23:00", text: "Лікар", note: null }] }] },
});
const ASKED = reply({ text: "Видалити задачу «Купити мило»?", question: ACTION, choices: ["так", "ні"] });
const ASKED_AGAIN = reply({ text: "Видалити «Купити бульбу» (2 з 2)?", question: { ...ACTION, id: "p-1:1" }, choices: ["так", "ні"] });
const ASKED_WITHOUT_BUTTONS = reply({ text: "На коли перенести «Лікар»?", question: WHEN });
const REPORT = reply({ text: "Видалила «Купити мило»." });
const FAILED_SAME_QUESTION = reply({
  text: "Не вдалося змінити, спробуйте ще раз. Видалити задачу «Купити мило»?",
  question: ACTION,
  choices: ["так", "ні"],
  state: "error",
});
const NOT_FOUND = reply({
  text: "Не знайшла задачі чи події «Купити слона». Скажіть назву інакше чи спитайте «які в мене задачі?», щоб побачити список.",
  state: "no-match",
});
const NO_TASKS = reply({ text: "Відкритих задач немає.", state: "empty" });

/** The facts after `events`, from `initialFacts()`. */
function run(events, facts = initialFacts()) {
  for (const event of events) facts = next(facts, event);
  return facts;
}

const kindAfter = (events) => kindOf(run(events));

/** The kind after each event of `events`, in order. */
function kinds(events) {
  let facts = initialFacts();
  return events.map((event) => kindOf((facts = next(facts, event))));
}

test("initial_facts_are_the_contracts_and_the_screen_starts_ideal", () => {
  assert.deepEqual(initialFacts(), {
    phase: "silence",
    awaiting: false,
    pressing: false,
    failure: null,
    reply: null,
    questionLive: false,
  });
  assert.equal(kindOf(initialFacts()), "ideal");
});

test("recording_is_listening_and_transcribing_or_ready_is_processing_before_anything_else", () => {
  assert.deepEqual(kinds([RECORDING, TRANSCRIBING, READY, SILENCE]), ["listening", "processing", "processing", "ideal"]);
  // She pressed 🎤 while the answer is on its way: the microphone comes first, then the wait again.
  assert.deepEqual(kinds([REQUEST_START, RECORDING, SILENCE, REQUEST_END]), ["processing", "listening", "processing", "ideal"]);
  // Over a live question, a failure and a running press alike.
  assert.equal(kindAfter([ASKED, RECORDING]), "listening");
  assert.equal(kindAfter([ASKED, TRANSCRIBING]), "processing");
  assert.equal(kindAfter([ASKED, EXECUTE_START, READY]), "processing");
  assert.equal(kindAfter([MIC_REFUSED, READY]), "processing");
});

test("awaiting_is_processing_until_the_request_ends_and_never_after_the_reply", () => {
  assert.deepEqual(kinds([REQUEST_START, REQUEST_END, CARD]), ["processing", "ideal", "ideal"]);
  assert.deepEqual(kinds([REQUEST_START, REQUEST_END, ASKED]), ["processing", "ideal", "question"]);
  assert.deepEqual(kinds([REQUEST_START, REQUEST_END, NOT_FOUND]), ["processing", "ideal", "no-match"]);
  // The wait is shown over a failure that came during it, and the failure after the request ends.
  assert.deepEqual(kinds([REQUEST_START, MIC_REFUSED, REQUEST_END]), ["processing", "processing", "error"]);
  // Over a reply with its own state, too.
  assert.deepEqual(kinds([NOT_FOUND, REQUEST_START, REQUEST_END, CARD]), ["no-match", "processing", "no-match", "ideal"]);
});

test("not_heard_is_no_input_until_the_microphone_is_pressed_again", () => {
  // The server's 400 «Не почула…» after a recording.
  assert.deepEqual(kinds([RECORDING, TRANSCRIBING, SILENCE, NOT_HEARD]), ["listening", "processing", "ideal", "no-input"]);
  // `recorder.onNoAudio`: nothing was recorded.
  assert.equal(kindAfter([RECORDING, NOT_HEARD, SILENCE]), "no-input");
  // Then 🎤 again: listening, and the failure does not come back.
  assert.deepEqual(kinds([NOT_HEARD, RECORDING, TRANSCRIBING, READY, SILENCE]), [
    "no-input",
    "listening",
    "processing",
    "processing",
    "ideal",
  ]);
});

test("a_phrase_without_network_is_offline_and_the_next_answered_phrase_is_ideal", () => {
  // J-1 AC-5: `request_start`, `offline`, `request_end`, `show(NOT_SENT)` (no event) — offline; then a phrase
  // that is answered with a card.
  assert.deepEqual(kinds([REQUEST_START, OFFLINE, REQUEST_END]), ["processing", "processing", "offline"]);
  assert.deepEqual(kinds([REQUEST_START, OFFLINE, REQUEST_END, REQUEST_START, REQUEST_END, CARD]), [
    "processing",
    "processing",
    "offline",
    "processing",
    "ideal",
    "ideal",
  ]);
  // A phrase under a question whose buttons it greyed (`retire`): no live question, so offline (J-1 S11).
  assert.equal(kindAfter([ASKED, RETIRE, REQUEST_START, OFFLINE, REQUEST_END]), "offline");
});

test("a_failure_is_taken_down_only_by_recording_request_start_execute_start_and_a_reply", () => {
  const failed = [REQUEST_START, OFFLINE, REQUEST_END];
  // Taken down by the events whose row takes it down.
  assert.equal(kindAfter([...failed, RECORDING, SILENCE]), "ideal");
  assert.equal(kindAfter([...failed, REQUEST_START, REQUEST_END]), "ideal");
  assert.equal(kindAfter([...failed, EXECUTE_START]), "ideal");
  assert.equal(kindAfter([NOT_HEARD, CARD]), "ideal");
  assert.equal(kindAfter([MIC_REFUSED, REPORT]), "ideal");
  // Not by the others.
  assert.equal(kindAfter([...failed, SILENCE]), "offline");
  assert.equal(kindAfter([...failed, TRANSCRIBING, SILENCE]), "offline");
  assert.equal(kindAfter([...failed, READY, SILENCE]), "offline");
  assert.equal(kindAfter([...failed, REQUEST_END]), "offline");
  assert.equal(kindAfter([...failed, RETIRE]), "offline");
  assert.equal(kindAfter([NOT_HEARD, REQUEST_END, RETIRE, SILENCE]), "no-input");
  assert.equal(kindAfter([MIC_REFUSED, REQUEST_END, RETIRE]), "error");
});

test("a_press_under_a_question_is_ideal_while_it_runs_not_processing_nor_question", () => {
  // J-2 S4: «так» — the buttons grey, «Видаляю…»; no `retire` on a press.
  assert.deepEqual(kinds([ASKED, EXECUTE_START, REQUEST_END, REPORT]), ["question", "ideal", "ideal", "ideal"]);
  // «ні» or a choice gives the next question: the press ends with the reply.
  assert.deepEqual(kinds([ASKED, EXECUTE_START, ASKED_AGAIN]), ["question", "ideal", "question"]);
  // A press is ideal over the server's own state too.
  assert.equal(kindAfter([FAILED_SAME_QUESTION, EXECUTE_START]), "ideal");
  assert.equal(kindAfter([NOT_FOUND, EXECUTE_START]), "ideal");
});

test("a_press_that_finds_no_network_under_a_live_question_is_error_and_the_question_lives_on", () => {
  // J-2 S13: the press does not take `questionLive` down; `offline` ends the press.
  assert.deepEqual(kinds([ASKED, EXECUTE_START, OFFLINE]), ["question", "ideal", "error"]);
  // 🎤 takes the failure down; the press is over and the question still lives.
  assert.equal(kindAfter([ASKED, EXECUTE_START, OFFLINE, RECORDING, SILENCE]), "question");
  // Pressed again: ideal while it runs.
  assert.equal(kindAfter([ASKED, EXECUTE_START, OFFLINE, EXECUTE_START]), "ideal");
});

test("a_press_answered_with_failed_and_the_same_question_is_error", () => {
  // J-2 S7: «Не вдалося змінити, спробуйте ще раз.» with the question alive — the server's state comes first.
  assert.deepEqual(kinds([ASKED, EXECUTE_START, FAILED_SAME_QUESTION]), ["question", "ideal", "error"]);
  assert.equal(kindAfter([FAILED_SAME_QUESTION]), "error");
  // «так» again, then the report.
  assert.deepEqual(kinds([FAILED_SAME_QUESTION, EXECUTE_START, REPORT]), ["error", "ideal", "ideal"]);
});

test("http_failed_is_error_and_ends_the_press", () => {
  assert.deepEqual(kinds([REQUEST_START, HTTP_FAILED, REQUEST_END]), ["processing", "processing", "error"]);
  assert.deepEqual(kinds([ASKED, EXECUTE_START, HTTP_FAILED]), ["question", "ideal", "error"]);
  // The press is over: once 🎤 takes the failure down, the live question shows again.
  assert.equal(kindAfter([ASKED, EXECUTE_START, HTTP_FAILED, RECORDING, SILENCE]), "question");
});

test("mic_refused_is_error_and_leaves_a_running_press", () => {
  assert.equal(kindAfter([MIC_REFUSED]), "error");
  assert.equal(kindAfter([ASKED, MIC_REFUSED]), "error");
  // The failure shows over a running press; `mic_refused` does not end the press.
  assert.equal(kindAfter([ASKED, EXECUTE_START, MIC_REFUSED]), "error");
  assert.equal(kindAfter([ASKED, EXECUTE_START, MIC_REFUSED, RECORDING, SILENCE]), "ideal");
});

test("transcribe_failed_is_error_until_the_microphone_is_pressed_again", () => {
  assert.deepEqual(kinds([RECORDING, TRANSCRIBING, SILENCE, TRANSCRIBE_FAILED]), ["listening", "processing", "ideal", "error"]);
  assert.equal(kindAfter([ASKED, RECORDING, TRANSCRIBING, SILENCE, TRANSCRIBE_FAILED]), "error");
  assert.equal(kindAfter([TRANSCRIBE_FAILED, RECORDING]), "listening");
  assert.equal(kindAfter([TRANSCRIBE_FAILED, RECORDING, SILENCE]), "ideal");
});

test("a_question_without_buttons_and_a_phrase_without_network_is_error", () => {
  // Nothing greys, so there is no `retire`: the question lives (J-2 S13).
  assert.deepEqual(kinds([ASKED_WITHOUT_BUTTONS, REQUEST_START, OFFLINE, REQUEST_END]), [
    "question",
    "processing",
    "processing",
    "error",
  ]);
});

test("a_reply_with_a_question_is_question_only_while_it_lives", () => {
  assert.equal(kindAfter([ASKED]), "question");
  assert.equal(kindAfter([ASKED_WITHOUT_BUTTONS]), "question");
  assert.equal(kindAfter([REPORT]), "ideal");
  assert.equal(kindAfter([ASKED, REPORT]), "ideal");
  assert.equal(kindAfter([REQUEST_START, REQUEST_END, ASKED_AGAIN]), "question");
});

test("retire_takes_the_live_question_down", () => {
  assert.deepEqual(kinds([ASKED, RETIRE]), ["question", "ideal"]);
  assert.deepEqual(kinds([ASKED, RETIRE, REQUEST_START, REQUEST_END, CARD]), ["question", "ideal", "processing", "ideal", "ideal"]);
  // `show` sends `reply` after `retirePrevious()`: the new question lives.
  assert.equal(kindAfter([ASKED, RETIRE, ASKED_AGAIN]), "question");
});

test("the_servers_state_in_kinds_is_the_kind_and_a_state_outside_kinds_is_as_if_there_were_none", () => {
  assert.equal(kindAfter([NOT_FOUND]), "no-match");
  assert.equal(kindAfter([NO_TASKS]), "empty");
  assert.equal(kindAfter([reply({ text: "Не вдалося прочитати задачі, спробуйте ще раз.", state: "error" })]), "error");
  for (const state of ["partial", "", "NO-MATCH", "toString", "constructor", "__proto__", "hasOwnProperty", null, 7]) {
    assert.equal(kindAfter([reply({ text: "Готово.", state })]), "ideal", `state ${String(state)}`);
    assert.equal(
      kindAfter([reply({ text: "Видалити задачу «Купити мило»?", question: ACTION, state })]),
      "question",
      `state ${String(state)} with a question`,
    );
  }
});

test("next_of_an_event_it_does_not_know_leaves_the_facts_as_they_are", () => {
  const states = [
    [],
    [ASKED],
    [REQUEST_START],
    [REQUEST_START, OFFLINE, REQUEST_END],
    [ASKED, EXECUTE_START],
    [RECORDING],
    [NOT_FOUND],
  ];
  const unknown = [
    { type: "made-up" },
    {},
    { type: "transcribed", status: 400, body: { error: "Не почула, спробуйте ще раз." } },
    { type: "recording_failed", error: "NotAllowedError" },
    { type: "mic" },
    { type: "send" },
    { type: "assistant_reply", reply: { text: "x", question: ACTION } },
  ];
  for (const events of states) {
    const facts = run(events);
    for (const event of unknown) {
      assert.deepEqual(next(facts, event), facts, `${JSON.stringify(event)} after ${events.length} events`);
    }
  }
});

test("next_and_kind_of_do_not_change_the_facts_they_are_given", () => {
  const events = [ASKED, RETIRE, REQUEST_START, OFFLINE, REQUEST_END, RECORDING, TRANSCRIBING, READY, SILENCE];
  const more = [EXECUTE_START, HTTP_FAILED, MIC_REFUSED, NOT_HEARD, TRANSCRIBE_FAILED, FAILED_SAME_QUESTION, CARD];
  let facts = initialFacts();
  for (const event of [...events, ...more]) {
    const before = structuredClone(facts);
    const after = next(facts, event);
    assert.deepEqual(facts, before, `next changed the facts it was given on ${event.type}`);
    kindOf(after);
    const kept = structuredClone(after);
    kindOf(after);
    assert.deepEqual(after, kept, `kindOf changed the facts after ${event.type}`);
    facts = after;
  }
});

test("test_I1_the_kind_is_always_one_of_the_kinds_of_the_journeys", () => {
  const alphabet = [
    RECORDING,
    TRANSCRIBING,
    READY,
    SILENCE,
    REQUEST_START,
    EXECUTE_START,
    REQUEST_END,
    OFFLINE,
    HTTP_FAILED,
    MIC_REFUSED,
    NOT_HEARD,
    TRANSCRIBE_FAILED,
    RETIRE,
    CARD,
    ASKED,
    ASKED_WITHOUT_BUTTONS,
    REPORT,
    FAILED_SAME_QUESTION,
    NOT_FOUND,
    NO_TASKS,
    reply({ text: "Задачі зараз не вдалося прочитати.", state: "partial" }),
    reply({ text: "x", state: "toString" }),
    reply({ text: "x", state: "constructor", question: ACTION }),
    reply({ text: "x", state: 7 }),
    { type: "reply", reply: { text: "без питання і стану" } },
    { type: "made-up" },
    {},
  ];
  const check = (facts, label) => {
    const kind = kindOf(facts);
    assert.ok(KINDS_BY_HAND.includes(kind), `${label}: ${String(kind)}`);
  };
  check(initialFacts(), "initial");
  // Every sequence of up to three events of the alphabet.
  for (const a of alphabet) {
    const fa = next(initialFacts(), a);
    check(fa, JSON.stringify([a]));
    for (const b of alphabet) {
      const fb = next(fa, b);
      check(fb, JSON.stringify([a, b]));
      for (const c of alphabet) check(next(fb, c), JSON.stringify([a, b, c]));
    }
  }
  // Longer sequences, as the page gives them and not.
  const long = [
    [ASKED, EXECUTE_START, OFFLINE, EXECUTE_START, FAILED_SAME_QUESTION, EXECUTE_START, REPORT, RECORDING, TRANSCRIBING, READY, SILENCE, RETIRE, REQUEST_START, REQUEST_END, NOT_FOUND],
    [RECORDING, NOT_HEARD, SILENCE, RECORDING, TRANSCRIBING, TRANSCRIBE_FAILED, SILENCE, MIC_REFUSED, REQUEST_START, HTTP_FAILED, REQUEST_END, { type: "made-up" }, NO_TASKS],
    [ASKED_WITHOUT_BUTTONS, REQUEST_START, OFFLINE, OFFLINE, REQUEST_END, REQUEST_END, RETIRE, RETIRE, EXECUTE_START, EXECUTE_START, {}, reply({ text: "x", state: "partial", question: WHEN })],
  ];
  for (const events of long) {
    let facts = initialFacts();
    events.forEach((event, i) => check((facts = next(facts, event)), `long sequence, step ${i}`));
  }
});
