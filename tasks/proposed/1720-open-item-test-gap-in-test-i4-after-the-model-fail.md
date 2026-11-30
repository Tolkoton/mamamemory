# 1720 — Брак тесту (overseer): In test_I4, after the model fails under a declined proposal, assert that the draft still has declined_at and that the reply is «Не вдалося» (or whatever the world's failure path gives), not only that

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-in-test-i4-after-the-model-fails-under-a-declined-proposal-a-1bcc9334

## Що сталося
Overseer прийняв юніт `plan-edit-more|-|unit 1` (PASS, запит `20261130T025419Z-744357`) і знайшов брак тесту: A failure path that clears or rewrites declined_at before calling parse_edit (for example, one that calls _without_shown first) passes today's test, but the next new matter would then be added to the declined proposal Де: `tests/test_plan_edit_more_invariants.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-11-30T02:57:20Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «In test_I4, after the model fails under a declined proposal, assert that the draft still has declined_at and that the reply is «Не вдалося» (or whatever the world's failure path gives), not only that nothing was written»: тест червоніє на тому, що описано вище (A failure path that clears or rewrites declined_at before calling parse_edit (for example, one that calls _without_shown first) passes today's test, but the next new matter would then be added to the declined proposal), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
