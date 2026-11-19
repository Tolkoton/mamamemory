// Contract tests of the slice show-document, Seam 4: `fileUrl`, `isImage`, `buildDocument`, `openDocument` and
// `OPEN_FAILED` of web/documents.js.
// Written by the slice tester from the sealed contract .engine/slices/show-document.md, without the code.
//
// A small fake DOM stands in for the page: elements made by `make(tag, className, text)` and by
// `document.createElement` are the same kind; `src`, `textContent`, `hidden`, `style`, attributes, `dataset`,
// listeners (`addEventListener` and `on<type>`), `append` / `remove` / `replaceWith` work as in a browser. The fake
// `page` records `fetch` and `open` and `location.assign`; it is passed to `openDocument`, passed to
// `buildDocument` as a fourth argument, and installed as the globals `fetch`, `open`, `location`, `document` and
// `window` — the contract does not say how `buildDocument` reaches the page, so every way reaches the same fake.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// Superseded by .engine/slices/find-document.md (J-3 v2 S7, AC-13): the new text of `OPEN_FAILED`.
const OPEN_FAILED = "Не вдалося відкрити документ. Спробуйте ще раз чи спитайте «які в мене файли?».";
const LOGIN_AGAIN = "Щоб показати документ, увійдіть знову.";
const INDEX_HTML = readFileSync(new URL("./index.html", import.meta.url), "utf8");

async function load() {
  let module;
  try {
    module = await import("./documents.js");
  } catch (error) {
    assert.fail(`web/documents.js is not there yet (${error && error.code})`);
  }
  return module;
}

// ------------------------------------------------------------------ the fake DOM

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
      // The page ships a #viewer of its own: the fake page has it too, hidden as a shipped layer would be.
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

const GLOBALS = ["fetch", "open", "location", "document", "window"];

// The fake page. `answer` is what `fetch` resolves to ({ok, status}), or an Error to reject with.
function fakePage(answer = { ok: true, status: 200 }) {
  const document = new FakeDocument();
  const page = {
    document,
    fetches: [],
    opens: [],
    assigns: [],
    fetch: async (url, options) => {
      page.fetches.push([url, options]);
      if (answer instanceof Error) throw answer;
      return answer;
    },
    open: (...args) => {
      page.opens.push(args);
      return {};
    },
    location: {
      assign: (url) => page.assigns.push(url),
      replace: (url) => page.assigns.push(url),
      href: "https://testserver/",
    },
  };
  page.window = page;
  return page;
}

function make(page) {
  return (tag, className, text) => {
    const element = page.document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined && text !== null) element.textContent = text;
    return element;
  };
}

async function withPage(page, run) {
  const saved = GLOBALS.map((name) => Object.getOwnPropertyDescriptor(globalThis, name));
  for (const name of GLOBALS) {
    const value = name === "window" ? page : name === "document" ? page.document : page[name];
    Object.defineProperty(globalThis, name, { value, configurable: true, writable: true });
  }
  try {
    return await run();
  } finally {
    GLOBALS.forEach((name, i) => {
      if (saved[i]) Object.defineProperty(globalThis, name, saved[i]);
      else delete globalThis[name];
    });
  }
}

async function settle() {
  for (let i = 0; i < 20; i += 1) await new Promise((resolve) => setImmediate(resolve));
}

function textOf(value) {
  if (value === undefined || value === null) return "";
  if (typeof value === "string") return value;
  if (value instanceof FakeElement) return value.textContent;
  return "";
}

// The innermost elements whose text is `text` (a wrapper with the same text is not counted again).
function byText(root, text) {
  const same = (n) => n.tagName !== "#TEXT" && n.textContent.trim() === text;
  return [...root.walk()].filter((n) => same(n) && !n.children.some(same));
}

function visibleImages(root) {
  return [...root.walk()].filter((n) => n.tagName === "IMG" && visible(n));
}

const PHOTO = { material_id: "p-1", kind: "photo", mime: "image/jpeg", title: "пані Шмідт", date: "11 листопада" };
const PDF = { material_id: "f-1", kind: "file", mime: "application/pdf", title: "пані Шмідт", date: "11 листопада" };

