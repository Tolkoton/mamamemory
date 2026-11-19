# Supersede package — tools-loop, changed by the sealed contract find-document

Seam find-document: «`TOOLS` += `document_find`, `documents_list` у кінці»; «`assistant.handle_message` під прапорцем `settings/use_tools`: перед циклом `memory.refresh` (запис `memory/current`, коли текст змінився); системна підказка циклу — `_tools_system(calendar, now)` + «\n\nПам'ять асистента:\n{MEMORY.md}»».

- `tests/test_tools_loop_flag.py::test_seam2_with_the_flag_and_no_reply_to_the_tool_reply_is_the_answer`

Requested: rewrite the listed test to the new contract; `uv run pytest -q` green.
