"""The operator's scripts of the tool loop run the model `load_config` runs (loop-flash, overseer test
gap 798).

The loop model moved three times in a week (Flash low → Hydrogen → Flash); each script copies it by hand, so
a change of `config.py` that leaves a script on the old model would pass every other test, and that script's
smoke would check the old model and print PASSED.
"""

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

from mamamemory.config import load_config
from tests.test_config import _environ

REPO = Path(__file__).resolve().parents[1]
SMOKES = ["smoke_tools_all", "smoke_match_words", "smoke_show_document"]


def _script(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("name", SMOKES)
def test_each_smoke_runs_the_loop_on_the_server_model(name: str) -> None:
    assert _script(name).TOOLS_CHOICE == load_config(_environ()).models["tools"]


def test_the_recent_turns_spike_runs_the_server_model_and_declares_no_ask_by_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for variable in ("MODEL", "LEVEL", "ASK"):
        monkeypatch.delenv(variable, raising=False)
    spike = _script("spike_recent_turns")
    assert spike.TOOLS_CHOICE == load_config(_environ()).models["tools"]
    assert spike.WITH_ASK is False


def test_the_find_document_smoke_runs_the_loop_on_the_server_model() -> None:
    choice = load_config(_environ()).models["tools"]
    source = (REPO / "scripts" / "smoke_find_document.py").read_text(encoding="utf-8")
    assert f'"tools": ModelChoice("{choice.model}", "{choice.thinking_level}")' in source
