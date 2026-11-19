# Supersede package — tools-loop, changed by the sealed contract confirm-edit (F6 S4)

Seam confirm-edit: «Інструменти (у `TOOLS`), лише пропонують: `calendar_edit(title, new_start_local, new_day)` …;
`tasks_edit(title, new_day)` …». `TOOLS` тепер = READ_TOOLS + tasks_delete, tasks_complete, calendar_delete,
calendar_edit, tasks_edit.

- `tests/test_tools_loop_flag.py::test_seam2_with_the_flag_and_no_reply_to_the_tool_reply_is_the_answer`

Requested: rewrite the listed test to the new contract; `uv run pytest -q` green.
