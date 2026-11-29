// Contract tests of the slice redraw-all on the page's pure modules: `card.js` `buildCard` writes `row_id` of a
// day or week row into `li[data-row-id]` without buttons (Seam 8); `shown_cards.js` `applyRedraw` applies the
// entry `{card_id, drop, patch}` of a stale card in place, with its 🔊 reading the card as it is now in the
// format of `show` (Seam 7), gives a redrawn card its new `source`, and keeps new buttons grey while busy;
// `setBusy` greys every row button of every registered card while a request counter is above zero, and
// `reading` / `stopReading` stop the 🔊 that reads (Seam 4, I2, J-2#AC-38); `voice_state.js` `discard`.
// Written by the slice tester from the sealed contract `.engine/slices/redraw-all.md`, without the code.
// The conversation is a small stand-in DOM: nodes made by `make(tag, className, text)`, `dataset` and
// attributes, simple selectors, listeners a click bubbles through; like a browser, a click on a disabled
// button reaches no listener. The cards are built by the real `buildCard`; `speakButton` is a fake that keeps
// the text it was made for (`spoken`). `shown_cards.js` is imported afresh for every test: its busy counter
// and its reading registry are the module's own state.
import { test } from "node:test";
import assert from "node:assert/strict";

import { buildCard } from "./card.js";
import { initial, on } from "./voice_state.js";

const MODULE = new URL("./shown_cards.js", import.meta.url);
let fresh = 0;
async function load() {
  fresh += 1;
  return import(`${MODULE.href}?redraw-all=${fresh}`);
}

// ------------------------------------------------------------------ the stand-in DOM

