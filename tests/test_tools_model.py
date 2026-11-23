"""The server's tool-loop model (F6 S1 tools-loop, overseer test gap): Flash on the server,
Flash-Lite by default.

Smoke F6 S1: Flash 7/7, Flash-Lite 6/7 («додай задачу купити хліб» → tasks_list); owner: «беремо флеш,
якщо він кращий». A `load_config` without the override would bring the Flash-Lite miss back under the flag.
"""

from mamamemory.config import DEFAULT_MODELS, load_config
from tests.test_config import _environ


def test_server_config_runs_the_tool_loop_on_flash_and_the_default_stays_flash_lite() -> None:
    assert load_config(_environ()).models["tools"].model == "gemini-3.8-flash"  # loop-flash, 2026-11-22
    assert DEFAULT_MODELS["tools"].model == "gemini-3.5-flash-lite"
    assert load_config(_environ()).models["route"] == DEFAULT_MODELS["route"]
