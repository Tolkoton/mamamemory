# Supersede package — confirm-core, changed by the sealed contract row-press

Seam row-press (server): «`GoogleWork.complete_task(task_id: str, *, due: str = "") -> bool` — 404 — `False` (було `-> None`); `GoogleWork.delete_task(task_id: str, *, due: str = "") -> bool` — як був, плюс `due`. … Кожен виклик у робочому коді передає `due` явно, і кожен має свій тест поведінки: `actions._run` передає `item["due"]` і повертає результат; планування (`planning/__init__.py:971, 1104`) передає `task.get("origin_due", "")`».
What the listed tests hold that the contract changes: their stand-in calendars define `delete_task(task_id)` / `complete_task(task_id)` without the keyword `due` (the call now raises `TypeError`, seen as «Не вдалося змінити, спробуйте ще раз. …»), and `complete_task` returning `None` (now `bool`: `False` means «Вже немає «…».»).

- `tests/test_confirm_core.py::test_seam2_yes_no_yes_on_three_deletes_the_first_and_the_third`
- `tests/test_confirm_core.py::test_seam2_several_to_complete_reports_and_asks_the_next_in_one_reply`
- `tests/test_confirm_core.py::test_seam2_buttons_give_the_same_replies_and_deletes_as_words`
- `tests/test_confirm_core.py::test_yes_words_whole_phrase_after_case_punctuation_and_edge_spaces`
- `tests/test_confirm_core.py::test_repeat_words_give_the_same_question_and_change_nothing`
- `tests/test_confirm_core.py::test_seam3_previous_element_button_is_stale_and_changes_nothing`
- `tests/test_confirm_core.py::test_seam3_a_new_proposal_replaces_the_old_one`
- `tests/test_confirm_core.py::test_answer_pending_yes_by_word_runs_the_element_without_the_loop`
- `tests/test_confirm_core.py::test_seam4_already_gone_says_so`
- `tests/test_confirm_core.py::test_seam4_google_error_says_failed_with_the_same_question_then_yes_again_works`
- `tests/test_confirm_core.py::test_seam4_login_expired_and_missing_scopes_go_up`
- `tests/test_confirm_core.py::test_seam5_completed_after_yes`
- `tests/test_confirm_core.py::test_I1_no_delete_or_complete_reaches_google_without_yes_on_that_element`
- `tests/test_confirm_core_disputed.py::test_q3_punctuation_inside_the_phrase_is_dropped_too`

Requested: rewrite the listed tests to the new contract — the stand-in calendars take the keyword `due` (and record it where the test checks writes) and `complete_task` returns `True` on success / `False` when the task is gone; or, for the card, the expected card carries `source={"kind": "tasks"}` and `task_id` on its rows. What each test is about stays; `uv run pytest -q` green.
