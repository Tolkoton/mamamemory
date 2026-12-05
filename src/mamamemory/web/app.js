// app.js — S3: розмова в застосунку. Показує відповіді й план, кнопку «так» під планом (і під «Створити справу?», F3) з `reply_to`
// свого повідомлення. Поле внизу (basics-1127, J-1 v3): розпізнаний чи набраний текст, ➤ надсилає його; `send(text)` —
// tracer з DevTools. Рядок угорі й поле з 🎤 ➤ ＋ прибито; найновіша відповідь — між ними (reveal.js).
import { caseButtons, clarifyButtons, nextReplyTo, noButton, planYes, revives, sendMessage, yesButton } from "/message.js";
import { uploadFile } from "/upload.js";
import { LOST_TEXT, clearPicking, lostOnLoad, markPicking } from "/picker.js";
import { speak } from "/speak.js";
import { makePlay } from "/player.js";
import { initialButton, onButton } from "/speak_button.js";
import { restore } from "/open_questions.js";
import { loadGuide, nextGuide, nextSignOut, signOutQuestion } from "/help.js";
import { bindButtons } from "/buttons.js";
import { mineText } from "/dialog.js";
import { buildCard } from "/card.js";
import { pendingText, retire } from "/stale.js";
import { buildDocument, openDocument } from "/documents.js";
import { createRecorder } from "/recorder.js";
import { initial, on, statusOf } from "/voice_state.js";
import { revealBlock } from "/reveal.js";
import { initialFacts, kindOf, next } from "/screen_state.js";
import { OFFLINE, createExpiry, offlineUnder } from "/narrow.js";
import {
  applyRedraw,
  oneAtATime,
  pressBody,
  pressLabel,
  reading,
  register,
  setBusy,
  shownOf,
  stopReading,
  withShown,
} from "/shown_cards.js";

const conversation = document.getElementById("conversation");
// Id розмови на екрані (recent-turns): раз на завантаження, лише в пам'яті сторінки — закрила застосунок, нова
// розмова, старих обмінів сервер у підказку не бере (рішення власника 3).
const conversationId = crypto.randomUUID();
let lastReplyTo = null;
let voice = initial(null);

const NOT_SENT = { text: "Не вдалося, спробуйте ще раз.", question: null, plan: null, failed: true };
// Картки, які сервер може перемалювати на місці (row-press): `card_id` → елемент, 🔊, `source`.
const cards = new Map();
const PRESS_FAILED = "Не вдалося, натисніть ще раз.";
const rowGuard = oneAtATime();

// Вид стану екрана (e2e-seam-2): факти сторінки, подія за подією; `data-state` оболонки читають сценарії e2e.
const shell = document.getElementById("mamamemory-shell");
let facts = initialFacts();

function emit(event) {
  facts = next(facts, event);
  shell.dataset.state = kindOf(facts);
}

async function answerOf(response) {
  if (!response.ok) {
    emit({ type: "http_failed" });
    return NOT_SENT;
  }
  try {
    return await response.json();
  } catch {
    emit({ type: "http_failed" });
    return NOT_SENT;
  }
}

async function post(url, body) {
  try {
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    return await answerOf(response);
  } catch {
    emit({ type: "offline" });
    return NOT_SENT;
  }
}

/** Повідомлення з новим `message_id` (повтор після обриву мережі — з тим самим); поки чекає — «Думаю…». */
async function message(text, replyTo) {
  emit({ type: "request_start" });
  // plan-edit-more: сказана згода під пропозицією — «Записую…» (J-5 AC-25), як натиск «так».
  // basics-1127: підпис запиту — у стані голосу, щоб набір у полі не стер «Думаю…» і ➤ був сірий (J-1 S2).
  waitFor(replyTo?.kind === "plan" && planYes(text) ? pendingText("Записати?") : "Думаю…");
  // redraw-all: поки запит у дорозі, кнопки рядків карток сірі (лічильник у shown_cards.js).
  setBusy(cards, true);
  let answer;
  try {
    answer = await answerOf(
      await sendMessage(fetch, () => crypto.randomUUID(), text, replyTo, conversationId, shownOf(cards)),
    );
  } catch {
    emit({ type: "offline" });
    answer = { ...NOT_SENT, offline: true };
  } finally {
    setBusy(cards, false);
  }
  emit({ type: "request_end" });
  doneWaiting();
  render();
  return answer;
}

