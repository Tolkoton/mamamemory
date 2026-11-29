// Намальовані картки, які сторінка може перемалювати на місці (row-press): реєстр карток з `source`, тіла
// запитів з `shown`, натиск рядка й перемальовування. Без `document` і мережі — елементи й побудову дає app.js.
// redraw-all: картки дня й тижня, запис `{card_id, drop, patch}` застарілої картки, сірі кнопки, поки запит у
// дорозі (`setBusy`, лічильник), і зупинка 🔊 (`reading`, `stopReading`).

const NOT_UPDATED = "Список зараз не вдалося оновити.";
const NOTHING_ROW = "В календарі нічого немає.";
const TASKS_HEADING = "Задачі без часу";
const ALL_DAY = "весь день";
let inFlight = 0;
let abortReading = null;
const PRESS_LABELS = { delete: "Видалити", complete: "Зроблено" };

/** Картка з `source` — у мапі під `c<N>`, з одним слухачем натиску рядка на самій картці; без `source` — `null`. */
export function register(cards, element, speak, source, onPress) {
  if (!source) return null;
  const cardId = `c${cards.size + 1}`;
  cards.set(cardId, { element, speak, source });
  element.addEventListener("click", (event) => {
    const button = event.target && event.target.closest ? event.target.closest("button.card-press") : null;
    if (!button) return;
    onPress({
      task_id: button.getAttribute("data-task-id"),
      title: button.getAttribute("data-title"),
      press: button.getAttribute("data-press"),
    });
  });
  return cardId;
}

/** `[{card_id, source}]` усіх намальованих карток з `source`. */
export function shownOf(cards) {
  return [...cards].map(([cardId, entry]) => ({ card_id: cardId, source: entry.source }));
}

/** Копія тіла з `shown` — тим, що на екрані зараз. */
export function withShown(body, cards) {
  return { ...body, shown: shownOf(cards) };
}

/** Тіло `POST /api/task/press` для натиснутого рядка. */
export function pressBody(row, conversationId, cards) {
  return withShown({ task_id: row.task_id, title: row.title, press: row.press, conversation: conversationId }, cards);
}

/** Що праворуч у розмові після натиску: «Видалити «…»» чи «Зроблено «…»». */
export function pressLabel(press, title) {
  return `${PRESS_LABELS[press]} «${title}»`;
}

/** Свіжий вміст показаних карток — у тих самих вузлах і з новим 🔊 на місці старого; збій — один рядок. */
export function applyRedraw(cards, redraw, { buildCard, make, speakButton }) {
  if (!Array.isArray(redraw)) return;
  for (const entry of redraw) {
    const shown = entry && cards.get(entry.card_id);
    if (!shown) continue;
    if (entry.failed) {
      markNotUpdated(shown.element, make);
      continue;
    }
    if (Array.isArray(entry.drop) || (entry.patch && typeof entry.patch === "object")) {
      if (applyRows(shown.element, entry.drop || [], entry.patch || {}, make)) respeak(shown, speakButton);
      continue;
    }
    if (!entry.card) continue;
    const built = buildCard(entry.card, make);
    shown.element.replaceChildren(...[...built.childNodes]);
    if (entry.card.source) shown.source = entry.card.source;
    markBusy(shown.element);
    const speak = speakButton(entry.text);
    shown.speak.replaceWith(speak);
    shown.speak = speak;
  }
}

/** Новий 🔊 картки з текстом, зібраним з її рядків, як є тепер. */
function respeak(shown, speakButton) {
  const speak = speakButton(cardText(shown.element));
  shown.speak.replaceWith(speak);
  shown.speak = speak;
}

/** Застаріла картка: рядки `li[data-row-id]` з `drop` прибрано, з `patch` — новий текст чи час; розділ без рядків
 * — без заголовка; агенда без подій — рядок «В календарі нічого немає.». Немає жодного такого рядка — нічого. */
function applyRows(element, drop, patch, make) {
  const rows = [...element.querySelectorAll("li")].filter((row) => row.getAttribute("data-row-id"));
  if (!rows.length) return false;
  let changed = false;
  for (const row of rows) {
    const id = row.getAttribute("data-row-id");
    if (drop.includes(id)) {
      const list = row.parentNode;
      row.remove();
      changed = true;
      if (list && !list.children.length) dropSection(element, list, make);
      continue;
    }
    const fields = patch[id];
    if (!fields) continue;
    if (typeof fields.title === "string") setSpan(row, "card-text", fields.title, make);
    if (typeof fields.time === "string") {
      setSpan(row, "card-time", fields.time, make);
      resort(row.parentNode);
    }
    changed = true;
  }
  if (changed) keepNothingRow(element, make);
  return changed;
}

function dropSection(element, list, make) {
  const heading = list.previousElementSibling;
  if (heading && heading.tagName === "H4") heading.remove();
  list.remove();
}

