// Contract test of the slice action-ui (web/stale.js) that waited for the slice planner's answer to Q1.
// The planner chose the other reading (testing ledger, 2026-11-15T15:01:58Z): not the start of the whole text —
// the question itself counts, the word «Видалити» / «Позначити» / «Перенести» anywhere in the text; a report of
// the previous element or «Не вдалося змінити…» before the question does not get in the way.
// Rewritten by a fresh slice tester from the sealed contract .engine/slices/action-ui.md and that answer, without the code.
import { test } from "node:test";
import assert from "node:assert/strict";

import { pendingText } from "./stale.js";

test("q1_the_question_after_a_report_or_a_failure_still_names_the_action", () => {
  // The planner's own two examples.
  assert.equal(pendingText("Видалила «тест 1». Видалити «тест 2» (2 з 3)?"), "Видаляю…");
  assert.equal(pendingText("Не вдалося змінити, спробуйте ще раз. Видалити задачу «aSXSA»?"), "Видаляю…");
  // The same rule for the other two words.
  assert.equal(pendingText("Позначила «Купити ліки». Позначити «Подзвонити лікарю» (2 з 2) виконаною?"), "Позначаю…");
  assert.equal(
    pendingText("Не вдалося змінити, спробуйте ще раз. Перенести «Лікар» з вівторка 10 листопада, 14:00 на четвер 12 листопада, 10:00?"),
    "Переношу…",
  );
});
