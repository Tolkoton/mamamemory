// mic.js — запис голосу (картка 30): 🎤 слухає, другий 🎤 чи ➤ — кінець запису, запис іде на `POST /api/hear`,
// розпізнане стає в поле й само не надсилається.
// Джерело: docs/architecture.md — 2.12 «Екран» (запис голосу — таблиця станів, у кожного є вихід і текст; 🎤 горить,
// доки не натиснуто 🎤 чи ➤; розпізнане стоїть у полі й само не надсилається; під час запису всі 🔊 сірі), 2.11
// (`POST /api/hear`: сирі байти запису з його `Content-Type` → `{text}`), 2.10, 4.2 крок 1, 4.9 п. 5, «Збій для мами»
// (400 — `error.text` сервера), 9.3 Є-28 (запис сам не гасне), Є-29 (🎤 чи кнопка в картці прибирають лише щойно
// розпізнаний і ще не правлений текст; набране чи правлене лишається, сказане дописується після нього); docs/essence.md
// — E-11, E-12, E-68 (🎤 зупиняє читання), урок 35; docs/journeys/J-1-shcho-v-mene.md S7, S8, S9, S10, S13, S14;
// «…а якщо ні, то лишай на лов» і «30» [власник, 2026-11-27] (понад 30 с — «Не вдалося розпізнати…»). Основа —
// `join`, `onTyped`, `onMic`, `onDiscard`, `onTranscribed` у src/mamamemory/web/voice_state.js гілки
// backup/before-rewrite-2026-12-17.
// Звук ніде не зберігається; без натиску 🎤 нічого не записується.

import { request } from "./app.js";
import { stopSpeaking } from "./speak.js";

/** Дослівно як `LISTENING` у src/mamamemory/base/texts.py (J-1 S7). */
const LISTENING = "Слухаю… Натисни 🎤 чи ➤, коли закінчиш.";
/** Дослівно як `RECOGNIZING` у src/mamamemory/base/texts.py (J-1 S8). */
const RECOGNIZING = "Розпізнаю…";
/** Дослівно як `CHECK_HEARD` у src/mamamemory/base/texts.py (J-1 S14, Є-29). */
const CHECK_HEARD = "Перевір текст, виправ, якщо треба. ➤ — надіслати, 🎤 — дописати голосом.";
/** Дослівно як `NOT_RECOGNIZED` у src/mamamemory/base/texts.py (J-1 S13). */
const NOT_RECOGNIZED = "Не вдалося розпізнати. Натисни 🎤 і скажи ще раз чи напиши.";
/** Дослівно як `MIC_DENIED` у src/mamamemory/base/texts.py (J-1 S10). */
const MIC_DENIED = "Не вдалося ввімкнути мікрофон. Попроси допомогти дозволити мікрофон.";

/** Межа розпізнавання: «30» [власник, 2026-11-27]. */
const HEAR_S = 30;
const WEBM = "audio/webm;codecs=opus";
const OGG = "audio/ogg;codecs=opus";
/** 🎤 червоний, поки слухає (J-1 S7). */
const RED = "#c62828";

// Таблиця станів запису: що видно в стані — текст (`not_heard` — слова сервера), чи 🎤 червоний, чи 🎤 сірий, чи
// 🔊 сірі. `starting` — мікрофон просять у телефона (вихід — `listening` чи `denied`).
const VIEW = {
  idle: { label: "", red: false, micGrey: false, speakGrey: false },
  starting: { label: "", red: false, micGrey: true, speakGrey: true },
  listening: { label: LISTENING, red: true, micGrey: false, speakGrey: true },
  recognizing: { label: RECOGNIZING, red: false, micGrey: true, speakGrey: true },
  ready: { label: CHECK_HEARD, red: false, micGrey: false, speakGrey: false },
  not_heard: { label: "", red: false, micGrey: false, speakGrey: false },
  failed: { label: NOT_RECOGNIZED, red: false, micGrey: false, speakGrey: false },
  denied: { label: MIC_DENIED, red: false, micGrey: false, speakGrey: false },
};

