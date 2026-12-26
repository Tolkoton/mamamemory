// app.js — порожній екран (картка 10): розмова на одне відкриття, хід `open`, «Що я вмію» на місці, вікно «Вийти».
// Джерело: docs/architecture.md — «Спільні домовленості» («Хід і відповідь»), 2.11 (запити), 2.12 «Екран» (лише
// textContent; вікно виходу — запис історії, «назад» Android закриває вікно, урок 33), 4.1 кроки 2–3, 4.9 п. 3
// (живе питання чи меню з `GET /api/open`, Є-34), 9.3 Є-30 (поле ніде не зберігається); docs/journeys/
// J-4-uviity-i-vyity.md S1, S5, S6, 4a. Основа — `SIGN_OUT_STEPS` і `nextSignOut` у src/mamamemory/web/help.js гілки
// backup/before-rewrite-2026-12-17. Тексти й кнопки приходять із сервера; своїх слів тут немає.
// Картка 21: ➤ шле `POST /api/say`, її репліка праворуч і «Думаю…» під нею, відповідь малює `drawItem` з items.js;
// найновіша відповідь видна з початку (2.12; J-1 S1, S2; «має завжди бути видимий внизу» [власник, 2026-11-27]).
// Картка 21а: один шлях натиску — кнопка стає реплікою з дієсловом, решта сіріє, відповідь замінює елемент на місці
// (2.12, 4.2 крок 5, урок 23; «При натисканні на кнопки взагалі нічого не відбувається.» [власник, 2026-12-03]);
// повтор запиту з тим самим id ходу, «ще записую» — питати знову до дедлайну запиту 60 с (2.11, 3.2 «Мертвий хід»,
// 4.9 пп. 1, 5; урок 26); збій — за `error.kind`, `SignInAgain` — ще «Увійти», а після входу та сама розмова й
// фраза в полі («Збій для мами», 4.9 п. 3, Є-34; J-5, J-6); після «Так» видимі картки перепитуються й стають на
// місці (4.2 крок 7, E-27; «видалити і перерендерити список. Все.» [власник, 2026-11-23]); строк питання 10 хвилин
// і звірка при поверненні з фону (3.2, 4.8 п. 4, урок 40); питання `m:…` строком не гасне (3.2). Кнопка в картці
// прибирає з поля лише щойно розпізнаний і не правлений текст (Є-29).
// Картка 22: хід з файлом (`sendFile`, кличе plus.js) — той самий запит, повтор, збої й відповідь, що для ➤ і
// натиску; тіло — сам файл з його MIME, `talk` і `turn` — параметри адреси (2.11, 4.5 крок 2); поки хід чекає
// відповіді, ＋ сірий, як ➤ (2.12: «решта сіріє»).
// Картка 29: 🎤 спершу кличе `stopSpeaking()` з speak.js (E-68: «🎤 теж зупиняє читання»); 🔊 і ⏹ запит ходу не
// сірить — сірі вони лише під час запису голосу (E-68), а читання має зупинятись завжди.
// Картка 30: 🎤 і ➤ під час запису — у mic.js (таблиця станів запису; 2.12, Є-28); ➤ поза записом надсилає поле, у
// «Розпізнаю…» сірий; натиск кнопки в картці спершу кличе з mic.js прибирання неправленого розпізнаного (Є-29);
// розпізнане само не надсилається ніколи (C9; J-1 S14).
// Картка 32: нова фраза ➤ сірить усі живі меню «Додати / Показати» на екрані (2.12; J-6 3b, AC-5).

import { drawItem } from "./items.js";
import { discardHeard, holdSpeak, micSend, micSent, micState, micTyped, startMic } from "./mic.js";
import { startPlus } from "./plus.js";

const TO_LOGIN = "/auth/login";

