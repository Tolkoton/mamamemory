// Builder's contract tests of the field (slice basics-1127, Seam A, Seam 1, I1, I2): text typed or corrected from
// the keyboard flows through voice_state as `typed`, and no voice event removes it (J-1 v3 S1, S8, S14).
import { test } from "node:test";
import assert from "node:assert/strict";

import { initial, on, statusOf } from "./voice_state.js";

const REPLY_TO = { kind: "action", id: "q-7" };
const MIC = { type: "mic" };
const SEND = { type: "send" };
const typed = (text) => ({ type: "typed", text });
const heard = (text) => ({ type: "transcribed", status: 200, body: { text } });
const failed = { type: "transcribed", status: 502, body: { error: "Не вдалося, спробуйте ще раз." } };
const blank = heard("");
const WAIT = { type: "waiting", label: "Думаю…" };
const DONE = { type: "answered" };

const CHECK = "Перевірте текст, виправте, якщо треба. ➤ — надіслати, 🎤 — сказати знову.";
const APPEND = "➤ — надіслати, 🎤 — дописати голосом.";
const LISTENING = "Слухаю… Натисніть 🎤 чи ➤, коли закінчите.";

function run(events, replyTo = REPLY_TO) {
  let state = initial(replyTo);
  const steps = [];
  for (const event of events) {
    const out = on(state, event);
    state = out.state;
    steps.push(out.actions);
  }
  return { state, steps, sent: steps.flat().filter((a) => a.do === "send_message") };
}

const words = (text) => text.split(/\s+/).filter(Boolean);

/** Every word of `typedText` is in `field`, in order. */
function keepsInOrder(field, typedText) {
  const have = words(field);
  let at = 0;
  for (const word of words(typedText)) {
    at = have.indexOf(word, at);
    if (at < 0) return false;
    at += 1;
  }
  return true;
}

// ------------------------------------------------------------------ Seam 1: whose text survives

test("typed → 🎤 keeps the typed text and starts recording", () => {
  const { state, steps } = run([typed("Купити"), MIC]);
  assert.equal(state.phase, "recording");
  assert.equal(state.draft, "Купити");
  assert.deepEqual(steps[1], [{ do: "start_recording" }]);
});

test("typed → 🎤 → ➤ → recognised: the recognised text goes after the typed one", () => {
  const { state, steps } = run([typed("Купити"), MIC, SEND, heard("хліб і молоко")]);
  assert.equal(state.phase, "ready");
  assert.equal(state.draft, "Купити хліб і молоко");
  assert.deepEqual(steps[3], [{ do: "show_draft", text: "Купити хліб і молоко" }]);
  assert.equal(statusOf(state).label, CHECK);
});

test("recognised, then 🎤 unedited: only the recognised words are dropped", () => {
  const { state, steps } = run([typed("Купити"), MIC, SEND, heard("хліб"), MIC]);
  assert.equal(state.phase, "recording");
  assert.equal(state.draft, "Купити");
  assert.deepEqual(steps[4], [{ do: "show_draft", text: "Купити" }, { do: "start_recording" }]);
});

test("recognised, corrected from the keyboard, then 🎤: the corrected text stays and what is said goes after it", () => {
  const { state } = run([MIC, SEND, heard("що в мене зьогодні"), typed("що в мене сьогодні"), MIC, SEND, heard("і завтра")]);
  assert.equal(state.draft, "що в мене сьогодні і завтра");
});

test("typed during «Розпізнаю…» goes after the recognised text, and a later 🎤 keeps all of it", () => {
  let { state } = run([typed("А"), MIC, SEND, typed("А Б"), heard("t")]);
  assert.equal(state.draft, "А t Б");
  assert.equal(state.edited, true);
  state = on(state, MIC).state;
  assert.equal(state.draft, "А t Б");
});

