// Contract tests of slice basics-1127 (`.engine/slices/basics-1127.md`) that stood on questions to the contract
// (Q1…Q3), written by the slice tester without the code. The slice planner answered all three on 2026-12-04
// (`.engine/testing/ledger.md`): Q1 and Q2 — the reading taken stands; Q3 — the other reading, so its test is
// rewritten here to the planner's answer. Every reading below is now the planner's, not the tester's.
import { test } from "node:test";
import assert from "node:assert/strict";

import { initial, on, statusOf } from "./voice_state.js";
import { revealBlock } from "./reveal.js";

const MIC = { type: "mic" };
const SEND = { type: "send" };
const typed = (text) => ({ type: "typed", text });
const heard = (text) => ({ type: "transcribed", status: 200, body: { text } });

function run(state, events) {
  for (const event of events) state = on(state, event).state;
  return state;
}

// Q1: «`recording` → «Слухаю…», recording, canSend, canMic» against «`canSend` = non-blank draft, phase
// silence/ready, no `waiting`». Answered, the reading taken stands: in `recording` ➤ is live (it is the stop, AC-11), blank field or not.
test("q1_recording_send_is_live", () => {
  assert.equal(statusOf(run(initial(null), [MIC])).canSend, true);
  assert.equal(statusOf(run(initial(null), [typed("купити"), MIC])).canSend, true);
});

// Q2: «"end" when the new reply fits between the bars» — does a reply exactly as tall as the space fit?
// Answered, the reading taken stands: yes, equal height fits → "end".
test("q2_reply_exactly_as_tall_as_the_space_fits", () => {
  assert.equal(revealBlock(500, 500), "end");
});

// Q3 (answered: the other reading): «`send` in `ready` without `waiting` → `send_message(draft.trim(), replyTo)` if
// non-blank, else nothing; `draft = ""`, `silence`.» The planner: «else nothing» is the whole step, as in the silence
// line «With blank `draft` … → nothing»; ➤ on a blank field in `ready` changes nothing — the field and the phase stay.
test("q3_blank_send_in_ready_changes_nothing", () => {
  const before = run(initial(null), [MIC, SEND, heard("що в мене"), typed("  ")]);
  const result = on(before, SEND);
  assert.deepEqual(result.actions, []);
  assert.equal(result.state.phase, "ready");
  assert.equal(result.state.draft, "  ");
  assert.deepEqual(result.state, before);
});
