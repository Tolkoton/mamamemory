# 782 — Брак тесту (overseer): In test_I1 (no tools flag), set up an asking draft about «Fitter завдання Finanzamt Umsatzsteuermittel» with an action question on the screen («Видалити задачу «X»?», reply_to kind 'action', answer_pe

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-in-test-i1-no-tools-flag-set-up-an-asking-draft-about-fitter-2267d40b

## Що сталося
Overseer прийняв юніт `-|-|unit 1` (PASS, запит `20261119T135357Z-95bfa0`) і знайшов брак тесту: A handle_message that takes replace_asking from the reply_to that came in, before answer_pending sets it to None. That version keeps appending to the old draft and asking about «Fitter …» under an action or document question. I ran this mutant on a temp copy and all 1482 tests still pass. Де: `tests/test_new_request_not_answer.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-11-19T14:00:25Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «In test_I1 (no tools flag), set up an asking draft about «Fitter завдання Finanzamt Umsatzsteuermittel» with an action question on the screen («Видалити задачу «X»?», reply_to kind 'action', answer_pending refuses «Додай задачу купити хліб»). Repeat with a document_choose question. Assert the reply asks «Коли «купити хліб»? Скажіть день і годину.», that «Fitter …» is not in the reply, and that the draft holds only «купити хліб».»: тест червоніє на тому, що описано вище (A handle_message that takes replace_asking from the reply_to that came in, before answer_pending sets it to None. That version keeps appending to the old draft and asking about «Fitter …» under an action or document question. I ran this mutant on a temp copy and all 1482 tests still pass.), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
