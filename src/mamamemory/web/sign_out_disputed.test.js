// Disputed contract test of web/help.js for the slice sign-out, written by the slice tester from the sealed
// contract `.engine/slices/sign-out.md`, without the code. It takes one reading of a line that can be read
// two ways and names its question (Q3 of the tester's hand-in); sealed only after the planner's answer.
import { test } from "node:test";
import assert from "node:assert/strict";

import { signOutQuestion } from "./help.js";

// Q3: «без адреси (`null`, порожньо) — «Вийти з акаунта? …»». `loadGuide` gives `{text}` with no `email` when
// the body has none, so the address the window gets is then `undefined`: the reading taken — `undefined` is
// «без адреси» too, not the word "undefined" in the question.
test("Q3_sign_out_question_of_undefined_is_the_question_without_an_address", () => {
  assert.equal(
    signOutQuestion(undefined),
    "Вийти з акаунта? Ваші справи й файли залишаться; щоб повернутися, треба буде знову увійти через Google.",
  );
});