const kebab = (name) => name.replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`);

class Node {
  constructor(tag, className = "", text = "") {
    this.tag = String(tag).toLowerCase();
    this.tagName = this.tag.toUpperCase();
    this.nodeName = this.tagName;
    this.nodeType = this.tag === "#text" ? 3 : 1;
    this.className = className ?? "";
    this.ownText = text === undefined || text === null ? "" : String(text);
    this.childNodes = [];
    this.parentNode = null;
    this.listeners = [];
    this.attributes = {};
    this.disabled = false;
    this.hidden = false;
    this.style = {};
    const attrs = this.attributes;
    this.dataset = new Proxy(
      {},
      {
        get: (_, prop) => (typeof prop === "string" ? attrs[`data-${kebab(prop)}`] : undefined),
        set: (_, prop, value) => {
          attrs[`data-${kebab(String(prop))}`] = String(value);
          return true;
        },
        has: (_, prop) => `data-${kebab(String(prop))}` in attrs,
        deleteProperty: (_, prop) => {
          delete attrs[`data-${kebab(String(prop))}`];
          return true;
        },
      },
    );
    const self = this;
    this.classList = {
      contains: (c) => self.classes().includes(c),
      add: (...cs) => {
        self.className = [...new Set([...self.classes(), ...cs])].join(" ");
      },
      remove: (...cs) => {
        self.className = self.classes().filter((c) => !cs.includes(c)).join(" ");
      },
      toggle: (c, force) => {
        const on = force === undefined ? !self.classes().includes(c) : force;
        if (on) self.classList.add(c);
        else self.classList.remove(c);
        return on;
      },
    };
  }
  classes() {
    return String(this.className ?? "").split(/\s+/).filter(Boolean);
  }
  get children() {
    return this.childNodes.filter((n) => n.nodeType === 1);
  }
  get childElementCount() {
    return this.children.length;
  }
  get parentElement() {
    return this.parentNode;
  }
  get firstChild() {
    return this.childNodes[0] ?? null;
  }
  get lastChild() {
    return this.childNodes[this.childNodes.length - 1] ?? null;
  }
  get firstElementChild() {
    return this.children[0] ?? null;
  }
  get lastElementChild() {
    const c = this.children;
    return c[c.length - 1] ?? null;
  }
  sibling(step, elementsOnly) {
    if (!this.parentNode) return null;
    const list = elementsOnly ? this.parentNode.children : this.parentNode.childNodes;
    const at = list.indexOf(this) + step;
    return at >= 0 ? (list[at] ?? null) : null;
  }
  get nextSibling() {
    return this.sibling(1, false);
  }
  get previousSibling() {
    return this.sibling(-1, false);
  }
  get nextElementSibling() {
    return this.sibling(1, true);
  }
  get previousElementSibling() {
    return this.sibling(-1, true);
  }
  get isConnected() {
    return true;
  }
  get textContent() {
    return this.ownText + this.childNodes.map((n) => n.textContent).join("");
  }
  set textContent(value) {
    for (const child of [...this.childNodes]) this.removeChild(child);
    this.ownText = value === null || value === undefined ? "" : String(value);
  }
  get innerText() {
    return this.textContent;
  }
  set innerText(value) {
    this.textContent = value;
  }
  get innerHTML() {
    return this.textContent;
  }
  set innerHTML(value) {
    this.textContent = value;
  }
  static of(node) {
    return node instanceof Node ? node : new Node("#text", "", String(node));
  }
  detach() {
    if (this.parentNode) {
      const list = this.parentNode.childNodes;
      list.splice(list.indexOf(this), 1);
      this.parentNode = null;
    }
  }
  insertAt(index, nodes) {
    const made = nodes.map(Node.of);
    for (const n of made) n.detach();
    const at = Math.min(index, this.childNodes.length);
    this.childNodes.splice(at, 0, ...made);
    for (const n of made) n.parentNode = this;
  }
  append(...nodes) {
    this.insertAt(this.childNodes.length, nodes.flatMap((n) => (n instanceof Fragment ? n.take() : [n])));
  }
  appendChild(node) {
    this.append(node);
    return node;
  }
  prepend(...nodes) {
    this.insertAt(0, nodes.flatMap((n) => (n instanceof Fragment ? n.take() : [n])));
  }
  insertBefore(node, ref) {
    const nodes = node instanceof Fragment ? node.take() : [node];
    if (ref === null || ref === undefined) {
      this.insertAt(this.childNodes.length, nodes);
    } else {
      for (const n of nodes) n.detach?.();
      this.insertAt(this.childNodes.indexOf(ref), nodes);
    }
    return node;
  }
  removeChild(node) {
    node.detach();
    return node;
  }
  replaceChild(node, old) {
    const at = this.childNodes.indexOf(old);
    old.detach();
    this.insertAt(at, node instanceof Fragment ? node.take() : [node]);
    return old;
  }
  replaceChildren(...nodes) {
    const taken = nodes.flatMap((n) => (n instanceof Fragment ? n.take() : [n]));
    for (const child of [...this.childNodes]) child.detach();
    this.insertAt(0, taken);
  }
  replaceWith(...nodes) {
    const parent = this.parentNode;
    if (!parent) return;
    const taken = nodes.flatMap((n) => (n instanceof Fragment ? n.take() : [n]));
    const at = parent.childNodes.indexOf(this);
    this.detach();
    parent.insertAt(at, taken);
  }
  remove() {
    this.detach();
  }
  before(...nodes) {
    const parent = this.parentNode;
    const taken = nodes.flatMap((n) => (n instanceof Fragment ? n.take() : [n]));
    for (const n of taken) Node.of(n).detach();
    parent.insertAt(parent.childNodes.indexOf(this), taken);
  }
  after(...nodes) {
    const parent = this.parentNode;
    const taken = nodes.flatMap((n) => (n instanceof Fragment ? n.take() : [n]));
    for (const n of taken) Node.of(n).detach();
    parent.insertAt(parent.childNodes.indexOf(this) + 1, taken);
  }
  insertAdjacentElement(where, node) {
    if (where === "beforebegin") this.before(node);
    else if (where === "afterend") this.after(node);
    else if (where === "afterbegin") this.prepend(node);
    else this.append(node);
    return node;
  }
  setAttribute(name, value) {
    this.attributes[name] = String(value);
    if (name === "class") this.className = String(value);
    if (name === "disabled") this.disabled = true;
  }
  getAttribute(name) {
    if (name === "class") return this.className;
    return name in this.attributes ? this.attributes[name] : null;
  }
  hasAttribute(name) {
    return name in this.attributes;
  }
  removeAttribute(name) {
    delete this.attributes[name];
    if (name === "disabled") this.disabled = false;
  }
  toggleAttribute(name, force) {
    const on = force === undefined ? !(name in this.attributes) : force;
    if (on) this.setAttribute(name, "");
    else this.removeAttribute(name);
    return on;
  }
  matchesOne(simple) {
    const m = simple.match(/^([a-z0-9]*)((?:\.[\w-]+)*)((?:\[[^\]]+\])*)$/i);
    if (!m) return false;
    const [, tag, cls, attrs] = m;
    if (tag && tag.toLowerCase() !== this.tag) return false;
    for (const c of cls.split(".").filter(Boolean)) if (!this.classes().includes(c)) return false;
    for (const a of attrs.match(/\[[^\]]+\]/g) ?? []) {
      const [name, raw] = a.slice(1, -1).split("=");
      if (!(name in this.attributes)) return false;
      if (raw !== undefined && this.attributes[name] !== raw.replace(/^["']|["']$/g, "")) return false;
    }
    return true;
  }
  matches(selector) {
    return selector.split(",").some((part) => {
      const steps = part.trim().split(/\s+/);
      if (!this.matchesOne(steps[steps.length - 1])) return false;
      let at = this.parentNode;
      for (let i = steps.length - 2; i >= 0; i -= 1) {
        while (at && !at.matchesOne(steps[i])) at = at.parentNode;
        if (!at) return false;
        at = at.parentNode;
      }
      return true;
    });
  }
  closest(selector) {
    let at = this;
    while (at) {
      if (at.nodeType === 1 && at.matches(selector)) return at;
      at = at.parentNode;
    }
    return null;
  }
  descendants() {
    return this.children.flatMap((c) => [c, ...c.descendants()]);
  }
  querySelectorAll(selector) {
    return this.descendants().filter((n) => n.matches(selector));
  }
  querySelector(selector) {
    return this.querySelectorAll(selector)[0] ?? null;
  }
  getElementsByTagName(tag) {
    return this.descendants().filter((n) => n.tag === String(tag).toLowerCase());
  }
  getElementsByClassName(cls) {
    return this.descendants().filter((n) => n.classes().includes(cls));
  }
  addEventListener(type, fn) {
    this.listeners.push({ type, fn });
  }
  removeEventListener(type, fn) {
    this.listeners = this.listeners.filter((l) => !(l.type === type && l.fn === fn));
  }
  dispatchEvent(event) {
    let at = this;
    let stopped = false;
    event.target = event.target ?? this;
    event.stopPropagation = () => {
      stopped = true;
    };
    event.preventDefault = () => {};
    while (at && !stopped) {
      event.currentTarget = at;
      for (const l of [...at.listeners]) if (l.type === event.type) l.fn.call(at, event);
      at = at.parentNode;
    }
    return true;
  }
  click() {
    // A browser does not dispatch a click on a disabled button.
    if (this.tag === "button" && this.disabled) return;
    this.dispatchEvent({ type: "click", target: this, bubbles: true });
  }
}

class Fragment extends Node {
  constructor() {
    super("#fragment");
  }
  take() {
    const taken = [...this.childNodes];
    for (const n of taken) n.detach();
    return taken;
  }
}

const make = (tag, className, text) => new Node(tag, className, text);

function speakButton(text) {
  const button = new Node("button", "speak", "🔊");
  button.spoken = text;
  return button;
}

const deps = { buildCard, make, speakButton };

// ------------------------------------------------------------------ cards

const NOTHING = "В календарі нічого немає.";
const TASKS = { kind: "tasks" };
const WEEK = { kind: "agenda", start: "2026-11-16T09:00:00+01:00", end: "2026-11-23T00:00:00+01:00", title: "На цей тиждень" };
const TODAY = { kind: "agenda", start: "2026-11-20T08:00:00+01:00", end: "2026-11-21T00:00:00+01:00", title: "На сьогодні" };
const TOMORROW = { kind: "agenda", start: "2026-11-20T00:00:00+01:00", end: "2026-11-21T00:00:00+01:00", title: "На завтра" };

const row = (time, text, row_id) => ({ time, text, note: null, row_id });

function weekCard() {
  return {
    title: "На цей тиждень",
    source: WEEK,
    sections: [
      { heading: "П'ятниця, 20 листопада", items: [row("15:00", "Лікар", "ev-doc")] },
      { heading: "Субота, 21 листопада", items: [row("весь день", "Ярмарок", "ev-fair")] },
      { heading: "Неділя, 22 листопада", items: [row("10:30", "Нотаріус", "ev-not")] },
      { heading: "Задачі без часу", items: [row(null, "Купити мило", "t-1"), row(null, "Полити квіти", "t-3")] },
    ],
  };
}

const WEEK_TEXT =
  "На цей тиждень:\nП'ятниця, 20 листопада:\n• 15:00 Лікар\nСубота, 21 листопада:\n• весь день — Ярмарок\n" +
  "Неділя, 22 листопада:\n• 10:30 Нотаріус\nЗадачі без часу:\n• Купити мило\n• Полити квіти";

const tasksCard = (...rows) => ({
  title: "Задачі в списку",
  source: TASKS,
  sections: [{ heading: null, items: rows.map(([text, task_id]) => ({ time: null, text, note: null, task_id })) }],
});

// A conversation: a message, the card and its 🔊, a message; more cards are added after it by `add`.
async function conversation(card, source, spoken) {
  const mod = await load();
  const conv = new Node("div", "conversation");
  const cards = new Map();
  const pressed = [];
  const onPress = (r) => pressed.push(r);
  const add = (c, s, text) => {
    const element = buildCard(c, make);
    const speak = speakButton(text);
    conv.append(element, speak, new Node("p", "theirs", "…"));
    return { element, speak, id: mod.register(cards, element, speak, s, onPress) };
  };
  conv.append(new Node("p", "mine", "що в мене на тиждень?"));
  const first = add(card, source, spoken);
  return { mod, conv, cards, pressed, add, ...first };
}

const rowIds = (root) => root.querySelectorAll("li").map((li) => li.getAttribute("data-row-id"));
const headings = (root) => root.querySelectorAll("h4").map((h) => h.textContent);
const pressButtons = (root) => root.querySelectorAll("button.card-press");

// ------------------------------------------------------------------ Seam 8: no buttons in a day or week card

test("seam8_a_day_or_week_row_carries_its_row_id_in_li_data_row_id_and_has_no_press_button", () => {
  const root = buildCard(weekCard(), make);
  assert.deepEqual(rowIds(root), ["ev-doc", "ev-fair", "ev-not", "t-1", "t-3"]);
  assert.equal(pressButtons(root).length, 0, "a day or week card has a row button");
  assert.equal(root.querySelectorAll("button").length, 0);
});

// ------------------------------------------------------------------ Seam 7: drop and patch on the page

test("seam7_drop_and_patch_change_the_rows_in_place_and_the_speak_button_reads_the_card_as_it_is_now", async () => {
  const { mod, conv, cards, element, id } = await conversation(weekCard(), WEEK, WEEK_TEXT);
  const before = conv.childNodes.length;
  mod.applyRedraw(cards, [{ card_id: id, drop: ["ev-doc", "t-1"], patch: { "t-3": { title: "Полити город" } } }], deps);
  assert.equal(conv.childNodes.length, before, "the conversation got or lost a node");
  assert.equal(conv.childNodes[1], element, "the card is not the same node in its place");
  assert.deepEqual(rowIds(element), ["ev-fair", "ev-not", "t-3"]);
  assert.ok(!element.textContent.includes("Лікар"));
  assert.ok(!element.textContent.includes("Купити мило"));
  assert.ok(element.textContent.includes("Полити город"));
  assert.ok(!element.textContent.includes("Полити квіти"));
  assert.ok(!headings(element).includes("П'ятниця, 20 листопада"), "the day left without rows kept its heading");
  const speak = cards.get(id).speak;
  assert.equal(conv.childNodes[2], speak, "the card's 🔊 is not right under it");
  assert.equal(
    speak.spoken,
    "На цей тиждень:\nСубота, 21 листопада:\n• весь день — Ярмарок\nНеділя, 22 листопада:\n• 10:30 Нотаріус\n" +
      "Задачі без часу:\n• Полити город",
  );
});

test("seam7_the_last_row_of_tasks_without_time_takes_the_section_and_its_heading", async () => {
  const { mod, cards, element, id } = await conversation(weekCard(), WEEK, WEEK_TEXT);
  mod.applyRedraw(cards, [{ card_id: id, drop: ["t-1", "t-3"], patch: {} }], deps);
  assert.deepEqual(headings(element), ["П'ятниця, 20 листопада", "Субота, 21 листопада", "Неділя, 22 листопада"]);
  assert.ok(!element.textContent.includes("Задачі без часу"));
  assert.equal(
    cards.get(id).speak.spoken,
    "На цей тиждень:\nП'ятниця, 20 листопада:\n• 15:00 Лікар\nСубота, 21 листопада:\n• весь день — Ярмарок\n" +
      "Неділя, 22 листопада:\n• 10:30 Нотаріус",
  );
});

test("seam7_an_agenda_card_left_without_event_rows_shows_nothing_row_and_speaks_as_show", async () => {
  const week = await conversation(weekCard(), WEEK, WEEK_TEXT);
  week.mod.applyRedraw(week.cards, [{ card_id: week.id, drop: ["ev-doc", "ev-fair", "ev-not"], patch: {} }], deps);
  assert.ok(week.element.textContent.includes(NOTHING), "no «В календарі нічого немає.» row");
  assert.deepEqual(headings(week.element), ["Задачі без часу"]);
  assert.equal(
    week.cards.get(week.id).speak.spoken,
    "На цей тиждень в календарі нічого немає.\nЗадачі без часу:\n• Купити мило\n• Полити квіти",
  );

  const todayCard = { title: "На сьогодні", source: TODAY, sections: [{ heading: null, items: [row("15:00", "Лікар", "ev-doc")] }] };
  const today = await conversation(todayCard, TODAY, "На сьогодні:\n• 15:00 Лікар");
  today.mod.applyRedraw(today.cards, [{ card_id: today.id, drop: ["ev-doc"], patch: {} }], deps);
  assert.ok(today.element.textContent.includes(NOTHING));
  assert.ok(!today.element.textContent.includes("Лікар"));
  assert.equal(today.cards.get(today.id).speak.spoken, "На сьогодні в календарі нічого немає.");
});

test("seam7_patch_time_changes_the_time_of_the_row_and_sorts_the_day_by_time_an_all_day_row_too", async () => {
  const card = {
    title: "На завтра",
    source: TOMORROW,
    sections: [
      { heading: null, items: [row("весь день", "Ярмарок", "ev-fair"), row("09:00", "Сніданок", "ev-b"), row("12:00", "Обід", "ev-l")] },
    ],
  };
  const { mod, cards, element, id } = await conversation(card, TOMORROW, "На завтра:\n• весь день — Ярмарок\n• 09:00 Сніданок\n• 12:00 Обід");
  mod.applyRedraw(cards, [{ card_id: id, drop: [], patch: { "ev-b": { time: "13:00" } } }], deps);
  assert.deepEqual(rowIds(element), ["ev-fair", "ev-l", "ev-b"]);
  assert.ok(element.textContent.includes("13:00"));
  assert.ok(!element.textContent.includes("09:00"));
  assert.equal(cards.get(id).speak.spoken, "На завтра:\n• весь день — Ярмарок\n• 12:00 Обід\n• 13:00 Сніданок");
  mod.applyRedraw(cards, [{ card_id: id, drop: [], patch: { "ev-fair": { time: "12:30" } } }], deps);
  assert.deepEqual(rowIds(element), ["ev-l", "ev-fair", "ev-b"]);
  assert.equal(cards.get(id).speak.spoken, "На завтра:\n• 12:00 Обід\n• 12:30 Ярмарок\n• 13:00 Сніданок");
});

test("seam7_an_old_card_without_data_row_id_is_not_changed", async () => {
  const old = weekCard();
  for (const section of old.sections) for (const item of section.items) delete item.row_id;
  const { mod, conv, cards, element, id } = await conversation(old, WEEK, WEEK_TEXT);
  const inside = element.descendants();
  const text = element.textContent;
  mod.applyRedraw(cards, [{ card_id: id, drop: ["ev-doc", "t-1"], patch: { "t-3": { title: "Полити город" } } }], deps);
  assert.equal(conv.childNodes[1], element);
  assert.equal(element.textContent, text);
  const now = element.descendants();
  assert.equal(now.length, inside.length);
  now.forEach((node, i) => assert.ok(node === inside[i], `node ${i} of the card changed`));
  assert.equal(cards.get(id).speak.spoken, WEEK_TEXT);
});

// ------------------------------------------------------------------ the new source of a redrawn card

test("a_redrawn_agenda_card_gets_its_new_source_in_the_map", async () => {
  const { mod, cards, id } = await conversation(weekCard(), WEEK, WEEK_TEXT);
  const moved = { ...WEEK, start: "2026-11-20T10:00:00+01:00" };
  mod.applyRedraw(cards, [{ card_id: id, card: { ...weekCard(), source: moved }, text: WEEK_TEXT }], deps);
  assert.deepEqual(cards.get(id).source, moved);
  assert.deepEqual(mod.shownOf(cards), [{ card_id: id, source: moved }]);
});

// ------------------------------------------------------------------ Seam 4: busy and 🔊

async function twoCards() {
  const c = await conversation(tasksCard(["Купити мило", "t-1"], ["Купити бульбу", "t-2"]), TASKS, "Задачі в списку: …");
  const week = c.add(weekCard(), WEEK, WEEK_TEXT);
  const second = c.add(tasksCard(["Полити квіти", "t-7"]), TASKS, "Задачі в списку: Полити квіти");
  return { ...c, week, second, all: () => pressButtons(c.conv) };
}

test("seam4_set_busy_greys_every_row_button_of_every_registered_card_and_frees_them", async () => {
  const { mod, cards, all } = await twoCards();
  assert.equal(all().length, 6);
  assert.ok(all().every((b) => !b.disabled), "a button is grey before any request");
  mod.setBusy(cards, true);
  assert.ok(all().every((b) => b.disabled), "a row button is live while busy");
  mod.setBusy(cards, false);
  assert.ok(all().every((b) => !b.disabled), "a row button stayed grey after the request");
});

test("seam4_busy_is_a_counter_of_requests_in_flight_never_below_zero", async () => {
  const { mod, cards, all } = await twoCards();
  mod.setBusy(cards, true);
  mod.setBusy(cards, true);
  mod.setBusy(cards, false);
  assert.ok(all().every((b) => b.disabled), "request A still in flight, B ended: a button came alive");
  mod.setBusy(cards, false);
  assert.ok(all().every((b) => !b.disabled));
  mod.setBusy(cards, false);
  mod.setBusy(cards, true);
  assert.ok(all().every((b) => b.disabled), "an extra end took the counter below zero");
  mod.setBusy(cards, false);
  assert.ok(all().every((b) => !b.disabled));
});

test("seam4_buttons_of_a_card_redrawn_while_busy_are_grey_and_come_alive_when_it_ends", async () => {
  const { mod, cards, id, element } = await twoCards();
  mod.setBusy(cards, true);
  mod.applyRedraw(cards, [{ card_id: id, card: tasksCard(["Купити бульбу", "t-2"], ["Нова справа", "t-9"]), text: "…" }], deps);
  const fresh = pressButtons(element);
  assert.equal(fresh.length, 4);
  assert.ok(fresh.every((b) => b.disabled), "a new button of a card redrawn while busy is live");
  mod.setBusy(cards, false);
  assert.ok(pressButtons(element).every((b) => !b.disabled));
  mod.applyRedraw(cards, [{ card_id: id, card: tasksCard(["Купити бульбу", "t-2"]), text: "…" }], deps);
  assert.ok(pressButtons(element).every((b) => !b.disabled), "a card redrawn while not busy has grey buttons");
});

test("ac38_while_a_press_is_in_flight_another_rows_button_is_grey_and_does_not_answer_then_it_does", async () => {
  const { mod, cards, element, pressed } = await twoCards();
  mod.setBusy(cards, true);
  const other = pressButtons(element).find((b) => b.getAttribute("data-task-id") === "t-2" && b.getAttribute("data-press") === "complete");
  assert.ok(other, "no «Зроблено» under «Купити бульбу»");
  other.click();
  assert.deepEqual(pressed, [], "a grey button answered");
  mod.setBusy(cards, false);
  other.click();
  assert.deepEqual(pressed, [{ task_id: "t-2", title: "Купити бульбу", press: "complete" }]);
});

test("seam4_stop_reading_calls_the_abort_of_the_reading_registered_and_nothing_after_reading_null", async () => {
  const mod = await load();
  mod.stopReading();
  let aborted = 0;
  mod.reading(() => {
    aborted += 1;
  });
  mod.stopReading();
  assert.equal(aborted, 1, "the 🔊 that reads was not stopped");
  mod.reading(null);
  mod.stopReading();
  assert.equal(aborted, 1, "a finished reading was stopped again");
});

// ------------------------------------------------------------------ voice_state: discard

test("seam4_discard_in_ready_is_silence_with_an_empty_draft_and_sends_nothing", () => {
  let state = initial(null);
  for (const event of [{ type: "mic" }, { type: "send" }, { type: "transcribed", status: 200, body: { text: "так" } }]) {
    state = on(state, event).state;
  }
  const out = on(state, { type: "discard" });
  assert.deepEqual(
    out.actions.filter((a) => a.do === "show_draft"),
    [{ do: "show_draft", text: "" }],
  );
  assert.deepEqual(out.actions.filter((a) => a.do === "send_message"), []);
  const send = on(out.state, { type: "send" });
  assert.deepEqual(send.actions.filter((a) => a.do === "send_message"), [], "the discarded «так» was sent");
  const mic = on(out.state, { type: "mic" });
  assert.equal(mic.actions.filter((a) => a.do === "start_recording").length, 1, "not back in silence");
});

// ------------------------------------------------------------------ I2

test("test_I2_while_any_request_or_voice_phase_is_in_flight_no_row_button_of_any_registered_card_is_live", async () => {
  const { mod, cards, id, element, add, conv, pressed } = await twoCards();
  const live = () => pressButtons(conv).filter((b) => !b.disabled);
  // «так» under a plan (request A), then the microphone (RECORDING), then a press (request B).
  mod.setBusy(cards, true);
  assert.deepEqual(live(), []);
  mod.setBusy(cards, true);
  mod.setBusy(cards, true);
  // A redraw of the tasks card and a card shown during them.
  mod.applyRedraw(cards, [{ card_id: id, card: tasksCard(["Купити бульбу", "t-2"]), text: "…" }], deps);
  const later = add(tasksCard(["Подзвонити сестрі", "t-8"]), TASKS, "…");
  mod.applyRedraw(cards, [{ card_id: later.id, card: tasksCard(["Подзвонити сестрі", "t-8"], ["Аптека", "t-10"]), text: "…" }], deps);
  assert.deepEqual(live(), [], "a button of a redrawn card is live");
  for (const button of pressButtons(element)) button.click();
  assert.deepEqual(pressed, []);
  // B fails, A ends: the voice is still transcribing.
  mod.setBusy(cards, false);
  mod.setBusy(cards, false);
  assert.deepEqual(live(), [], "a button came alive while the voice is busy");
  // The voice ends; a second end of the same kind does not make the next request live.
  mod.setBusy(cards, false);
  assert.equal(live().length, pressButtons(conv).length);
  mod.setBusy(cards, false);
  mod.setBusy(cards, true);
  assert.deepEqual(live(), []);
  mod.setBusy(cards, false);
  assert.equal(live().length, pressButtons(conv).length);
});
