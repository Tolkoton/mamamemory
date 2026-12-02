// Contract tests of the slice rename-core, Seam 7: `pendingText` of web/stale.js for «Змінити назву …?».
// Written by the slice tester from the sealed contract .engine/slices/rename-core.md, without the code.
import { test } from "node:test";
import assert from "node:assert/strict";

import { pendingText } from "./stale.js";

test("seam7_rename_question_is_changing", () => {
  assert.equal(pendingText("Змінити назву «Перенести бульбу» на «Перенести бульбу, завтра»?"), "Змінюю…");
  assert.equal(pendingText("Змінити назву лише цього разу: «Йога» на «Йога, килимок»?"), "Змінюю…");
});

test("seam7_the_verb_is_the_start_of_the_question_not_anywhere_in_the_title", () => {
  assert.equal(pendingText("Видалити «Змінити масло»?"), "Видаляю…");
  assert.equal(pendingText("Перенести «Змінити шини» з вівторка 10 листопада, 14:00 на четвер 12 листопада, 10:00?"), "Переношу…");
  assert.equal(pendingText("Котрий «Змінити масло»?"), "Зачекайте…");
});
