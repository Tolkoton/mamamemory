# 1743 — Брак тесту (overseer): test_main_keeps_judged_turns_when_one_judge_call_fails: a decide that raises a timeout or ServerError on one turn still gives exit code 0, a result file, and that turn counted as unjudged or failed

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-test-main-keeps-judged-turns-when-one-judge-call-fails-a-dec-f8a01329

## Що сталося
Overseer прийняв юніт `-|501-real-eval-dataset|unit 1` (PASS, запит `20261203T135534Z-6abdd4`) і знайшов брак тесту: judge() at src/mamamemory/real_eval.py:400 retries only on errors.ServerError. A JSON decode error, an httpx timeout or a third ServerError on any one turn reaches main's `except Exception` → code 3, and nothing is written for any of the 61 turns. No test tries a judge failure. Де: `tests/test_real_eval.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-12-03T13:57:34Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «test_main_keeps_judged_turns_when_one_judge_call_fails: a decide that raises a timeout or ServerError on one turn still gives exit code 0, a result file, and that turn counted as unjudged or failed»: тест червоніє на тому, що описано вище (judge() at src/mamamemory/real_eval.py:400 retries only on errors.ServerError. A JSON decode error, an httpx timeout or a third ServerError on any one turn reaches main's `except Exception` → code 3, and nothing is written for any of the 61 turns. No test tries a judge failure.), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
