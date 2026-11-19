# Supersede package — tools-speed, changed by the sealed contract model-hydrogen

Seam model-hydrogen: «`config.load_config`: `models["tools"] = ModelChoice("gemini-4-hydrogen", "low")`»; запит циклу йде
на `gemini-4-hydrogen` з `thinking_level` LOW. Повтор на `ServerError` (решта tools-speed) — без змін.

- `tests/test_tools_speed.py::test_seam2_server_config_runs_the_tool_loop_on_flash_low`
- `tests/test_tools_speed.py::test_seam2_the_loop_request_carries_thinking_level_low`

Requested: rewrite the listed tests to the new contract; `uv run pytest -q` green.
