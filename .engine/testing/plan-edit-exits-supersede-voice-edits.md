# Supersede package — voice-edits, changed by the sealed contract plan-edit-exits

Seam plan-edit-exits (`.engine/slices/plan-edit-exits.md`, sealed 2026-11-28):
- «Після запису однієї події: `«Записала в календар: <день тижня>, <дата>, <початок>–<кінець> — <назва>.»` (рядок пропозиції без «Пропоную»), AC-3; кілька — рядок на кожну через «; »» — the bare «Записала в календар.» after a write with events becomes the report with the event rows (J-5#AC-3).
- «`reply_to.kind == "plan"` — у точці `PENDING_KINDS` (до циклу й `route`)…; `route` під `plan` більше не вибирає `yes` / `edit`: `allowed()` без гілки `plan`, `_route_prompt` без `on_plan` / `shown_titles`, гілки `_dispatch` 286-293 прибрано» — a phrase under a plan question goes to `planning.answer_plan`, not to the route.
- «`NOT_UNDERSTOOD_EDIT` = «Не зрозуміла правку. Скажіть, що змінити: час, назву чи прибрати.»», «Не виходить змінити …» on the second, «Добре, нічого не записую. Скажіть усе заново.» on the third; «ні» → «Добре, нічого не записую.» without a question.
- Exit criterion: «крім тих, що закріплюють стару поведінку, яку цей контракт міняє (текст `NOT_UNDERSTOOD_EDIT`, `route` під `plan` з `yes` / `edit`) — їх переписує той, хто пише тести контракту, з посиланням на цей рядок».

The listed tests fail on one of those changes (run each to see which):

- `tests/test_voice_edits_disputed.py::test_Q1_route_prompt_names_the_edit_hint`
- `tests/test_voice_edits_planning.py::test_seam3_message_replying_to_the_plan_with_intent_edit_goes_to_edit_plan`
- `tests/test_voice_edits_planning.py::test_seam3_edit_not_understood_keeps_the_plan_and_its_fingerprint`
- `tests/test_voice_edits_planning.py::test_seam3_what_is_not_an_edit_is_still_other`

Requested: rewrite the listed tests to the new contract — keep what each one is about; expected texts after a write carry the event rows; a phrase under a plan goes through `answer_plan` (its words, `parse_edit` with `ANSWER_SCHEMA`); `uv run pytest -q` green. The helper `tests/voice_edits_world.py` (unsealed) already calls `answer_plan` and translates its fake's old edit answers into `ANSWER_SCHEMA`.
