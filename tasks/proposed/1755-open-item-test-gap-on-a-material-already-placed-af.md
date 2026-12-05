# 1755 — Брак тесту (overseer): «ні» / «не треба» on a material already placed (after «так») returns NOT_ACTUAL and leaves it placed in its case

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-on-a-material-already-placed-after-returns-not-actual-and-le-eb0306b8

## Що сталося
Overseer прийняв юніт `model-leads|504-model-leads-in-product|unit 1` (PASS, запит `20261204T221752Z-26ca70`) і знайшов брак тесту: a route that skipped the pending check could unplace an already-filed material from a stale button. Only a nonexistent id ('nope') is tried Де: `tests/test_case_no_button.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-12-05T01:35:31Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку ««ні» / «не треба» on a material already placed (after «так») returns NOT_ACTUAL and leaves it placed in its case»: тест червоніє на тому, що описано вище (a route that skipped the pending check could unplace an already-filed material from a stale button. Only a nonexistent id ('nope') is tried), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