// rename-narrow-name (Seam 5): вужче питання живе 10 хвилин від показу — сіріє вчасно, також після фону.
const expiry = createExpiry({
  clock: () => Date.now(),
  setTimer: (fn, ms) => setTimeout(fn, ms),
  clearTimer: (timer) => clearTimeout(timer),
  onExpire: (id) => {
    retirePrevious();
    if (lastReplyTo && lastReplyTo.id === id) lastReplyTo = null;
    voice = on(voice, { type: "expired", id }).state;
  },
});
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") expiry.check();
});

/** Фраза під живим вужчим питанням: його кнопки не сіріють на «моє» — лише на відповідь сервера (AC-62);
 *  повертає їх для `release`, інакше null. */
function holdNarrow(replyTo) {
  if (!replyTo || expiry.live() !== replyTo.id) return null;
  const kept = previousButtons;
  previousButtons = [];
  return kept;
}

function release(kept) {
  if (kept !== null) previousButtons = kept;
}

/** Відповідь на фразу: без інтернету під живим вужчим питанням — питання з кнопками лишається (AC-62). */
function answered(replyTo, answer) {
  if (offlineUnder(expiry, replyTo, answer)) {
    renderText(OFFLINE);
    return;
  }
  show(answer);
}

/** Мамине повідомлення в розмові (dialog): абзац праворуч, без 🔊; очікуване питання й голос не змінює. */
// Кнопки останнього повідомлення асистента: нова фраза мами чи нова відповідь робить їх старими (action-ui).
let previousButtons = [];
// plan-edit-more: остання показана пропозиція — її відповідь, вузол перед кнопками, кнопки «так» «ні» й примітка
// «Питання вже не діє.», коли саме ці кнопки зроблено старими.
let lastProposal = null;

/** Старі кнопки — сірі з «Питання вже не діє.» одразу після них. */
function retirePrevious() {
  const note = retire(previousButtons, make);
  if (note) {
    previousButtons[previousButtons.length - 1].after(note);
    if (lastProposal && previousButtons === lastProposal.buttons) lastProposal.note = note;
    emit({ type: "retire" });
  }
  previousButtons = [];
}

function renderMine(text) {
  retirePrevious();
  if (!text) return;
  const item = document.createElement("p");
  item.className = "mine";
  item.textContent = text;
  conversation.append(item);
  reveal(item);
}

/** Найновіше в розмові — між прибитими рядками (J-1 AC-10): уміщається — його кінець над полем, вище за видиму
 *  частину — від заголовка. `first` — перший новий вузол; кінець — останній вузол розмови. */
function reveal(first) {
  const last = conversation.lastElementChild;
  if (!first || !last || typeof first.scrollIntoView !== "function") return;
  const topBar = document.getElementById("top").getBoundingClientRect().height;
  const dock = document.getElementById("dock").getBoundingClientRect().height;
  // Прокрутка рахує прибиті рядки (присвоєнням властивостей, без setProperty).
  document.documentElement.style.scrollPaddingTop = `${topBar}px`;
  document.documentElement.style.scrollPaddingBottom = `${dock}px`;
  const height = last.getBoundingClientRect().bottom - first.getBoundingClientRect().top;
  const block = revealBlock(height, (window.innerHeight || 0) - topBar - dock);
  (block === "end" ? last : first).scrollIntoView({ block });
}

/** Лише абзац і 🔊 — без змін очікуваного питання (гайд кнопкою, calm-open); `questionId` — вужче питання,
 *  під яким 🔊 несе його id (rename-narrow-name). */
function renderText(text, questionId = null) {
  const item = document.createElement("p");
  item.textContent = text;
  conversation.append(item);
  if (text) conversation.append(speakButton(text, questionId));
}

/** Елемент для `buildCard`: тег, клас, текст лише через `textContent`. */
function make(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== null && text !== undefined) element.textContent = text;
  return element;
}

