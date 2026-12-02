// stale.js — старе питання в історії не обманює (F6 S5 action-ui): кнопки сіріють, «Питання вже не діє.»;
// поки «так» виконується — «Видаляю…» / «Позначаю…» / «Переношу…» / «Змінюю…» (rename-core).

const ACTIONS = [
  ["Видалити", "Видаляю…"],
  ["Позначити", "Позначаю…"],
  ["Перенести", "Переношу…"],
  ["Змінити", "Змінюю…"],
];

/** Що зараз виконується — за першим із дієслів у тексті питання (звіт чи збій перед ним не заважають). */
export function pendingText(questionText) {
  // Пропозиція плану («… Записати?», plan-edit-exits AC-3) — раніше за дієслова в назвах задач.
  if (questionText.trim().endsWith("Записати?")) return "Записую…";
  // Дієслово питання — не всередині назви в «…» (rename-core: «Котрий «Змінити масло»?» — не «Змінюю…»).
  const outside = questionText.replace(/«[^«»]*(«[^«»]*»[^«»]*)*»/g, (quoted) => " ".repeat(quoted.length));
  let found = null;
  for (const [verb, doing] of ACTIONS) {
    const at = outside.indexOf(verb);
    if (at !== -1 && (found === null || at < found.at)) found = { at, doing };
  }
  return found ? found.doing : "Зачекайте…";
}

/** Живі кнопки попереднього повідомлення — сірі й недоступні; примітка «Питання вже не діє.» чи `null`. */
export function retire(elements, make) {
  const live = elements.filter((element) => element.isConnected !== false);
  if (live.length === 0) return null;
  for (const element of live) {
    element.disabled = true;
    if (element.classList) element.classList.add("stale");
    else element.className = `${element.className || ""} stale`.trim();
  }
  return make("p", "stale-note", "Питання вже не діє.");
}
