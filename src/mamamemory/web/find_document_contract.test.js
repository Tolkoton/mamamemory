// Contract tests of the slice find-document on the page: `buildCard` makes a row with `material_id` a button
// (`button.card-row`) and leaves the other rows as they were; `OPEN_FAILED` of web/documents.js names the list.
// Written by the slice tester from the sealed contract .engine/slices/find-document.md, without the code.
// A fake `make(tag, className, text)` records every element; the text of an element is its own `text` and
// whatever `textContent` was written, with the texts of its children.
import { test } from "node:test";
import assert from "node:assert/strict";

import { buildCard } from "./card.js";
import { OPEN_FAILED } from "./documents.js";

function fakeMake() {
  const made = [];
  const make = (tag, className, text) => {
    const el = { tag: String(tag).toLowerCase(), className: className ?? "", text, children: [], own: "" };
    el.append = (...children) => {
      el.children.push(...children);
    };
    el.appendChild = (child) => {
      el.children.push(child);
      return child;
    };
    el.setAttribute = () => {};
    el.addEventListener = () => {};
    el.dataset = {};
    el.classList = { add: (...names) => (el.className = [el.className, ...names].join(" ").trim()) };
    Object.defineProperty(el, "textContent", {
      get: () => (el.text ?? "") + el.own + el.children.map((c) => (typeof c === "string" ? c : c.textContent)).join(""),
      set: (value) => {
        el.own = String(value ?? "");
      },
    });
    made.push(el);
    return el;
  };
  return { make, made };
}

function classes(el) {
  return String(el.className ?? "").split(/\s+/).filter(Boolean);
}

const CARD = {
  title: "Справи й файли",
  sections: [
    {
      heading: "Робота",
      items: [{ time: null, text: "Резюме Мирона Леськіва · 15 листопада", note: null, material_id: "cv" }],
    },
    { heading: "пані Шмідт", items: [{ time: null, text: "лише записи", note: null }] },
  ],
};

test("a_row_with_material_id_is_a_card_row_button_and_a_row_without_it_is_not", () => {
  const fake = fakeMake();
  buildCard(CARD, fake.make);
  const buttons = fake.made.filter((el) => el.tag === "button");
  assert.equal(buttons.length, 1, `buttons: ${buttons.map((b) => b.textContent).join(" | ")}`);
  assert.ok(classes(buttons[0]).includes("card-row"), buttons[0].className);
  assert.ok(buttons[0].textContent.includes("Резюме Мирона Леськіва · 15 листопада"), buttons[0].textContent);
  assert.ok(!buttons[0].textContent.includes("лише записи"));
});

test("open_failed_of_the_page_names_the_file_list", () => {
  assert.equal(OPEN_FAILED, "Не вдалося відкрити документ. Спробуйте ще раз чи спитайте «які в мене файли?».");
});