/** Список документів (show-document): кнопка на кожну мітку → POST /api/document/answer з документом того ж індексу. */
function documentButtons(reply) {
  if (!reply.question || reply.question.kind !== "document_choose") return [];
  if (!Array.isArray(reply.choices) || !Array.isArray(reply.documents)) return [];
  return reply.choices.map((label, i) => ({
    label,
    url: "/api/document/answer",
    body: { question_id: reply.question.id, material_id: reply.documents[i].material_id },
  }));
}

/** Кнопки-рядки картки під питанням `document_choose` → POST /api/document/answer з `material_id` рядка. */
function cardRows(card, reply) {
  if (!reply.question || reply.question.kind !== "document_choose") return [];
  return [...card.querySelectorAll("button.card-row")].map((element) => ({
    element,
    target: {
      label: element.textContent,
      url: "/api/document/answer",
      body: { question_id: reply.question.id, material_id: element.dataset.materialId },
    },
  }));
}

function show(reply) {
  retirePrevious();
  const mark = conversation.lastElementChild;
  // Збій надсилання (`NOT_SENT`) свою подію вже дав — `offline` чи `http_failed`; відповіді сервера тут немає.
  if (!reply.failed) emit({ type: "reply", reply });
  if (!reply.failed) expiry.shown(reply);
  let rows = [];
  if (reply.card) {
    const card = buildCard(reply.card, make);
    conversation.append(card);
    rows = cardRows(card, reply);
    const spoken = speakButton(reply.text);
    conversation.append(spoken);
    register(cards, card, spoken, reply.card.source, pressRow);
  } else {
    renderText(reply.text, typeof reply.question?.expires_in_s === "number" ? reply.question.id : null);
  }
  applyRedraw(cards, reply.redraw, { buildCard, make, speakButton });
  if (Array.isArray(reply.documents) && !reply.question) {
    for (const doc of reply.documents) conversation.append(buildDocument(make, doc, (d) => openDocument(d)));
  }
  const anchor = conversation.lastElementChild;
  const targets = [];
  const button = yesButton(reply);
  if (button) targets.push({ label: "так", url: button.url, body: button.body });
  const no = noButton(reply, conversationId);
  if (no) targets.push(no);
  for (const choice of caseButtons(reply)) targets.push(choice);
  for (const choice of clarifyButtons(reply, conversationId, () => crypto.randomUUID())) targets.push(choice);
  if (rows.length === 0) for (const choice of documentButtons(reply)) targets.push(choice);
  const elements = targets.map((target) => {
    const element = document.createElement("button");
    element.textContent = target.label;
    conversation.append(element);
    return element;
  });
  // Рядки картки «Справи й файли» — ті самі кнопки повідомлення (сторожа, сірі на наступну відповідь).
  for (const row of rows) {
    targets.push(row.target);
    elements.push(row.element);
  }
  // Одна сторожа на всі кнопки повідомлення (one-message): один натиск — одна відповідь.
  const press = bindButtons(elements, post);
  elements.forEach((element, n) => {
    element.addEventListener("click", () => pressed(press, targets[n], reply.text));
  });
  previousButtons = elements;
  lastReplyTo = nextReplyTo(reply);
  if (reply.plan) lastProposal = { reply, anchor, buttons: elements, note: null };
  else if (lastProposal && revives(reply, lastProposal.reply)) revive(lastProposal);
  voice = on(voice, { type: "assistant_reply", reply }).state;
  reveal(mark ? mark.nextElementSibling : conversation.firstElementChild);
}

/** Відповідь на «ні» над живою пропозицією (plan-edit-more): старі кнопки (після натиску їх уже немає, після
 *  сказаного — сірі з приміткою) прибрано, одразу після вузла пропозиції — нова пара «так» «ні» з новою сторожею;
 *  її «так» пише з «Записую…», бо стан бере текст питання пропозиції. */
function revive(proposal) {
  for (const old of proposal.buttons) if (old.isConnected !== false) old.remove();
  if (proposal.note && proposal.note.isConnected !== false) proposal.note.remove();
  const targets = [];
  const yes = yesButton(proposal.reply);
  if (yes) targets.push({ label: "так", url: yes.url, body: yes.body });
  const no = noButton(proposal.reply, conversationId);
  if (no) targets.push(no);
  let after = proposal.anchor;
  const elements = targets.map((target) => {
    const element = document.createElement("button");
    element.textContent = target.label;
    if (after && after.after) after.after(element);
    else conversation.append(element);
    after = element;
    return element;
  });
  const press = bindButtons(elements, post);
  elements.forEach((element, n) => {
    element.addEventListener("click", () => pressed(press, targets[n], "Записати?"));
  });
  previousButtons = elements;
  proposal.buttons = elements;
  proposal.note = null;
}

