# 1753 — Брак тесту (overseer): a test that ties the web client's ASK_WHICH in message.js to the server's cases.ASK_WHICH (e.g. an HTTP «ні» reply passed to caseButtons/yesButton gives exactly [«Не треба»] and no «так»)

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-a-test-that-ties-the-web-client-s-ask-which-in-message-js-to-ddce237c

## Що сталося
Overseer прийняв юніт `model-leads|504-model-leads-in-product|unit 1` (PASS, запит `20261204T221752Z-26ca70`) і знайшов брак тесту: the next task (case-no-folder.md) renames «справа» to «папка», which changes the server's ASK_WHICH text. message.js still compares against the hard-coded 'У яку справу покласти?', so the which-question would show «так»+«ні» again. case_buttons.test.js hard-codes the same old string, so it stays green Де: `src/mamamemory/web/case_buttons.test.js`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-12-05T01:35:31Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «a test that ties the web client's ASK_WHICH in message.js to the server's cases.ASK_WHICH (e.g. an HTTP «ні» reply passed to caseButtons/yesButton gives exactly [«Не треба»] and no «так»)»: тест червоніє на тому, що описано вище (the next task (case-no-folder.md) renames «справа» to «папка», which changes the server's ASK_WHICH text. message.js still compares against the hard-coded 'У яку справу покласти?', so the which-question would show «так»+«ні» again. case_buttons.test.js hard-codes the same old string, so it stays green), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
