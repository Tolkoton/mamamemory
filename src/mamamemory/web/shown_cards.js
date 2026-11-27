// Намальовані картки, які сторінка може перемалювати на місці (row-press): реєстр карток з `source`, тіла
// запитів з `shown`, натиск рядка й перемальовування. Без `document` і мережі — елементи й побудову дає app.js.

const NOT_UPDATED = "Список зараз не вдалося оновити.";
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
    const built = buildCard(entry.card, make);
    shown.element.replaceChildren(...[...built.childNodes]);
    const speak = speakButton(entry.text);
    shown.speak.replaceWith(speak);
    shown.speak = speak;
  }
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
