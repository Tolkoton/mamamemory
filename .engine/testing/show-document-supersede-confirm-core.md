# Supersede package — confirm-core, changed by the sealed contract show-document (F6 S6)

Seam show-document: «`tools.case_show_material` … `TOOLS` += `case_show_material`». `TOOLS` тепер = READ_TOOLS +
tasks_delete, tasks_complete, calendar_delete, calendar_edit, tasks_edit, case_show_material.

- `tests/test_confirm_core.py::test_tools_are_the_read_tools_and_the_proposing_tools_and_the_loop_gets_them`

Requested: rewrite the listed test to the new contract; `uv run pytest -q` green.
