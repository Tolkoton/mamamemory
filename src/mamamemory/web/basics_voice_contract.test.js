// Contract tests of web/voice_state.js for slice basics-1127 (Seam A, Hardest seam 1, I1, I2), written by the
// slice tester from the sealed contract `.engine/slices/basics-1127.md`, without the code. The state fields the
// contract names (`draft`, `before`, `edited`, `waiting`, `inflight`, `phase`) and the returned actions are observed.
import { test } from "node:test";
import assert from "node:assert/strict";

import { initial, on, statusOf } from "./voice_state.js";

const REPLY_TO = { kind: "duration", id: "q-41", fingerprint: null };
const FAILED = "Не вдалося, спробуйте ще раз.";
const LISTENING = "Слухаю… Натисніть 🎤 чи ➤, коли закінчите.";
const CHECK = "Перевірте текст, виправте, якщо треба. ➤ — надіслати, 🎤 — сказати знову.";
const MORE = "➤ — надіслати, 🎤 — дописати голосом.";

const MIC = { type: "mic" };
const SEND = { type: "send" };
const DISCARD = { type: "discard" };
const CANCEL = { type: "cancel" };
const ANSWERED = { type: "answered" };
const typed = (text) => ({ type: "typed", text });
const waiting = (label) => ({ type: "waiting", label });
const heard = (text) => ({ type: "transcribed", status: 200, body: { text } });
const refused = (status, error) => ({ type: "transcribed", status, body: { error } });

const of = (actions, kind) => actions.filter((a) => a.do === kind);

/** Feed events in order; returns the last state and every step's actions. */
function run(state, events) {
  const steps = [];
  for (const event of events) {
    const out = on(state, event);
    state = out.state;
    steps.push(out.actions);
  }
  return { state, steps };
}

const last = (steps) => steps[steps.length - 1];
const sent = (steps) => steps.flatMap((actions) => of(actions, "send_message"));

// ------------------------------------------------------------------ new events

test("typed_in_silence_becomes_the_draft", () => {
  const { state } = run(initial(null), [typed("купити хліб")]);
  assert.equal(state.phase, "silence");
  assert.equal(state.draft, "купити хліб");
});

test("typed_in_ready_becomes_the_draft_and_sets_edited", () => {
  const { state } = run(initial(null), [MIC, SEND, heard("купити хліб"), typed("купити чорний хліб")]);
  assert.equal(state.phase, "ready");
  assert.equal(state.draft, "купити чорний хліб");
  assert.equal(state.edited, true);
});

test("typed_in_recording_becomes_draft_and_before", () => {
  const { state } = run(initial(null), [MIC, typed("купити")]);
  assert.equal(state.phase, "recording");
  assert.equal(state.draft, "купити");
  assert.equal(state.before, "купити");
});

test("waiting_and_answered_count_requests_in_flight", () => {
  const { state, steps } = run(initial(null), [waiting("Думаю…"), waiting("Надсилаю…"), ANSWERED]);
  assert.equal(state.inflight, 1);
  assert.equal(state.waiting, "Надсилаю…");
  assert.deepEqual(steps, [[], [], []]);
  const ended = run(state, [ANSWERED]);
  assert.equal(ended.state.inflight, 0);
  assert.equal(ended.state.waiting, null);
  const extra = run(ended.state, [ANSWERED]);
  assert.equal(extra.state.inflight, 0);
  assert.equal(extra.state.waiting, null);
  assert.deepEqual(extra.steps, [[]]);
});

// ------------------------------------------------------------------ mic

test("mic_in_silence_keeps_the_typed_text_and_records", () => {
  const { state, steps } = run(initial(null), [typed("купити хліб"), MIC]);
  assert.equal(state.phase, "recording");
  assert.equal(state.draft, "купити хліб");
  assert.equal(state.before, "купити хліб");
  assert.equal(of(last(steps), "start_recording").length, 1);
  assert.deepEqual(of(last(steps), "show_draft"), []);
});

test("mic_in_ready_not_edited_drops_only_the_recognised_text", () => {
  const { state, steps } = run(initial(null), [typed("купити"), MIC, SEND, heard("хліб"), MIC]);
  assert.equal(state.phase, "recording");
  assert.equal(state.draft, "купити");
  assert.deepEqual(of(last(steps), "show_draft"), [{ do: "show_draft", text: "купити" }]);
  assert.equal(of(last(steps), "start_recording").length, 1);
});

