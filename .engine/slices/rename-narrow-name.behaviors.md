# rename-narrow-name — behaviours (builder, point (a) NOT A RISK)

Sealed contract: `.engine/slices/rename-narrow-name.md`. Tests: `tests/test_rename_narrow_name.py` (server, through the
tool, `actions` and the HTTP app), `src/mamamemory/web/rename_narrow_name.test.js` (page). Invariants I1–I3 get one
test each, named `test_I<n>_…`.

## Step 0 — scope
- Seam: Seams 1–5 of the contract (`propose_rename(…, ask=…)`, `rename` schema + sentence, `parse_answer`, the
  answer / expiry / `touch` / `Question.expires_in_s`, the page deadline). External dependency: the loop and the
  narrow model (`AI.generate_json`), Google through `GoogleWork` — both faked in tests as in rename-core; spikes
  cover the real model.
- Not done here: S3b's stages; «Скасувати» / 10 minutes under other questions; page-side offline «Скасувати»; S1's
  texts and confirm stage; other tools' descriptions.
- Conventions: `tests/rename_core_world.py` (RenameGoogle, RenameApp, ScriptAI); page tests in `src/mamamemory/web/*.test.js`
  run by `tests/test_e2e_seam.py`; frozen dataclasses; mypy strict.

## Behaviours
- B1 «допиши до лікаря» (`rename(title, ask="append")`, no text) → «Що дописати до «Лікар»?» with
  `choices == ["Скасувати"]`, `question.expires_in_s == 600`, nothing written, proposal at `rename_text` with
  `shown_at`. Same for `ask="new_title"` → «Скажіть нову назву для «…».», stage `rename_name` (AC-60). And «перейменуй це» (`title` from the exchanges, `ask`) → the same. B1 + B10
  run through the HTTP app (AC-60).
- B2 by time (HTTP app, with B10 / B11 / B13 — AC-58): the day card, `rename(at_time="16:00", ask="append")` → «Що дописати до «Sam read doc, esg marking
  page»?» (title read from Google now; `missed` prefix kept as S1).
- B2a the item gone or completed in Google when the narrow question would be shown (single item, and after the choice)
  → S1's «Вже немає «…».» / «Вже виконано «…».», no narrow stage, nothing written.
- B3 two items + `ask` → S1's choice; the pick → the narrow question (not the confirm).
- B4 a text and `ask` together → S1's confirm with the text (ask ignored); no text and no / invalid `ask` → `NO_SUBJECT`.
- B5 the `rename` declaration: schema property `ask` (enum append/new_title, its description verbatim); the sentence verbatim just before the
  cannot-do sentence, which stays last.
- B6 `parse_answer` stop words (STOP = NO ∪ …, «ні, не треба» included) → `stop`; repeat words → `repeat`; neither
  makes a model call; otherwise `generate_json` is called with the key `"parse_rename"` and the spike's prompt
  (and `config.DEFAULT_MODELS["parse_rename"]` is gemini-3.8-flash low).
- B7 `parse_answer` model `text` → the phrase without fillers (Seam F cases); nothing left → `repeat`.
- B8 `parse_answer` model `other` → `other`.
- B9 `parse_answer` model raises or answers neither → `text` (fillers stripped), one log line `ParseRenameFailed`.
- B10 answer `text` → S1's «Змінити назву «…» на «…»?» (append: «<old>, X»; new_title: capitalised Y), new question
  id, nothing written (AC-58, AC-60).
- B11 answer `stop` (voice) and «Скасувати» (`/api/action/answer`) → «Добре, нічого не змінюю.», proposal gone,
  nothing written.
- B12 answer `repeat` five times → each the same question with the example, proposal alive, `shown_at` moved; then a
  text → the confirm.
- B13 answer `other` (voice, «Подзвонити Вольфу завтра») → the proposal gone, the phrase answered by the loop as
  without a question; nothing renamed.
- B14 expiry (HTTP app — AC-62 server side): 599 s → answered; 600 s → voice phrase new (proposal gone), button `NOT_ACTUAL`; a re-ask resets.
- B15 `/api/speak` with `question_id` = the narrow question at < 600 s → `shown_at` moved (the answer at 1000 s
  counts after a 🔊 at 500 s); another id, an expired question (🔊 at 650 s) → nothing; the audio as before.
- B16 `Question.expires_in_s` in JSON only for the narrow question; every other reply's `question` unchanged; a `reply_to` carrying `expires_in_s` is accepted by
  `/api/message`.
