# 1729 — Брак тесту (overseer): a test that starts a «додай» draft, lets 11 minutes pass while the mother answers a question (asked_at moves forward), then adds a matter within 10 minutes of that answer, and asserts the same plan_id

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-a-test-that-starts-a-draft-lets-11-minutes-pass-while-the-mo-175ca119

## Що сталося
Overseer повернув юніт `-|-|unit 1` (BLOCK, запит `20261202T140451Z-b101ef`) і назвав ще й брак тесту: a _silent that measures from t0 (first show) instead of _asked_at passes today's tests, because they never answer before the second «додай» Де: `tests/test_bug_002_old_proposal.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-12-02T14:07:08Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «a test that starts a «додай» draft, lets 11 minutes pass while the mother answers a question (asked_at moves forward), then adds a matter within 10 minutes of that answer, and asserts the same plan_id»: тест червоніє на тому, що описано вище (a _silent that measures from t0 (first show) instead of _asked_at passes today's tests, because they never answer before the second «додай»), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
