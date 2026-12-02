// Builder's contract test of the slice rename-core, Seam 7: the question «Змінити назву …?» shows «Змінюю…»
// while «так» runs, even when the title itself holds another verb.
import { test } from "node:test";
import assert from "node:assert/strict";

import { pendingText } from "./stale.js";

test("seam7_rename_question_shows_zminiuiu_even_with_another_verb_in_the_title", () => {
  assert.equal(pendingText("Змінити назву «Перенести бульбу» на «Перенести бульбу, завтра»?"), "Змінюю…");
  assert.equal(pendingText("Змінити назву лише цього разу: «Видалити спам» на «Видалити спам, x»?"), "Змінюю…");
});
