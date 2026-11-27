// Contract tests of the slice row-press on `card.js` (Seam 5): a row with `task_id` is li.card-task with its text
// and two button.card-press («Зроблено» complete, «Видалити» delete) carrying data-press, data-task-id and
// data-title; a row without `task_id` is as it was — no button.
// Written by the slice tester from the sealed contract `.engine/slices/row-press.md`, without the code.
// A fake `make(tag, className, text)` records every element; `data-*` is read from `setAttribute` or `dataset`,
// a text from the third argument of `make` or a later `textContent`.
import { test } from "node:test";
import assert from "node:assert/strict";

import { buildCard } from "./card.js";

const camel = (name) => name.replace(/-([a-z])/g, (_, c) => c.toUpperCase());

function fakeMake() {
  const make = (tag, className, text) => {
    const el = { tag: String(tag).toLowerCase(), className: className ?? "", text, children: [], attributes: {}, dataset: {} };
    el.append = (...children) => {
      el.children.push(...children);
    };
    el.appendChild = (child) => {
      el.children.push(child);
      return child;
    };
    el.setAttribute = (name, value) => {
      el.attributes[name] = String(value);
      if (name === "class") el.className = String(value);
    };
    el.classList = {
      add: (...cs) => {
        el.className = [el.className, ...cs].filter(Boolean).join(" ");
      },
    };
    Object.defineProperty(el, "textContent", {
      get: () => el.text,
      set: (value) => {
        el.text = value;
      },
    });
    return el;
  };
  return { make };
}

const classes = (el) => String(el.className ?? "").split(/\s+/).filter(Boolean);
const all = (el) => [el, ...el.children.filter((c) => typeof c === "object").flatMap(all)];
const data = (el, name) => el.attributes[`data-${name}`] ?? el.dataset[camel(name)];
const textOf = (el) => [el.text, ...el.children.map((c) => (typeof c === "object" ? textOf(c) : String(c)))].filter((t) => t !== undefined && t !== null).join("");

const CARD = {
  title: "Задачі в списку",
  source: { kind: "tasks" },
  sections: [
    {
      heading: null,
      items: [
        { time: null, text: "Купити мило", note: null, task_id: "t-1" },
        { time: null, text: "Лікар", note: "до 24 листопада", task_id: "t-2" },
      ],
    },
  ],
};

test("a_row_with_task_id_is_li_card_task_with_its_text_and_two_press_buttons", () => {
  const root = buildCard(CARD, fakeMake().make);
  const rows = all(root).filter((el) => el.tag === "li");
  assert.equal(rows.length, 2);
  for (const [row, id, title] of [
    [rows[0], "t-1", "Купити мило"],
    [rows[1], "t-2", "Лікар"],
  ]) {
    assert.ok(classes(row).includes("card-task"), `li has class ${row.className}, not card-task`);
    assert.ok(textOf(row).includes(title), `the row does not show ${title}`);
    const buttons = all(row).filter((el) => el.tag === "button" && classes(el).includes("card-press"));
    assert.equal(buttons.length, 2, "not two button.card-press in the row");
    const byPress = Object.fromEntries(buttons.map((b) => [data(b, "press"), b]));
    assert.deepEqual(Object.keys(byPress).sort(), ["complete", "delete"]);
    assert.equal(textOf(byPress.complete), "Зроблено");
    assert.equal(textOf(byPress.delete), "Видалити");
    for (const b of buttons) {
      assert.equal(data(b, "task-id"), id);
      assert.equal(data(b, "title"), title);
    }
  }
  assert.ok(textOf(rows[1]).includes("до 24 листопада"), "the note of a dated row is gone");
});

test("a_row_without_task_id_has_no_press_button_and_is_not_card_task", () => {
  const card = {
    title: "На сьогодні",
    sections: [{ heading: null, items: [{ time: "14:00", text: "Лікар", note: null }] }],
  };
  const root = buildCard(card, fakeMake().make);
  const rows = all(root).filter((el) => el.tag === "li");
  assert.equal(rows.length, 1);
  assert.ok(!classes(rows[0]).includes("card-task"));
  assert.equal(all(root).filter((el) => el.tag === "button").length, 0);
});
