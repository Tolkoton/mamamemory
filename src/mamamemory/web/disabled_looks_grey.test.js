// Feedback 010 (.engine/feedback/010-dead-buttons-look-alive.md): a button in the conversation that does not answer
// must look grey. The page disables the card's row buttons and 🔊 while busy (shown_cards.js `setBusy`, speak_button),
// but the only grey rule was for .controls and .stale — a disabled row button stayed green and «nothing happened».
// States where buttons of the conversation are disabled and must look so: J-1 S7 (🎤 red), J-1 S8 («Розпізнаю…»)
// and every «Думаю…» state (the card's buttons grey, J-2 1h).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const html = readFileSync(new URL("./index.html", import.meta.url), "utf8");
const GREY = /background:\s*#c9cfcb/;

function rule(selector) {
  const at = html.indexOf(selector);
  if (at < 0) return null;
  return html.slice(at, html.indexOf("}", at) + 1);
}

// Every processing state disables the card buttons on screen (`message` / `pressRow` / `pressed` call setBusy).
const STATES = ["J-1 S7", "J-1 S2", "J-1 S8", "J-2 S2", "J-3 S2", "J-4 S2", "J-5 S2", "J-5 S12", "J-6 S2", "J-6 S6"];
for (const state of STATES) {
  test(`${state}: a disabled button in the conversation is grey, not the live green`, () => {
    const css = rule("#conversation button:disabled");
    assert.ok(css, "no #conversation button:disabled rule in index.html");
    assert.match(css, GREY);
    // It must come after the green `#conversation button` rule, or the green one wins.
    assert.ok(html.indexOf("#conversation button:disabled") > html.indexOf("#conversation button {"));
  });
}
