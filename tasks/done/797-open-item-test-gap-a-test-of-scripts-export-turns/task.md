# 797 — Брак тесту (overseer): A test of scripts/export_turns.py with subprocess.run faked. _ids calls gcloud with exactly trace_export.gcloud_args(filter, 'value(jsonPayload.account)') and returns the non-empty stripped lines. _tu

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-a-test-of-scripts-export-turns-py-with-subprocess-run-faked-a4d7b379

## Що сталося
Overseer прийняв юніт `-|-|unit 1` (PASS, запит `20261122T111204Z-6d814a`) і знайшов брак тесту: An _ids rewritten to read --format=json and pick jsonPayload.account in Python, for example a 'simplification' to one _gcloud form. All 1893 tests still pass, because no test imports the script. The other accounts' whole rows (mama's traces later) would then reach the Python process, which is exactly what Decision Q3 rejects and what AC-2 guards. The one-off smoke would not catch it either, since it counts ids rather than checking the form. Де: `tests/test_trace_export_script.py (new; scripts/export_turns.py)`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-11-22T11:18:48Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «A test of scripts/export_turns.py with subprocess.run faked. _ids calls gcloud with exactly trace_export.gcloud_args(filter, 'value(jsonPayload.account)') and returns the non-empty stripped lines. _turns calls it with the 'json' form and returns the jsonPayload of each entry, [] on empty stdout. A non-zero returncode raises, with stderr in the message.»: тест червоніє на тому, що описано вище (An _ids rewritten to read --format=json and pick jsonPayload.account in Python, for example a 'simplification' to one _gcloud form. All 1893 tests still pass, because no test imports the script. The other accounts' whole rows (mama's traces later) would then reach the Python process, which is exactly what Decision Q3 rejects and what AC-2 guards. The one-off smoke would not catch it either, since it counts ids rather than checking the form.), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
