"""Contract tests of the slice loop-flash: the server's tool loop back on `gemini-3.8-flash`, `low` (Seam 1);
`DEFAULT_MODELS` and the rest of the server's models as they were.

Written by the slice tester from the sealed contract `.engine/slices/loop-flash.md`, without the code.
The model is the fake `google-genai` client of `tests.tools_loop_world`: it records every request the real
`AI.run_tools` sends, so the test sees what would fly to Vertex, not only the config value.
"""

from google.genai import types

from mamamemory.config import DEFAULT_MODELS, ModelChoice, load_config
from mamamemory.tools import READ_TOOLS, ToolResult
from tests.test_config import _environ
from tests.tools_loop_world import CARD, Recorder, answer, call, context, real_ai, scripted

FLASH_LOW = ModelChoice("gemini-3.8-flash", "low")
HYDROGEN_LOW = ModelChoice("gemini-4-hydrogen", "low")


def test_seam1_server_config_runs_the_tool_loop_on_flash_3_8_low() -> None:
    assert load_config(_environ()).models["tools"] == FLASH_LOW


def test_seam1_every_loop_request_goes_to_flash_3_8_with_thinking_level_low() -> None:
    server = load_config(_environ())

    # one step: calendar_list answers «що на тижні?»
    week = answer(call("calendar_list", {"period": "week"}, "c-1"))
    ai, client = real_ai(scripted(week), server)
    ai.run_tools("tools", "system", "що на тижні?", READ_TOOLS, context())
    assert len(client.models.sent) == 1

    # two steps: `look` gives no reply (the loop asks the model again), `finish` gives the card
    rec = Recorder()
    tools = [rec.tool("look", ToolResult(None, "три події")), rec.tool("finish", ToolResult(CARD, "ok"))]
    two, two_client = real_ai(
        scripted(answer(call("look", {}, "call-look")), answer(call("finish", {}, "call-finish"))), server
    )
    two.run_tools("tools", "system", "що у вівторок?", tools, context())
    assert len(two_client.models.sent) == 2

    for sent in [*client.models.sent, *two_client.models.sent]:
        assert sent.model == "gemini-3.8-flash"
        assert sent.config.thinking_config is not None
        assert sent.config.thinking_config.thinking_level == types.ThinkingLevel.LOW


def test_seam1_default_tools_stays_flash_lite() -> None:
    assert DEFAULT_MODELS["tools"].model == "gemini-3.5-flash-lite"


def test_seam1_default_find_document_stays_hydrogen_low() -> None:
    assert DEFAULT_MODELS["find_document"] == HYDROGEN_LOW


def test_seam1_the_rest_of_the_server_models_are_as_in_default_models() -> None:
    server = load_config(_environ()).models
    rest = {name: choice for name, choice in server.items() if name != "tools"}
    defaults = {name: choice for name, choice in DEFAULT_MODELS.items() if name != "tools"}
    assert rest == defaults
    assert server["find_document"] == HYDROGEN_LOW
