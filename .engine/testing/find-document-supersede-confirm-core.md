# Supersede package — confirm-core, changed by the sealed contract find-document

Seam find-document: «`TOOLS` += `document_find`, `documents_list` у кінці»; «`assistant.handle_message` під прапорцем `settings/use_tools`: перед циклом `memory.refresh` (запис `memory/current`, коли текст змінився); системна підказка циклу — `_tools_system(calendar, now)` + «\n\nПам'ять асистента:\n{MEMORY.md}»».

- `tests/test_confirm_core.py::test_tools_are_the_read_tools_and_the_proposing_tools_and_the_loop_gets_them`

Requested: rewrite the listed test to the new contract; `uv run pytest -q` green.
