# 1760 — Брак тесту (overseer): A committed test (static CSS check or headless browser at 360px width) that nothing in #conversation is wider than the screen: #conversation has min-width: 0 and overflow-wrap: anywhere, .card li wrap

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-a-committed-test-static-css-check-or-headless-browser-at-360-35a264cc

## Що сталося
Overseer прийняв юніт `-|-|unit 3` (PASS, запит `20261205T025505Z-efe506`) і знайшов брак тесту: Reverting the ba8f75c width change (index.html from ba8f75c^) leaves all 372 node tests and pytest green. On the phone the page zooms out and the pinned 🎤 ➤ ＋ slide out of view again: complaint 001 returns. Де: `src/mamamemory/web/controls_pinned.test.js`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-12-05T02:56:26Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «A committed test (static CSS check or headless browser at 360px width) that nothing in #conversation is wider than the screen: #conversation has min-width: 0 and overflow-wrap: anywhere, .card li wraps, and document scrollWidth <= innerWidth after a long task card»: тест червоніє на тому, що описано вище (Reverting the ba8f75c width change (index.html from ba8f75c^) leaves all 372 node tests and pytest green. On the phone the page zooms out and the pinned 🎤 ➤ ＋ slide out of view again: complaint 001 returns.), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
