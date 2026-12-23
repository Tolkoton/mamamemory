// speak.js — 🔊 читає `speech` елемента вголос частинами, та сама кнопка (⏹) зупиняє (картка 29).
// Джерело: docs/architecture.md — «Спільні домовленості» («Хід і відповідь»: `speech` — що читати вголос; «Збій для
// мами»), 2.11 (`POST /api/speak {text, part}` → `audio/ogg` з `X-Parts`), 2.12 «Екран» («🔊 читає все частинами, та
// сама кнопка зупиняє»), 4.7 крок 4 (наступна частина вантажиться, поки грає поточна; лише на натиск), 4.9 п. 5;
// docs/essence.md — E-68, урок 37 (телефон без OGG Opus «грає» мовчки — перевірка `canPlayType`; без `X-Parts` —
// збій, а не тиша); docs/journeys/J-1-shcho-v-mene.md крок 7, S3; «відповідати голосом по запиту, а не кожен раз»
// [власник, 2026-10-23]; «Суть має бути вся, скільки б знаків вона не мала» [власник, 2026-11-12]. Основа — `partsCount`,
// `fetchPart`, `playAll` у src/mamamemory/web/speak.js гілки backup/before-rewrite-2026-12-17.
// Без натиску нічого не звучить; звук ніде не зберігається.

import { request, showNotice } from "./app.js";

/** Дослівно як `SPEAK_FAILED` у src/mamamemory/base/texts.py (E-68; 4.9 п. 5). */
const SPEAK_FAILED = "Не вдалося озвучити.";
/** Знак кнопки: читати (E-68). */
const SPEAK = "🔊";
/** Знак кнопки під час читання: зупинити (E-68). */
const STOP = "⏹";
const OPUS = "audio/ogg; codecs=opus";

/** Чинне читання: `{button, controller, audio}` або `null`. */
let current = null;

/** `X-Parts` — лише десяткові цифри й ≥ 1; інакше `NaN`. */
function partsCount(header) {
  return /^[0-9]+$/.test(header ?? "") && Number(header) >= 1 ? Number(header) : NaN;
}

/** Звук частини `part` і кількість частин; мережа, сервер чи інша відповідь — `null`. */
async function fetchPart(text, part, signal) {
  const response = await request("/api/speak", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, part }),
    signal,
  });
  if (!response || !response.ok) return null;
  try {
    return { audio: await response.blob(), count: partsCount(response.headers.get("X-Parts")) };
  } catch {
    return null;
  }
}

/** Грає звук до кінця; збій програвання — виняток; зупинка (`signal`) — кінець без винятку. */
function play(reading, blob, signal) {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(blob);
    const audio = reading.audio;
    const done = (failed) => {
      audio.onended = null;
      audio.onerror = null;
      signal.removeEventListener("abort", stopped);
      URL.revokeObjectURL(url);
      if (failed) reject(new Error("play"));
      else resolve();
    };
    const stopped = () => {
      audio.pause();
      done(false);
    };
    audio.onended = () => done(false);
    audio.onerror = () => done(true);
    signal.addEventListener("abort", stopped);
    audio.src = url;
    audio.play().catch(() => {
      if (!signal.aborted) done(true);
    });
  });
}

/** Читає `text` частинами: перша — `part` 0, кількість — з `X-Parts`; наступна вантажиться, поки грає поточна.
 *  Повертає `true`, коли не вдалося (і читання не зупинили). */
async function readAll(reading, text) {
  const signal = reading.controller.signal;
  let fetched = await fetchPart(text, 0, signal);
  if (signal.aborted) return false;
  if (!fetched || Number.isNaN(fetched.count)) return true;
  const count = fetched.count;
  for (let part = 0; part < count; part += 1) {
    const next = part + 1 < count ? fetchPart(text, part + 1, signal) : null;
    try {
      await play(reading, fetched.audio, signal);
    } catch {
      return !signal.aborted;
    }
    if (signal.aborted || next === null) return false;
    fetched = await next;
    if (signal.aborted) return false;
    if (!fetched) return true;
  }
  return false;
}

/** Зупиняє чинне читання (⏹, новий 🔊, 🎤): звук стихає, запити скасовано, кнопка знову 🔊. */
export function stopSpeaking() {
  if (!current) return;
  const reading = current;
  current = null;
  reading.controller.abort();
  reading.audio.pause();
  reading.button.textContent = SPEAK;
}

/** Натиск 🔊: спершу зупиняє попереднє читання; телефон не грає OGG Opus — «Не вдалося озвучити.». */
async function start(button, text) {
  stopSpeaking();
  const audio = new Audio();
  if (audio.canPlayType(OPUS) === "") {
    showNotice(SPEAK_FAILED);
    return;
  }
  const reading = { button, controller: new AbortController(), audio };
  current = reading;
  button.textContent = STOP;
  const failed = await readAll(reading, text);
  if (current === reading) stopSpeaking();
  if (failed) showNotice(SPEAK_FAILED);
}

/** Кнопка 🔊 для непорожнього `speech`; порожній — `null`. Під час читання кнопка ⏹, її натиск зупиняє. */
export function speakButton(speech) {
  if (typeof speech !== "string" || speech.trim() === "") return null;
  const node = document.createElement("button");
  node.type = "button";
  node.className = "speak";
  node.textContent = SPEAK;
  node.addEventListener("click", () => {
    if (current && current.button === node) stopSpeaking();
    else start(node, speech);
  });
  return node;
}