/** Відповідь на натиск: збій — лише текст (кнопки знову ввімкнені, очікуване питання те саме); інакше — `show`. */
async function pressed(press, target, questionText) {
  if (target.label === "Скасувати" && target.url === "/api/action/answer") {
    // J-2 13b: як натиск у картці — зупинити 🔊, відкинути готовий текст і запис.
    stopReading();
    dispatch({ type: "cancel" });
  }
  emit({ type: "execute_start" });
  // «Видаляю…» тощо — лише поки виконується «так» (J-2 крок 3).
  waitFor(target.label === "так" ? pendingText(questionText || "") : "");
  // Кнопка-фраза («ні» під пропозицією) — новий `message_id` у мить натиску, як у кожного повідомлення.
  const newId = () => crypto.randomUUID();
  const made = typeof target.body === "function" ? target.body(newId) : target.body;
  const body = target.url === "/api/message" && !made.message_id ? { ...made, message_id: newId() } : made;
  setBusy(cards, true);
  let answer;
  try {
    answer = await press(target.url, withShown(body, cards));
  } finally {
    setBusy(cards, false);
  }
  doneWaiting();
  if (answer === null) return;
  // Збій — кнопки цього повідомлення лишаються живими (one-message): не робити їх старими.
  const kept = previousButtons;
  if (answer.failed) previousButtons = [];
  renderMine(mineText("button", target.label));
  if (answer.failed) previousButtons = kept;
  if (answer.failed) renderText(answer.text);
  else show(answer);
}

/** Натиск «Зроблено» / «Видалити» в рядку картки «Задачі в списку» (row-press): праворуч — що натиснуто,
 *  «Думаю…», POST /api/task/press; поки чекає — другий натиск рядка нічого не шле. */
function pressRow(row) {
  // redraw-all: під час запису й розпізнавання рядки не відповідають; натиск зупиняє 🔊 і відкидає
  // розпізнаний текст, що чекає ➤ (щоб надиктоване «так» не відповіло на питання натиску).
  if (voice.phase === "recording" || voice.phase === "transcribing") return;
  stopReading();
  if (voice.phase === "ready") dispatch({ type: "discard" });
  rowGuard(async () => {
    renderMine(pressLabel(row.press, row.title));
    emit({ type: "request_start" });
    waitFor("Думаю…");
    setBusy(cards, true);
    let answer;
    try {
      const response = await fetch("/api/task/press", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(pressBody(row, conversationId, cards)),
      });
      answer = response.ok ? await response.json().catch(() => null) : null;
      if (answer === null) emit({ type: "http_failed" });
    } catch {
      emit({ type: "offline" });
      answer = null;
    } finally {
      setBusy(cards, false);
    }
    emit({ type: "request_end" });
    doneWaiting();
    show(answer === null ? { ...NOT_SENT, text: PRESS_FAILED } : answer);
  });
}

const play = makePlay(Audio, URL);

/** «🔊» біля відповіді: озвучує її на натиск; під час озвучення — «⏹», натиск зупиняє (C4: лише на прохання). */
function speakButton(text, questionId = null) {
  const element = document.createElement("button");
  element.setAttribute("aria-label", "прочитай");
  let button = initialButton();
  let controller = null;
  const paint = () => {
    element.textContent = button.label;
    element.disabled = button.disabled;
  };
  const dispatch = (event) => {
    const next = onButton(button, event);
    button = next.button;
    paint();
    return next.action;
  };
  element.addEventListener("click", async () => {
    const action = dispatch("press");
    if (action === "abort") controller?.abort();
    if (action !== "start") return;
    controller = new AbortController();
    const current = controller;
    reading(() => current.abort());
    const options = questionId ? { questionId, onReached: () => expiry.spoke(questionId, true) } : {};
    const failed = await speak(fetch, play, text, controller.signal, options);
    reading(null);
    if (failed) status.textContent = failed;
    dispatch("finished");
  });
  paint();
  return element;
}