// Крок за станом і подією; чого тут немає — той самий стан без дії. Події: `mic` (🎤), `end` (другий 🎤 чи ➤ під
// час запису), `stream` (мікрофон дали), `denied` (не дали), `broken` (доріжка чи запис зламались), `heard`,
// `refused` (400), `failed` (інший збій чи понад 30 с), `discard` (кнопка в картці), `sent` (➤ надіслав поле).
const STEPS = {
  "idle mic": "starting",
  "ready mic": "starting",
  "not_heard mic": "starting",
  "failed mic": "starting",
  "denied mic": "starting",
  "starting stream": "listening",
  "starting denied": "denied",
  "listening end": "recognizing",
  "listening broken": "failed",
  "recognizing heard": "ready",
  "recognizing refused": "not_heard",
  "recognizing failed": "failed",
  "ready discard": "idle",
  "idle sent": "idle",
  "ready sent": "idle",
  "not_heard sent": "idle",
  "failed sent": "idle",
  "denied sent": "idle",
};

const draft = document.getElementById("draft");
const micButton = document.getElementById("mic");
/** Рядок стану запису над полем. */
const status = document.createElement("p");
status.className = "thinking";
status.hidden = true;
draft.before(status);

let state = "idle";
/** Слова сервера для `not_heard` (`error.text` відповіді 400). */
let refusedText = "";
/** Текст поля до сказаного: розпізнане стає після нього, а прибрати — повернути його (Є-29). */
let before = "";
/** У полі щойно розпізнаний і ще не правлений текст (правка з клавіатури знімає). */
let fresh = false;
let stream = null;
let recorder = null;
let chunks = [];
/** Що сказати app.js про зміну стану (➤ сірий чи ні). */
let changed = () => {};

/** Два шматки тексту через один пробіл; пробіли на стику прибрано (старий `join`). */
function join(a, b) {
  const left = String(a ?? "").trimEnd();
  const right = String(b ?? "").trimStart();
  if (!left) return right;
  if (!right) return left;
  return `${left} ${right}`;
}

/** 🔊 у `root` сірі на час запису (позначка `micHeld` — що ввімкнути потім). */
function greySpeak(root) {
  for (const node of root.querySelectorAll("button.speak")) {
    if (node.disabled) continue;
    node.disabled = true;
    node.dataset.micHeld = "true";
  }
}

/** Поза записом 🔊 знову діють. */
function freeSpeak() {
  for (const node of document.querySelectorAll("button.speak[data-mic-held]")) {
    node.disabled = false;
    delete node.dataset.micHeld;
  }
}

/** Стан на екрані: текст, 🎤, 🔊; ➤ — через app.js. */
function show() {
  const view = VIEW[state];
  status.textContent = state === "not_heard" ? refusedText : view.label;
  status.hidden = status.textContent === "";
  micButton.style.background = view.red ? RED : "";
  micButton.disabled = view.micGrey;
  if (view.speakGrey) greySpeak(document);
  else freeSpeak();
  changed();
}

/** Крок таблиці; `false` — у цьому стані подія нічого не робить. */
function step(event) {
  const next = STEPS[`${state} ${event}`];
  if (!next) return false;
  state = next;
  show();
  return true;
}

/** Мікрофон зупинено, `MediaRecorder` скинуто. */
function release() {
  if (recorder) {
    recorder.ondataavailable = null;
    recorder.onstop = null;
    recorder.onerror = null;
  }
  if (stream) {
    for (const track of stream.getTracks()) {
      track.onended = null;
      track.stop();
    }
  }
  stream = null;
  recorder = null;
}

/** Доріжку мікрофона забрали чи запис зламався під час запису — «Не вдалося розпізнати…». */
function broken() {
  if (state !== "listening") return;
  const active = recorder;
  release();
  chunks = [];
  try {
    if (active && active.state !== "inactive") active.stop();
  } catch {
    // запис уже зупинився
  }
  step("broken");
}

/** Відповідь `POST /api/hear` → подія: `{event, text}`. */
async function outcomeOf(response) {
  if (!response) return { event: "failed" };
  let body = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }
  if (response.status === 400 && body && body.error && typeof body.error.text === "string") {
    return { event: "refused", text: body.error.text };
  }
  if (response.ok && body && typeof body.text === "string" && body.text.trim() !== "") {
    return { event: "heard", text: body.text.trim() };
  }
  return { event: "failed" };
}

