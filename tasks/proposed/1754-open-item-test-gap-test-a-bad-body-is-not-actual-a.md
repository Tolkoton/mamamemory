# 1754 — Брак тесту (overseer): test_a_bad_body_is_not_actual_and_changes_nothing asserts that the material's state equals ['pending'] (still asked), not != ['unplaced']

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-test-a-bad-body-is-not-actual-and-changes-nothing-asserts-th-e78faf71

## Що сталося
Overseer прийняв юніт `model-leads|504-model-leads-in-product|unit 1` (PASS, запит `20261204T221752Z-26ca70`) і знайшов брак тесту: a route that deletes or loses the material on a bad body gives [] and passes, because [] != ['unplaced'] Де: `tests/test_case_no_button.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-12-05T01:35:31Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «test_a_bad_body_is_not_actual_and_changes_nothing asserts that the material's state equals ['pending'] (still asked), not != ['unplaced']»: тест червоніє на тому, що описано вище (a route that deletes or loses the material on a bad body gives [] and passes, because [] != ['unplaced']), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
