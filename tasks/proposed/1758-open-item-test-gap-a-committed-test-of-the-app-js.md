# 1758 — Брак тесту (overseer): A committed test of the app.js wiring (static parse or headless browser): clicking ＋ writes the pick key before the input opens, the input's change and cancel each clear it, and a page load with a fre

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-a-committed-test-of-the-app-js-wiring-static-parse-or-headle-36384a0b

## Що сталося
Overseer прийняв юніт `-|-|unit 1` (PASS, запит `20261205T024559Z-bc2e69`) і знайшов брак тесту: If the two click listeners on #add are swapped, the cancel listener is dropped, or the lostOnLoad line is removed from app.js, all 299 node tests and 2589 pytest still pass Де: `src/mamamemory/web/picker_lost.test.js`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-12-05T02:47:28Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «A committed test of the app.js wiring (static parse or headless browser): clicking ＋ writes the pick key before the input opens, the input's change and cancel each clear it, and a page load with a fresh key renders LOST_TEXT into #conversation exactly once»: тест червоніє на тому, що описано вище (If the two click listeners on #add are swapped, the cancel listener is dropped, or the lostOnLoad line is removed from app.js, all 299 node tests and 2589 pytest still pass), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
