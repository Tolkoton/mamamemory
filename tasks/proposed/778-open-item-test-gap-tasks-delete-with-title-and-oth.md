# 778 — Брак тесту (overseer): tasks_delete with title «Купити мило» and other_titles [«купити мило мамі»] over all_four() (a full match first, then a name that only guesses the same task) asserts one element whose guess_for is []

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-tasks-delete-with-title-and-other-titles-over-all-four-a-ful-00a47b6d

## Що сталося
Overseer прийняв юніт `-|-|unit 1` (PASS, запит `20261119T113356Z-35545f`) і знайшов брак тесту: an _add_guess that appends the name whenever the task is already in found (`else:` instead of `elif found[task.id][1]:`) turns a fully found task into a guess when the guessing name comes after the full one. I tried this mutant on a copy: all 120 tests of test_task_names, the disputed file, action_ui, match_words, confirm_core and tools_all still pass, because test_seam1_no_task_twice_a_full_match_is_no_guess_and_one_element_for_two_guessing_names and Q3 try only the order guess-then-full Де: `tests/test_task_names.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-11-19T11:41:04Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «tasks_delete with title «Купити мило» and other_titles [«купити мило мамі»] over all_four() (a full match first, then a name that only guesses the same task) asserts one element whose guess_for is [] and the question «Видалити задачу «Купити мило»?», not «Може, «Купити мило»? Видалити її?»»: тест червоніє на тому, що описано вище (an _add_guess that appends the name whenever the task is already in found (`else:` instead of `elif found[task.id][1]:`) turns a fully found task into a guess when the guessing name comes after the full one. I tried this mutant on a copy: all 120 tests of test_task_names, the disputed file, action_ui, match_words, confirm_core and tools_all still pass, because test_seam1_no_task_twice_a_full_match_is_no_guess_and_one_element_for_two_guessing_names and Q3 try only the order guess-then-full), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
