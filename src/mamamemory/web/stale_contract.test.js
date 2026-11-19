// Contract tests of the slice action-ui, Seams 2 and 3: `retire` and `pendingText` of web/stale.js.
// Written by the slice tester from the sealed contract .engine/slices/action-ui.md, without the code.
import { test } from "node:test";
import assert from "node:assert/strict";

import { pendingText, retire } from "./stale.js";

const NOTE = "Питання вже не діє.";

// A fake button: `isConnected` as given (absent when `connected` is undefined), classes through classList or
// className alike.
function button(connected) {
  const classes = new Set(["choice"]);
  const element = {
    disabled: false,
    classList: {
      add: (...names) => names.forEach((n) => classes.add(n)),
      remove: (...names) => names.forEach((n) => classes.delete(n)),
      toggle: (n, force) => {
        const on = force === undefined ? !classes.has(n) : force;
        if (on) classes.add(n);
        else classes.delete(n);
        return on;
      },
      contains: (n) => classes.has(n),
    },
    get className() {
      return [...classes].join(" ");
    },
    set className(value) {
      classes.clear();
      String(value)
        .split(/\s+/)
        .filter(Boolean)
        .forEach((n) => classes.add(n));
    },
    hasStale: () => classes.has("stale"),
  };
  if (connected !== undefined) element.isConnected = connected;
  return element;
}

function maker() {
  const calls = [];
  const made = { note: true };
  const make = (...args) => {
    calls.push(args);
    return made;
  };
  return { make, calls, made };
}

test("retire_live_elements_get_disabled_and_stale_and_a_note_is_returned", () => {
  const live = [button(true), button(undefined)];
  const { make, calls, made } = maker();
  const note = retire(live, make);
  for (const element of live) {
    assert.equal(element.disabled, true);
    assert.equal(element.hasStale(), true);
  }
  assert.equal(note, made);
  assert.deepEqual(calls, [["p", "stale-note", NOTE]]);
});

test("retire_leaves_removed_elements_untouched", () => {
  const live = button(true);
  const gone = button(false);
  const { make, made } = maker();
  assert.equal(retire([gone, live], make), made);
  assert.equal(gone.disabled, false);
  assert.equal(gone.hasStale(), false);
  assert.equal(live.disabled, true);
  assert.equal(live.hasStale(), true);
});

test("retire_with_all_removed_or_none_returns_null", () => {
  const gone = [button(false), button(false)];
  const { make } = maker();
  assert.equal(retire(gone, make), null);
  for (const element of gone) {
    assert.equal(element.disabled, false);
    assert.equal(element.hasStale(), false);
  }
  assert.equal(retire([], make), null);
});

test("pending_text_delete", () => {
  assert.equal(pendingText("Видалити «тест 1» (1 з 3)?"), "Видаляю…");
  assert.equal(pendingText("Видалити задачу «aSXSA»?"), "Видаляю…");
});

test("pending_text_mark", () => {
  assert.equal(pendingText("Позначити «Купити ліки» виконаною?"), "Позначаю…");
});

test("pending_text_move", () => {
  assert.equal(pendingText("Перенести «Лікар» з вівторка 10 листопада, 14:00 на четвер 12 листопада, 10:00?"), "Переношу…");
});

test("pending_text_otherwise_wait", () => {
  assert.equal(pendingText("Котрий «Лікар»?"), "Зачекайте…");
  assert.equal(pendingText("На коли перенести «Лікар»? Скажіть день і годину."), "Зачекайте…");
  assert.equal(pendingText(""), "Зачекайте…");
});
