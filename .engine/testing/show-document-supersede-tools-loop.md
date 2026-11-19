# Supersede package — tools-loop, changed by the sealed contract show-document (F6 S6)

Seam show-document: «`assistant`: `TOOLS_RULE` = «викликай інструмент, лише коли фраза про календар, список задач чи
документ справи; інакше нічого не відповідай»». Старе правило («…про календар чи список задач…») більше не стоїть у
системній підказці циклу.

- `tests/test_tools_loop_disputed.py::test_q1_system_holds_the_rule_word_for_word`

Seam show-document також: «`TOOLS` += `case_show_material`» — `TOOLS` тепер = READ_TOOLS + tasks_delete,
tasks_complete, calendar_delete, calendar_edit, tasks_edit, case_show_material.

- `tests/test_tools_loop_flag.py::test_seam2_with_the_flag_and_no_reply_to_the_tool_reply_is_the_answer`

Requested: rewrite the listed test to the new contract (the new rule word for word in `system`); `uv run pytest -q` green.
