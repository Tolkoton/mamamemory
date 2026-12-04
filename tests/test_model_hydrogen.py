"""Contract tests of the slice model-hydrogen: the tool loop and `find_document` on `gemini-4-hydrogen`
(Seam 1), the rest of the models as they were, and the «моє» rule in the `find_document` prompt (Seam 2).

Seam 1, the server's tool loop, superseded by `.engine/slices/loop-flash.md`: the loop runs on
`gemini-3.8-flash`, still `low`; `find_document` stays on `gemini-4-hydrogen`, `low`.
The new task type `lead` of `.engine/slices/model-leads.md` runs on `gemini-4-hydrogen`, `low`.

Written by the slice tester from the sealed contract `.engine/slices/model-hydrogen.md`, without the code.
The prompt is read from the `find_document` fake of `tests.find_document_world`; the request asks for
«резюме», so «моє» / «мій» in the prompt can come only from the rule, not from the request.
"""

from google.genai import types

from mamamemory.config import DEFAULT_MODELS, ModelChoice, load_config
from mamamemory.tools import READ_TOOLS
from tests.find_document_world import Finds, work_and_photo
from tests.test_config import _environ
from tests.tools_loop_world import answer, call, context, real_ai

HYDROGEN_LOW = ModelChoice("gemini-4-hydrogen", "low")
UNMEASURED = ("transcribe", "classify_case", "describe_case", "choose_material")


def find_prompt() -> str:
    """The one `find_document` prompt of a search for «резюме», case-folded, apostrophes made ASCII."""
    world = Finds()
    work_and_photo(world)
    world.ai.numbers = [1]
    world.find("резюме")
    prompts = world.ai.find_prompts()
    assert len(prompts) == 1, prompts
    return prompts[0].replace("’", "'").replace("ʼ", "'").casefold()


# --- Seam 1: the models --------------------------------------------------------------------------


def test_seam1_server_config_runs_the_tool_loop_on_hydrogen_low() -> None:
    # superseded by loop-flash: the loop runs on gemini-3.8-flash, still `low` (the id is kept)
    assert load_config(_environ()).models["tools"] == ModelChoice("gemini-3.8-flash", "low")


def test_seam1_the_loop_request_goes_to_hydrogen_with_thinking_level_low() -> None:
    week = answer(call("calendar_list", {"period": "week"}, "c-1"))
    ai, client = real_ai(lambda n: week, load_config(_environ()))
    ai.run_tools("tools", "system", "що на тижні?", READ_TOOLS, context())
    assert len(client.models.sent) == 1
    sent = client.models.sent[0]
    assert sent.model == "gemini-3.8-flash"  # superseded by loop-flash (the id is kept)
    assert sent.config.thinking_config is not None
    assert sent.config.thinking_config.thinking_level == types.ThinkingLevel.LOW


def test_seam1_default_find_document_is_hydrogen_low() -> None:
    assert DEFAULT_MODELS["find_document"] == HYDROGEN_LOW


def test_seam1_default_tools_stays_flash_lite() -> None:
    assert DEFAULT_MODELS["tools"].model == "gemini-3.5-flash-lite"


def test_seam1_transcribe_and_case_calls_stay_on_flash() -> None:
    server = load_config(_environ()).models
    for name in UNMEASURED:
        assert DEFAULT_MODELS[name].model == "gemini-3.8-flash", name
        assert server[name].model == "gemini-3.8-flash", name


def test_seam1_no_other_model_moves_to_hydrogen() -> None:
    # superseded by model-leads: the new task type `lead` runs on gemini-4-hydrogen, `low`;
    # no other task type moves to hydrogen
    assert DEFAULT_MODELS["lead"] == HYDROGEN_LOW
    server = load_config(_environ()).models
    for name, choice in DEFAULT_MODELS.items():
        if name not in ("find_document", "lead"):
            assert choice.model != "gemini-4-hydrogen", name
    for name, choice in server.items():
        if name not in ("tools", "find_document", "lead"):
            assert choice.model != "gemini-4-hydrogen", name


# --- Seam 2: the «моє» prompt --------------------------------------------------------------------


def test_seam2_the_prompt_speaks_of_the_person_using_the_app_not_of_mama() -> None:
    prompt = find_prompt()
    assert "мама просить" not in prompt
    assert "що користується застосунком" in prompt


def test_seam2_the_prompt_chooses_by_kind_and_content() -> None:
    assert "за видом і змістом" in find_prompt()


def test_seam2_the_prompt_carries_the_moie_mii_rule() -> None:
    prompt = find_prompt()
    assert "моє" in prompt
    assert "мій" in prompt


def test_seam2_the_prompt_says_not_to_reject_a_document_for_the_name_in_it() -> None:
    prompt = find_prompt()
    assert "не відкида" in prompt
    assert "документ через ім'я" in prompt
