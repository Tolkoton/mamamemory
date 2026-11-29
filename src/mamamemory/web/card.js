// card.js — відповідь розкладу чи задач карткою (agenda-card): заголовок, розділи, рядки з часом.
// `make(tag, className, text)` створює елемент (текст — лише через `textContent`) з методом `append`.

/** Корінь `div.card` з картки сервера: h3, на розділ — h4 (якщо є заголовок) і ul, на рядок — li зі span-ами. */
export function buildCard(card, make) {
  const root = make("div", "card", null);
  root.append(make("h3", "card-title", card.title));
  for (const section of card.sections) {
    if (section.heading) root.append(make("h4", "card-heading", section.heading));
    const list = make("ul", "card-list", null);
    for (const item of section.items) {
      const row = make("li", item.material_id ? "card-item" : item.task_id ? "card-task" : "card-row", null);
      // find-document: рядок файла — кнопка, що показує його (J-3 v2 S11).
      const body = item.material_id ? make("button", "card-row", null) : row;
      if (item.material_id) {
        body.dataset.materialId = item.material_id;
        row.append(body);
      }
      // redraw-all: рядок картки дня й тижня несе id задачі чи події, без кнопок.
      if (item.row_id) row.setAttribute("data-row-id", item.row_id);
      if (item.time) body.append(make("span", "card-time", item.time));
      body.append(make("span", "card-text", item.text));
      if (item.note) body.append(make("span", "card-note", item.note));
      // row-press: рядок «Задачі в списку» — дві кнопки; натиск ловить слухач картки (shown_cards.js).
      if (item.task_id) for (const [press, label] of PRESSES) row.append(pressButton(make, item, press, label));
      list.append(row);
    }
    root.append(list);
  }
  return root;
}

const PRESSES = [
  ["complete", "Зроблено"],
  ["delete", "Видалити"],
];

function pressButton(make, item, press, label) {
  const button = make("button", "card-press", label);
  button.setAttribute("data-press", press);
  button.setAttribute("data-task-id", item.task_id);
  button.setAttribute("data-title", item.text);
  return button;
}