/** Надсилає текст мами з `reply_to` останньої відповіді на екрані. */
export async function send(text) {
  const reply_to = lastReplyTo;
  const kept = holdNarrow(reply_to);
  renderMine(mineText("said", text));
  release(kept);
  answered(reply_to, await message(text, reply_to));
}

// ------------------------------------------------------------------ голос (S2)

const FAILED = "Не вдалося, спробуйте ще раз.";

function pickType() {
  return ["audio/webm;codecs=opus", "audio/ogg;codecs=opus"].find((t) => MediaRecorder.isTypeSupported(t));
}

async function transcribe(blob) {
  try {
    const response = await fetch("/api/transcribe", {
      method: "POST",
      headers: { "Content-Type": blob.type },
      body: blob,
    });
    const body = await response.json().catch(() => ({ error: FAILED }));
    if (response.status === 400) {
      notHeard(body);
      return;
    }
    if (!response.ok) emit({ type: "transcribe_failed" });
    dispatch({ type: "transcribed", status: response.status, body });
  } catch {
    emit({ type: "transcribe_failed" });
    dispatch({ type: "transcribed", status: 0, body: { error: FAILED } });
  }
}

/** «Не почула» (J-1 S9): сервер відповів 400 на порожній запис, чи запису немає зовсім (`onNoAudio`). */
function notHeard(body) {
  emit({ type: "not_heard" });
  dispatch({ type: "transcribed", status: 400, body });
}

const recorder = createRecorder({
  getUserMedia: () => navigator.mediaDevices.getUserMedia({ audio: true }),
  MediaRecorder,
  Blob,
  mimeType: pickType(),
  onAudio: transcribe,
  onNoAudio: () => notHeard({ error: FAILED }),
  onFailed: () => {
    emit({ type: "mic_refused" });
    dispatch({ type: "recording_failed", error: FAILED });
  },
});

const draft = document.getElementById("draft");

const status = document.getElementById("status");
const mic = document.getElementById("mic");
const sendButton = document.getElementById("send");

function render() {
  const view = statusOf(voice);
  status.textContent = view.label;
  mic.classList.toggle("recording", view.recording);
  sendButton.disabled = !view.canSend;
  mic.disabled = !view.canMic;
}

/** Запит до сервера почався: `label` у рядку стану, ➤ сірий, поки не прийде відповідь (лічильник у voice_state). */
function waitFor(label) {
  voice = on(voice, { type: "waiting", label }).state;
  render();
}

function doneWaiting() {
  voice = on(voice, { type: "answered" }).state;
  render();
}

function dispatch(event) {
  const before = voice.phase;
  const out = on(voice, event);
  voice = out.state;
  busyOfVoice(before, voice.phase);
  emit({ type: "voice", phase: voice.phase });
  render();
  for (const action of out.actions) {
    if (action.do === "start_recording") recorder.start();
    if (action.do === "stop_and_transcribe" || action.do === "stop_recording") recorder.stop();
    if (action.do === "show_draft") draft.value = action.text;
    if (action.do === "show_error") status.textContent = action.error;
    if (action.do === "send_message") {
      // J-1 крок 4: поле порожнє, клавіатура ховається.
      draft.value = "";
      draft.blur();
      const kept = holdNarrow(action.reply_to);
      renderMine(mineText("said", action.text));
      release(kept);
      message(action.text, action.reply_to).then((answer) => answered(action.reply_to, answer));
    }
  }
}

/** Голос — теж зайнятість (J-2 1h): тиша чи готовий текст → запис — +1; розпізнано, скасовано чи збій — −1. */
function busyOfVoice(before, after) {
  if ((before === "silence" || before === "ready") && after === "recording") setBusy(cards, true);
  if (before === "transcribing" && (after === "ready" || after === "silence")) setBusy(cards, false);
  if (before === "recording" && after === "silence") setBusy(cards, false);
}

// ------------------------------------------------------------------ відкриття (S4)

async function openQuestions() {
  const response = await fetch("/api/open");
  if (response.status === 401) {
    window.location.href = "/auth/login";
    return;
  }
  if (!response.ok) return;
  const restored = restore(await response.json());
  restored.shown.forEach(show);
  if (restored.loginNeeded) {
    const link = document.createElement("a");
    link.href = "/auth/login";
    link.textContent = "Увійти";
    conversation.append(link);
  }
}

