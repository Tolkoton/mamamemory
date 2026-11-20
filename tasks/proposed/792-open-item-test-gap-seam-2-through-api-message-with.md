# 792 — Брак тесту (overseer): Seam 2 through /api/message with the app clock at the real now minus 45 s: the chain deadline (start + 30 s) has passed, but start + request_timeout_s (60 s) has not. A ServerError on parse_when then

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-seam-2-through-api-message-with-the-app-clock-at-the-real-no-7a315c1e

## Що сталося
Overseer прийняв юніт `-|-|unit 1` (PASS, запит `20261120T153640Z-341e31`) і знайшов брак тесту: _message opens request_deadline with a different value than the _deadline(config, now) that handle_message gets, for example now + request_timeout_s (60 s). I ran this mutant on a copy and all 13 json-retry tests pass. Seam 2 only tries PAST_NOW (a year back) and FUTURE_NOW (2036), so any offset from the start passes. In real work a 5xx 30–60 s into a request would then be retried after GoogleWork already refuses, which only delays «Не вдалося». Де: `tests/test_json_retry.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-11-20T15:40:43Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «Seam 2 through /api/message with the app clock at the real now minus 45 s: the chain deadline (start + 30 s) has passed, but start + request_timeout_s (60 s) has not. A ServerError on parse_when then gives FAILED_TEXT after exactly one generate_content call, and a run with the clock at now minus 10 s retries (two calls, the task's time set).»: тест червоніє на тому, що описано вище (_message opens request_deadline with a different value than the _deadline(config, now) that handle_message gets, for example now + request_timeout_s (60 s). I ran this mutant on a copy and all 13 json-retry tests pass. Seam 2 only tries PAST_NOW (a year back) and FUTURE_NOW (2036), so any offset from the start passes. In real work a 5xx 30–60 s into a request would then be retried after GoogleWork already refuses, which only delays «Не вдалося».), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
