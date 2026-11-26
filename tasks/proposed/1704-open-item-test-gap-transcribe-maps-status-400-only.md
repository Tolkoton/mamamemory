# 1704 — Брак тесту (overseer): transcribe maps status 400 only to not_heard, and any other non-2xx or a rejected fetch only to transcribe_failed, checked branch by branch (today the test only asks that both events and the number 40

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-transcribe-maps-status-400-only-to-not-heard-and-any-other-n-48baff82

## Що сталося
Overseer прийняв юніт `-|-|unit 2` (PASS, запит `20261126T101107Z-01c702`) і знайшов брак тесту: the branches swapped (400 → transcribe_failed, other non-2xx → not_heard): an empty recording gives 'error' instead of 'no-input' (J-1 S9) and a server failure gives 'no-input'. Mutation run in a copy: 17 passed Де: `tests/test_e2e_seam_2_web.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-11-26T10:16:50Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «transcribe maps status 400 only to not_heard, and any other non-2xx or a rejected fetch only to transcribe_failed, checked branch by branch (today the test only asks that both events and the number 400 appear somewhere in transcribe)»: тест червоніє на тому, що описано вище (the branches swapped (400 → transcribe_failed, other non-2xx → not_heard): an empty recording gives 'error' instead of 'no-input' (J-1 S9) and a server failure gives 'no-input'. Mutation run in a copy: 17 passed), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