- B17 a press in a card while the narrow question is live → the narrow proposal is gone (a later phrase is new).
- B18 eval: `expect.args_empty` in `loop` judging; kind `rename_answer` (judge + replay); `scripts/build_rename_narrow_eval.py`
  → `evals/rename-narrow.jsonl` (10 loop + 33 rename_answer cases).
- P1 page: the deadline passes (timer) → that question's buttons grey with «Питання вже не діє.», the next send has
  no `reply_to`; `visibilitychange` after a clock jump → the same.
- P2 page: a newer reply clears the deadline — the confirm stays `reply_to` past the old deadline.
- P3 page: 🔊 ok with `question_id` moves the deadline; a failed 🔊 does not; 🔊 under a greyed question does not
  un-grey it.
- P4 page: an offline send under the live narrow question → «Немає інтернету. Спробуйте, коли з'явиться.», buttons
  enabled, `reply_to` kept, deadline unchanged; the field's text untouched on expiry, 🔊 and offline.
- P5 page: «Скасувати» stops reading, discards recognised text waiting for ➤, stops and discards a recording, then
  sends the press.
- I1 no answer under a narrow question writes to Google (every branch of B10–B15, B17).
- I2 nothing she sends ≥ 600 s after the last live showing counts as the answer (voice and button, with 🔊 edges).
- I3 the text taken from a narrow answer never begins or ends with a filler (any case, any punctuation around it).

## Build log (RED → GREEN, 2026-12-02)
- B1 RED (`NO_SUBJECT` — no `ask` yet) → GREEN: `Question.expires_in_s`, `tools._ask`, `propose_rename(ask=)`,
  `_rename_confirm` → `_ask_narrow` / `_narrow_question`. B1b green with it.
- B2a: green at once — S1's `_rename_confirm` already says «Вже немає / Вже виконано» before the narrow branch (pin).
- B3 RED (the choice went to the confirm with «»: `_answer_rename` had no `now`) → GREEN: `now`, `ai` threaded.
- B4: green at once (B1's `_ask` gate). B5 RED (`KeyError: 'ask'`) → GREEN: schema + sentence before ADD_TO.
- B6 RED (`parse_answer` missing) → GREEN: STOP / AGAIN, `_classify`, `_parse_prompt`, `parse_rename` model.
- B7 / I3 RED (fillers kept) → GREEN: `_without_fillers`, `_is_filler`. B8 green with B6.
- B9 RED (`RuntimeError: down` raised) → GREEN: `_classify` catches, `_parse_failed`; refactor: odd answer logged.
- B10 RED (`None`) → GREEN: `_answer_narrow` text branch. B11 RED (confirm with «») → GREEN: stop branch, `labels()`.
- B12 RED (confirm) → GREEN: repeat → `_ask_narrow(again=True)`. B13 RED (confirm) → GREEN: other branch.
- B14 / I2 RED (answered at 600 s) → GREEN: `_expired`. B15 RED → GREEN: `actions.touch`, `/api/speak` `question_id`.
- B16 RED (`expires_in_s` in every question) → GREEN: `_reply_json` drops a `None`. B17: green at once (pin).
- B2 (HTTP, AC-58) and the prefix case: green with B1–B13. I1: green (all branches write nothing).
- B18 RED (dataset refused `args_empty`) → GREEN: `dataset` / `eval_run` kind `rename_answer`, `args_empty`;
  `scripts/build_rename_narrow_eval.py` → `evals/rename-narrow.jsonl` (43).
- Page: P1–P4 RED (no `narrow.js`) → GREEN; speak `question_id` RED → GREEN (`speak.js` options); P5 / expired RED
  (unknown events) → GREEN (`voice_state` `cancel`, `expired`); `app.js` wiring; `/narrow.js` served (test).
- Superseded by the tester (sealed by other slices): `test_f8_eval_integration.py::test_s2_to_s3_…` (seed kinds),
  `test_rename_core_contract.py::test_rename_is_in_the_register_with_its_five_arguments` (six arguments).
- `test_dialog_web.py` (sealed, text of `app.js`) kept green by keeping `renderMine(…)` then `message(…)` inline.
- Overseer gaps (PASS 20261202T230843Z-0b9918): test_I3 free-standing «…» RED (`… розказати Сему`) → GREEN (marks next to a stripped filler go with it); AC-60 through the HTTP app — green at once.