/** Дослівно як `THINKING` у src/mamamemory/base/texts.py (J-1 S2: «своє повідомлення праворуч, «Думаю…»»). */
const THINKING = "Думаю…";
/** Дослівно як `NO_INTERNET` у src/mamamemory/base/texts.py (E-21; 4.9 п. 5). */
const NO_INTERNET = "Немає інтернету. Спробуй, коли з'явиться.";
/** Дослівно як `NOT_SENT` у src/mamamemory/base/texts.py (E-21; J-1 S9, S10). */
const NOT_SENT = "Не надіслано";
/** Дослівно як `FAILED` у src/mamamemory/base/texts.py (E-21; 4.9 п. 1). */
const FAILED = "Не вдалося, спробуй ще раз.";
/** Дослівно як `SIGN_IN` у src/mamamemory/base/texts.py (E-06; «Збій для мами»). */
const SIGN_IN = "Увійти";

/** Вид збою «увійди знову» — назва класу з src/mamamemory/base/errors.py, як її шле сервер у `error.kind`. */
const SIGN_IN_AGAIN = "SignInAgain";
/** Дедлайн запиту (2.11: «запит 60 с»): доти «ще записую» питається знову. */
const REQUEST_S = 60;
/** «Ще записую» — питати знову кожні 2 с. */
const ASK_AGAIN_MS = 2000;
/** Строк питання — 10 хвилин від показу (3.2); рахує сервер, екран лише сіріє й звіряється. */
const QUESTION_MS = 10 * 60 * 1000;
/** Id питання про папку для внесеного — строком не гасне (3.2). */
const MATERIAL = "m:";
/** Стан елемента, який нова фраза погасила («Хід і відповідь»: `state`). */
const REPLACED = "replaced";
/** Ключ `sessionStorage`: текст поля й id розмови перед «Увійти» (Є-34). */
const RETURN_KEY = "mm_sign_in_return";
const JSON_TYPE = "application/json";
/** Файл без типу від телефона — сервер відмовить словами `BadFile` (тип). */
const OCTET_TYPE = "application/octet-stream";

/** Що екран поклав перед «Увійти»: `{talk, draft}` один раз; інакше `null`. */
function takeReturn() {
  let saved = null;
  try {
    saved = JSON.parse(sessionStorage.getItem(RETURN_KEY) || "null");
  } catch {
    saved = null;
  }
  sessionStorage.removeItem(RETURN_KEY);
  return saved && typeof saved.talk === "string" ? saved : null;
}

const back = takeReturn();

/** Id розмови — новий на кожне завантаження сторінки («3 не зберігати контекст» [власник, 2026-11-19]); після
 *  «Увійти» — той самий, що був (Є-34). */
export const talk = back ? back.talk : crypto.randomUUID();

const conversation = document.getElementById("conversation");
const guide = document.getElementById("guide");
const guideText = document.getElementById("guide-text");
const signOutWindow = document.getElementById("sign-out-window");
const signOutText = document.getElementById("sign-out-text");
const signOutActions = document.getElementById("sign-out-actions");
const signOutForm = document.getElementById("sign-out-form");

/** Запит до сервера; 401 на будь-якому — на вхід, і тоді `null`. Мережа впала — `null`. */
export async function request(path, options) {
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    return null;
  }
  if (response.status === 401) {
    location.href = TO_LOGIN;
    return null;
  }
  return response;
}

/** Елемент `GET /api/card?id=…` (з id розмови — для поясу дат) або `null` (вхід, мережа, інша відповідь). */
async function card(id) {
  const response = await request(`/api/card?id=${encodeURIComponent(id)}&talk=${talk}`);
  if (!response || !response.ok) return null;
  try {
    return await response.json();
  } catch {
    return null;
  }
}

/** Блок «Що я вмію» розгорнутий з цим текстом; одна функція для ходу `open` і кнопки «Що я вмію». */
export function showGuide(text) {
  guideText.textContent = text;
  guide.hidden = false;
}

const draft = document.getElementById("draft");
const send = document.getElementById("send");
const add = document.getElementById("add");
let waiting = false;

/** ➤ сірий, поки поле порожнє й поки хід чекає відповіді (J-1 S1, S2); під час запису ➤ діє завжди — це кінець
 *  запису (J-1 S7), у «Розпізнаю…» і поки мікрофон просять — сірий (S8); ＋ сірий, поки хід чекає відповіді. */
