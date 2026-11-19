# Supersede package — skeleton-measure, changed by the sealed contract sign-out

Seam sign-out: «`GET /` — `Cache-Control: no-cache, no-store` (решта маршрутів — як були, `no-cache`)» і «Supersede:
`tests/test_f1_skeleton_integration.py:377` (`== "no-cache"` на `/` → `no-cache, no-store`)». Чому (Premise verified):
`no-store` на `/` змушує «назад» після виходу запитати `/` наново, а не показати розмову акаунта A з кешу (C10).

- `tests/test_f1_skeleton_integration.py::test_S2_S3_S4_to_S5_the_deployed_service_answers_what_the_measure_reads`,
  рядок 377: `assert shell.headers["cache-control"] == "no-cache"` — тепер оболонка `/` з сесією несе
  `no-cache, no-store`. Нове очікування: `no-cache` і `no-store` серед директив `Cache-Control` оболонки (як
  `smoke_access_shell.py` читає `no-cache` за директивою). Решта тесту — як була.

Requested: rewrite the listed line to the new contract; `uv run pytest -q` green once sign-out is built.
