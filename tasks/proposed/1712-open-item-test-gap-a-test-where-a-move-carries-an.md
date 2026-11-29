# 1712 — Брак тесту (overseer): A test where a move carries an end_local at or before the new start (move to 11:00 with end_local '10:00') asserts the result is a miss, or at least that the duration is not kept silently

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-a-test-where-a-move-carries-an-end-local-at-or-before-the-ne-27ef3829

## Що сталося
Overseer прийняв юніт `-|-|unit 1` (PASS, запит `20261129T060943Z-8400fd`) і знайшов брак тесту: _edit_task returns `_resized(...) or moved`. An invalid named end is dropped without a word and the old 60-minute duration stays, so mama sees 11:00–12:00 after saying 'до 10-ї'. No test tries this case Де: `tests/test_plan_answer_eval.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-11-29T06:11:22Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «A test where a move carries an end_local at or before the new start (move to 11:00 with end_local '10:00') asserts the result is a miss, or at least that the duration is not kept silently»: тест червоніє на тому, що описано вище (_edit_task returns `_resized(...) or moved`. An invalid named end is dropped without a word and the old 60-minute duration stays, so mama sees 11:00–12:00 after saying 'до 10-ї'. No test tries this case), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
