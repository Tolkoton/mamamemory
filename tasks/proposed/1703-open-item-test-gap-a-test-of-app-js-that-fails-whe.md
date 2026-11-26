# 1703 — Брак тесту (overseer): a test of app.js that fails when the 'voice' event in dispatch carries the phase from before on() — e.g. dispatch({type:'mic'}) from silence leaves data-state 'listening', or the text test requires em

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-a-test-of-app-js-that-fails-when-the-voice-event-in-dispatch-b4678ae0

## Що сталося
Overseer прийняв юніт `-|-|unit 2` (PASS, запит `20261126T101107Z-01c702`) і знайшов брак тесту: emit({ type: 'voice', phase: voice.phase }) moved above voice = out.state: on 🎤 the screen shows «Слухаю…» while data-state stays 'ideal' (J-1 S7 expects 'listening'), and every later phase is one step behind. I ran this mutation in a copy and all 17 tests of test_e2e_seam_2_web.py still pass Де: `tests/test_e2e_seam_2_web.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-11-26T10:16:50Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «a test of app.js that fails when the 'voice' event in dispatch carries the phase from before on() — e.g. dispatch({type:'mic'}) from silence leaves data-state 'listening', or the text test requires emit({type:'voice'}) to come after the assignment voice = out.state»: тест червоніє на тому, що описано вище (emit({ type: 'voice', phase: voice.phase }) moved above voice = out.state: on 🎤 the screen shows «Слухаю…» while data-state stays 'ideal' (J-1 S7 expects 'listening'), and every later phase is one step behind. I ran this mutation in a copy and all 17 tests of test_e2e_seam_2_web.py still pass), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
