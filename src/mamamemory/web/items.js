// items.js — одна функція малює елемент відповіді за його видом, станом і діями (картка 21).
// Джерело: docs/architecture.md — «Спільні домовленості» («Хід і відповідь»: елемент `{id, kind, state, text, rows?,
// actions, speech}`, рядок `{id, text, actions}`, кнопка `{id, label, verb}`), 2.12 «Екран» (одна функція малює
// елемент; кнопки приходять із сервера; рядки-кнопки в картці «Папки й файли» і у виборі; ✓ ✗ невеликі, праворуч від
// назви — «✓ ✗ праворуч» [власник, 2026-12-03]; лише textContent), 2.7 (`guide()` — «Що я вмію» вгорі); docs/journeys/
// J-3-pokazaty-dokument.md S5 (кожен документ натискається), S11 (рядок файла — велика кнопка, заголовок папки не
// натискається). Своїх слів і своїх кнопок тут немає. Обробку натиску будує наступна картка.
// Картка 22: `document` — фото чи підпис і «Відкрити на весь екран» малює `documentNodes` з plus.js (J-3 S3).
// Картка 29: під кожним елементом з непорожнім `speech` — 🔊 з speak.js (2.12, E-68; J-1 крок 7).
// Картка 32: `menu` — текст і великі кнопки з `actions` тим самим шляхом натиску; «Файл» спершу відкриває вибір
// файла `pickFile` з plus.js, як ＋ (2.12 «меню «Додати / Показати»»; J-6 S3–S5, 4b, AC-7).
// Картка 36л: «Друкувати» на картці списку задач — єдина кнопка без дії на сервері: телефон сам відкриває вікно друку
// цієї картки (2.12 «Що робить», «Хід і відповідь»; «Так, додавай друкувати.» [власник, 2027-01-01]).

import { showGuide } from "./app.js";
import { documentNodes, pickFile } from "./plus.js";
import { speakButton } from "./speak.js";

/** Дія «Файл» меню — як `FILE` у src/mamamemory/talk/turn.py (картка 32). */
const MENU_FILE = "file";

/** Дія «Друкувати» картки списку задач — як `PRINT` у src/mamamemory/plans/cards.py (картка 36л). Натиск не йде на
 *  сервер і не стає реплікою: позначка `printing` на картці й на `body`, системне вікно друку, позначка знімається на
 *  `afterprint` (2.12, «Хід і відповідь»). */
const PRINT = "print";

/** Друк лише цієї картки: `@media print` в app.css лишає на папері позначений елемент (картка 36л). */
function printItem(node) {
  const clear = () => {
    node.classList.remove("printing");
    document.body.classList.remove("printing");
  };
  window.addEventListener("afterprint", clear, { once: true });
  node.classList.add("printing");
  document.body.classList.add("printing");
  window.print();
}

/** Кнопка дії: підпис — `label`; елемент не живий — сіра й `disabled`. */
function button(action, live, className, onPress) {
  const node = document.createElement("button");
  node.type = "button";
  node.className = className;
  node.textContent = action.label;
  node.dataset.action = action.id;
  node.disabled = !live;
  node.addEventListener("click", onPress);
  return node;
}

/** Абзац з текстом і класом. */
function paragraph(text, className) {
  const node = document.createElement("p");
  node.className = className;
  node.textContent = text;
  return node;
}

/** Рядок картки чи вибору: одна дія — весь рядок одна велика кнопка з текстом рядка; кілька — назва й невеликі
 *  кнопки праворуч; без дій — простий текст (заголовок папки). */
function drawRow(item, row, live, onAction) {
  const actions = row.actions || [];
  const press = (action) => () => {
    if (onAction) onAction(item, row, action);
  };
  if (actions.length === 1) {
    const node = button(actions[0], live, "row-button", press(actions[0]));
    node.textContent = row.text;
    node.dataset.row = row.id;
    return node;
  }
  if (actions.length === 0) {
    const node = paragraph(row.text, "row-plain");
    node.dataset.row = row.id;
    return node;
  }
  const node = document.createElement("div");
  node.className = "row";
  node.dataset.row = row.id;
  const buttons = document.createElement("span");
  buttons.className = "row-actions";
  buttons.append(...actions.map((action) => button(action, live, "row-small", press(action))));
  node.append(paragraph(row.text, "row-text"), buttons);
  return node;
}

/** Елемент відповіді → DOM-вузол; `guide` у розмові нічого не малює (`null`), а розгортає «Що я вмію» вгорі.
 *  Натиск кнопки елемента кличе `onAction(item, null, action)`, кнопки рядка — `onAction(item, row, action)`. */
export function drawItem(item, onAction) {
  if (item.kind === "guide") {
    showGuide(item.text);
    return null;
  }
  const live = item.state === "live";
  const node = document.createElement("div");
  node.className = `item ${item.kind}`;
  node.dataset.id = item.id;
  node.dataset.kind = item.kind;
  node.dataset.state = item.state;
  // крок питання, який бачив екран, — для натиску й ➤ (2.12, 4.2; картка 36і)
  if (Number.isInteger(item.step)) node.dataset.step = String(item.step);
  if (item.kind === "card") {
    node.append(paragraph(item.text, "item-title"));
  } else if (item.kind === "notice") {
    node.append(paragraph(item.text, "notice-text"));
  } else if (item.kind === "document") {
    node.append(...documentNodes(item));
  } else {
    node.append(paragraph(item.text, "item-text"));
  }
  if (item.kind === "card" || item.kind === "choice") {
    const rows = document.createElement("div");
    rows.className = "rows";
    rows.append(...(item.rows || []).map((row) => drawRow(item, row, live, onAction)));
    node.append(rows);
  }
  const actions = item.actions || [];
  if (actions.length) {
    const buttons = document.createElement("div");
    buttons.className = "actions";
    buttons.append(
      ...actions.map((action) =>
        button(action, live, "action", () => {
          // «Друкувати» на картці списку задач: вікно друку телефона, без сервера (картка 36л; 2.12)
          if (item.kind === "card" && action.id === PRINT) {
            printItem(node);
            return;
          }
          // «Файл» у меню: спершу вибір файла, як ＋, далі звичайний натиск (картка 32; J-6 4b)
          if (item.kind === "menu" && action.id === MENU_FILE) pickFile();
          if (onAction) onAction(item, null, action);
        }),
      ),
    );
    node.append(buttons);
  }
  const speak = speakButton(item.speech);
  if (speak) node.append(speak);
  return node;
}
