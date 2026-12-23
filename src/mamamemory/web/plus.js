// plus.js — одна ＋ → камера чи файл, «Фото не дійшло…», документ у розмові й на весь екран (картка 22).
// Джерело: docs/architecture.md — «Спільні домовленості» («Хід і відповідь»: елемент `document` з `file` і `mime`, які
// складає folders/listing.py), 2.8 (типи файлів — `TYPES` у folders/intake.py), 2.11 (`POST /api/file`: тіло — сам
// файл, `Content-Type` — MIME, `talk` і `turn` — параметри адреси; `GET /api/files/{id}`), 2.12 «Екран» (одна ＋ →
// камера чи файл; документ у розмові й на весь екран; химери Android: позначка в `sessionStorage` перед вибором і один
// раз «Фото не дійшло…», позначка знімається, коли вибір закрито без файла, а сторінка лишилась жива, — урок 39;
// HEIC і PDF — у вкладці, урок 41; шар додає запис історії, тож «назад» закриває його, а не застосунок, — урок 33;
// лише textContent), 3.1 (id матеріалу), 4.5 кроки 1–2, 4.7 крок 2, 9.3 Є-33 («Вони мають той самий функціонал. Так
// не треба.» [власник, 2026-11-12] — окремої кнопки камери немає, камеру чи файли пропонує сам Android); docs/essence.md
// — E-49, E-54, E-57, E-60; docs/journeys/J-3-pokazaty-dokument.md S3, S4, S12. Основа — `markPicking`,
// `clearPicking`, `lostOnLoad` у src/mamamemory/web/picker.js і `buildDocument`, `openDocument`, `showViewer` у
// src/mamamemory/web/documents.js гілки backup/before-rewrite-2026-12-17. Питання про папку для внесеного малює
// items.js з кнопками сервера; своїх кнопок тут лише «Відкрити на весь екран» і «Закрити» шару — без дії на сервері.
// Картка 32: вибір файла — `pickFile`, одна функція для ＋ і кнопки «Файл» меню (2.12; J-6 4b, AC-7).

import { sendFile, showNotice } from "./app.js";

/** Дослівно як `SENDING` у src/mamamemory/base/texts.py (E-49; 4.5 крок 2). */
const SENDING = "Надсилаю…";
/** Дослівно як `PHOTO_LOST` у src/mamamemory/base/texts.py (E-54; J-3 10c). */
const PHOTO_LOST = "Фото не дійшло: поки була відкрита камера, телефон перезапустив застосунок. Натисни ＋ і спробуй ще раз.";
/** Дослівно як `OPEN_FULL` у src/mamamemory/base/texts.py (E-57, E-60; J-3 S3). */
const OPEN_FULL = "Відкрити на весь екран";
/** Дослівно як `CLOSE` у src/mamamemory/base/texts.py (E-60; J-3 S4). */
const CLOSE = "Закрити";
/** Дослівно як `OPEN_FAILED` у src/mamamemory/base/texts.py (E-60; J-3 S7, 3a). */
const OPEN_FAILED = "Не вдалося відкрити документ. Спробуй ще раз чи спитай «які в мене файли?».";

/** Знак перед ім'ям файла в її репліці (E-49: праворуч «📎 ім'я файла»). */
const CLIP = "📎 ";
/** Ті самі типи, що приймає folders/intake.py (`TYPES`). */
const ACCEPT = "image/png,image/jpeg,image/webp,image/heic,application/pdf,text/plain";
/** Фото, які браузер малює сам; HEIC, PDF і текст — лише підпис, а на весь екран — у новій вкладці (урок 41). */
const IMAGES = new Set(["image/png", "image/jpeg", "image/webp"]);
/** Ключ `sessionStorage`: вибір файла відкрито (2.12, урок 39). */
const PICKING_KEY = "mm_picking";
/** Сторінка знову видима, а файла (`change`) за стільки немає — вибір закрито без файла. */
const NO_FILE_MS = 1000;

function markPicking() {
  try {
    sessionStorage.setItem(PICKING_KEY, String(Date.now()));
  } catch {
    // сховища немає — нічого не запам'ятати
  }
}

function clearPicking() {
  try {
    sessionStorage.removeItem(PICKING_KEY);
  } catch {
    // сховища немає
  }
}