// A block of `doc` built through `make`, put into the page's body.
async function built(module, page, doc, open = () => {}) {
  const block = module.buildDocument(make(page), doc, open, page);
  assert.ok(block instanceof FakeElement, "buildDocument returns the element it built");
  page.document.body.append(block);
  return block;
}

// ------------------------------------------------------------------ fileUrl, isImage, OPEN_FAILED

test("file_url_is_api_files_and_the_material_id", async () => {
  const { fileUrl } = await load();
  assert.equal(fileUrl(PHOTO), "/api/files/p-1");
  assert.equal(fileUrl({ ...PDF, material_id: "A-_z09" }), "/api/files/A-_z09");
});

test("is_image_only_for_png_jpeg_and_webp", async () => {
  const { isImage } = await load();
  for (const mime of ["image/png", "image/jpeg", "image/webp"]) {
    assert.equal(Boolean(isImage({ ...PHOTO, mime })), true, mime);
  }
  for (const mime of ["image/heic", "image/heif", "application/pdf", "text/plain", "image/gif", ""]) {
    assert.equal(Boolean(isImage({ ...PHOTO, mime })), false, mime);
  }
});

test("open_failed_is_the_servers_text", async () => {
  const module = await load();
  assert.equal(module.OPEN_FAILED, OPEN_FAILED);
});

// ------------------------------------------------------------------ buildDocument

test("build_document_photo_is_a_doc_block_with_the_image_and_a_full_screen_button", async () => {
  const module = await load();
  const page = fakePage();
  await withPage(page, async () => {
    const opened = [];
    const block = await built(module, page, PHOTO, (d) => opened.push(d));
    assert.ok(block._classes.has("doc"), `the block has class ${block.className}, not doc`);
    const images = visibleImages(block);
    assert.equal(images.length, 1);
    assert.equal(images[0].src, "/api/files/p-1");
    const buttons = byText(block, "Відкрити на весь екран");
    assert.equal(buttons.length, 1);
    await buttons[0].click();
    assert.deepEqual(opened, [PHOTO]);
  });
});

test("build_document_pdf_is_a_document_line_without_an_image", async () => {
  const module = await load();
  const page = fakePage();
  await withPage(page, async () => {
    const opened = [];
    const block = await built(module, page, PDF, (d) => opened.push(d));
    assert.ok(block._classes.has("doc"), `the block has class ${block.className}, not doc`);
    assert.equal(visibleImages(block).length, 0);
    assert.equal(byText(block, "📄 Документ").length >= 1, true, block.textContent);
    await byText(block, "Відкрити на весь екран")[0].click();
    assert.deepEqual(opened, [PDF]);
    const heic = await built(module, page, { ...PHOTO, mime: "image/heic" });
    assert.equal(visibleImages(heic).length, 0);
    assert.ok(heic.textContent.includes("📄 Документ"));
  });
});

test("build_document_photo_error_and_head_401_is_login_again_and_sign_in", async () => {
  const module = await load();
  const page = fakePage({ ok: false, status: 401 });
  await withPage(page, async () => {
    const block = await built(module, page, PHOTO);
    await visibleImages(block)[0].dispatch("error");
    await settle();
    assert.deepEqual(
      page.fetches.map(([url, options]) => [url, options && options.method]),
      [["/api/files/p-1", "HEAD"]],
    );
    assert.equal(visibleImages(block).length, 0, "the photo is still shown");
    assert.ok(block.textContent.includes(LOGIN_AGAIN), block.textContent);
    const signIn = byText(block, "Увійти");
    assert.equal(signIn.length, 1);
    await signIn[0].click();
    assert.deepEqual(page.assigns, ["/"]);
  });
});

test("build_document_photo_error_and_another_answer_is_exactly_open_failed", async () => {
  const module = await load();
  for (const answer of [{ ok: false, status: 500 }, { ok: false, status: 404 }, new Error("offline")]) {
    const page = fakePage(answer);
    await withPage(page, async () => {
      const block = await built(module, page, PHOTO);
      await visibleImages(block)[0].dispatch("error");
      await settle();
      assert.equal(page.fetches.length, 1);
      assert.equal(visibleImages(block).length, 0, "the photo is still shown");
      assert.equal(byText(block, OPEN_FAILED).length >= 1, true, block.textContent);
      assert.equal(block.textContent.includes(LOGIN_AGAIN), false);
    });
  }
});

// ------------------------------------------------------------------ openDocument

