# Supersede package — action-ui, changed by the sealed contract task-names

Seam task-names: «Кожне `_run`, що повернуло `True`, додає 1 до `"changed"` пропозиції. Остання відповідь на «ні» (будь-яке
слово з `NO`) на останньому елементі, коли `changed` > 0, — «Добре, «T» лишаю.» (T — назва цього елемента) замість «Добре,
нічого не змінюю.» (J-2 S8, J-2#AC-24, рішення власника А)». Exit criterion task-names: «supersede: … 
`tests/test_action_ui.py::test_I2_no_element_skipped_without_a_question_and_no_report_contradicts_google` (після
видаленого «тест 1» останнє «ні» на «тест 3» — «Добре, «тест 3» лишаю.», не «Добре, нічого не змінюю.»)».

- `tests/test_action_ui.py::test_I2_no_element_skipped_without_a_question_and_no_report_contradicts_google`

Requested: rewrite the listed test to the new contract — only the assert after the final «ні» on element 3 changes (to
«Добре, «тест 3» лишаю.»: «тест 1» was deleted earlier in this proposal); every other assert stays; `uv run pytest -q`
green.