function setSpan(row, className, text, make) {
  const span = row.querySelector(`span.${className}`);
  if (span) {
    span.textContent = text;
    return;
  }
  const made = make("span", className, text);
  if (row.firstChild) row.insertBefore(made, row.firstChild);
  else row.append(made);
}

/** Рядки дня за часом: «весь день» — першим, далі «HH:MM». */
function resort(list) {
  if (!list) return;
  const rows = [...list.children];
  const key = (row) => {
    const time = row.querySelector("span.card-time");
    const value = time ? time.textContent : "";
    return value === ALL_DAY ? "" : value;
  };
  rows.sort((a, b) => (key(a) < key(b) ? -1 : key(a) > key(b) ? 1 : 0));
  for (const row of rows) list.append(row);
}

/** Картка агенди без рядків подій — один рядок `NOTHING_ROW` перед задачами. */
function keepNothingRow(element, make) {
  const sections = sectionsOf(element);
  if (sections.some((section) => !section.tasks)) return;
  const list = make("ul", "card-list", null);
  const row = make("li", "card-row", null);
  row.append(make("span", "card-text", NOTHING_ROW));
  list.append(row);
  const title = element.querySelector("h3");
  const notUpdated = element.querySelector(".card-not-updated");
  const after = notUpdated || title;
  if (after) after.after(list);
  else element.prepend(list);
}

/** Розділи картки: `{heading, list, tasks}` у порядку на екрані. */
function sectionsOf(element) {
  const sections = [];
  let heading = null;
  for (const child of element.children) {
    if (child.tagName === "H4") heading = child.textContent;
    else if (child.tagName === "UL") {
      sections.push({ heading, list: child, tasks: heading === TASKS_HEADING });
      heading = null;
    }
  }
  return sections;
}

/** Текст картки для 🔊 у форматі показу: «<заголовок>:», заголовки днів, «• <час> <назва>», «• весь день —
 * <назва>», «Задачі без часу:»; без подій — «<заголовок> в календарі нічого немає.». */
export function cardText(element) {
  const title = element.querySelector("h3")?.textContent ?? "";
  const lines = [];
  const tasks = [];
  let events = 0;
  for (const section of sectionsOf(element)) {
    const rows = [...section.list.children].map(rowParts).filter((row) => row.text !== NOTHING_ROW);
    if (section.tasks) {
      tasks.push(...rows.map((row) => `• ${row.text}`));
      continue;
    }
    if (!rows.length) continue;
    if (section.heading) lines.push(`${section.heading}:`);
    for (const row of rows) {
      events += 1;
      if (row.time === ALL_DAY) lines.push(`• ${ALL_DAY} — ${row.text}`);
      else if (row.time) lines.push(`• ${row.time} ${row.text}`);
      else lines.push(`• ${row.text}`);
    }
  }
  const head = events ? [`${title}:`, ...lines] : [`${title} в календарі нічого немає.`];
  return [...head, ...(tasks.length ? [`${TASKS_HEADING}:`, ...tasks] : [])].join("\n");
}

function rowParts(row) {
  const time = row.querySelector("span.card-time");
  const text = row.querySelector("span.card-text");
  return { time: time ? time.textContent : "", text: text ? text.textContent : "" };
}

/** Зайнятість: `true` — ще один запит у дорозі, `false` — один закінчився (не нижче нуля); кнопки рядків кожної
 * зареєстрованої картки сірі, поки хоч один у дорозі. */
export function setBusy(cards, busy) {
  inFlight = busy ? inFlight + 1 : Math.max(0, inFlight - 1);
  for (const [, entry] of cards) markBusy(entry.element);
}

function markBusy(element) {
  for (const button of element.querySelectorAll("button.card-press")) button.disabled = inFlight > 0;
}

/** Реєстр поточного читання 🔊: `abort` — як зупинити його, `null` — читання скінчилось. */
export function reading(abort) {
  abortReading = abort || null;
}

/** Зупинити 🔊, що читає (натиск рядка). */
export function stopReading() {
  const abort = abortReading;
  abortReading = null;
  if (abort) abort();
}

/** Рядок «Список зараз не вдалося оновити.» під заголовком картки — один, хоч би скільки збоїв. */
function markNotUpdated(element, make) {
  if (element.querySelector(".card-not-updated")) return;
  const line = make("p", "card-not-updated", NOT_UPDATED);
  const heading = element.firstChild;
  if (heading) heading.after(line);
  else element.append(line);
}

/** Одна сторожа на всі кнопки рядків: поки натиск чекає відповіді, другий нічого не шле (`null`). */
export function oneAtATime() {
  let busy = false;
  return (run) => {
    if (busy) return null;
    busy = true;
    const done = Promise.resolve().then(run);
    return done.finally(() => {
      busy = false;
    });
  };
}
