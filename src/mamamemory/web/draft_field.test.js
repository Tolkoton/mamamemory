// Feedback 004 (.engine/feedback/004-keyboard-edit.md): the recognised text was shown read-only («Перевірте текст і
// натисніть ➤ ще раз.») — a wrong word could not be fixed from the keyboard, only said again. Fixed in basics-1127
// (ba8f75c): the recognised text goes into the field, is corrected from the keyboard and sent as corrected; a phrase
// can be typed without the voice. The one state the record answers «так» is J-1 S8 (the recognised text on screen).
import { test } from "node:test";
import assert from "node:assert/strict";

import { initial, on } from "./voice_state.js";

const REPLY_TO = { kind: "action", id: "q-1" };
const heard = (text) => ({ type: "transcribed", status: 200, body: { text } });

function run(events) {
  let state = initial(REPLY_TO);
  const actions = [];
  for (const event of events) {
    const out = on(state, event);
    state = out.state;
    actions.push(...out.actions);
  }
  return { state, sent: actions.filter((a) => a.do === "send_message") };
}

for (const state of ["J-1 S8"]) {
  test(`${state}: the recognised text is in the field, corrected from the keyboard and sent as corrected`, () => {
    const recognised = run([{ type: "mic" }, { type: "mic" }, heard("що в мене зьогодні?")]);
    assert.equal(recognised.state.draft, "що в мене зьогодні?");
    assert.deepEqual(recognised.sent, []);
    const { sent } = run([{ type: "mic" }, { type: "mic" }, heard("що в мене зьогодні?"),
      { type: "typed", text: "що в мене сьогодні?" }, { type: "send" }]);
    assert.deepEqual(sent, [{ do: "send_message", text: "що в мене сьогодні?", reply_to: REPLY_TO }]);
  });

  test(`${state}: a phrase typed without the voice is sent by ➤`, () => {
    const { sent } = run([{ type: "typed", text: "які в мене задачі?" }, { type: "send" }]);
    assert.deepEqual(sent, [{ do: "send_message", text: "які в мене задачі?", reply_to: REPLY_TO }]);
  });
}
