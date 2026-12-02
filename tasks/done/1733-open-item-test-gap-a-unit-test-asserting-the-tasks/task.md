# 1733 — Брак тесту (overseer): a unit test asserting the tasks_edit tool description carries the several-tasks restriction (e.g. contains «обидві» and 'do not call it') so a later prompt edit that drops the sentence is caught offli

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-a-unit-test-asserting-the-tasks-edit-tool-description-carrie-95545d1b

## Що сталося
Overseer повернув юніт `-|-|unit 1` (BLOCK, запит `20261202T192921Z-2a7130`) і назвав ще й брак тесту: a refactor of tasks_edit's description that removes the one-task-per-call sentence passes all 2375 tests; the regression only reappears in the next paid eval run Де: `tests/test_tools.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-12-02T19:29:58Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «a unit test asserting the tasks_edit tool description carries the several-tasks restriction (e.g. contains «обидві» and 'do not call it') so a later prompt edit that drops the sentence is caught offline»: тест червоніє на тому, що описано вище (a refactor of tasks_edit's description that removes the one-task-per-call sentence passes all 2375 tests; the regression only reappears in the next paid eval run), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
