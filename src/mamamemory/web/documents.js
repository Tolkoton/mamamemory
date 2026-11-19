// documents.js — документ справи в розмові (F6 S6 show-document): фото чи «📄 Документ», «Відкрити на весь екран»;
// фото — шар #viewer із «Закрити», PDF і решта — переглядач телефона в новій вкладці. Не завантажилось —
// «Не вдалося відкрити документ…» чи, коли вхід протух, «Щоб показати документ, увійдіть знову.» і «Увійти».

export const OPEN_FAILED = "Не вдалося відкрити документ. Спробуйте ще раз чи спитайте «які в мене файли?».";
export const LOGIN_AGAIN = "Щоб показати документ, увійдіть знову.";
const IMAGES = new Set(["image/png", "image/jpeg", "image/webp"]);

export function fileUrl(doc) {
  return `/api/files/${doc.material_id}`;
}

/** Фото, яке браузер малює сам; HEIC/HEIF і решта — як файл. */
export function isImage(doc) {
  return IMAGES.has(doc.mime);
}

/** Блок `.doc`: фото чи «📄 Документ» і кнопка «Відкрити на весь екран» → `open(doc)`. */
export function buildDocument(make, doc, open, page = globalThis) {
  const block = make("div", "doc");
  if (isImage(doc)) block.append(photo(make, doc, page));
  else block.append(make("p", "doc-file", "📄 Документ"));
  const full = make("button", "doc-open", "Відкрити на весь екран");
  full.addEventListener("click", () => open(doc));
  block.append(full);
  return block;
}

/** Фото — шар на весь екран; інше — нова вкладка, лише коли файл відповідає (HEAD). */
export async function openDocument(doc, page = globalThis) {
  const make = maker(page.document);
  if (isImage(doc)) {
    showViewer(make, doc, page);
    return null;
  }
  const status = await headStatus(doc, page);
  if (status === 200) {
    page.open(fileUrl(doc), "_blank");
    return null;
  }
  const note = failure(make, status, page);
  page.document.body.append(note);
  return note;
}

function photo(make, doc, page) {
  const image = make("img", "doc-photo");
  image.src = fileUrl(doc);
  image.alt = `${doc.title} · ${doc.date}`;
  image.addEventListener("error", async () => {
    const status = await headStatus(doc, page);
    image.replaceWith(failure(make, status, page));
  });
  return image;
}

function showViewer(make, doc, page) {
  const old = page.document.getElementById("viewer");
  const viewer = make("div", "viewer");
  viewer.id = "viewer";
  const close = make("button", "viewer-close", "Закрити");
  close.addEventListener("click", () => viewer.remove());
  const image = photo(make, doc, page);
  image.style.touchAction = "pinch-zoom";
  viewer.append(close, image);
  if (old) old.replaceWith(viewer);
  else page.document.body.append(viewer);
}

/** Код відповіді `HEAD` адреси файла; збій мережі — 0. */
async function headStatus(doc, page) {
  try {
    const response = await page.fetch(fileUrl(doc), { method: "HEAD" });
    return response.ok ? 200 : response.status;
  } catch {
    return 0;
  }
}

function failure(make, status, page) {
  if (status !== 401) return make("p", "doc-failed", OPEN_FAILED);
  const box = make("div", "doc-failed");
  box.append(make("p", "doc-login", LOGIN_AGAIN));
  const signIn = make("button", "doc-sign-in", "Увійти");
  signIn.addEventListener("click", () => page.location.assign("/"));
  box.append(signIn);
  return box;
}

function maker(document) {
  return (tag, className, text) => {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined && text !== null) element.textContent = text;
    return element;
  };
}
