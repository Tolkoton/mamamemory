# 1751 — Брак тесту (overseer): a plan left in 'writing' (Google writes done, then the store.set to 'written' failed) whose calendar_add event already exists in Google: a press → the summary names the event as present (read by event

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-a-plan-left-in-writing-google-writes-done-then-the-store-set-66c073c7

## Що сталося
Overseer прийняв юніт `model-leads|504-model-leads-in-product|unit 1` (PASS, запит `20261204T205954Z-27bae6`) і знайшов брак тесту: the contract's Q8 says a re-press of a 'writing' plan answers with the summary read from Google. Today _summary has no ids for such a plan and says «Подію … не записано» while the event exists (reproduced with /tmp/ov_probe.py). Mama would ask again and get a duplicate event. test_I2_a_plan_in_writing_is_not_written_again only tries an empty Google, so it passes either way Де: `tests/test_model_leads.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-12-04T21:03:14Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «a plan left in 'writing' (Google writes done, then the store.set to 'written' failed) whose calendar_add event already exists in Google: a press → the summary names the event as present (read by event_id(plan_id, index)), not «не записано»»: тест червоніє на тому, що описано вище (the contract's Q8 says a re-press of a 'writing' plan answers with the summary read from Google. Today _summary has no ids for such a plan and says «Подію … не записано» while the event exists (reproduced with /tmp/ov_probe.py). Mama would ask again and get a duplicate event. test_I2_a_plan_in_writing_is_not_written_again only tries an empty Google, so it passes either way), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника

## Закрито

Тест додано в тій самій задачі 504, коміт fd93e64 (`tests/test_model_leads.py`): прогалину закрито до того, як пропозицію прочитав власник.