test("mic_in_ready_edited_keeps_the_text_and_records", () => {
  const { state, steps } = run(initial(null), [MIC, SEND, heard("купити хліб"), typed("купити чорний хліб"), MIC]);
  assert.equal(state.phase, "recording");
  assert.equal(state.draft, "купити чорний хліб");
  assert.equal(state.before, "купити чорний хліб");
  assert.equal(of(last(steps), "start_recording").length, 1);
  for (const shown of of(last(steps), "show_draft")) assert.equal(shown.text, "купити чорний хліб");
});

// ------------------------------------------------------------------ send

test("send_in_silence_sends_the_typed_text_trimmed_with_reply_to", () => {
  const { state, steps } = run(initial(REPLY_TO), [typed("  які в мене задачі?  "), SEND]);
  assert.deepEqual(of(last(steps), "send_message"), [
    { do: "send_message", text: "які в мене задачі?", reply_to: REPLY_TO },
  ]);
  assert.equal(state.draft, "");
});

test("send_in_silence_blank_or_while_waiting_does_nothing", () => {
  const blank = run(initial(REPLY_TO), [typed("   "), SEND]);
  assert.deepEqual(last(blank.steps), []);
  const busy = run(initial(REPLY_TO), [typed("купити хліб"), waiting("Думаю…"), SEND]);
  assert.deepEqual(last(busy.steps), []);
  assert.equal(busy.state.draft, "купити хліб");
});

test("send_in_ready_sends_the_corrected_text_and_goes_silent", () => {
  const { state, steps } = run(initial(REPLY_TO), [
    MIC, SEND, heard("що в мене зьогодні?"), typed("що в мене сьогодні? "), SEND,
  ]);
  assert.deepEqual(of(last(steps), "send_message"), [
    { do: "send_message", text: "що в мене сьогодні?", reply_to: REPLY_TO },
  ]);
  assert.equal(state.draft, "");
  assert.equal(state.phase, "silence");

  const blank = run(initial(REPLY_TO), [MIC, SEND, heard("що в мене"), typed("  "), SEND]);
  assert.deepEqual(sent(blank.steps), []);
});

test("send_in_ready_while_waiting_does_nothing", () => {
  const { state, steps } = run(initial(REPLY_TO), [MIC, SEND, heard("купити хліб"), waiting("Думаю…"), SEND]);
  assert.deepEqual(last(steps), []);
  assert.equal(state.phase, "ready");
  assert.equal(state.draft, "купити хліб");
});

// ------------------------------------------------------------------ transcribed

test("transcribed_joins_the_recognised_text_after_the_typed_one", () => {
  const { state, steps } = run(initial(null), [typed("купити "), MIC, SEND, heard("хліб")]);
  assert.equal(state.phase, "ready");
  assert.equal(state.draft, "купити хліб");
  assert.equal(state.edited, false);
  assert.deepEqual(of(last(steps), "show_draft"), [{ do: "show_draft", text: "купити хліб" }]);
});

test("typed_during_transcribing_goes_after_the_recognised_text", () => {
  const { state, steps } = run(initial(null), [typed("купити"), MIC, SEND, typed("купити молоко"), heard("хліб")]);
  assert.equal(state.phase, "ready");
  assert.equal(state.draft, "купити хліб молоко");
  assert.equal(state.edited, true);
  assert.deepEqual(of(last(steps), "show_draft"), [{ do: "show_draft", text: "купити хліб молоко" }]);
});

test("prefix_edited_during_transcribing_gets_the_recognised_text_after_it", () => {
  const { state, steps } = run(initial(null), [typed("купити"), MIC, SEND, typed("куплю"), heard("хліб")]);
  assert.equal(state.draft, "куплю хліб");
  assert.equal(state.edited, true);
  assert.deepEqual(of(last(steps), "show_draft"), [{ do: "show_draft", text: "куплю хліб" }]);
});

test("transcribed_failed_or_blank_keeps_the_field", () => {
  const failed = run(initial(null), [typed("купити хліб"), MIC, SEND, refused(502, FAILED)]);
  assert.equal(failed.state.phase, "silence");
  assert.equal(failed.state.draft, "купити хліб");
  assert.deepEqual(of(last(failed.steps), "show_error"), [{ do: "show_error", error: FAILED }]);
  assert.deepEqual(of(last(failed.steps), "show_draft"), []);

  const blank = run(initial(null), [typed("купити хліб"), MIC, SEND, heard("  ")]);
  assert.equal(blank.state.phase, "silence");
  assert.equal(blank.state.draft, "купити хліб");
  assert.deepEqual(of(last(blank.steps), "show_draft"), []);
});

test("recording_failed_keeps_the_field_and_shows_the_error", () => {
  const { state, steps } = run(initial(null), [typed("купити хліб"), MIC, { type: "recording_failed", error: FAILED }]);
  assert.equal(state.phase, "silence");
  assert.equal(state.draft, "купити хліб");
  assert.equal(of(last(steps), "show_error").length, 1);
});

