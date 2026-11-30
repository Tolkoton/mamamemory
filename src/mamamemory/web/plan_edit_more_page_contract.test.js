// Contract tests of the slice plan-edit-more on the page (Seam 4, AC-20, AC-25): after the reply to «ні» the
// proposal gets a new live pair «так» «ні» right after its anchor; pressed, it writes with the proposal's
// fingerprint and the status line says «Записую…»; the next phrase goes with `reply_to` of the proposal.
// Written by the slice tester from the sealed contract `.engine/slices/plan-edit-more.md`, without the code:
// app.js runs in a small fake page with a fake server, built below from the folder of this file (index.html
// and the page's modules), so the file runs the same from a copy of web/ (tests/test_e2e_seam.py, Seam 3); the
// fake DOM follows the one of `tests/f6_close_page.mjs`.
import { test } from "node:test";
import assert from "node:assert/strict";

import { readFileSync } from "node:fs";
import { registerHooks } from "node:module";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const WEB = path.dirname(fileURLToPath(import.meta.url));
const WEB_URL = pathToFileURL(WEB + path.sep).href;
const INDEX_HTML = readFileSync(path.join(WEB, "index.html"), "utf8");

let generation = 0;

registerHooks({
  resolve(specifier, context, nextResolve) {
    if (/^\/[\w.-]+\.js$/.test(specifier)) {
      return { url: `${WEB_URL}${specifier.slice(1)}?page=${generation}`, shortCircuit: true, format: "module" };
    }
    const resolved = nextResolve(specifier, context);
    if (resolved.url.startsWith(WEB_URL) && !resolved.url.includes("?page=")) {
      return { ...resolved, url: `${resolved.url}?page=${generation}` };
    }
    return resolved;
  },
});

