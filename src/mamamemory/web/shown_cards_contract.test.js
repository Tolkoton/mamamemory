// Contract tests of the slice row-press on the pure module `web/shown_cards.js` (Seams 5 and 6): `register`,
// `shownOf`, `withShown`, `pressBody`, `pressLabel`, `applyRedraw`, `oneAtATime`.
// Written by the slice tester from the sealed contract `.engine/slices/row-press.md`, without the code.
// The conversation is a small stand-in DOM (below): nodes made by a fake `make(tag, className, text)`, with the
// usual ways to add, move and replace children, `closest` / `querySelector` on simple selectors, `dataset`
// and attributes, and listeners that a click bubbles through. `buildCard` and `speakButton` are fakes too:
// the card is div.card > h3 + ul > li (span.card-text, span.card-note, a button.card-press per press for a
// row with `task_id`); the 🔊 is a node that keeps the text it was made for (`spoken`).
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";

const MODULE = new URL("./shown_cards.js", import.meta.url);
const NOT_UPDATED = "Список зараз не вдалося оновити.";
const TASKS = { kind: "tasks" };

async function load() {
  assert.ok(existsSync(fileURLToPath(MODULE)), "web/shown_cards.js does not exist yet");
  return import(MODULE.href);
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
    return list[list.indexOf(this) + step] ?? null;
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

function fakeMake() {
  const made = [];
  const make = (tag, className, text) => {
    const el = new Node(tag, className, text);
    made.push(el);
    return el;
  };
  return { make, made };
}

function buildCard(card, make) {
  const root = make("div", "card");
  root.append(make("h3", "", card.title));
  for (const section of card.sections) {
    if (section.heading) root.append(make("h4", "card-heading", section.heading));
    const list = make("ul", "");
    for (const item of section.items) {
      const row = make("li", item.task_id ? "card-task" : "");
      row.append(make("span", "card-text", item.text));
      if (item.note) row.append(make("span", "card-note", item.note));
      if (item.task_id) {
        for (const [press, label] of [
          ["complete", "Зроблено"],
          ["delete", "Видалити"],
        ]) {
          const button = make("button", "card-press");
          button.append(make("span", "", label));
          button.setAttribute("data-press", press);
          button.setAttribute("data-task-id", item.task_id);
          button.setAttribute("data-title", item.text);
          row.append(button);
        }
      }
      list.append(row);
    }
    root.append(list);
  }
  return root;
}

function speakButton(text) {
  const button = new Node("button", "speak", "🔊");
  button.spoken = text;
  return button;
}

const tasksCard = (...rows) => ({
  title: "Задачі в списку",
  sections: [{ heading: null, items: rows.map(([text, task_id, note]) => ({ time: null, text, note: note ?? null, task_id })) }],
});

function ownTexts(root) {
  return [root, ...root.descendants()].map((n) => n.ownText).filter(Boolean);
}

function same(now, before, what) {
  assert.equal(now.length, before.length, `${what}: ${now.length} nodes, not ${before.length}`);
  now.forEach((node, i) => assert.ok(node === before[i], `${what}: node ${i} is not the same`));
}

function speaks(root) {
  return root.childNodes.filter((n) => n.spoken !== undefined);
}

// Two tasks cards in a conversation: a message, card 1 and its 🔊, a message, card 2 and its 🔊, a message.
async function conversation() {
  const mod = await load();
  const fake = fakeMake();
  const conv = new Node("div", "conversation");
  const first = buildCard(tasksCard(["Купити мило", "t-1"], ["Лікар", "t-2", "до 24 листопада"]), fake.make);
  const second = buildCard(tasksCard(["Полити квіти", "t-7"]), fake.make);
  const speak1 = speakButton("Задачі в списку: Купити мило, Лікар");
  const speak2 = speakButton("Задачі в списку: Полити квіти");
  conv.append(new Node("p", "mine", "які в мене задачі?"), first, speak1, new Node("p", "mine", "ще раз"), second, speak2, new Node("p", "theirs", "кінець"));
  const cards = new Map();
  const pressed = [];
  const onPress = (row) => pressed.push(row);
  const id1 = mod.register(cards, first, speak1, TASKS, onPress);
  const id2 = mod.register(cards, second, speak2, TASKS, onPress);
  const deps = { buildCard, make: fake.make, speakButton };
  return { mod, conv, first, second, speak1, speak2, cards, id1, id2, pressed, deps, fake };
}

// ------------------------------------------------------------------ register, shownOf, withShown, pressBody

test("register_puts_a_card_with_source_in_the_map_under_a_c_number", async () => {
  const { cards, id1, id2, first, second, speak1, speak2 } = await conversation();
  assert.match(String(id1), /^c\d+$/);
  assert.match(String(id2), /^c\d+$/);
  assert.notEqual(id1, id2);
  assert.equal(cards.size, 2);
  assert.equal(cards.get(id1).element, first);
  assert.equal(cards.get(id1).speak, speak1);
  assert.deepEqual(cards.get(id1).source, TASKS);
  assert.equal(cards.get(id2).element, second);
  assert.equal(cards.get(id2).speak, speak2);
});

test("register_without_source_is_null_out_of_the_map_and_binds_nothing", async () => {
  const mod = await load();
  const fake = fakeMake();
  const element = buildCard({ title: "Справи й файли", sections: [{ heading: null, items: [{ time: null, text: "пані Шмідт", note: null }] }] }, fake.make);
  const cards = new Map();
  for (const source of [null, undefined]) {
    assert.equal(mod.register(cards, element, speakButton("x"), source, () => {}), null);
  }
  assert.equal(cards.size, 0);
  assert.equal(element.listeners.length, 0);
  assert.deepEqual(mod.shownOf(cards), []);
});

test("register_binds_one_click_listener_on_the_card_element_and_none_on_the_buttons", async () => {
  const { first } = await conversation();
  assert.equal(first.listeners.filter((l) => l.type === "click").length, 1);
  for (const button of first.querySelectorAll("button.card-press")) {
    assert.equal(button.listeners.length, 0, "a row button is bound on its own");
  }
});

test("a_click_inside_a_row_button_reaches_on_press_with_the_rows_data", async () => {
  const { first, pressed } = await conversation();
  const doctor = first.querySelectorAll("button.card-press").filter((b) => b.getAttribute("data-task-id") === "t-2");
  const remove = doctor.find((b) => b.getAttribute("data-press") === "delete");
  remove.firstChild.click();
  assert.deepEqual(pressed, [{ task_id: "t-2", title: "Лікар", press: "delete" }]);
  first.querySelector("h3").click();
  assert.equal(pressed.length, 1, "a click outside a row button presses nothing");
});

test("shown_of_lists_every_registered_card_with_its_source", async () => {
  const { mod, cards, id1, id2 } = await conversation();
  assert.deepEqual(mod.shownOf(cards), [
    { card_id: id1, source: TASKS },
    { card_id: id2, source: TASKS },
  ]);
});

test("with_shown_is_a_copy_of_the_body_with_shown", async () => {
  const { mod, cards, id1, id2 } = await conversation();
  const body = { action_id: "p-1:0", answer: "так", conversation: "conv-1" };
  const sent = mod.withShown(body, cards);
  assert.deepEqual(sent, { ...body, shown: [{ card_id: id1, source: TASKS }, { card_id: id2, source: TASKS }] });
  assert.equal(Object.hasOwn(body, "shown"), false, "withShown changed the body it was given");
});

test("press_body_and_press_label", async () => {
  const { mod, cards, id1, id2 } = await conversation();
  const row = { task_id: "t-2", title: "Лікар", press: "complete" };
  assert.deepEqual(mod.pressBody(row, "conv-1", cards), {
    task_id: "t-2",
    title: "Лікар",
    press: "complete",
    conversation: "conv-1",
    shown: [
      { card_id: id1, source: TASKS },
      { card_id: id2, source: TASKS },
    ],
  });
  assert.equal(mod.pressLabel("delete", "Купити мило"), "Видалити «Купити мило»");
  assert.equal(mod.pressLabel("complete", "Лікар"), "Зроблено «Лікар»");
});

// ------------------------------------------------------------------ Seam 5: applyRedraw

test("apply_redraw_changes_the_first_card_in_place_and_its_speak_button_in_place", async () => {
  const { mod, conv, first, second, speak1, speak2, cards, id1, deps } = await conversation();
  const before = [...conv.childNodes];
  const secondChildren = [...second.childNodes];
  const secondText = second.textContent;
  mod.applyRedraw(cards, [{ card_id: id1, card: tasksCard(["Лікар", "t-2", "до 24 листопада"]), text: "Задачі в списку: Лікар" }], deps);
  assert.equal(conv.childNodes.length, before.length, "the conversation got or lost a node");
  assert.equal(conv.childNodes[1], first, "the card's node is not the same, or not in its place");
  assert.equal(conv.childNodes[conv.childNodes.length - 1], before[before.length - 1], "a node was added at the end");
  assert.ok(!first.textContent.includes("Купити мило"), "the redrawn card still shows the task");
  assert.ok(first.textContent.includes("Лікар"));
  const spoken = conv.childNodes[2];
  assert.notEqual(spoken, speak1, "the 🔊 under the card is the old one");
  assert.equal(spoken.spoken, "Задачі в списку: Лікар");
  assert.equal(speaks(conv).length, 2);
  assert.equal(cards.get(id1).speak, spoken, "the map does not hold the new 🔊");
  assert.equal(conv.childNodes[4], second);
  assert.equal(conv.childNodes[5], speak2);
  same(second.childNodes, secondChildren, "the second card");
  assert.equal(second.textContent, secondText);
  for (const i of [0, 3, 6]) assert.equal(conv.childNodes[i], before[i]);
});

test("two_cycles_on_one_card_leave_one_speak_button_in_its_place_and_live_row_buttons", async () => {
  const { mod, conv, first, cards, id1, deps, pressed } = await conversation();
  mod.applyRedraw(cards, [{ card_id: id1, card: tasksCard(["Лікар", "t-2"]), text: "перший" }], deps);
  mod.applyRedraw(cards, [{ card_id: id1, card: tasksCard(["Полити город", "t-8"]), text: "другий" }], deps);
  assert.equal(conv.childNodes[1], first);
  assert.equal(conv.childNodes[2].spoken, "другий");
  assert.equal(speaks(conv).length, 2, "the card has more than one 🔊");
  assert.equal(conv.childNodes.length, 7);
  const button = first.querySelectorAll("button.card-press").find((b) => b.getAttribute("data-press") === "complete");
  assert.ok(button, "the redrawn card has no row button");
  button.firstChild.click();
  assert.deepEqual(pressed, [{ task_id: "t-8", title: "Полити город", press: "complete" }]);
});

test("failed_keeps_the_card_with_one_line_under_the_heading_and_a_good_redraw_takes_it_away", async () => {
  const { mod, conv, first, speak1, cards, id1, deps } = await conversation();
  mod.applyRedraw(cards, [{ card_id: id1, failed: true }], deps);
  mod.applyRedraw(cards, [{ card_id: id1, failed: true }], deps);
  assert.equal(ownTexts(first).filter((t) => t === NOT_UPDATED).length, 1, "not exactly one «not updated» line");
  assert.ok(first.textContent.includes("Купити мило"), "the failed card lost its rows");
  assert.equal(conv.childNodes[1], first);
  assert.equal(conv.childNodes[2], speak1, "the 🔊 changed on a failure");
  assert.equal(conv.childNodes.length, 7);
  mod.applyRedraw(cards, [{ card_id: id1, card: tasksCard(["Лікар", "t-2"]), text: "Лікар" }], deps);
  assert.equal(ownTexts(first).filter((t) => t === NOT_UPDATED).length, 0, "the line stayed after a good redraw");
});

test("an_unknown_card_id_and_an_empty_redraw_change_nothing", async () => {
  const { mod, conv, first, cards, deps } = await conversation();
  const before = [...conv.childNodes];
  const inside = [...first.childNodes];
  for (const redraw of [[{ card_id: "c99", card: tasksCard(["Лікар", "t-2"]), text: "x" }], [], undefined]) {
    mod.applyRedraw(cards, redraw, deps);
  }
  same(conv.childNodes, before, "the conversation");
  same(first.childNodes, inside, "the card");
});

// ------------------------------------------------------------------ oneAtATime

test("one_at_a_time_sends_nothing_while_a_press_waits_and_again_after_it_ends", async () => {
  const mod = await load();
  const guard = mod.oneAtATime();
  let release;
  const waiting = new Promise((resolve) => {
    release = resolve;
  });
  const runs = [];
  const first = guard(() => {
    runs.push(1);
    return waiting;
  });
  assert.ok(first && typeof first.then === "function", "the first press does not run");
  assert.equal(guard(() => runs.push(2)), null, "a second press ran while the first waits");
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.deepEqual(runs, [1]);
  release();
  await first;
  const third = guard(() => {
    runs.push(3);
    return Promise.reject(new Error("offline"));
  });
  assert.ok(third, "a press after the first ended does not run");
  await third.catch(() => {});
  const fourth = guard(() => {
    runs.push(4);
    return Promise.resolve();
  });
  assert.ok(fourth, "a press after a failed one does not run");
  await fourth;
  assert.deepEqual(runs, [1, 3, 4]);
});