// ------------------------------------------------------------------ discard, cancel

test("discard_in_ready_drops_unedited_recognised_text_keeps_edited", () => {
  const plain = run(initial(null), [typed("купити"), MIC, SEND, heard("хліб"), DISCARD]);
  assert.equal(plain.state.phase, "silence");
  assert.equal(plain.state.draft, "купити");
  assert.deepEqual(of(last(plain.steps), "show_draft"), [{ do: "show_draft", text: "купити" }]);

  const edited = run(initial(null), [MIC, SEND, heard("купити хліб"), typed("купити сир"), DISCARD]);
  assert.equal(edited.state.phase, "silence");
  assert.equal(edited.state.draft, "купити сир");
  assert.deepEqual(last(edited.steps), []);
});

test("cancel_by_phase", () => {
  const recording = run(initial(null), [typed("купити"), MIC, CANCEL]);
  assert.equal(recording.state.phase, "silence");
  assert.equal(recording.state.draft, "купити");
  assert.equal(of(last(recording.steps), "stop_recording").length, 1);

  const transcribing = run(initial(null), [typed("купити"), MIC, SEND, typed("купити хліб"), CANCEL]);
  assert.equal(transcribing.state.phase, "silence");
  assert.equal(transcribing.state.draft, "купити хліб");

  const ready = run(initial(null), [typed("купити"), MIC, SEND, heard("хліб"), CANCEL]);
  assert.equal(ready.state.phase, "silence");
  assert.equal(ready.state.draft, "купити");
  assert.deepEqual(of(last(ready.steps), "show_draft"), [{ do: "show_draft", text: "купити" }]);
});

// ------------------------------------------------------------------ statusOf

test("status_recording", () => {
  const status = statusOf(run(initial(null), [MIC]).state);
  assert.equal(status.label, LISTENING);
  assert.equal(status.recording, true);
  assert.equal(status.canMic, true);
});

test("status_transcribing", () => {
  const status = statusOf(run(initial(null), [typed("купити"), MIC, SEND]).state);
  assert.deepEqual(status, { label: "Розпізнаю…", recording: false, canSend: false, canMic: false });
});

test("status_while_waiting_shows_its_label_mic_live_send_grey", () => {
  const silence = statusOf(run(initial(null), [typed("купити"), waiting("Думаю…")]).state);
  assert.deepEqual(silence, { label: "Думаю…", recording: false, canSend: false, canMic: true });
  const ready = statusOf(run(initial(null), [MIC, SEND, heard("купити"), waiting("Записую…")]).state);
  assert.deepEqual(ready, { label: "Записую…", recording: false, canSend: false, canMic: true });
});

test("status_ready_not_edited", () => {
  const status = statusOf(run(initial(null), [MIC, SEND, heard("що в мене зьогодні?")]).state);
  assert.deepEqual(status, { label: CHECK, recording: false, canSend: true, canMic: true });
});

test("status_other_non_blank_draft", () => {
  const silence = statusOf(run(initial(null), [typed("купити")]).state);
  assert.deepEqual(silence, { label: MORE, recording: false, canSend: true, canMic: true });
  const edited = statusOf(run(initial(null), [MIC, SEND, heard("купити"), typed("купити хліб")]).state);
  assert.deepEqual(edited, { label: MORE, recording: false, canSend: true, canMic: true });
});

test("status_blank_draft", () => {
  assert.deepEqual(statusOf(initial(null)), { label: "", recording: false, canSend: false, canMic: true });
  assert.deepEqual(statusOf(run(initial(null), [typed("   ")]).state), {
    label: "", recording: false, canSend: false, canMic: true,
  });
});

test("state_without_the_new_fields_reads_them_as_defaults", () => {
  const old = { phase: "silence", draft: "купити", replyTo: REPLY_TO };
  assert.deepEqual(statusOf(old), { label: MORE, recording: false, canSend: true, canMic: true });
  assert.deepEqual(of(on(old, SEND).actions, "send_message"), [
    { do: "send_message", text: "купити", reply_to: REPLY_TO },
  ]);
  const busy = on(old, waiting("Думаю…")).state;
  assert.equal(busy.inflight, 1);
  assert.equal(on(busy, ANSWERED).state.waiting, null);
});

// ------------------------------------------------------------------ invariants

/** Every non-blank word of `typed` is in `field`, in order. */
function keepsWords(field, typedText, name) {
  const words = field.split(/\s+/).filter(Boolean);
  let at = 0;
  for (const word of typedText.split(/\s+/).filter(Boolean)) {
    const found = words.indexOf(word, at);
    assert.ok(found >= 0, `${name}: «${word}» of «${typedText}» is not in the field «${field}» in order`);
    at = found + 1;
  }
}

