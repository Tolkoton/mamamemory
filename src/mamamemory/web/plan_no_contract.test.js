// Contract tests of the slice plan-edit-exits on the page: «Записую…» while «так» of a proposal writes.
// Written by the slice tester from the sealed contract `.engine/slices/plan-edit-exits.md`, without the code.
import { test } from "node:test";
import assert from "node:assert/strict";

import { pendingText } from "./stale.js";

test("pending_text_of_a_proposal_is_writing_even_with_a_verb_in_a_title", () => {
  assert.equal(pendingText("Пропоную: четвер, 12 листопада, 11:00–12:00 — Зустріч з Ганною. Записати?"), "Записую…");
  assert.equal(pendingText("Пропоную: четвер, 12 листопада, 11:00–12:00 — Перенести шафу. Записати?"), "Записую…");
  assert.equal(
    pendingText("Пропоную:\nчетвер, 12 листопада, 11:00–12:00 — Видалити старі фото\nчетвер, 12 листопада, 15:00–15:30 — Позначити межу\nЗаписати?"),
    "Записую…",
  );
  // Other questions keep their own words.
  assert.equal(pendingText("Перенести «Лікар» з вівторка 10 листопада, 14:00 на четвер 12 листопада, 10:00?"), "Переношу…");
});