function updateSend() {
  const mic = micState();
  if (mic === "listening") send.disabled = false;
  else if (mic === "recognizing" || mic === "starting") send.disabled = true;
  else send.disabled = waiting || draft.value.trim() === "";
  add.disabled = waiting;
}

/** Поки йде запит, усі кнопки розмови сірі й не відповідають; позначка `held` — що ввімкнути потім. */
function hold(root) {
  for (const node of root.querySelectorAll("button:not(.speak)")) {
    if (node.disabled) continue;
    node.disabled = true;
    node.dataset.held = "true";
  }
}

/** Запит скінчився: кнопки, які сіріли лише через нього, знову діють. */
function release() {
  for (const node of conversation.querySelectorAll("button[data-held]")) {
    node.disabled = false;
    delete node.dataset.held;
  }
}

/** Живе питання з id не `m:…`: через 10 хвилин від показу сіріє, і екран питає сервер, що з ним (3.2, 4.8 п. 4). */
function watchQuestion(node) {
  if (node.dataset.kind !== "question" || node.dataset.state !== "live") return;
  if (node.dataset.id.startsWith(MATERIAL)) return;
  setTimeout(() => {
    if (!node.isConnected || node.dataset.state !== "live") return;
    for (const button of node.querySelectorAll("button")) {
      button.disabled = true;
      delete button.dataset.held;
    }
    refresh(node);
  }, QUESTION_MS);
}

/** Елемент → вузол через `drawItem` з натиском `press`, який знає свій вузол (картка 36і); живий елемент позначено;
 *  поки йде запит — кнопки сірі. */
function draw(item, live) {
  // кличеться лише після натиску, коли `node` уже є
  const node = drawItem(item, (it, row, action) => press(it, row, action, node));
  if (!node) return null;
  if (item.id === live) node.dataset.live = "true";
  if (waiting) hold(node);
  holdSpeak(node);
  watchQuestion(node);
  return node;
}

/** Елементи відповіді `{items, live}`. Вузли — у порядку відповіді. */
function drawAnswer(answer) {
  const nodes = [];
  for (const item of answer.items || []) {
    const node = draw(item, answer.live);
    if (node) nodes.push(node);
  }
  return nodes;
}

/** Намальований елемент стає таким, яким його знає сервер (`GET /api/card`), на тому самому місці. */
async function refresh(node) {
  const item = await card(node.dataset.id);
  if (!item || !node.isConnected) return;
  const fresh = draw(item, node.dataset.live === "true" ? item.id : null);
  if (fresh) node.replaceWith(fresh);
}

/** Видимі живі питання; `withMaterial` — разом з `m:…`. */
function liveQuestions(withMaterial) {
  const nodes = conversation.querySelectorAll('[data-kind="question"][data-state="live"]');
  return [...nodes].filter((node) => withMaterial || !node.dataset.id.startsWith(MATERIAL));
}

/** Після відповіді: був записаний `question` (`done`) — кожна видима картка наново на місці (4.2 крок 7); живі на
 *  екрані питання, яких у відповіді немає ні серед елементів, ні в `live`, — звірити із сервером. */
function afterAnswer(answer) {
  const items = answer.items || [];
  if (items.some((item) => item.kind === "question" && item.state === "done")) {
    for (const node of conversation.querySelectorAll('[data-kind="card"]')) refresh(node);
  }
  const named = new Set(items.map((item) => item.id));
  if (answer.live) named.add(answer.live);
  for (const node of liveQuestions(false)) {
    if (!named.has(node.dataset.id)) refresh(node);
  }
}

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/** Хід `POST path` з тілом `body` типу `type` (id ходу один на всі повтори), однаково для ➤, натиску й файла:
 *  `fetch` кинув — одразу ще раз; удруге — `{offline: true}`; «ще записую» (409 `{busy: true}` з talk/turn.py) —
 *  знову кожні 2 с, доки від першого надсилання не мине 60 с, тоді `{failed: true}`; 401 без `error` — на вхід
 *  (`null`); `{items, live}` чи `{error: {kind, text}}` — як є; решта — `{failed: true}`. */
