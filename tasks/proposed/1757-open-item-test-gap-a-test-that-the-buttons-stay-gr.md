# 1757 — Брак тесту (overseer): a test that the «ні» / «Не треба» buttons stay grey after one press and the question does not come back after reload when the reply came from GET of open questions (reopening the app), driven through

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-a-test-that-the-buttons-stay-grey-after-one-press-and-the-qu-354e83c5

## Що сталося
Overseer прийняв юніт `-|201-case-no-folder|unit 1` (PASS, запит `20261205T014622Z-056ed3`) і знайшов брак тесту: a client that re-renders the reopened question without the case buttons (e.g. an open-questions path that bypasses show()) passes today's tests while the owner's «питання висить» persists Де: `src/mamamemory/web/case_buttons.test.js`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-12-05T01:48:31Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «a test that the «ні» / «Не треба» buttons stay grey after one press and the question does not come back after reload when the reply came from GET of open questions (reopening the app), driven through the web client and not only through cases.open_questions»: тест червоніє на тому, що описано вище (a client that re-renders the reopened question without the case buttons (e.g. an open-questions path that bypasses show()) passes today's tests while the owner's «питання висить» persists), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
