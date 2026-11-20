# 790 — Брак тесту (overseer): A calendar read that fails in schedule.show (events at 500, and timezone at 500), with the flag off and on, writes exactly one journal line {"event": "error", "kind": "CalendarFailed", "error": "HTTPE

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-a-calendar-read-that-fails-in-schedule-show-events-at-500-an-41124079

## Що сталося
Overseer прийняв юніт `-|-|unit 1` (PASS, запит `20261119T194127Z-207e30`) і знайшов брак тесту: A show that returns CALENDAR_FAILED without the print. A calendar outage would then leave no trace in the journal: the error used to reach http._log_error, and the new catch swallows it before it gets there. I ran this mutant on a copy and all 1639 tests pass. Де: `tests/test_read_failure_words.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-11-19T19:46:39Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «A calendar read that fails in schedule.show (events at 500, and timezone at 500), with the flag off and on, writes exactly one journal line {"event": "error", "kind": "CalendarFailed", "error": "HTTPError"} (capsys), and no ToolFailed line.»: тест червоніє на тому, що описано вище (A show that returns CALENDAR_FAILED without the print. A calendar outage would then leave no trace in the journal: the error used to reach http._log_error, and the new catch swallows it before it gets there. I ran this mutant on a copy and all 1639 tests pass.), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
