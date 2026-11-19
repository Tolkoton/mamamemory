# Supersede package — tools-loop, changed by the sealed contract tools-all (F6 S7)

Seam tools-all: «`TOOLS` = попередні (…, case_show_material) + `tasks_add, plan_week, case_note, case_move, case_recall,
journal_working_on, journal_ask, help` у цьому порядку» і «`assistant.TOOLS_RULE` = «викликай інструмент, коли фраза
просить одне з того, що вміють інструменти; коли фраза двозначна чи ні про що з цього — нічого не відповідай»».

- `tests/test_tools_loop_disputed.py::test_q1_system_holds_the_rule_word_for_word`
- `tests/test_tools_loop_flag.py::test_seam2_with_the_flag_and_no_reply_to_the_tool_reply_is_the_answer`

Requested: rewrite the listed tests to the new contract; `uv run pytest -q` green once the slice is built.
