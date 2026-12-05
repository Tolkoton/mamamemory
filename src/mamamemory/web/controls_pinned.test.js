// Feedback 001 (.engine/feedback/001-mic-pinned.md): in a conversation longer than the screen, 🎤 ➤ ＋ scrolled away with
// the text. Fixed in basics-1127 (ba8f75c): the field and 🎤 ➤ ＋ sit in `#dock`, pinned to the bottom; «Що я вмію» in
// `#top`, pinned to the top; the conversation scrolls between them. Every state below is a state of the one conversation
// page (index.html), so the class is checked on that page once per state the record answers «так».
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const PAGE = readFileSync(new URL("./index.html", import.meta.url), "utf8");

const STATES = [
  "J-1 S1", "J-1 S2", "J-1 S3", "J-1 S4", "J-1 S5", "J-1 S6", "J-1 S7", "J-1 S8", "J-1 S9", "J-1 S10", "J-1 S11",
  "J-1 S12", "J-1 S13", "J-1 S14",
  "J-2 S1", "J-2 S2", "J-2 S3", "J-2 S4", "J-2 S5", "J-2 S6", "J-2 S7", "J-2 S8", "J-2 S9", "J-2 S10", "J-2 S11",
  "J-2 S13", "J-2 S14", "J-2 S15", "J-2 S16", "J-2 S17", "J-2 S18",
  "J-3 S1", "J-3 S2", "J-3 S3", "J-3 S5", "J-3 S6", "J-3 S7", "J-3 S8", "J-3 S9", "J-3 S10", "J-3 S11", "J-3 S12",
  "J-3 S13", "J-3 S14",
  "J-4 S1",
  "J-5 S1", "J-5 S2", "J-5 S3", "J-5 S4", "J-5 S5", "J-5 S6", "J-5 S7", "J-5 S8", "J-5 S9", "J-5 S10", "J-5 S11",
  "J-5 S12", "J-5 S13",
  "J-6 S1", "J-6 S2", "J-6 S3", "J-6 S4", "J-6 S5", "J-6 S6", "J-6 S7", "J-6 S8", "J-6 S9", "J-6 S10", "J-6 S11",
];

function rule(selector) {
  const m = PAGE.match(new RegExp(`${selector.replace("#", "#")}\\s*\\{([^}]*)\\}`));
  return m ? m[1] : "";
}

function inside(id) {
  const open = PAGE.search(new RegExp(`<(\\w+)[^>]*id="${id}"`));
  const tag = PAGE.slice(open).match(/^<(\w+)/)[1];
  return PAGE.slice(open, PAGE.indexOf(`</${tag}>`, open));
}

for (const state of STATES) {
  test(`${state}: the field and 🎤 ➤ ＋ are pinned to the bottom, «Що я вмію» to the top`, () => {
    assert.match(rule("#dock"), /position:\s*sticky/);
    assert.match(rule("#dock"), /bottom:\s*0/);
    assert.match(rule("#top"), /position:\s*sticky/);
    assert.match(rule("#top"), /top:\s*0/);
    const dock = inside("dock");
    for (const id of ["draft", "mic", "send", "add"]) assert.match(dock, new RegExp(`id="${id}"`), `#${id} is not in #dock`);
    assert.match(inside("top"), /id="help"/);
    assert.doesNotMatch(dock, /id="conversation"/, "the conversation must scroll, not sit in the pinned bar");
  });
}

// The other half of feedback/001 (ba8f75c): nothing in the conversation is wider than the screen — otherwise the
// phone zooms the page out and the pinned 🎤 ➤ ＋ slide out of view. Static: the three rules that hold the width.
test("feedback/001: the conversation never grows wider than the screen", () => {
  const css = PAGE.replace(/\s+/g, " ");
  assert.match(css, /#conversation \{[^}]*min-width: 0;[^}]*overflow-wrap: anywhere;/, "long words must wrap");
  assert.match(css, /\.card li \{[^}]*flex-wrap: wrap;/, "a task row must wrap, not widen");
  assert.match(css, /\.card-text \{[^}]*min-width: 0;/, "the task text must be allowed to shrink");
});