// ------------------------------------------------------------------ фото й файли (F3 S2)

async function upload(input) {
  clearPicking(pickStore);
  const file = input.files && input.files[0];
  input.value = "";
  if (!file) return;
  waitFor("Надсилаю…");
  renderMine(mineText("file", file.name));
  emit({ type: "request_start" });
  let answer;
  try {
    answer = await uploadFile(fetch, () => crypto.randomUUID().replaceAll("-", ""), file);
  } catch {
    answer = NOT_SENT;
  }
  emit({ type: "request_end" });
  show(answer);
  doneWaiting();
}

// Feedback 014: the phone may reload the page while the camera is open — the photo is lost; say so instead of silence.
const pickStore = (() => { try { return window.sessionStorage; } catch { return null; } })();
for (const [button, input] of [["add", "add-input"]]) {
  const field = document.getElementById(input);
  // Listeners run in order: the pick is remembered before the picker opens; `upload` forgets it.
  document.getElementById(button).addEventListener("click", () => markPicking(pickStore, Date.now()));
  document.getElementById(button).addEventListener("click", () => field.click());
  field.addEventListener("change", () => upload(field));
  field.addEventListener("cancel", () => clearPicking(pickStore));
}
if (lostOnLoad(pickStore, Date.now())) renderText(LOST_TEXT, null);

mic.addEventListener("click", () => dispatch({ type: "mic" }));
// Правка з клавіатури — у стан голосу (basics-1127): ➤ надсилає поле, як воно є; Enter — новий рядок (AC-18).
draft.addEventListener("input", () => dispatch({ type: "typed", text: draft.value }));
sendButton.addEventListener("click", () => dispatch({ type: "send" }));
render();
openQuestions();

window.mamamemory = { send };

// ------------------------------------------------------------------ «Що я вмію» (calm-open)

// Один блок `#guide`: перший клік відкриває, другий згортає (add-simply). Розмови й `reply_to` не чіпає.
const guideBlock = document.getElementById("guide");
const guideText = document.getElementById("guide-text");
let guideEmail = null;
document.getElementById("help").addEventListener("click", async () => {
  if (nextGuide(!guideBlock.hidden) === "close") {
    guideBlock.hidden = true;
    return;
  }
  const guide = await loadGuide(fetch);
  if (guide === "login") window.location.href = "/auth/login";
  else if (guide) {
    guideText.textContent = guide.text;
    guideEmail = guide.email ?? null;
    guideBlock.hidden = false;
  }
});

// ------------------------------------------------------------------ «Вийти» (sign-out)

// Вікно поверх розмови, лише натиском; розмови й `lastReplyTo` не чіпає (J-4 S5). Запис історії — щоб «назад»
// Android закривав вікно, а не застосунок.
const signOutWindow = document.getElementById("sign-out-window");
const signOutText = document.getElementById("sign-out-text");
const signOutYes = document.getElementById("sign-out-yes");
const signOutNo = document.getElementById("sign-out-no");
let signOutState = "closed";

function stepSignOut(event) {
  const { state, effect } = nextSignOut(signOutState, event);
  signOutState = state;
  if (effect === "push") {
    history.pushState({ signOut: true }, "");
    signOutText.textContent = signOutQuestion(guideEmail);
    signOutYes.hidden = false;
    signOutNo.hidden = false;
    signOutWindow.hidden = false;
  } else if (effect === "post") {
    signOutText.textContent = "Виходжу…";
    signOutYes.hidden = true;
    signOutNo.hidden = true;
    document.getElementById("sign-out-form").submit();
  } else if (effect === "back") {
    signOutWindow.hidden = true;
    history.back();
  } else if (effect === "reload") {
    window.location.replace("/");
  }
  if (state === "closed") signOutWindow.hidden = true;
}

document.getElementById("sign-out").addEventListener("click", () => stepSignOut("open"));
signOutYes.addEventListener("click", () => stepSignOut("yes"));
signOutNo.addEventListener("click", () => stepSignOut("no"));
signOutWindow.addEventListener("click", (event) => {
  if (event.target === signOutWindow) stepSignOut("outside");
});
window.addEventListener("popstate", () => stepSignOut("popstate"));