/** Сторінка завантажилась з позначкою — телефон перезапустив застосунок, поки був відкритий вибір; позначку знято. */
function lostOnLoad() {
  let found = null;
  try {
    found = sessionStorage.getItem(PICKING_KEY);
  } catch {
    return false;
  }
  clearPicking();
  return found !== null;
}

/** Вибір відкрито з цієї сторінки й файла ще немає. */
let picking = false;
/** Прихований `input type="file"`; ставить `startPlus`. */
let input = null;

/** Вибір фото чи файла — однаково для ＋ і для «Файл» у меню (картка 32; J-6 4b, AC-7): позначка, тоді вибір. */
export function pickFile() {
  if (!input) return;
  markPicking();
  picking = true;
  input.value = "";
  input.click();
}

/** Обраний файл: праворуч «📎 ім'я», під ним «Надсилаю…»; id ходу — новий id матеріалу; позначку знято, щойно
 *  запит скінчився (відповідь, збій чи «немає інтернету» — сторінка жива, фото не загубилось). */
async function send(file) {
  try {
    await sendFile(file, crypto.randomUUID(), CLIP + file.name, SENDING);
  } finally {
    clearPicking();
  }
}

/** ＋, прихований `input type="file"` і позначка; «Фото не дійшло…» один раз, якщо сторінка завантажилась з нею. */
export function startPlus() {
  const add = document.getElementById("add");
  input = document.createElement("input");
  input.type = "file";
  input.accept = ACCEPT;
  input.hidden = true;
  document.body.append(input);
  add.addEventListener("click", () => {
    if (add.disabled) return;
    pickFile();
  });
  input.addEventListener("change", () => {
    picking = false;
    const file = input.files && input.files[0];
    input.value = "";
    if (!file) {
      clearPicking();
      return;
    }
    send(file);
  });
  // події `cancel` вибір файла не дає (урок 39): сторінка знову видима, а файла за 1 с немає — вибір закрито
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState !== "visible" || !picking) return;
    setTimeout(() => {
      if (!picking) return;
      picking = false;
      clearPicking();
    }, NO_FILE_MS);
  });
  window.addEventListener("popstate", closeViewer);
  if (lostOnLoad()) showNotice(PHOTO_LOST);
}

function paragraph(text, className) {
  const node = document.createElement("p");
  node.className = className;
  node.textContent = text;
  return node;
}

/** Фото документа; не завантажилось — на його місці «Не вдалося відкрити документ…». */
function photo(item, className) {
  const image = document.createElement("img");
  image.className = className;
  image.src = item.file;
  image.alt = item.text;
  image.addEventListener("error", () => image.replaceWith(paragraph(OPEN_FAILED, "doc-failed")));
  return image;
}

/** Документ у розмові (items.js для `document`): фото png, jpeg, webp — картинкою, HEIC, PDF і текст — лише
 *  підписом; під ними «Відкрити на весь екран». Вузли — у порядку показу. */
export function documentNodes(item) {
  const nodes = [];
  if (IMAGES.has(item.mime)) nodes.push(photo(item, "doc-photo"));
  nodes.push(paragraph(item.text, "item-text"));
  const buttons = document.createElement("div");
  buttons.className = "actions";
  const full = document.createElement("button");
  full.type = "button";
  full.className = "action";
  full.textContent = OPEN_FULL;
  full.addEventListener("click", () => openDocument(item));
  buttons.append(full);
  nodes.push(buttons);
  return nodes;
}

/** Фото — шар на весь екран; HEIC, PDF, текст — та сама адреса в новій вкладці (урок 41). */
function openDocument(item) {
  if (IMAGES.has(item.mime)) showViewer(item);
  else window.open(item.file, "_blank");
}

/** Шар на чорному тлі з «Закрити» і фото, яке збільшується пальцями; шар — запис історії, тож «назад» його закриває. */
function showViewer(item) {
  const viewer = document.createElement("div");
  viewer.id = "viewer";
  const close = document.createElement("button");
  close.type = "button";
  close.className = "viewer-close";
  close.textContent = CLOSE;
  close.addEventListener("click", () => history.back());
  viewer.append(close, photo(item, "viewer-photo"));
  const old = document.getElementById("viewer");
  if (old) {
    old.replaceWith(viewer);
    return;
  }
  document.body.append(viewer);
  history.pushState({ viewer: true }, "");
}

/** «Назад» чи «Закрити»: шар прибрано. */
function closeViewer() {
  const viewer = document.getElementById("viewer");
  if (viewer) viewer.remove();
}
