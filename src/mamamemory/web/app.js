// app.js — порожній екран (картка 10): розмова на одне відкриття, хід `open`, «Що я вмію» на місці, вікно «Вийти».
// Джерело: docs/architecture.md — «Спільні домовленості» («Хід і відповідь»), 2.11 (запити), 2.12 «Екран» (лише
// textContent; вікно виходу — запис історії, «назад» Android закриває вікно, урок 33), 4.1 кроки 2–3, 4.9 п. 3
// (живе питання чи меню з `GET /api/open`, Є-34), 9.3 Є-30 (поле ніде не зберігається); docs/journeys/
// J-4-uviity-i-vyity.md S1, S5, S6, 4a. Основа — `SIGN_OUT_STEPS` і `nextSignOut` у src/mamamemory/web/help.js гілки
// backup/before-rewrite-2026-12-17. Тексти й кнопки приходять із сервера; своїх слів тут немає.

const TO_LOGIN = "/auth/login";

/** Id розмови — новий на кожне завантаження сторінки («3 не зберігати контекст» [власник, 2026-11-19]). */
export const talk = crypto.randomUUID();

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

/** Елемент `GET /api/card?id=…` або `null` (вхід, мережа, інша відповідь). */
async function card(id) {
  const response = await request(`/api/card?id=${encodeURIComponent(id)}`);
  if (!response || !response.ok) return null;
  return response.json();
}

/** Блок «Що я вмію» розгорнутий з цим текстом; одна функція для ходу `open` і кнопки «Що я вмію». */
export function showGuide(text) {
  guideText.textContent = text;
  guide.hidden = false;
}

/** Елемент відповіді за `kind`: `guide` розгортає блок «Що я вмію», решта — абзац ліворуч з текстом. */
export function draw(item, live) {
  if (item.kind === "guide") {
    showGuide(item.text);
    return;
  }
  const paragraph = document.createElement("p");
  paragraph.textContent = item.text;
  paragraph.dataset.id = item.id;
  paragraph.dataset.kind = item.kind;
  paragraph.dataset.state = item.state;
  if (live) paragraph.dataset.live = "true";
  conversation.append(paragraph);
}

/** Хід `open`: id ходу новий на кожен запит; `items` малюються за `kind`, живе питання чи меню (`live`) — живе. */
async function open() {
  const turn = crypto.randomUUID();
  const response = await request(`/api/open?talk=${talk}&turn=${turn}`);
  if (!response || !response.ok) return;
  const answer = await response.json();
  for (const item of answer.items || []) draw(item, item.id === answer.live);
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

document.getElementById("help").addEventListener("click", toggleGuide);
document.getElementById("sign-out").addEventListener("click", askSignOut);
signOutWindow.addEventListener("click", (event) => {
  if (event.target === signOutWindow) signOut("outside");
});
window.addEventListener("popstate", () => signOut("popstate"));

open();