test("typed during «Розпізнаю…», then a row press (discard): all of it stays", () => {
  const { state, steps } = run([MIC, SEND, typed("Б"), heard("t"), { type: "discard" }]);
  assert.equal(state.phase, "silence");
  assert.equal(state.draft, "t Б");
  assert.deepEqual(steps[4], []);
});

test("a prefix edited during «Розпізнаю…»: the recognised text goes after the whole field", () => {
  const { state } = run([typed("Ана"), MIC, SEND, typed("Анна"), heard("t")]);
  assert.equal(state.draft, "Анна t");
});

test("typed, then a failed or blank recognition: the typed text stays, nothing is shown over it", () => {
  for (const answer of [failed, blank]) {
    const { state, steps } = run([typed("Купити"), MIC, SEND, answer]);
    assert.equal(state.phase, "silence");
    assert.equal(state.draft, "Купити");
    assert.deepEqual(steps[3].filter((a) => a.do === "show_draft"), []);
  }
});

test("typed while recording becomes the text the recognised words follow", () => {
  const { state } = run([MIC, typed("Купити"), SEND, heard("хліб")]);
  assert.equal(state.draft, "Купити хліб");
});

test("join trims the seam: one space between the pieces", () => {
  const { state } = run([typed("Купити  "), MIC, SEND, typed("Купити   ще"), heard("  хліб ")]);
  assert.equal(state.draft, "Купити хліб ще");
});

test("«Скасувати» while recording leaves the typed text", () => {
  const { state, steps } = run([typed("Купити"), MIC, { type: "cancel" }]);
  assert.equal(state.phase, "silence");
  assert.equal(state.draft, "Купити");
  assert.deepEqual(steps[2], [{ do: "stop_recording" }]);
});

test("a late transcription outside «Розпізнаю…» does nothing", () => {
  const { state, steps } = run([typed("Купити"), MIC, { type: "cancel" }, heard("хліб")]);
  assert.equal(state.draft, "Купити");
  assert.deepEqual(steps[3], []);
});

// ------------------------------------------------------------------ sending, waiting

test("a typed phrase in an empty field is sent by ➤ with the reply_to on the screen (AC-15)", () => {
  const { state, sent } = run([typed("які в мене задачі?"), SEND]);
  assert.deepEqual(sent, [{ do: "send_message", text: "які в мене задачі?", reply_to: REPLY_TO }]);
  assert.equal(state.draft, "");
  assert.equal(state.phase, "silence");
});

test("a recognised phrase corrected from the keyboard is sent as corrected (AC-14)", () => {
  const { sent } = run([MIC, SEND, heard("що в мене зьогодні?"), typed("що в мене сьогодні?"), SEND]);
  assert.deepEqual(sent, [{ do: "send_message", text: "що в мене сьогодні?", reply_to: REPLY_TO }]);
});

test("➤ with a blank field sends nothing", () => {
  const { sent } = run([typed("   "), SEND]);
  assert.deepEqual(sent, []);
});

test("while a request is in flight ➤ sends nothing and the line says «Думаю…»; after the answer it sends", () => {
  let { state, sent } = run([WAIT, typed("ще одне")]);
  assert.equal(statusOf(state).label, "Думаю…");
  assert.equal(statusOf(state).canSend, false);
  assert.equal(statusOf(state).canMic, true);
  let out = on(state, SEND);
  assert.deepEqual(out.actions, []);
  state = on(out.state, DONE).state;
  assert.equal(statusOf(state).label, APPEND);
  out = on(state, SEND);
  assert.deepEqual(out.actions, [{ do: "send_message", text: "ще одне", reply_to: REPLY_TO }]);
  assert.deepEqual(sent, []);
});

test("two requests in flight: the first answer does not make ➤ live", () => {
  let { state } = run([WAIT, { type: "waiting", label: "Надсилаю…" }, typed("ще"), DONE]);
  assert.equal(statusOf(state).canSend, false);
  state = on(state, DONE).state;
  assert.equal(statusOf(state).canSend, true);
  state = on(state, DONE).state;
  assert.equal(state.inflight, 0);
});