async function turnRequest(path, body, type) {
  const started = Date.now();
  const options = { method: "POST", headers: { "Content-Type": type }, body };
  let unanswered = 0;
  for (;;) {
    const left = REQUEST_S * 1000 - (Date.now() - started);
    if (left <= 0) return { failed: true };
    let response;
    try {
      response = await fetch(path, { ...options, signal: AbortSignal.timeout(left) });
    } catch {
      if (Date.now() - started >= REQUEST_S * 1000) return { failed: true };
      unanswered += 1;
      if (unanswered >= 2) return { offline: true };
      continue;
    }
    unanswered = 0;
    let answer = null;
    try {
      answer = await response.json();
    } catch {
      answer = null;
    }
    if (response.status === 401 && !(answer && answer.error)) {
      location.href = TO_LOGIN;
      return null;
    }
    if (response.status === 409 && answer && answer.busy) {
      await wait(ASK_AGAIN_MS);
      continue;
    }
    if (answer && (answer.error || (response.ok && Array.isArray(answer.items)))) return answer;
    return { failed: true };
  }
}

/** «Увійти» під словами збою: спершу текст поля й id розмови — у `sessionStorage`, тоді на вхід (Є-34). */
function signInButton() {
  const node = document.createElement("button");
  node.type = "button";
  node.className = "action";
  node.textContent = SIGN_IN;
  node.addEventListener("click", () => {
    sessionStorage.setItem(RETURN_KEY, JSON.stringify({ talk, draft: draft.value }));
    location.href = TO_LOGIN;
  });
  return node;
}

/** Слова збою як `notice`; для `SignInAgain` — ще «Увійти». */
function failureNode(error) {
  const node = drawItem({ id: "error", kind: "notice", state: "done", text: error.text, actions: [] });
  if (error.kind === SIGN_IN_AGAIN) {
    const buttons = document.createElement("div");
    buttons.className = "actions";
    buttons.append(signInButton());
    node.append(buttons);
  }
  return node;
}

/** Слова для мами як `notice` (немає інтернету, не вдалося). */
function noticeNode(text) {
  return drawItem({ id: "notice", kind: "notice", state: "done", text, actions: [] });
}

/** Її репліка праворуч і рядок з дієсловом під нею. */
function mineWith(text, verb) {
  const mine = document.createElement("p");
  mine.className = "mine";
  mine.textContent = text;
  const thinking = document.createElement("p");
  thinking.className = "thinking";
  thinking.textContent = verb;
  conversation.append(mine, thinking);
  thinking.scrollIntoView({ block: "end" });
  return { mine, thinking };
}

/** Позначка «Не надіслано» під її реплікою. */
function markNotSent(mine) {
  const mark = document.createElement("p");
  mark.className = "thinking";
  mark.textContent = NOT_SENT;
  mine.after(mark);
}

/** Початок запиту: ➤ і всі кнопки розмови сірі. */
function begin() {
  waiting = true;
  updateSend();
  hold(conversation);
}

/** Кінець запиту: вузли `nodes` стають на місце рядка з дієсловом, кнопки знову діють, відповідь видна з початку. */
function finish(thinking, nodes) {
  thinking.replaceWith(...nodes);
  waiting = false;
  release();
  updateSend();
  if (nodes.length) nodes[0].scrollIntoView({ block: "start" });
}

/** Відповідь ходу на місці рядка з дієсловом: збій словами; `inPlace` — елемент, чий id уже на екрані, замінює
 *  його на місці: натиснутий вузол `pressed`, коли він ще на сторінці й id той самий, інакше перший вузол з цим id
 *  (картка 36і). */
