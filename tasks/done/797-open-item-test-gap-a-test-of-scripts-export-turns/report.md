# 797 — Брак тесту (overseer): A test of scripts/export_turns.py with subprocess.run faked. _ids calls gcloud with exactly trace_export.gcloud_args(filter, 'value(jsonPayload.account)') and returns the non-empty stripped lines. _tu: звіт

## Що змінилось для власника
Питання знято без вашої відповіді: Тест написано: tests/test_export_turns_script.py (_ids — лише value(jsonPayload.account), _turns — json і [] на порожньому виводі, код gcloud ≠ 0 — виняток зі stderr). Червоний, коли _ids читає json (1 failed), зелений на коді (3 passed).

- Закрито: 2026-11-22T11:21:11Z
