# 1716 — Брак тесту (overseer): test_neighbour_i_dont_know_under_what_hour_to_move_an_event_does_not_ask_it_again asserts the exact outcome: the action is gone from the store and the phrase reached the main loop (world.ai.run_tools_

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-test-neighbour-i-dont-know-under-what-hour-to-move-an-event-233d04aa

## Що сталося
Overseer прийняв юніт `-|-|unit 1` (PASS, запит `20261129T225256Z-d6f040`) і знайшов брак тесту: an implementation that answers «не знаю» with any other text, such as an error line or the move question for the wrong day, still passes `again.text != hour.text` Де: `tests/test_bug_001_hour_question_loop.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-11-29T22:54:32Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «test_neighbour_i_dont_know_under_what_hour_to_move_an_event_does_not_ask_it_again asserts the exact outcome: the action is gone from the store and the phrase reached the main loop (world.ai.run_tools_calls user_text == ['не знаю']), as test_seam3_not_an_answer_goes_to_the_loop does»: тест червоніє на тому, що описано вище (an implementation that answers «не знаю» with any other text, such as an error line or the move question for the wrong day, still passes `again.text != hour.text`), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
