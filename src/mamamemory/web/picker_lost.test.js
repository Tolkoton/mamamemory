// Feedback 014 (.engine/feedback/014-photo-lost-after-camera.md): ＋ → camera → the phone reloads the page while the
// camera is open → the picked photo is lost and the app says nothing («зробив фотку, потім не було нічого»). The pick
// is remembered before the picker opens; a page that loads with a pick still open says «Фото не дійшло…».
// ＋ is in the bottom bar of every state below, and the mechanism is one (app.js `add` → `field.click()`).
import { test } from "node:test";
import assert from "node:assert/strict";

import { LOST_TEXT, clearPicking, lostOnLoad, markPicking } from "./picker.js";

const STATES = [
  "J-1 S1", "J-1 S3", "J-1 S14", "J-2 S1", "J-2 S4", "J-2 S8", "J-2 S11", "J-3 S1", "J-3 S3", "J-3 S11",
  "J-3 S13", "J-4 S1", "J-5 S1", "J-5 S4", "J-5 S6", "J-6 S1", "J-6 S7",
];

function memory() {
  const data = new Map();
  return { getItem: (k) => (data.has(k) ? data.get(k) : null), setItem: (k, v) => data.set(k, String(v)), removeItem: (k) => data.delete(k) };
}

const NOW = 1_764_854_170_000;

for (const state of STATES) {
  test(`${state}: ＋, the page reloads before a file came back — the next load says the photo did not arrive`, () => {
    const storage = memory();
    markPicking(storage, NOW);
    assert.equal(lostOnLoad(storage, NOW + 40_000), true);
    assert.equal(lostOnLoad(storage, NOW + 41_000), false, "said once, not on every load");
  });
}

test("a file that came back (or a cancelled picker) clears the pick: nothing is said on the next load", () => {
  const storage = memory();
  markPicking(storage, NOW);
  clearPicking(storage);
  assert.equal(lostOnLoad(storage, NOW + 1_000), false);
});

test("an old pick (over 15 minutes) is forgotten, not reported", () => {
  const storage = memory();
  markPicking(storage, NOW);
  assert.equal(lostOnLoad(storage, NOW + 16 * 60_000), false);
});

test("no storage (private mode, blocked) — no error, nothing said", () => {
  const broken = { getItem: () => { throw new Error("x"); }, setItem: () => { throw new Error("x"); }, removeItem: () => { throw new Error("x"); } };
  markPicking(broken, NOW);
  clearPicking(broken);
  assert.equal(lostOnLoad(broken, NOW), false);
  assert.equal(lostOnLoad(null, NOW), false);
});

test("the words mama sees", () => {
  assert.equal(LOST_TEXT, "Фото не дійшло: поки була відкрита камера, телефон перезапустив застосунок. Натисніть ＋ і спробуйте ще раз.");
});

// The wiring in app.js (overseer's gap on 2a208bb): the pick is remembered before the picker opens, forgotten by
// `upload` and by `cancel`, and a load with a pick still open says LOST_TEXT. Static: app.js runs only in a page.
import { readFileSync } from "node:fs";

const APP = readFileSync(new URL("./app.js", import.meta.url), "utf8");

test("app.js: ＋ marks the pick before it opens the picker", () => {
  const mark = APP.indexOf('addEventListener("click", () => markPicking(pickStore, Date.now()))');
  const open = APP.indexOf('addEventListener("click", () => field.click())');
  assert.ok(mark > 0 && open > mark, "markPicking must be the earlier click listener of #add");
});

test("app.js: upload and cancel forget the pick; a load with an open pick says LOST_TEXT", () => {
  const upload = APP.slice(APP.indexOf("async function upload("));
  assert.match(upload.slice(0, 120), /clearPicking\(pickStore\)/);
  assert.match(APP, /field\.addEventListener\("cancel", \(\) => clearPicking\(pickStore\)\)/);
  assert.match(APP, /if \(lostOnLoad\(pickStore, Date\.now\(\)\)\) renderText\(LOST_TEXT, null\)/);
});