function place(answer, mine, thinking, inPlace, pressed = null) {
  if (answer.offline) {
    markNotSent(mine);
    finish(thinking, [noticeNode(NO_INTERNET)]);
    return;
  }
  if (answer.failed) {
    finish(thinking, [noticeNode(FAILED)]);
    return;
  }
  if (answer.error) {
    finish(thinking, [failureNode(answer.error)]);
    return;
  }
  const rest = [];
  for (const node of drawAnswer(answer)) {
    let shown = null;
    if (inPlace && pressed && pressed.isConnected && pressed.dataset.id === node.dataset.id) shown = pressed;
    else if (inPlace) shown = conversation.querySelector(`[data-id="${CSS.escape(node.dataset.id)}"]`);
    if (shown) shown.replaceWith(node);
    else rest.push(node);
  }
  finish(thinking, rest);
  afterAnswer(answer);
}

/** Нова фраза: кожне живе меню на екрані сіріє й більше не натискається (картка 32; J-6 3b, AC-5) — сервер так
 *  само поверне його `replaced`. */
function greyMenus() {
  for (const node of conversation.querySelectorAll('[data-kind="menu"][data-state="live"]')) {
    node.dataset.state = REPLACED;
    for (const button of node.querySelectorAll("button:not(.speak)")) {
      button.disabled = true;
      delete button.dataset.held;
    }
  }
}

/** ➤: фраза праворуч, поле порожніє, під нею «Думаю…»; відповідь стає на місце «Думаю…» і видна з початку; без
 *  інтернету фраза повертається на початок поля. У тілі ще `shown` — останнє живе питання на екрані й його крок
 *  (`{question, step}`, без кроку — `step: null`; немає живого — обидва `null`), щоб сказане «так» чи «ні» стосувалося
 *  лише того питання, яке вона бачить (2.12, 4.2; картка 36і). */
async function sendDraft() {
  const text = draft.value.trim();
  if (waiting || text === "") return;
  greyMenus();
  const { mine, thinking } = mineWith(text, THINKING);
  draft.value = "";
  micSent();
  const seen = liveQuestions(true).at(-1);
  const shown = seen
    ? { question: seen.dataset.id, step: seen.dataset.step === undefined ? null : Number(seen.dataset.step) }
    : { question: null, step: null };
  begin();
  const body = { talk, turn: crypto.randomUUID(), text, shown };
  const answer = await turnRequest("/api/say", JSON.stringify(body), JSON_TYPE);
  if (!answer) return;
  if (answer.offline) draft.value = draft.value ? `${text} ${draft.value}` : text;
  place(answer, mine, thinking, false);
}

/** Натиск кнопки (`onAction` для `drawItem`): кнопка стає її реплікою з `label`, під нею `verb`; `POST /api/press`
 *  з новим id ходу — `item` — id рядка, якщо натиснуто в рядку, інакше id елемента (`m:…` як прийшло); кнопка самого
 *  елемента з цілим `item.step` — ще `step`, крок, який бачив екран. Відповідь стає на місце натиснутого вузла
 *  `pressed` (2.12, 4.2; картка 36і). */
async function press(item, row, action, pressed) {
  if (waiting) return;
  discardHeard();
  updateSend();
  const { mine, thinking } = mineWith(action.label, action.verb || "");
  begin();
  const body = { talk, turn: crypto.randomUUID(), item: row ? row.id : item.id, action: action.id };
  if (!row && Number.isInteger(item.step)) body.step = item.step;
  const answer = await turnRequest("/api/press", JSON.stringify(body), JSON_TYPE);
  if (!answer) return;
  place(answer, mine, thinking, true, row ? null : pressed);
}

/** Хід з файлом (plus.js): її репліка `label` праворуч, під нею `verb`; `POST /api/file?talk=…&turn=id` з тілом —
 *  самим файлом і його MIME (`id` — id ходу й матеріалу, той самий на всіх повторах); відповідь стає на місце
 *  `verb`. Повертає, коли запит скінчився. */
