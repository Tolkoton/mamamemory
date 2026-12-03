// Feedback 002 (.engine/feedback/002-mic-second-press.md): J-1 v3 S7, AC-11 — a second 🎤 while recording is the
// same as ➤: the recording stops and goes to «Розпізнаю…». The class is every state where 🎤 is red (listening):
// only J-1 S7. Parametrised over the presses that end a recording, so 🎤 and ➤ are checked to do the same thing.
import { test } from "node:test";
import assert from "node:assert/strict";

import { initial, on } from "./voice_state.js";

const STATES = [{ state: "J-1 S7", replyTo: null }, { state: "J-1 S7 under a narrower question", replyTo: { id: "q1" } }];

for (const { state, replyTo } of STATES) {
  for (const press of ["mic", "send"]) {
    test(`${state}: ${press} while recording stops it and transcribes (AC-11)`, () => {
      const recording = on(initial(replyTo), { type: "mic" }).state;
      const out = on(recording, { type: press });
      assert.equal(out.state.phase, "transcribing");
      assert.deepEqual(out.actions, [{ do: "stop_and_transcribe" }]);
      assert.deepEqual(out.state.replyTo, replyTo);
    });
  }

  test(`${state}: 🎤 during «Розпізнаю…» does nothing (S8, 🎤 grey)`, () => {
    let s = on(initial(replyTo), { type: "mic" }).state;
    s = on(s, { type: "mic" }).state;
    const out = on(s, { type: "mic" });
    assert.equal(out.state.phase, "transcribing");
    assert.deepEqual(out.actions, []);
  });
}
