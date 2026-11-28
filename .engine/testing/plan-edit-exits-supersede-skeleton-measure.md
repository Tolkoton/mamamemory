# Supersede package — skeleton-measure, changed by the sealed contract plan-edit-exits

Seam plan-edit-exits (`.engine/slices/plan-edit-exits.md`, sealed 2026-11-28):
- «Після запису однієї події: `«Записала в календар: <день тижня>, <дата>, <початок>–<кінець> — <назва>.»` (рядок пропозиції без «Пропоную»), AC-3; кілька — рядок на кожну через «; »» — the bare «Записала в календар.» after a write with events becomes the report with the event rows (J-5#AC-3).
- «`reply_to.kind == "plan"` — у точці `PENDING_KINDS` (до циклу й `route`)…; `route` під `plan` більше не вибирає `yes` / `edit`: `allowed()` без гілки `plan`, `_route_prompt` без `on_plan` / `shown_titles`, гілки `_dispatch` 286-293 прибрано» — a phrase under a plan question goes to `planning.answer_plan`, not to the route.
- «`NOT_UNDERSTOOD_EDIT` = «Не зрозуміла правку. Скажіть, що змінити: час, назву чи прибрати.»», «Не виходить змінити …» on the second, «Добре, нічого не записую. Скажіть усе заново.» on the third; «ні» → «Добре, нічого не записую.» without a question.
- Exit criterion: «крім тих, що закріплюють стару поведінку, яку цей контракт міняє (текст `NOT_UNDERSTOOD_EDIT`, `route` під `plan` з `yes` / `edit`) — їх переписує той, хто пише тести контракту, з посиланням на цей рядок».

The listed tests fail on one of those changes (run each to see which):

- `tests/test_f1_skeleton_integration.py::test_S1_to_S3_session_gives_the_plan_its_account_its_own_google_credentials_and_its_store`
- `tests/test_f1_skeleton_integration.py::test_S3_to_S4_open_question_is_built_from_the_plan_draft`
- `tests/test_f1_skeleton_integration.py::test_AC1_install_from_chrome_and_any_google_account_signs_in_and_sees_only_its_own`
- `tests/test_f1_skeleton_integration.py::test_AC3_proposed_time_one_duration_question_yes_writes_once`
- `tests/test_f1_skeleton_integration.py::test_AC4_closed_midway_the_next_open_shows_the_unclosed_plan`

Requested: rewrite the listed tests to the new contract — keep what each one is about; expected texts after a write carry the event rows; a phrase under a plan goes through `answer_plan` (its words, `parse_edit` with `ANSWER_SCHEMA`); `uv run pytest -q` green. The helper `tests/voice_edits_world.py` (unsealed) already calls `answer_plan` and translates its fake's old edit answers into `ANSWER_SCHEMA`.
