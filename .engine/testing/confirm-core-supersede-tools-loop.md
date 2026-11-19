# Supersede package — tools-loop, changed by the sealed contract confirm-core (F6 S3a)

Seam confirm-core: «`TOOLS = READ_TOOLS + [tasks_delete, tasks_complete, calendar_delete]`; `handle_message` під
прапорцем кличе цикл з `TOOLS`.» Тест tools-loop чекає `READ_TOOLS` у виклику `run_tools`.

- `tests/test_tools_loop_flag.py::test_seam2_with_the_flag_and_no_reply_to_the_tool_reply_is_the_answer`

Requested: rewrite the listed test to the new contract; `uv run pytest -q` green.
