# 1715 — Брак тесту (overseer): a behavioural test that runs the voice transitions through the page (SILENCE→RECORDING→TRANSCRIBING→READY, and RECORDING→SILENCE) and checks after each step that every button.card-press is disabled du

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-a-behavioural-test-that-runs-the-voice-transitions-through-t-fbf4b34c

## Що сталося
Overseer прийняв юніт `redraw-all|-|unit 1` (PASS, запит `20261129T221632Z-e8c6dd`) і знайшов брак тесту: test_seam4_the_voice_makes_the_page_busy_and_frees_it_apart_from_the_requests only checks that some setBusy(cards,true) and setBusy(cards,false) appear outside the three request functions. A busyOfVoice that calls setBusy(false) on RECORDING→TRANSCRIBING (buttons come alive during «Розпізнаю…», which breaks I2) or never calls −1 after TRANSCRIBING→READY (buttons stay grey) still passes Де: `tests/test_redraw_all_web.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-11-29T22:19:11Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «a behavioural test that runs the voice transitions through the page (SILENCE→RECORDING→TRANSCRIBING→READY, and RECORDING→SILENCE) and checks after each step that every button.card-press is disabled during RECORDING and TRANSCRIBING and live again after READY or SILENCE, with the counter back at 0»: тест червоніє на тому, що описано вище (test_seam4_the_voice_makes_the_page_busy_and_frees_it_apart_from_the_requests only checks that some setBusy(cards,true) and setBusy(cards,false) appear outside the three request functions. A busyOfVoice that calls setBusy(false) on RECORDING→TRANSCRIBING (buttons come alive during «Розпізнаю…», which breaks I2) or never calls −1 after TRANSCRIBING→READY (buttons stay grey) still passes), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
