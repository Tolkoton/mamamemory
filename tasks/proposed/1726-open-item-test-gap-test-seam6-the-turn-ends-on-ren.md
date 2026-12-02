# 1726 — Брак тесту (overseer): test_seam6_the_turn_ends_on_rename_no_other_tool_runs should assert status == 200, text == CANNOT_TEXT and question is None as separate assertions, and should tell NO_SUBJECT apart from the loop's own

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-test-seam6-the-turn-ends-on-rename-no-other-tool-runs-should-5de3c013

## Що сталося
Overseer прийняв юніт `rename-core|-|unit 1` (PASS, запит `20261202T101339Z-32f7be`) і знайшов брак тесту: At tests/test_rename_core.py:253 the expression `a and b and c or got.get('question') is None` is true whenever the response's 'question' is null. The HTTP body always carries 'question': None, so the assertion never fails. A rename that returned None and fell back to the loop's CANNOT_TEXT, or one that answered with a different text, also passes. Де: `tests/test_rename_core.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-12-02T10:16:31Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «test_seam6_the_turn_ends_on_rename_no_other_tool_runs should assert status == 200, text == CANNOT_TEXT and question is None as separate assertions, and should tell NO_SUBJECT apart from the loop's own fallback, for example by checking that the trace's tools list holds rename»: тест червоніє на тому, що описано вище (At tests/test_rename_core.py:253 the expression `a and b and c or got.get('question') is None` is true whenever the response's 'question' is null. The HTTP body always carries 'question': None, so the assertion never fails. A rename that returned None and fell back to the loop's CANNOT_TEXT, or one that answered with a different text, also passes.), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника

## Стан 2026-12-02

Зроблено будівником до коміту rename-core: `tests/test_rename_core.py` (45 тестів). Пропозицію можна прибрати.
