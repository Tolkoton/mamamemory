# Supersede package — confirm-core, changed by the sealed contract tools-all (F6 S7)

Seam tools-all: «`TOOLS` = попередні (READ_TOOLS, tasks_delete, tasks_complete, calendar_delete, calendar_edit,
tasks_edit, case_show_material) + `tasks_add, plan_week, case_note, case_move, case_recall, journal_working_on,
journal_ask, help` у цьому порядку».

- `tests/test_confirm_core.py::test_tools_are_the_read_tools_and_the_proposing_tools_and_the_loop_gets_them`

Requested: rewrite the listed test to the new contract; `uv run pytest -q` green once the slice is built.
