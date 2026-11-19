// Disputed contract test of the slice action-ui (web/stale.js): it depends on the question Q3 to the contract
// and is sealed only after the slice planner's answer.
// Written by the slice tester from the sealed contract .engine/slices/action-ui.md and the answer to Q1, without the code.
import { test } from "node:test";
import assert from "node:assert/strict";

import { pendingText } from "./stale.js";

// Q3: with the word looked for anywhere in the text (answer to Q1), a title may hold another of the three words.
// Reading taken: the word that comes first in the text is the question's own action — the verb stands before the
// title in «Позначити «…» виконаною?», «Видалити «…»?», «Перенести «…» …?».
test("q3_the_first_of_the_words_in_the_text_names_the_action", () => {
  assert.equal(pendingText("Позначити «Видалити старі фото» виконаною?"), "Позначаю…");
  assert.equal(pendingText("Перенести «Видалити зуб» з вівторка 10 листопада, 14:00 на четвер 12 листопада, 10:00?"), "Переношу…");
  assert.equal(pendingText("Видалила «тест 1». Видалити «Перенести шафу» (2 з 2)?"), "Видаляю…");
});
