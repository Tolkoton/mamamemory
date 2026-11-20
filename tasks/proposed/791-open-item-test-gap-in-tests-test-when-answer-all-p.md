# 791 — Брак тесту (overseer): In tests/test_when_answer_all.py, after the owner's plan is shown (first task from_now 12:35, end 13:15, plan 12:45–13:15), a voice 'move' of the first task to 2026-11-20T12:40 at NOW+30s puts it at 1

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-in-tests-test-when-answer-all-py-after-the-owner-s-plan-is-s-e68e740e

## Що сталося
Overseer прийняв юніт `-|-|unit 1` (PASS, запит `20261120T124122Z-2a543f`) і знайшов брак тесту: An _edit_task that does not call _untied (or an _untied that keeps from_now/end_local). The task stays from_now, and _task_spec moves its start to the step bound: the owner asks for 12:40 and gets 12:45–13:15, so her correction looks ignored. A move to a past hour such as 12:00 gets quietly placed at 12:45 instead of landing in «Не вмістилось». All 53 tests of the slice and of voice-edits pass on this mutant (I ran it on a copy): the sealed Seam 3 test moves to 16:00, which is after the bound, so whether from_now is cleared never shows. Де: `tests/test_when_answer_all.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-11-20T12:47:51Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «In tests/test_when_answer_all.py, after the owner's plan is shown (first task from_now 12:35, end 13:15, plan 12:45–13:15), a voice 'move' of the first task to 2026-11-20T12:40 at NOW+30s puts it at 12:40–13:20 Berlin (11:40Z–12:20Z), and the stored task no longer has from_now or end_local.»: тест червоніє на тому, що описано вище (An _edit_task that does not call _untied (or an _untied that keeps from_now/end_local). The task stays from_now, and _task_spec moves its start to the step bound: the owner asks for 12:40 and gets 12:45–13:15, so her correction looks ignored. A move to a past hour such as 12:00 gets quietly placed at 12:45 instead of landing in «Не вмістилось». All 53 tests of the slice and of voice-edits pass on this mutant (I ran it on a copy): the sealed Seam 3 test moves to 16:00, which is after the bound, so whether from_now is cleared never shows.), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
