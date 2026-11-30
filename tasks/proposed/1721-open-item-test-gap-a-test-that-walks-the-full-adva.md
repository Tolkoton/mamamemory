# 1721 — Брак тесту (overseer): A test that walks the full _advance path and the «так» on «Записати без часу» path from a draft with declined_at, and asserts that neither field is in the stored draft afterwards (the I4 'Broken by' l

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-a-test-that-walks-the-full-advance-path-and-the-on-path-from-772d8a5f

## Що сталося
Overseer прийняв юніт `plan-edit-more|-|unit 1` (PASS, запит `20261130T025419Z-744357`) і знайшов брак тесту: A future store.set in _advance that writes the shown draft without going through _without_shown keeps declined_at. Today's test covers only the edit and confirm-branch-3 paths plus the helpers on their own, so it would not see this Де: `tests/test_plan_edit_more_invariants.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-11-30T02:57:20Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «A test that walks the full _advance path and the «так» on «Записати без часу» path from a draft with declined_at, and asserts that neither field is in the stored draft afterwards (the I4 'Broken by' line asks for one test per show path)»: тест червоніє на тому, що описано вище (A future store.set in _advance that writes the shown draft without going through _without_shown keeps declined_at. Today's test covers only the edit and confirm-branch-3 paths plus the helpers on their own, so it would not see this), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
