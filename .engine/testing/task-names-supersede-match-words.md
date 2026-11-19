# Supersede package — match-words, changed by the sealed contract task-names

Seam task-names: «`tools._propose_tasks` (`tasks_delete`, `tasks_complete`): … немає й таких — назва в «не знайдені» (без
повторів…)» і «`actions.propose(context, kind, items, missing=[…])` … Питання про перший елемент … несе «Не знайшла «A».»
… перший елемент не здогадка — «Не знайшла …», далі префікс, як був, далі питання». Exit criterion task-names: «supersede:
`tests/test_match_words.py::test_seam3_every_name_is_searched_and_nothing_found_by_any_is_not_found_of_title`
(«бухгалтер» тепер у «Не знайшла «бухгалтер».» перед «Позначити «Тестовий таск» виконаною (1 з 2)?»)».

- `tests/test_match_words.py::test_seam3_every_name_is_searched_and_nothing_found_by_any_is_not_found_of_title`

Requested: rewrite the listed test to the new contract — the first assert becomes «Не знайшла «бухгалтер». Позначити
«Тестовий таск» виконаною (1 з 2)?» (the rest of the test, the three «nobody» cases with `not_found("бухгалтер")`,
stays as it is: no name found by any search and no guess → `_not_found` as before); `uv run pytest -q` green.
