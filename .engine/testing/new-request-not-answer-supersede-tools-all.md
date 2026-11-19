# Supersede package — tools-all, changed by the sealed contract new-request-not-answer

Seam new-request-not-answer: «`assistant.handle_message`: `replace_asking = True` з першого рядка … кожен `new_task` /
`plan_week`, який маршрутизує `handle_message`, — нова задача не у відповідь на питання чернетки: кидає чернетку «питаю»
(`start`, `abandoned`)» і «`tools._start` (`tasks_add`, `plan_week`): `replace_asking=True`». «Замінює з tools-all:
«`replace_asking=False`» для `tasks_add`, `plan_week` (I1, Broken by «`replace_asking=True`»)». Exit criterion — supersede
дослівно: `tests/test_tools_all.py::test_I2_without_the_flag_no_tool_runs_and_the_reply_is_as_before` (для `tasks_add` над
чернеткою «питаю» — питання про нову задачу «купити хліб», не старе «Скільки часу займе «подзвонити нотаріусу»?»).

- `tests/test_tools_all.py::test_I2_without_the_flag_no_tool_runs_and_the_reply_is_as_before` — у сцені «all» чернетка
  «питаю» питає «Скільки часу займе «подзвонити нотаріусу»?»; маршрутизатор `new_task` на «додай задачу купити хліб»
  тепер кидає цю чернетку: очікуване `I2_EXPECTED["tasks_add"]` — питання про «купити хліб» (без часу — «Коли «купити
  хліб»? Скажіть день і годину.»), а не старе питання тривалості. Решта тесту (жоден інструмент не кличеться без
  прапорця, маршрутизатор кличеться, інші інструменти й «так» на неактуальний план) — як була.

Requested: rewrite the listed test to the new contract; `uv run pytest -q` green once new-request-not-answer is built.