export async function sendFile(file, id, label, verb) {
  if (waiting) return;
  const { mine, thinking } = mineWith(label, verb);
  begin();
  const path = `/api/file?talk=${encodeURIComponent(talk)}&turn=${encodeURIComponent(id)}`;
  const answer = await turnRequest(path, file, file.type || OCTET_TYPE);
  if (!answer) return;
  place(answer, mine, thinking, false);
}

/** Слова для мами `text` як `notice` у кінці розмови (plus.js: «Фото не дійшло…»). */
export function showNotice(text) {
  conversation.append(noticeNode(text));
}

/** Хід `open`: id ходу новий на кожен запит; `items` малюються за `kind`, живе питання чи меню (`live`) — живе. */
async function open() {
  const turn = crypto.randomUUID();
  const response = await request(`/api/open?talk=${talk}&turn=${turn}`);
  if (!response || !response.ok) return;
  conversation.append(...drawAnswer(await response.json()));
}

/** «Що я вмію»: розгорнутий — згорнути; згорнутий — текст з `GET /api/card?id=guide` і розгорнути. */
async function toggleGuide() {
  if (!guide.hidden) {
    guide.hidden = true;
    return;
  }
  const item = await card("guide");
  if (item) showGuide(item.text);
}

// Крок вікна виходу за станом і подією; чого тут немає — той самий стан без дії (J-4 S5, S6, 4a).
const SIGN_OUT_STEPS = {
  "closed open": ["asking", "push"],
  "asking yes": ["leaving", "post"],
  "asking no": ["closed", "back"],
  "asking outside": ["closed", "back"],
  "asking popstate": ["closed", "none"],
  "leaving popstate": ["closed", "reload"],
};

/** Крок вікна виходу: `{state, effect}` за станом `closed | asking | leaving` і подією. */
export function nextSignOut(state, event) {
  const step = SIGN_OUT_STEPS[`${state} ${event}`];
  return step ? { state: step[0], effect: step[1] } : { state, effect: "none" };
}

let signOutState = "closed";
let leavingVerb = "";

function signOut(event) {
  const step = nextSignOut(signOutState, event);
  signOutState = step.state;
  if (step.state === "closed") signOutWindow.hidden = true;
  if (step.effect === "push") {
    signOutWindow.hidden = false;
    history.pushState({ signOut: true }, "");
  } else if (step.effect === "back") {
    history.back();
  } else if (step.effect === "post") {
    signOutText.textContent = leavingVerb;
    signOutActions.replaceChildren();
    signOutForm.submit();
  } else if (step.effect === "reload") {
    location.reload();
  }
}

/** «Вийти»: питання з `GET /api/card?id=sign_out` — текст і кнопки з `actions` — у вікні поверх розмови. */
async function askSignOut() {
  if (signOutState !== "closed") return;
  const item = await card("sign_out");
  if (!item || signOutState !== "closed") return;
  signOutText.textContent = item.text;
  const buttons = (item.actions || []).map((action) => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = action.label;
    button.addEventListener("click", () => {
      if (action.id === "yes") leavingVerb = action.verb;
      signOut(action.id);
    });
    return button;
  });
  signOutActions.replaceChildren(...buttons);
  signOut("open");
}

draft.addEventListener("input", () => {
  micTyped();
  updateSend();
});
// ➤ під час запису — кінець запису в mic.js, не надсилання (J-1 S7); інакше надсилає поле.
send.addEventListener("click", () => {
  if (!micSend()) sendDraft();
});
// 🎤 — у mic.js: спершу зупиняє читання — інакше 🔊 потрапив би в запис (E-68, урок 37).
startMic(updateSend);
document.getElementById("help").addEventListener("click", toggleGuide);
document.getElementById("sign-out").addEventListener("click", askSignOut);
signOutWindow.addEventListener("click", (event) => {
  if (event.target === signOutWindow) signOut("outside");
});
window.addEventListener("popstate", () => signOut("popstate"));
// Повернулась із фону — кожне видиме живе питання таким, як каже сервер (урок 40).
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") for (const node of liveQuestions(true)) refresh(node);
});

if (back && typeof back.draft === "string") draft.value = back.draft;
updateSend();
startPlus();
open();