test("test_I1_typed_text_is_never_removed_by_a_voice_event", () => {
  const STOP = SEND; // ➤ in recording is the stop, not a send
  const sequences = [
    ["typed → 🎤 → ➤ → recognised", [MIC, STOP, heard("і молоко")], "купити хліб і молоко"],
    ["typed → 🎤 → 🎤 → failed 502", [MIC, MIC, refused(502, FAILED)], "купити хліб"],
    ["typed → 🎤 → ➤ → failed 400", [MIC, STOP, refused(400, "Не почула, спробуйте ще раз.")], "купити хліб"],
    ["typed → 🎤 → ➤ → blank", [MIC, STOP, heard("")], "купити хліб"],
    ["typed → 🎤 → recording failed", [MIC, { type: "recording_failed", error: FAILED }], "купити хліб"],
    ["typed → 🎤 → cancel", [MIC, CANCEL], "купити хліб"],
    ["typed → 🎤 → typed more → cancel", [MIC, typed("купити хліб і"), CANCEL], "купити хліб і"],
    ["typed during transcribing → recognised → 🎤 → ➤ → blank",
      [MIC, STOP, typed("купити хліб завтра"), heard("і молоко"), MIC, STOP, heard("")],
      "купити хліб і молоко завтра"],
    ["typed during transcribing → recognised → discard",
      [MIC, STOP, typed("купити хліб завтра"), heard("і молоко"), DISCARD], "купити хліб і молоко завтра"],
    ["typed during transcribing → recognised → cancel",
      [MIC, STOP, typed("купити хліб завтра"), heard("і молоко"), CANCEL], "купити хліб і молоко завтра"],
    ["typed during transcribing → failed",
      [MIC, STOP, typed("купити хліб завтра"), refused(502, FAILED)], "купити хліб завтра"],
    ["recognised → typed edit → 🎤 → ➤ → recognised → discard",
      [MIC, STOP, heard("і сир"), typed("купити хліб і сир теж"), MIC, STOP, heard("і масло"), DISCARD],
      "купити хліб і сир теж"],
    ["presses while transcribing", [MIC, STOP, SEND, MIC, heard("і сир")], "купити хліб і сир"],
    ["waiting → ➤ refused → answered → 🎤 → cancel",
      [waiting("Думаю…"), SEND, ANSWERED, MIC, CANCEL], "купити хліб"],
    ["a reply and an expiry around a recording",
      [{ type: "assistant_reply", reply: { text: "Добре." } }, MIC, { type: "expired", id: "q-7" }, STOP,
        heard("і сир")], "купити хліб і сир"],
    ["discard and cancel in silence", [DISCARD, CANCEL, waiting("Записую…"), ANSWERED], "купити хліб"],
  ];
  for (const [name, events, expected] of sequences) {
    let state = on(initial(REPLY_TO), typed("купити хліб")).state;
    let typedSoFar = "купити хліб";
    for (const event of events) {
      if (event.type === "typed") typedSoFar = event.text;
      state = on(state, event).state;
      keepsWords(state.draft, typedSoFar, name);
    }
    assert.equal(state.draft, expected, name);
  }
});

test("test_I2_send_sends_the_field_as_shown_with_reply_to", () => {
  const sequences = [
    ["typed", [typed(" купити хліб ")], "купити хліб"],
    ["recognised", [MIC, SEND, heard("купити хліб")], "купити хліб"],
    ["recognised then corrected", [MIC, SEND, heard("купити хліп"), typed("купити хліб ")], "купити хліб"],
    ["typed then recognised", [typed("купити"), MIC, SEND, heard("хліб")], "купити хліб"],
    ["typed during transcribing", [typed("купити"), MIC, SEND, typed("купити сир"), heard("хліб")],
      "купити хліб сир"],
    ["after a request ended", [typed("купити хліб"), waiting("Думаю…"), SEND, ANSWERED], "купити хліб"],
    ["after an edited 🎤 and a failure", [MIC, SEND, heard("купити"), typed("купити хліб"), MIC, SEND,
      refused(502, FAILED)], "купити хліб"],
  ];
  for (const replyTo of [REPLY_TO, null]) {
    for (const [name, events, text] of sequences) {
      const { state } = run(initial(replyTo), events);
      const { actions } = on(state, SEND);
      assert.deepEqual(of(actions, "send_message"), [{ do: "send_message", text, reply_to: replyTo }],
        `${name}, reply_to ${JSON.stringify(replyTo)}`);
    }
  }
});