test("🎤 during «Думаю…» still records (J-1 S2)", () => {
  const { state, steps } = run([WAIT, MIC]);
  assert.equal(state.phase, "recording");
  assert.deepEqual(steps[1], [{ do: "start_recording" }]);
  assert.equal(statusOf(state).label, LISTENING);
});

// ------------------------------------------------------------------ the line under the conversation

test("the hints: listening, recognising, check, append, empty", () => {
  let state = initial(null);
  assert.deepEqual(statusOf(state), { label: "", recording: false, canSend: false, canMic: true });
  state = on(state, MIC).state;
  assert.deepEqual(statusOf(state), { label: LISTENING, recording: true, canSend: true, canMic: true });
  state = on(state, SEND).state;
  assert.deepEqual(statusOf(state), { label: "Розпізнаю…", recording: false, canSend: false, canMic: false });
  state = on(state, heard("Привіт")).state;
  assert.deepEqual(statusOf(state), { label: CHECK, recording: false, canSend: true, canMic: true });
  state = on(state, typed("Привіт, мамо")).state;
  assert.equal(statusOf(state).label, APPEND);
  state = on(initial(null), typed("Купити")).state;
  assert.deepEqual(statusOf(state), { label: APPEND, recording: false, canSend: true, canMic: true });
});

// ------------------------------------------------------------------ invariants

const OTHERS = [
  MIC,
  SEND, // only as a stop: sequences below never send from silence/ready (checked)
  heard("розпізнане"),
  failed,
  blank,
  { type: "recording_failed", error: "x" },
  { type: "discard" },
  { type: "cancel" },
  { type: "assistant_reply", reply: { question: { id: "q-9" } } },
  { type: "expired", id: "q-7" },
  WAIT,
  DONE,
];

test("test_I1_typed_text_survives_every_sequence_of_voice_events_without_a_send", () => {
  const TYPED = "Подзвонити Müller";
  let checked = 0;
  for (const a of OTHERS) {
    for (const b of OTHERS) {
      for (const c of [...OTHERS, typed(null)]) {
        let state = on(initial(REPLY_TO), typed(TYPED)).state;
        let draftNow = TYPED;
        let skip = false;
        for (const event of [a, b, c]) {
          let e = event;
          if (e.type === "typed") e = typed(`${state.draft} ще`); // a further typed event that adds text
          if (e.type === "send" && (state.phase === "silence" || state.phase === "ready")) {
            skip = true; // a send from silence/ready is outside the domain
            break;
          }
          state = on(state, e).state;
          draftNow = state.draft;
        }
        if (skip) continue;
        checked += 1;
        assert.ok(keepsInOrder(draftNow, TYPED), `${[a, b, c].map((e) => e.type).join(" → ")}: «${draftNow}»`);
      }
    }
  }
  assert.ok(checked > 500, `only ${checked} sequences checked`);
});

test("test_I2_send_sends_exactly_the_field_trimmed_with_the_reply_to_on_the_screen", () => {
  const cases = [
    ["typed", [typed("  які в мене задачі?  ")], "які в мене задачі?"],
    ["recognised", [MIC, SEND, heard("що в мене сьогодні?")], "що в мене сьогодні?"],
    ["recognised then corrected", [MIC, SEND, heard("зьогодні"), typed("сьогодні")], "сьогодні"],
    ["typed then recognised", [typed("Купити"), MIC, SEND, heard("хліб")], "Купити хліб"],
    ["typed during recognising", [MIC, SEND, typed("ще"), heard("хліб")], "хліб ще"],
    ["after an answer cleared waiting", [WAIT, typed("так"), DONE], "так"],
  ];
  for (const [name, events, expected] of cases) {
    const { state } = run(events);
    const out = on(state, SEND);
    assert.deepEqual(out.actions, [{ do: "send_message", text: expected, reply_to: REPLY_TO }], name);
    assert.equal(out.state.draft, "", name);
  }
});
