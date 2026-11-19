# Supersede package — tools-all, changed by the sealed contract find-document

Seam find-document: «`TOOLS` += `document_find`, `documents_list` у кінці»; «`assistant.handle_message` під прапорцем `settings/use_tools`: перед циклом `memory.refresh` (запис `memory/current`, коли текст змінився); системна підказка циклу — `_tools_system(calendar, now)` + «\n\nПам'ять асистента:\n{MEMORY.md}»». Шлях циклу тепер пише й `memory/current` (MEMORY.md), а маршрутизація — ні; система циклу має пам'ять.

- `tests/test_tools_all.py::test_seam2_through_the_loop_each_new_tool_reply_is_the_answer_without_the_route`
- `tests/test_tools_all.py::test_seam3_tools_are_the_previous_then_the_eight_in_order_each_without_parameters`
- `tests/test_tools_all.py::test_seam3_the_loop_is_given_every_tool_of_the_register`

Requested: rewrite the listed tests to the new contract (records compared without `memory/current`; `TOOLS` ends with
the two new tools); `uv run pytest -q` green.