class FakeElement {
  constructor(document, tag) {
    this.ownerDocument = document;
    this.tagName = String(tag).toUpperCase();
    this.children = [];
    this.parentNode = null;
    this.ownText = "";
    this.attributes = {};
    this.listeners = {};
    this.style = {};
    this.hidden = false;
    this.disabled = false;
    this.value = "";
    const classes = new Set();
    this._classes = classes;
    this.classList = {
      add: (...names) => names.forEach((n) => classes.add(n)),
      remove: (...names) => names.forEach((n) => classes.delete(n)),
      toggle: (n, force) => {
        const on = force === undefined ? !classes.has(n) : force;
        if (on) classes.add(n);
        else classes.delete(n);
        return on;
      },
      contains: (n) => classes.has(n),
    };
    const element = this;
    this.dataset = new Proxy(
      {},
      {
        get: (_, key) => element.attributes[`data-${String(key).replace(/[A-Z]/g, (c) => "-" + c.toLowerCase())}`],
        set: (_, key, value) => {
          element.attributes[`data-${String(key).replace(/[A-Z]/g, (c) => "-" + c.toLowerCase())}`] = String(value);
          return true;
        },
        deleteProperty: (_, key) => {
          delete element.attributes[`data-${String(key).replace(/[A-Z]/g, (c) => "-" + c.toLowerCase())}`];
          return true;
        },
      },
    );
  }
  get nodeType() {
    return this.tagName === "#TEXT" ? 3 : 1;
  }
  get tag() {
    return this.tagName.toLowerCase();
  }
  get className() {
    return [...this._classes].join(" ");
  }
  set className(value) {
    this._classes.clear();
    String(value ?? "")
      .split(/\s+/)
      .filter(Boolean)
      .forEach((n) => this._classes.add(n));
  }
  get id() {
    return this.attributes.id ?? "";
  }
  set id(value) {
    this.attributes.id = String(value);
  }
  get textContent() {
    return this.ownText + this.children.map((c) => c.textContent).join("");
  }
  set textContent(value) {
    this.children.forEach((c) => (c.parentNode = null));
    this.children = [];
    this.ownText = String(value ?? "");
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
    this.textContent = String(value ?? "").replace(/<[^>]*>/g, "");
  }
  get childNodes() {
    return this.children;
  }
  get firstChild() {
    return this.children[0] ?? null;
  }
  get lastChild() {
    return this.children[this.children.length - 1] ?? null;
  }
  get firstElementChild() {
    return this.children.find((c) => c.nodeType === 1) ?? null;
  }
  get lastElementChild() {
    return [...this.children].reverse().find((c) => c.nodeType === 1) ?? null;
  }
  get nextSibling() {
    if (!this.parentNode) return null;
    const siblings = this.parentNode.children;
    return siblings[siblings.indexOf(this) + 1] ?? null;
  }
  get previousSibling() {
    if (!this.parentNode) return null;
    const siblings = this.parentNode.children;
    return siblings[siblings.indexOf(this) - 1] ?? null;
  }
  get nextElementSibling() {
    let node = this.nextSibling;
    while (node && node.nodeType !== 1) node = node.nextSibling;
    return node;
  }
  get previousElementSibling() {
    let node = this.previousSibling;
    while (node && node.nodeType !== 1) node = node.previousSibling;
    return node;
  }
  get parentElement() {
    return this.parentNode;
  }
  get isConnected() {
    let node = this;
    while (node) {
      if (node === this.ownerDocument.documentElement) return true;
      node = node.parentNode;
    }
    return false;
  }
  setAttribute(name, value) {
    if (name === "class") this.className = value;
    else this.attributes[name] = String(value);
  }
  getAttribute(name) {
    if (name === "class") return this.className;
    return this.attributes[name] ?? null;
  }
  hasAttribute(name) {
    return this.getAttribute(name) !== null;
  }
  removeAttribute(name) {
    delete this.attributes[name];
  }
  toggleAttribute(name, force) {
    const on = force === undefined ? !this.hasAttribute(name) : force;
    if (on) this.attributes[name] = "";
    else delete this.attributes[name];
    return on;
  }
  _adopt(node) {
    if (typeof node === "string") {
      const text = new FakeElement(this.ownerDocument, "#text");
      text.ownText = node;
      return text;
    }
    if (node.parentNode) node.parentNode.removeChild(node);
    return node;
  }
  append(...nodes) {
    for (const raw of nodes) {
      const node = this._adopt(raw);
      node.parentNode = this;
      this.children.push(node);
    }
  }
  appendChild(node) {
    this.append(node);
    return node;
  }
  prepend(...nodes) {
    const made = nodes.map((n) => this._adopt(n));
    made.forEach((n) => (n.parentNode = this));
    this.children.unshift(...made);
  }
  insertBefore(node, reference) {
    const made = this._adopt(node);
    const at = reference ? this.children.indexOf(reference) : -1;
    made.parentNode = this;
    if (at < 0) this.children.push(made);
    else this.children.splice(at, 0, made);
    return made;
  }
  insertAdjacentElement(where, node) {
    if (where === "afterend") this.after(node);
    else if (where === "beforebegin") this.before(node);
    else if (where === "afterbegin") this.prepend(node);
    else this.append(node);
    return node;
  }
  after(...nodes) {
    if (!this.parentNode) return;
    const parent = this.parentNode;
    const made = nodes.map((n) => parent._adopt(n));
    let at = parent.children.indexOf(this) + 1;
    for (const node of made) {
      node.parentNode = parent;
      parent.children.splice(at, 0, node);
      at += 1;
    }
  }
  before(...nodes) {
    if (!this.parentNode) return;
    const parent = this.parentNode;
    const made = nodes.map((n) => parent._adopt(n));
    let at = parent.children.indexOf(this);
    for (const node of made) {
      node.parentNode = parent;
      parent.children.splice(at, 0, node);
      at += 1;
    }
  }
  removeChild(node) {
    const at = this.children.indexOf(node);
    if (at >= 0) this.children.splice(at, 1);
    node.parentNode = null;
    return node;
  }
  remove() {
    if (this.parentNode) this.parentNode.removeChild(this);
  }
  replaceWith(...nodes) {
    if (!this.parentNode) return;
    this.before(...nodes);
    this.remove();
  }
  replaceChildren(...nodes) {
    this.textContent = "";
    this.append(...nodes);
  }
  contains(node) {
    for (let n = node; n; n = n.parentNode) if (n === this) return true;
    return false;
  }
  addEventListener(type, handler) {
    (this.listeners[type] ??= []).push(handler);
  }
  removeEventListener(type, handler) {
    this.listeners[type] = (this.listeners[type] ?? []).filter((h) => h !== handler);
  }
  dispatchEvent(event) {
    this.dispatch(event.type);
    return true;
  }
  dispatch(type) {
    const event = { type, target: this, currentTarget: this, preventDefault() {}, stopPropagation() {} };
    const results = [];
    const own = this[`on${type}`];
    if (typeof own === "function") results.push(own.call(this, event));
    for (const handler of this.listeners[type] ?? []) results.push(handler.call(this, event));
    return Promise.all(results.map((r) => Promise.resolve(r)));
  }
  click() {
    if (this.disabled) return Promise.resolve([]);
    return this.dispatch("click");
  }
  submit() {}
  focus() {}
  blur() {}
  select() {}
  scrollIntoView() {}
  scrollTo() {}
  getBoundingClientRect() {
    return { top: 0, left: 0, bottom: 0, right: 0, width: 0, height: 0 };
  }
  *walk() {
    yield this;
    for (const child of this.children) yield* child.walk();
  }
  _matches(compound) {
    const parts = compound.match(/^([a-zA-Z]*)((?:[#.][\w-]+|\[[^\]]+\])*)$/);
    if (!parts) return false;
    if (parts[1] && parts[1].toUpperCase() !== this.tagName) return false;
    for (const piece of parts[2].match(/[#.][\w-]+|\[[^\]]+\]/g) ?? []) {
      if (piece[0] === "#" && this.id !== piece.slice(1)) return false;
      if (piece[0] === "." && !this._classes.has(piece.slice(1))) return false;
      if (piece[0] === "[") {
        const [, name, value] = piece.match(/^\[([\w-]+)(?:=["']?([^"'\]]*)["']?)?\]$/) ?? [];
        const actual = this.getAttribute(name);
        if (actual === null || (value !== undefined && actual !== value)) return false;
      }
    }
    return true;
  }
  _matchesSelector(selector) {
    const steps = selector.trim().split(/\s+/);
    if (!this._matches(steps[steps.length - 1])) return false;
    let node = this.parentNode;
    for (let i = steps.length - 2; i >= 0; i -= 1) {
      while (node && !node._matches(steps[i])) node = node.parentNode;
      if (!node) return false;
      node = node.parentNode;
    }
    return true;
  }
  querySelectorAll(selectors) {
    const found = [];
    for (const node of this.walk()) {
      if (node === this || node.tagName === "#TEXT") continue;
      if (selectors.split(",").some((s) => node._matchesSelector(s))) found.push(node);
    }
    return found;
  }
  querySelector(selectors) {
    return this.querySelectorAll(selectors)[0] ?? null;
  }
  closest(selector) {
    let node = this;
    while (node) {
      if (node.tagName !== "#TEXT" && node._matchesSelector(selector)) return node;
      node = node.parentNode;
    }
    return null;
  }
}

class FakeDocument {
  constructor() {
    this.listeners = {};
    this.visibilityState = "visible";
    this.hidden = false;
    this.documentElement = new FakeElement(this, "html");
    this.body = new FakeElement(this, "body");
    this.documentElement.append(this.body);
    // Every element of index.html that has an id, in the order of the file, under <body>.
    const main = new FakeElement(this, "main");
    for (const m of INDEX_HTML.matchAll(/<(\w+)\b([^>]*)\bid="([^"]+)"([^>]*)>/g)) {
      const [, tag, before, id, after] = m;
      const element = tag === "main" ? main : new FakeElement(this, tag);
      element.id = id;
      const attrs = `${before} ${after}`;
      if (/\bhidden\b/.test(attrs)) element.hidden = true;
      const state = attrs.match(/data-state="([^"]*)"/);
      if (state) element.setAttribute("data-state", state[1]);
      const cls = attrs.match(/class="([^"]*)"/);
      if (cls) element.className = cls[1];
      if (tag === "main") this.body.append(main);
      else if (main.isConnected) main.append(element);
      else this.body.append(element);
    }
  }
  createElement(tag) {
    return new FakeElement(this, tag);
  }
  createTextNode(text) {
    const node = new FakeElement(this, "#text");
    node.ownText = String(text);
    return node;
  }
  createDocumentFragment() {
    return new FakeElement(this, "#fragment");
  }
  getElementById(id) {
    return [...this.documentElement.walk()].find((n) => n.tagName !== "#TEXT" && n.id === id) ?? null;
  }
  querySelector(selectors) {
    return this.documentElement.querySelector(selectors);
  }
  querySelectorAll(selectors) {
    return this.documentElement.querySelectorAll(selectors);
  }
  addEventListener(type, handler) {
    (this.listeners[type] ??= []).push(handler);
  }
  removeEventListener() {}
}

class FakeAudio {
  constructor(src) {
    this.src = src ?? "";
    this.paused = true;
    this.listeners = {};
  }
  addEventListener(type, handler) {
    (this.listeners[type] ??= []).push(handler);
  }
  removeEventListener() {}
  play() {
    this.paused = false;
    return Promise.resolve();
  }
  pause() {
    this.paused = true;
  }
}

/** Lets every pending promise and timer of zero delay run. */
async function settle() {
  for (let i = 0; i < 30; i += 1) await new Promise((resolve) => setImmediate(resolve));
}

/** A promise a test settles itself: `{promise, resolve}`. */
function deferred() {
  let resolve;
  const promise = new Promise((r) => (resolve = r));
  return { promise, resolve };
}

function define(name, value) {
  Object.defineProperty(globalThis, name, { value, configurable: true, writable: true });
}

/** A fresh page with app.js loaded and its first requests answered. */
async function openPage() {
  generation += 1;
  const document = new FakeDocument();
  const page = {
    document,
    requests: [],
    errors: [],
    answer: () => ({}),
  };
  const fetch = async (url, options = {}) => {
    const body = typeof options.body === "string" ? safeJson(options.body) : (options.body ?? null);
    const request = { url: String(url), method: options.method ?? "GET", body };
    page.requests.push(request);
    const answered = await page.answer(request.url, body, request);
    if (answered instanceof Response) return answered;
    return new Response(JSON.stringify(answered ?? {}), {
      status: 200,
      headers: { "content-type": "application/json" },
    });
  };
  const window = {
    listeners: {},
    addEventListener(type, handler) {
      (this.listeners[type] ??= []).push(handler);
    },
    removeEventListener() {},
    location: { href: "https://testserver/", origin: "https://testserver", pathname: "/", assign() {}, replace() {}, reload() {} },
    matchMedia: () => ({ matches: false, addEventListener() {}, removeEventListener() {} }),
    requestAnimationFrame: (f) => setTimeout(f, 0),
  };
  const storage = new Map();
  define("document", document);
  define("window", window);
  define("fetch", fetch);
  define("Audio", FakeAudio);
  define("location", window.location);
  define("localStorage", {
    getItem: (k) => (storage.has(k) ? storage.get(k) : null),
    setItem: (k, v) => storage.set(k, String(v)),
    removeItem: (k) => storage.delete(k),
  });
  define("requestAnimationFrame", window.requestAnimationFrame);
  define("matchMedia", window.matchMedia);
  define("MediaRecorder", class {
    static isTypeSupported() {
      return true;
    }
  });
  if (typeof globalThis.addEventListener !== "function") define("addEventListener", window.addEventListener.bind(window));
  const app = await import(`${WEB_URL}app.js?page=${generation}`);
  await settle();
  page.app = app;
  page.conversation = document.getElementById("conversation");
  page.status = document.getElementById("status");
  return page;
}

function safeJson(text) {
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}

/** The elements of the conversation in document order (no text nodes). */
function nodes(page) {
  return [...page.conversation.walk()].filter((n) => n !== page.conversation && n.tagName !== "#TEXT");
}

/** The buttons of the conversation with this exact label. */
function buttons(page, label) {
  return nodes(page).filter((n) => n.tagName === "BUTTON" && n.textContent.trim() === label);
}

function live(button) {
  return button.isConnected && !button.disabled && !button.classList.contains("stale");
}

/** The last element of the conversation, not a button, whose text is `text` (a message as the page shows it). */
function messageNode(page, text) {
  const found = nodes(page).filter((n) => n.tagName !== "BUTTON" && n.textContent.trim() === text.trim());
  const innermost = found.filter((n) => !found.some((m) => m !== n && n.contains(m)));
  return innermost[innermost.length - 1] ?? null;
}

/**
 * The anchor of a message (contract: «останній вузол повідомлення перед його кнопками (текст чи 🔊)»): its
 * text node, or the 🔊 right after it.
 */
function anchorOf(page, text) {
  const message = messageNode(page, text);
  if (!message) return null;
  const next = message.nextElementSibling;
  return next && next.tagName === "BUTTON" && next.textContent.trim() === "🔊" ? next : message;
}

/** The labels and liveness of the `count` elements right after the anchor of the message `text`. */
function afterAnchor(page, text, count = 2) {
  const anchor = anchorOf(page, text);
  if (!anchor) return null;
  const out = [];
  for (let n = anchor.nextElementSibling; n && out.length < count; n = n.nextElementSibling) {
    out.push({ tag: n.tagName, label: n.textContent.trim(), live: n.tagName === "BUTTON" && live(n) });
  }
  return out;
}

const NOTE = "Питання вже не діє.";

/** What of the old questions is on the screen: stale buttons and the notes «Питання вже не діє.». */
function staleLeft(page) {
  return {
    staleButtons: nodes(page).filter((n) => n.tagName === "BUTTON" && ["так", "ні"].includes(n.textContent.trim()) && !live(n)).map((n) => n.textContent.trim()),
    notes: nodes(page).filter((n) => n.textContent.trim() === NOTE && !n.children.some((c) => c.nodeType === 1)).length,
  };
}

/** Sends a typed phrase as the page does (`send` of app.js) and lets the page draw the answer. */
async function say(page, text) {
  const sent = page.app.send(text);
  await settle();
  return sent;
}

/** Presses a button and lets the page draw the answer. */
async function press(button) {
  const pressed = button.click();
  await settle();
  return pressed;
}

const QUESTION = { kind: "plan", id: "p-1", fingerprint: "f-1" };
const PROPOSAL_TEXT = "Пропоную: четвер, 12 листопада, 11:00–12:00 — Зустріч з Ганною. Записати?";
const PROPOSAL = {
  text: PROPOSAL_TEXT,
  question: QUESTION,
  plan: {
    plan_id: "p-1",
    fingerprint: "f-1",
    title: "Зустріч з Ганною",
    start: "2026-11-12T11:00:00+01:00",
    end: "2026-11-12T12:00:00+01:00",
    items: [
      { task_id: "t1", title: "Зустріч з Ганною", start: "2026-11-12T11:00:00+01:00", end: "2026-11-12T12:00:00+01:00" },
    ],
    untimed: [],
    unplaced: [],
  },
};
const DECLINED_TEXT = "Добре, нічого не записую.";
const DECLINED = { text: DECLINED_TEXT, question: QUESTION, plan: null, state: "ideal" };
const GIVE_UP = { text: "Добре, нічого не записую. Скажіть усе заново.", question: QUESTION, plan: null, state: "ideal" };
const PLAN_SHOWN = { text: "План уже показано — натисніть «так» під ним.", question: QUESTION, plan: null };
const WRITTEN = { text: "Записала в календар: четвер, 12 листопада, 11:00–12:00 — Зустріч з Ганною.", question: null, plan: null };
const PAIR = [
  { tag: "BUTTON", label: "так", live: true },
  { tag: "BUTTON", label: "ні", live: true },
];

/** A page with the proposal shown under the phrase that asked for it; `/api/message` answers by `replies`. */
async function withProposal(replies = {}) {
  const page = await openPage();
  page.answer = (url, body) => {
    if (url.includes("/api/message")) {
      if (body && body.text in replies) return replies[body.text];
      return PROPOSAL;
    }
    if (url.includes("/api/plan/confirm")) return WRITTEN;
    return {};
  };
  await say(page, "в четвер об 11-й зустріч з Ганною");
  assert.deepEqual(afterAnchor(page, PROPOSAL_TEXT), PAIR, "the proposal is shown with «так» «ні»");
  return page;
}

function liveButton(page, label, where) {
  const found = buttons(page, label).find(live);
  assert.ok(found, `${where}: a live «${label}» to press`);
  return found;
}

function onlyPair(page, where) {
  assert.deepEqual(afterAnchor(page, PROPOSAL_TEXT), PAIR, `${where}: a live pair right after the proposal`);
  assert.deepEqual(staleLeft(page), { staleButtons: [], notes: 0 }, `${where}: nothing grey, no note`);
  assert.equal(buttons(page, "так").filter(live).length, 1, `${where}: one live «так»`);
  assert.equal(buttons(page, "ні").filter(live).length, 1, `${where}: one live «ні»`);
}

test("seam4_pressed_no_gives_a_new_live_pair_after_the_proposal_and_its_yes_confirms_with_the_fingerprint", async () => {
  const page = await withProposal({ "ні": DECLINED });
  await press(liveButton(page, "ні", "the proposal"));
  onlyPair(page, "after the pressed «ні»");
  const held = deferred();
  page.answer = (url) => (url.includes("/api/plan/confirm") ? held.promise.then(() => WRITTEN) : {});
  const pressing = press(liveButton(page, "так", "the new pair"));
  await settle();
  const confirm = page.requests.filter((r) => r.url.includes("/api/plan/confirm"));
  assert.equal(confirm.length, 1, "one request to /api/plan/confirm");
  // Only the fields this contract names; `shown` (redraw-all) may ride along in the same body.
  assert.equal(confirm[0].body.plan_id, "p-1", "plan_id of the proposal");
  assert.equal(confirm[0].body.fingerprint, "f-1", "fingerprint of the proposal");
  assert.equal(page.status.textContent, "Записую…", "the status line while it writes");
  held.resolve();
  await pressing;
  await settle();
  assert.ok(
    page.conversation.textContent.includes(WRITTEN.text),
    "the reply of confirm is shown",
  );
});

test("seam4_said_no_removes_the_grey_buttons_and_the_note_and_puts_a_new_pair_in_their_place", async () => {
  const page = await withProposal({ "ні": DECLINED });
  await say(page, "ні");
  onlyPair(page, "after the said «ні»");
});

test("seam4_no_twice_and_no_then_repeat_leave_one_live_pair_and_nothing_grey", async () => {
  const pressedTwice = await withProposal({ "ні": DECLINED });
  await press(liveButton(pressedTwice, "ні", "the proposal"));
  await press(liveButton(pressedTwice, "ні", "after the first pressed «ні»"));
  onlyPair(pressedTwice, "«ні» pressed twice");

  const saidTwice = await withProposal({ "ні": DECLINED });
  await say(saidTwice, "ні");
  await say(saidTwice, "ні");
  onlyPair(saidTwice, "«ні» said twice");

  const thenRepeat = await withProposal({ "ні": DECLINED, "що?": DECLINED });
  await press(liveButton(thenRepeat, "ні", "the proposal"));
  await say(thenRepeat, "що?");
  onlyPair(thenRepeat, "«ні», then «що?»");
});

test("seam4_only_the_reply_to_no_of_the_same_proposal_revives_it_not_another_id_a_plan_or_plan_shown", async () => {
  const same = await withProposal({ "ні": DECLINED });
  await press(liveButton(same, "ні", "the proposal"));
  assert.deepEqual(afterAnchor(same, PROPOSAL_TEXT), PAIR, "the same id: a new pair");

  const other = await withProposal({ "ні": { ...DECLINED, question: { kind: "plan", id: "p-2", fingerprint: "f-1" } } });
  await press(liveButton(other, "ні", "the proposal"));
  assert.equal(buttons(other, "так").filter(live).length, 0, "another id: no live «так»");
  assert.equal(buttons(other, "ні").filter(live).length, 0, "another id: no live «ні»");

  const NEW_TEXT = "Пропоную: четвер, 12 листопада, 15:00–15:30 — Купити хліб. Записати?";
  const fresh = {
    ...PROPOSAL,
    text: NEW_TEXT,
    question: { kind: "plan", id: "p-1", fingerprint: "f-2" },
    plan: { ...PROPOSAL.plan, fingerprint: "f-2" },
    state: "ideal",
  };
  const withPlan = await withProposal({ "ні": fresh });
  await press(liveButton(withPlan, "ні", "the proposal"));
  assert.deepEqual(afterAnchor(withPlan, NEW_TEXT), PAIR, "a reply with a plan has its own pair");
  assert.equal(buttons(withPlan, "так").filter(live).length, 1, "a reply with a plan: only its own «так» is live");

  const shown = await withProposal({ "що там?": PLAN_SHOWN });
  await say(shown, "що там?");
  assert.equal(buttons(shown, "так").filter(live).length, 0, "PLAN_SHOWN: no live «так»");
  assert.equal(buttons(shown, "ні").filter(live).length, 0, "PLAN_SHOWN: no live «ні»");
});

test("seam4_the_third_miss_with_the_proposal_question_and_state_ideal_gives_a_new_pair", async () => {
  const page = await withProposal({ "а оте ж": GIVE_UP });
  await say(page, "а оте ж");
  onlyPair(page, "after the third miss");
  const held = deferred();
  page.answer = (url) => (url.includes("/api/plan/confirm") ? held.promise.then(() => WRITTEN) : {});
  const pressing = press(liveButton(page, "так", "the new pair"));
  await settle();
  assert.equal(page.status.textContent, "Записую…", "the status line says «Записую…», not the reply's words");
  held.resolve();
  await pressing;
});

test("ac20_after_the_reply_to_no_a_typed_phrase_goes_with_reply_to_of_the_proposal", async () => {
  const page = await withProposal({ "ні": DECLINED, "з 11-ї до 14-ї": { text: "Не зрозуміла.", question: null, plan: null } });
  await press(liveButton(page, "ні", "the proposal"));
  await say(page, "з 11-ї до 14-ї");
  const sent = page.requests.filter((r) => r.url.includes("/api/message") && r.body && r.body.text === "з 11-ї до 14-ї");
  assert.equal(sent.length, 1);
  assert.deepEqual(sent[0].body.reply_to, QUESTION);
});

test("ac25_said_yes_under_the_proposal_question_says_writing_not_thinking", async () => {
  const page = await withProposal({ "ні": DECLINED });
  await say(page, "ні");
  const held = deferred();
  page.answer = (url, body) => (url.includes("/api/message") && body.text === "А, так, записуй" ? held.promise.then(() => WRITTEN) : {});
  const saying = say(page, "А, так, записуй");
  await settle();
  const sent = page.requests.filter((r) => r.url.includes("/api/message") && r.body && r.body.text === "А, так, записуй");
  assert.equal(sent.length, 1);
  assert.deepEqual(sent[0].body.reply_to, QUESTION);
  assert.equal(page.status.textContent, "Записую…");
  held.resolve();
  await saying;
});
