# 1756 — Брак тесту (overseer): a client-level test that show() in app.js renders, for a reply {text: 'Створити справу «X»?', question: {kind: 'case'}}, two buttons «так» and «ні», and for 'У яку справу покласти?' exactly one button

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-a-client-level-test-that-show-in-app-js-renders-for-a-reply-26501b85

## Що сталося
Overseer прийняв юніт `-|201-case-no-folder|unit 1` (PASS, запит `20261205T014622Z-056ed3`) і знайшов брак тесту: deleting or misplacing the `for (const choice of caseButtons(reply)) targets.push(choice);` line in app.js leaves mama with no «ні» button again, and all 278 node tests plus the Python tests still pass Де: `src/mamamemory/web/app.js`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-12-05T01:48:31Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «a client-level test that show() in app.js renders, for a reply {text: 'Створити справу «X»?', question: {kind: 'case'}}, two buttons «так» and «ні», and for 'У яку справу покласти?' exactly one button «Не треба» posting to /api/case/answer»: тест червоніє на тому, що описано вище (deleting or misplacing the `for (const choice of caseButtons(reply)) targets.push(choice);` line in app.js leaves mama with no «ні» button again, and all 278 node tests plus the Python tests still pass), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
