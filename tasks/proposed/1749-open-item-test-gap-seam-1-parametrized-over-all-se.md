# 1749 — Брак тесту (overseer): Seam 1 parametrized over all seven old tools (help, document_find, documents_list, case_show_material, journal_working_on, journal_ask, case_move): after turn, MemoryGoogle is unchanged

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-seam-1-parametrized-over-all-seven-old-tools-help-document-f-00d9aeaf

## Що сталося
Overseer прийняв юніт `model-leads|504-model-leads-in-product|unit 1` (PASS, запит `20261204T205954Z-27bae6`) і знайшов брак тесту: the contract's Seam 1 names each of the seven; today's test covers only help, journal_working_on and documents_list. An old tool in OLD that writes to Calendar or Tasks (document_find, case_show_material, journal_ask or case_move) would pass Де: `tests/test_model_leads.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-12-04T21:03:14Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «Seam 1 parametrized over all seven old tools (help, document_find, documents_list, case_show_material, journal_working_on, journal_ask, case_move): after turn, MemoryGoogle is unchanged»: тест червоніє на тому, що описано вище (the contract's Seam 1 names each of the seven; today's test covers only help, journal_working_on and documents_list. An old tool in OLD that writes to Calendar or Tasks (document_find, case_show_material, journal_ask or case_move) would pass), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника

## Закрито

Тест додано в тій самій задачі 504, коміт fd93e64 (`tests/test_model_leads.py`): прогалину закрито до того, як пропозицію прочитав власник.