test("open_document_photo_is_a_viewer_layer_that_close_removes", async () => {
  const module = await load();
  const page = fakePage();
  await withPage(page, async () => {
    await built(module, page, PHOTO);
    await module.openDocument(PHOTO, page);
    await settle();
    const viewer = page.document.getElementById("viewer");
    assert.ok(viewer && visible(viewer), "no visible #viewer");
    const images = visibleImages(viewer);
    assert.equal(images.length, 1);
    assert.equal(images[0].src, "/api/files/p-1");
    const inline = `${images[0].style.touchAction ?? ""} ${images[0].getAttribute("style") ?? ""} ${
      images[0].style.cssText ?? ""
    }`;
    assert.ok(
      inline.includes("pinch-zoom") || /touch-action\s*:\s*pinch-zoom/.test(INDEX_HTML),
      "the viewer's photo has no touch-action: pinch-zoom",
    );
    assert.deepEqual(page.opens, []);
    const close = byText(viewer, "Закрити");
    assert.equal(close.length, 1);
    await close[0].click();
    await settle();
    const after = page.document.getElementById("viewer");
    assert.ok(!after || !visible(after), "the viewer is still shown after «Закрити»");
  });
});

test("open_document_viewer_photo_error_is_open_failed_or_login_again", async () => {
  const module = await load();
  for (const [answer, expected] of [
    [{ ok: false, status: 500 }, OPEN_FAILED],
    [{ ok: false, status: 401 }, LOGIN_AGAIN],
  ]) {
    const page = fakePage(answer);
    await withPage(page, async () => {
      await built(module, page, PHOTO);
      await module.openDocument(PHOTO, page);
      await settle();
      const viewer = page.document.getElementById("viewer");
      assert.ok(viewer && visible(viewer), "no visible #viewer");
      await visibleImages(viewer)[0].dispatch("error");
      await settle();
      assert.deepEqual(
        page.fetches.map(([url, options]) => [url, options && options.method]),
        [["/api/files/p-1", "HEAD"]],
      );
      assert.ok(page.document.body.textContent.includes(expected), page.document.body.textContent);
    });
  }
});

test("open_document_pdf_with_head_ok_opens_a_new_tab", async () => {
  const module = await load();
  const page = fakePage({ ok: true, status: 200 });
  await withPage(page, async () => {
    await built(module, page, PDF);
    await module.openDocument(PDF, page);
    await settle();
    assert.deepEqual(
      page.fetches.map(([url, options]) => [url, options && options.method]),
      [["/api/files/f-1", "HEAD"]],
    );
    assert.deepEqual(page.opens, [["/api/files/f-1", "_blank"]]);
    assert.equal(page.document.body.textContent.includes(OPEN_FAILED), false);
  });
});

test("open_document_pdf_with_head_not_ok_or_failing_opens_nothing_and_says_open_failed", async () => {
  const module = await load();
  for (const answer of [{ ok: false, status: 500 }, { ok: false, status: 404 }, new Error("offline")]) {
    const page = fakePage(answer);
    await withPage(page, async () => {
      await built(module, page, PDF);
      const returned = await module.openDocument(PDF, page);
      await settle();
      assert.equal(page.fetches.length, 1);
      assert.deepEqual(page.opens, []);
      const shown = page.document.body.textContent + textOf(returned);
      assert.ok(shown.includes(OPEN_FAILED), shown);
      assert.equal(shown.includes(LOGIN_AGAIN), false);
    });
  }
});

test("open_document_pdf_with_head_401_opens_nothing_and_says_login_again_with_sign_in", async () => {
  const module = await load();
  const page = fakePage({ ok: false, status: 401 });
  await withPage(page, async () => {
    await built(module, page, PDF);
    const returned = await module.openDocument(PDF, page);
    await settle();
    assert.deepEqual(page.opens, []);
    const shown = page.document.body.textContent + textOf(returned);
    assert.ok(shown.includes(LOGIN_AGAIN), shown);
    const roots = [page.document.body, returned].filter((r) => r instanceof FakeElement);
    const signIn = roots.flatMap((r) => byText(r, "Увійти"));
    assert.ok(signIn.length >= 1, "no «Увійти»");
    await signIn[0].click();
    assert.deepEqual(page.assigns, ["/"]);
  });
});
