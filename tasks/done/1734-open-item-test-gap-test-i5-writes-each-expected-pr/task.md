# 1734 — Брак тесту (overseer): test_I5_… writes each expected prefix by hand ('У четвер о 16:00 нічого немає. ', 'У середу …', 'У пʼятницю …') and asserts the full question after the choice, with the chosen row's day: '(середа, 16:

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-test-i5-writes-each-expected-prefix-by-hand-16-00-and-assert-e33031e4

## Що сталося
Overseer прийняв юніт `-|-|unit 1` (PASS, запит `20261202T201717Z-6359d8`) і знайшов брак тесту: The expected prefix comes from actions.ACCUSATIVE, the code's own table, so a wrong form there passes. The assertion '16:00): «' in question.text also passes when the question names the wrong day, e.g. '(понеділок, 16:00)' after picking 'Standup, середа'. Either way invariant I5 ('the question names the day of the row') is not pinned. Де: `tests/test_name_by_time.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-12-02T20:19:31Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «test_I5_… writes each expected prefix by hand ('У четвер о 16:00 нічого немає. ', 'У середу …', 'У пʼятницю …') and asserts the full question after the choice, with the chosen row's day: '(середа, 16:00)' for week-choice-days and '(вівторок, 16:00)' for today-card-choice-rows»: тест червоніє на тому, що описано вище (The expected prefix comes from actions.ACCUSATIVE, the code's own table, so a wrong form there passes. The assertion '16:00): «' in question.text also passes when the question names the wrong day, e.g. '(понеділок, 16:00)' after picking 'Standup, середа'. Either way invariant I5 ('the question names the day of the row') is not pinned.), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
