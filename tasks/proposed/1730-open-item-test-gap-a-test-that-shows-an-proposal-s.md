# 1730 — Брак тесту (overseer): A test that shows an «додай» proposal (state SHOWN, t0 set), lets the mother correct it 9 minutes later so asked_at moves but t0 stays, then says a new matter 7 minutes after that correction. It asser

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-a-test-that-shows-an-proposal-state-shown-t0-set-lets-the-mo-352e8ab0

## Що сталося
Overseer прийняв юніт `-|-|unit 1` (PASS, запит `20261202T140910Z-e45a53`) і знайшов брак тесту: In test_an_answer_within_ten_minutes_keeps_the_proposal_alive_for_the_next_matter, the answer to «Коли…?» is itself the first show, so t0, horizon_end − HORIZON and asked_at are all 14:08. A `_silent` that measures from t0 (first show) instead of `_asked_at` passes all 4 tests. I checked this with a mutant in a temp copy. The gap named in tasks/proposed/1729 is therefore still open. Де: `tests/test_bug_002_old_proposal.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-12-02T14:14:03Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «A test that shows an «додай» proposal (state SHOWN, t0 set), lets the mother correct it 9 minutes later so asked_at moves but t0 stays, then says a new matter 7 minutes after that correction. It asserts the same plan_id.»: тест червоніє на тому, що описано вище (In test_an_answer_within_ten_minutes_keeps_the_proposal_alive_for_the_next_matter, the answer to «Коли…?» is itself the first show, so t0, horizon_end − HORIZON and asked_at are all 14:08. A `_silent` that measures from t0 (first show) instead of `_asked_at` passes all 4 tests. I checked this with a mutant in a temp copy. The gap named in tasks/proposed/1729 is therefore still open.), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