/** Запис → `POST /api/hear` (до 30 с); розпізнане — після тексту, що був у полі до запису, а набране під час
 *  «Розпізнаю…» — після розпізнаного (старий `onTranscribed`); саме нічого не надсилається. */
async function recognize(audio) {
  let outcome;
  try {
    const response = await request("/api/hear", {
      method: "POST",
      headers: { "Content-Type": audio.type || WEBM },
      body: audio,
      signal: AbortSignal.timeout(HEAR_S * 1000),
    });
    outcome = await outcomeOf(response);
  } catch {
    outcome = { event: "failed" };
  }
  if (state !== "recognizing") return;
  if (outcome.event === "heard") {
    const now = draft.value;
    draft.value = now.startsWith(before)
      ? join(join(before, outcome.text), now.slice(before.length))
      : join(now, outcome.text);
    fresh = now === before;
  } else if (outcome.event === "refused") {
    refusedText = outcome.text;
  }
  step(outcome.event);
}

/** Другий 🎤 чи ➤ під час запису: кінець запису, не надсилання; мікрофон зупинено, запис іде на розпізнавання. */
function end() {
  const active = recorder;
  const type = active.mimeType || WEBM;
  active.onstop = () => {
    const audio = new Blob(chunks, { type });
    chunks = [];
    release();
    recognize(audio);
  };
  try {
    active.stop();
  } catch {
    broken();
    return;
  }
  step("end");
}

/** 🎤: під час запису — кінець; у «Розпізнаю…» і поки мікрофон просять — нічого; інакше спершу зупиняє читання, з
 *  поля прибирає лише щойно розпізнаний і неправлений текст (Є-29) і слухає. Запис сам не гасне. */
async function onMic() {
  if (state === "listening") {
    end();
    return;
  }
  if (!STEPS[`${state} mic`]) return;
  stopSpeaking();
  if (state === "ready" && fresh) draft.value = before;
  fresh = false;
  before = draft.value;
  step("mic");
  let got = null;
  try {
    got = await navigator.mediaDevices.getUserMedia({ audio: true });
    const mimeType = MediaRecorder.isTypeSupported(WEBM) ? WEBM : OGG;
    recorder = new MediaRecorder(got, { mimeType });
  } catch {
    if (got) for (const track of got.getTracks()) track.stop();
    recorder = null;
    step("denied");
    return;
  }
  stream = got;
  chunks = [];
  recorder.ondataavailable = (event) => {
    if (event.data && event.data.size > 0) chunks.push(event.data);
  };
  recorder.onerror = broken;
  for (const track of stream.getTracks()) track.onended = broken;
  recorder.start();
  step("stream");
}

/** Стан запису для app.js (➤: у `listening` діє завжди, у `starting` і `recognizing` сірий). */
export function micState() {
  return state;
}

/** ➤ з app.js: під час запису — кінець запису (`true`); поки мікрофон просять чи «Розпізнаю…» — нічого (`true`);
 *  інакше `false` — app.js надсилає поле. */
export function micSend() {
  if (state === "listening") {
    end();
    return true;
  }
  return state === "starting" || state === "recognizing";
}

/** Правка поля з клавіатури: під час запису набране стає текстом «до» (старий `onTyped`); розпізнане правлене —
 *  кнопка в картці й 🎤 його вже не прибирають. */
export function micTyped() {
  if (state === "listening" || state === "starting") before = draft.value;
  fresh = false;
}

/** ➤ надіслав поле: розпізнаного в полі вже немає, текст стану знято. */
export function micSent() {
  fresh = false;
  step("sent");
}

/** Кнопка в картці: з поля — лише щойно розпізнаний і неправлений текст; набране чи правлене лишається (Є-29, J-1
 *  S14; старий `onDiscard`). */
export function discardHeard() {
  if (state !== "ready") return;
  if (fresh) draft.value = before;
  fresh = false;
  step("discard");
}

/** Новий вузол відповіді: його 🔊 сірі, якщо зараз запис (2.12, E-68). */
export function holdSpeak(node) {
  if (VIEW[state].speakGrey) greySpeak(node);
}

/** 🎤 слухає; `onChange` — app.js оновлює ➤ після кожного кроку. */
export function startMic(onChange) {
  changed = onChange;
  micButton.addEventListener("click", onMic);
}
