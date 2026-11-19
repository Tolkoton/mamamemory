# Supersede package — confirm-core, changed by the sealed contract confirm-edit (F6 S4)

Seam confirm-edit: «Інструменти (у `TOOLS`), лише пропонують: `calendar_edit(title, new_start_local, new_day)` …;
`tasks_edit(title, new_day)` …». `TOOLS` тепер = READ_TOOLS + tasks_delete, tasks_complete, calendar_delete,
calendar_edit, tasks_edit.

- `tests/test_confirm_core.py::test_tools_are_the_read_tools_and_the_three_proposing_tools_and_the_loop_gets_them`

Requested: rewrite the listed test to the new contract; `uv run pytest -q` green.
