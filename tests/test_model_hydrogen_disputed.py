"""Disputed contract tests of the slice model-hydrogen: each fixes the reading taken of one question to the
contract `.engine/slices/model-hydrogen.md`; the file is sealed after the slice planner's answer.

Written by the slice tester from the sealed contract, without the code.
"""

from mamamemory.config import ModelChoice, load_config
from tests.find_document_world import Finds, work_and_photo
from tests.test_config import _environ


def find_prompt() -> str:
    """The one `find_document` prompt of a search for «резюме», case-folded, apostrophes made ASCII."""
    world = Finds()
    work_and_photo(world)
    world.ai.numbers = [1]
    world.find("резюме")
    prompts = world.ai.find_prompts()
    assert len(prompts) == 1, prompts
    return prompts[0].replace("’", "'").replace("ʼ", "'").casefold()


def test_q1_the_prompt_says_ne_vidkydai_dokument_cherez_imia_verbatim() -> None:
    assert "не відкидай документ через ім'я" in find_prompt()


def test_q2_the_prompt_names_the_person_in_the_nominative_verbatim() -> None:
    assert "людина, що користується застосунком" in find_prompt()


def test_q3_server_config_runs_find_document_on_hydrogen_low() -> None:
    assert load_config(_environ()).models["find_document"] == ModelChoice("gemini-4-hydrogen", "low")
