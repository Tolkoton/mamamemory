# 1728 — Брак тесту (overseer): test_I1 should also try «так» given under a different live question, such as a move or delete proposal, while a rename proposal was shown earlier, and assert that no title changed

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-test-i1-should-also-try-given-under-a-different-live-questio-79d963e3

## Що сталося
Overseer прийняв юніт `rename-core|-|unit 1` (PASS, запит `20261202T101339Z-32f7be`) і знайшов брак тесту: The I1 domain covers «так» under another question (its 'Broken by' names it), but the test only feeds phrases under the rename question itself. A dispatch bug that ran _execute_rename for a stale or other proposal would not be caught by I1. Де: `tests/test_rename_core.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-12-02T10:16:31Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «test_I1 should also try «так» given under a different live question, such as a move or delete proposal, while a rename proposal was shown earlier, and assert that no title changed»: тест червоніє на тому, що описано вище (The I1 domain covers «так» under another question (its 'Broken by' names it), but the test only feeds phrases under the rename question itself. A dispatch bug that ran _execute_rename for a stale or other proposal would not be caught by I1.), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника

## Стан 2026-12-02

Зроблено будівником до коміту rename-core: `tests/test_rename_core.py` (45 тестів). Пропозицію можна прибрати.
