// Test helper of the integration tests that close the feature f6-tools (J-3#AC-2): the page's own documents.js,
// as the app serves it, in a small fake page. Written by the slice tester (mode block) from the feature artifact
// and journey J-3, without the code; the fake DOM follows the one of the show-document contract tests.
//
// node f6_close_page.mjs <folder with documents.js and index.html> <document JSON> <status of a HEAD of its file>
//
// Builds the document's block with `buildDocument(make, doc, open, page)` where `open` is `openDocument(doc, page)`,
// presses «Відкрити на весь екран», then «Закрити» of the viewer, and prints what the page showed, as JSON.
import { readFileSync } from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const [folder, documentJson, headStatus] = process.argv.slice(2);
const INDEX_HTML = readFileSync(path.join(folder, "index.html"), "utf8");
const status = Number(headStatus);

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
      },
    );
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
  get src() {
    return this.attributes.src ?? "";
  }
  set src(value) {
    this.attributes.src = String(value);
  }
  get href() {
    return this.attributes.href ?? "";
  }
  set href(value) {
    this.attributes.href = String(value);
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
  get firstChild() {
    return this.children[0] ?? null;
  }
  get lastChild() {
    return this.children[this.children.length - 1] ?? null;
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
  after(...nodes) {
    if (!this.parentNode) return;
    const parent = this.parentNode;
    let at = parent.children.indexOf(this) + 1;
    for (const raw of nodes) {
      const node = parent._adopt(raw);
      node.parentNode = parent;
      parent.children.splice(at, 0, node);
      at += 1;
    }
  }
  before(...nodes) {
    if (!this.parentNode) return;
    const parent = this.parentNode;
    let at = parent.children.indexOf(this);
    for (const raw of nodes) {
      const node = parent._adopt(raw);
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
  addEventListener(type, handler) {
    (this.listeners[type] ??= []).push(handler);
  }
  removeEventListener(type, handler) {
    this.listeners[type] = (this.listeners[type] ?? []).filter((h) => h !== handler);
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
    return this.dispatch("click");
  }
  focus() {}
  scrollIntoView() {}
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
    this.documentElement = new FakeElement(this, "html");
    this.body = new FakeElement(this, "body");
    this.documentElement.append(this.body);
    if (/id\s*=\s*["']viewer["']/.test(INDEX_HTML)) {
      // The page the app serves ships a #viewer of its own: the fake page has it too, hidden.
      const viewer = new FakeElement(this, "div");
      viewer.id = "viewer";
      viewer.hidden = true;
      this.body.append(viewer);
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
  getElementById(id) {
    return [...this.documentElement.walk()].find((n) => n.tagName !== "#TEXT" && n.id === id) ?? null;
  }
  querySelector(selectors) {
    return this.documentElement.querySelector(selectors);
  }
  querySelectorAll(selectors) {
    return this.documentElement.querySelectorAll(selectors);
  }
}

function visible(element) {
  let node = element;
  while (node) {
    if (node.hidden || node.style.display === "none") return false;
    node = node.parentNode;
  }
  return element.isConnected;
}

function byText(root, text) {
  const same = (n) => n.tagName !== "#TEXT" && n.textContent.trim() === text;
  return [...root.walk()].filter((n) => same(n) && !n.children.some(same));
}

function visibleImages(root) {
  return [...root.walk()].filter((n) => n.tagName === "IMG" && visible(n)).map((n) => n.src);
}

async function settle() {
  for (let i = 0; i < 20; i += 1) await new Promise((resolve) => setImmediate(resolve));
}

const document = new FakeDocument();
const page = {
  document,
  fetches: [],
  opens: [],
  fetch: async (url, options) => {
    page.fetches.push([String(url), options?.method ?? "GET"]);
    return { ok: status >= 200 && status < 300, status };
  },
  open: (...args) => {
    page.opens.push(args.map(String));
    return {};
  },
  location: { assign() {}, replace() {}, href: "https://testserver/" },
};
page.window = page;
for (const name of ["fetch", "open", "location", "document", "window"]) {
  const value = name === "window" ? page : name === "document" ? document : page[name];
  Object.defineProperty(globalThis, name, { value, configurable: true, writable: true });
}

const make = (tag, className, text) => {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined && text !== null) element.textContent = text;
  return element;
};

const module = await import(pathToFileURL(path.join(folder, "documents.js")).href);
const doc = JSON.parse(documentJson);
const opened = [];
const block = module.buildDocument(make, doc, (d) => {
  opened.push(d);
  return module.openDocument(d, page);
}, page);
document.body.append(block);
await settle();

const result = {
  blockText: block.textContent,
  blockImages: visibleImages(block),
  fullScreenButtons: byText(block, "Відкрити на весь екран").length,
};
const fullScreen = byText(block, "Відкрити на весь екран");
if (fullScreen.length) await fullScreen[0].click();
await settle();
const viewer = document.getElementById("viewer");
result.opened = opened.map((d) => d.material_id);
result.viewerShown = Boolean(viewer && visible(viewer));
result.viewerImages = viewer ? visibleImages(viewer) : [];
const close = viewer ? byText(viewer, "Закрити") : [];
result.closeButtons = close.length;
if (close.length) await close[0].click();
await settle();
const after = document.getElementById("viewer");
result.viewerShownAfterClose = Boolean(after && visible(after));
result.blockStillShown = visible(block);
result.newTabs = page.opens;
process.stdout.write(JSON.stringify(result));
