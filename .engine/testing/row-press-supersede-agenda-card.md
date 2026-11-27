# Supersede package — agenda-card, changed by the sealed contract row-press

Seam row-press (server): «`replies.CardItem.task_id: str | None = None` — лише рядки картки «Задачі в списку» (`schedule.tasks`). `replies.Card.source: dict[str, str] | None = None` — `{"kind": "tasks"}` для картки «Задачі в списку»».
What the listed tests hold that the contract changes: they compare the «Задачі в списку» card with a `Card(...)` built without `source` and with rows without `task_id`.

- `tests/test_agenda_card.py::test_seam1_and_seam2_the_card_reaches_the_reply_of_the_message`
- `tests/test_agenda_card.py::test_seam2_tasks_card_in_list_order_with_note_only_on_the_dated_task_and_none_otherwise`
- `tests/test_agenda_card_disputed.py::test_q1_none_fields_inside_the_card_are_kept_as_null`

Requested: rewrite the listed tests to the new contract — the stand-in calendars take the keyword `due` (and record it where the test checks writes) and `complete_task` returns `True` on success / `False` when the task is gone; or, for the card, the expected card carries `source={"kind": "tasks"}` and `task_id` on its rows. What each test is about stays; `uv run pytest -q` green.
