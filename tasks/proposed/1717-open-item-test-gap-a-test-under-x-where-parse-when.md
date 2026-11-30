# 1717 — Брак тесту (overseer): a test under «О котрій годині «X»?» where parse_when returns a different day than the known one with no hour: it is taken as an answer and resets when_misses, so it is not a miss

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-a-test-under-x-where-parse-when-returns-a-different-day-than-916ae560

## Що сталося
Overseer прийняв юніт `-|-|unit 1` (PASS, запит `20261129T225256Z-d6f040`) і знайшов брак тесту: a filter that treats any day without an hour as a miss would turn a real change of day into a miss, and neither regression test tries a different day Де: `tests/test_bug_001_hour_question_loop.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-11-29T22:54:32Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «a test under «О котрій годині «X»?» where parse_when returns a different day than the known one with no hour: it is taken as an answer and resets when_misses, so it is not a miss»: тест червоніє на тому, що описано вище (a filter that treats any day without an hour as a miss would turn a real change of day into a miss, and neither regression test tries a different day), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
