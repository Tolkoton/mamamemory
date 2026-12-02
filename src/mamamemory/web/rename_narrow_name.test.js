// Builder's contract tests of the slice rename-narrow-name, Seam 5 (the page): the narrow question's ten minutes
// on the page — the deadline, a newer reply, 🔊, the return from the background, a send without internet.
import { test } from "node:test";
import assert from "node:assert/strict";

import { createExpiry, offlineUnder, speakBody } from "./narrow.js";
import { speak } from "./speak.js";
import { initial, on } from "./voice_state.js";

const MIN = 60 * 1000;

function world() {
  let now = 0;
  const timers = [];
  const expired = [];
  const expiry = createExpiry({
    clock: () => now,
    setTimer: (fn, ms) => {
      const timer = { fn, at: now + ms, cleared: false };
      timers.push(timer);
      return timer;
    },
    clearTimer: (timer) => {
      if (timer) timer.cleared = true;
    },
    onExpire: (id) => expired.push(id),
  });
  const advance = (ms, { fire = true } = {}) => {
    now += ms;
    if (!fire) return;
    for (const timer of timers) if (!timer.cleared && timer.at <= now) timer.fn();
  };
  return { expiry, expired, advance };
}

const narrow = (id) => ({ text: "Що дописати до «Лікар»?", question: { kind: "action", id, expires_in_s: 600 } });
const confirm = (id) => ({ text: "Змінити назву «Лікар» на «Лікар, x»?", question: { kind: "action", id } });

test("p1_the_deadline_passes_by_the_timer_and_the_question_expires_once", () => {
  const { expiry, expired, advance } = world();
  expiry.shown(narrow("a:1"));
  advance(10 * MIN - 1);
  assert.deepEqual(expired, []);
  assert.equal(expiry.live(), "a:1");
  advance(1);
  assert.deepEqual(expired, ["a:1"]);
  assert.equal(expiry.live(), null);
  expiry.check();
  assert.deepEqual(expired, ["a:1"]);
});

test("p1_visibility_after_a_clock_jump_expires_it_though_the_timer_never_fired", () => {
  const { expiry, expired, advance } = world();
  expiry.shown(narrow("a:1"));
  advance(30 * MIN, { fire: false });
  assert.deepEqual(expired, []);
  expiry.check();
  assert.deepEqual(expired, ["a:1"]);
});

test("p2_a_newer_reply_clears_the_deadline_and_a_reply_without_expires_keeps_nothing", () => {
  const { expiry, expired, advance } = world();
  expiry.shown(narrow("a:1"));
  advance(9 * MIN + 50 * 1000);
  expiry.shown(confirm("a:2"));
  advance(5 * MIN);
  expiry.check();
  assert.deepEqual(expired, []);
  assert.equal(expiry.live(), null);
});

test("p3_speak_ok_moves_the_deadline_a_failed_or_late_one_does_not", () => {
  const { expiry, expired, advance } = world();
  expiry.shown(narrow("a:1"));
  advance(5 * MIN);
  expiry.spoke("a:1", false);
  expiry.spoke("b:1", true);
  advance(5 * MIN);
  assert.deepEqual(expired, ["a:1"]);
  expiry.spoke("a:1", true);
  assert.equal(expiry.live(), null);
  const second = world();
  second.expiry.shown(narrow("a:1"));
  second.advance(5 * MIN);
  second.expiry.spoke("a:1", true);
  second.advance(9 * MIN);
  assert.deepEqual(second.expired, []);
  second.advance(1 * MIN);
  assert.deepEqual(second.expired, ["a:1"]);
});

test("p3_speak_under_a_live_narrow_question_carries_its_id", () => {
  assert.deepEqual(speakBody("Що?", 0, "a:1"), { text: "Що?", part: 0, question_id: "a:1" });
  assert.deepEqual(speakBody("Що?", 1, null), { text: "Що?", part: 1 });
});

test("p4_a_send_without_internet_under_the_live_narrow_question_keeps_it", () => {
  const { expiry } = world();
  expiry.shown(narrow("a:1"));
  assert.equal(offlineUnder(expiry, { kind: "action", id: "a:1" }, { offline: true }), true);
  assert.equal(offlineUnder(expiry, { kind: "action", id: "a:1" }, { failed: true }), false);
  assert.equal(offlineUnder(expiry, { kind: "action", id: "b:1" }, { offline: true }), false);
  assert.equal(offlineUnder(expiry, null, { offline: true }), false);
});

test("p3_speak_sends_the_question_id_and_says_when_a_part_reached_the_server", async () => {
  const bodies = [];
  const reached = [];
  const ok = async (url, init) => {
    bodies.push(JSON.parse(init.body));
    return { ok: true, blob: async () => "audio", headers: { get: () => "1" } };
  };
  await speak(ok, async () => {}, "Що дописати до «Лікар»?", undefined, {
    questionId: "a:1",
    onReached: () => reached.push("a:1"),
  });
  assert.deepEqual(bodies, [{ text: "Що дописати до «Лікар»?", part: 0, question_id: "a:1" }]);
  assert.deepEqual(reached, ["a:1"]);
  const down = async () => ({ ok: false });
  const none = [];
  await speak(down, async () => {}, "Що ще?", undefined, { questionId: "a:1", onReached: () => none.push(1) });
  assert.deepEqual(none, []);
  const plain = [];
  await speak(async (url, init) => {
    plain.push(JSON.parse(init.body));
    return { ok: true, blob: async () => "audio", headers: { get: () => "1" } };
  }, async () => {}, "Інше", undefined);
  assert.deepEqual(plain, [{ text: "Інше", part: 0 }]);
});

test("p5_cancel_stops_a_recording_drops_a_transcription_and_discards_ready_text", () => {
  const recording = { phase: "recording", draft: "", replyTo: { kind: "action", id: "a:1" } };
  const stopped = on(recording, { type: "cancel" });
  assert.equal(stopped.state.phase, "silence");
  assert.deepEqual(stopped.actions, [{ do: "stop_recording" }]);
  const late = on(stopped.state, { type: "transcribed", status: 200, body: { text: "так" } });
  assert.equal(late.state.phase, "silence");
  assert.deepEqual(late.actions, []);
  const transcribing = on({ ...recording, phase: "transcribing" }, { type: "cancel" });
  assert.equal(transcribing.state.phase, "silence");
  assert.deepEqual(on(transcribing.state, { type: "transcribed", status: 200, body: { text: "так" } }).actions, []);
  const ready = on({ ...recording, phase: "ready", draft: "так" }, { type: "cancel" });
  assert.equal(ready.state.phase, "silence");
  assert.deepEqual(ready.actions, [{ do: "show_draft", text: "" }]);
  assert.deepEqual(on(initial(null), { type: "cancel" }).actions, []);
});

test("p1_expiry_drops_the_voice_reply_to_only_while_it_is_that_question", () => {
  const state = { phase: "silence", draft: "", replyTo: { kind: "action", id: "a:1" } };
  assert.equal(on(state, { type: "expired", id: "a:1" }).state.replyTo, null);
  assert.deepEqual(on(state, { type: "expired", id: "a:2" }).state.replyTo, { kind: "action", id: "a:1" });
});
