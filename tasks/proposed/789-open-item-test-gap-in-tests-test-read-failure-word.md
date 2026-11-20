# 789 — Брак тесту (overseer): In tests/test_read_failure_words.py, with the tools flag on and Google's timezone (and events, tasks) answering 500, send a pronoun phrase such as «перенеси її на завтра» or «видали її» with the route

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-in-tests-test-read-failure-words-py-with-the-tools-flag-on-a-23b69412

## Що сталося
Overseer прийняв юніт `-|-|unit 1` (PASS, запит `20261119T194127Z-207e30`) і знайшов брак тесту: A handle_message that runs recent.unclear_reference even when _loop_system returned None. That catches the phrase before the router, against the Seam's 'цикл пропущено, фраза йде маршрутизатором, як без прапорця'. I ran this mutant on a copy and all 1639 tests pass: the only Seam 1 (b) flag test uses «що в мене на цей тиждень?», which has no pronoun. Де: `tests/test_read_failure_words.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-11-19T19:46:39Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «In tests/test_read_failure_words.py, with the tools flag on and Google's timezone (and events, tasks) answering 500, send a pronoun phrase such as «перенеси її на завтра» or «видали її» with the router answering schedule. Assert that the router was asked, the tool loop did not run, and the reply is not recent.WHICH_TEXT «Не зрозуміла, котру саме. Скажіть її назву.».»: тест червоніє на тому, що описано вище (A handle_message that runs recent.unclear_reference even when _loop_system returned None. That catches the phrase before the router, against the Seam's 'цикл пропущено, фраза йде маршрутизатором, як без прапорця'. I ran this mutant on a copy and all 1639 tests pass: the only Seam 1 (b) flag test uses «що в мене на цей тиждень?», which has no pronoun.), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
