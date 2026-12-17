# 1759 — Брак тесту (overseer): A test that a dismissed picker with no 'cancel' event, followed by a reload within 15 minutes, does not say «Фото не дійшло» (or a documented decision that this false message is accepted)

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-a-test-that-a-dismissed-picker-with-no-cancel-event-followed-1ccf65ca

## Що сталося
Overseer прийняв юніт `-|-|unit 1` (PASS, запит `20261205T024559Z-bc2e69`) і знайшов брак тесту: On browsers without the input cancel event, tapping ＋, backing out and reopening the app shows the lost-photo message although no photo was taken Де: `src/mamamemory/web/picker_lost.test.js`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-12-05T02:47:28Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «A test that a dismissed picker with no 'cancel' event, followed by a reload within 15 minutes, does not say «Фото не дійшло» (or a documented decision that this false message is accepted)»: тест червоніє на тому, що описано вище (On browsers without the input cancel event, tapping ＋, backing out and reopening the app shows the lost-photo message although no photo was taken), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
