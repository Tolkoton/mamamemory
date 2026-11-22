"""`scripts/export_turns.py` (slice trace-candidates, Decision Q3): the ids of other accounts are read with
`--format=value(jsonPayload.account)` only — their rows never reach Python — and the listed rows with
`--format=json`; a non-zero gcloud code is an exception. Builder's test of the wiring the contract tests
inject (overseer test gap, 2026-11-22).
"""

import importlib.util
import subprocess
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from mamamemory import trace_export

REPO = Path(__file__).resolve().parents[1]
FILTER = (
    'jsonPayload.event="turn" AND timestamp>="2026-11-15T00:00:00+00:00" AND jsonPayload.account=("walker")'
)


def _script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("export_turns_script", REPO / "scripts" / "export_turns.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _faked(
    monkeypatch: pytest.MonkeyPatch, stdout: str, code: int = 0, stderr: str = ""
) -> tuple[ModuleType, list[list[str]]]:
    script = _script()
    seen: list[list[str]] = []

    def run(args: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        seen.append(args)
        return subprocess.CompletedProcess(args, code, stdout, stderr)

    monkeypatch.setattr(script.subprocess, "run", run)
    return script, seen


def test_ids_read_only_the_account_field_and_give_the_non_empty_lines(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    script, seen = _faked(monkeypatch, "5550001112\n\n  5550001112 \n5550009999\n")
    assert script._ids(FILTER) == ["5550001112", "5550001112", "5550009999"]
    assert seen == [trace_export.gcloud_args(FILTER, "value(jsonPayload.account)")]


def test_turns_read_json_and_give_the_payload_of_every_entry(monkeypatch: pytest.MonkeyPatch) -> None:
    script, seen = _faked(
        monkeypatch, '[{"jsonPayload": {"message_id": "m-1"}}, {"jsonPayload": {"message_id": "m-2"}}]'
    )
    assert script._turns(FILTER) == [{"message_id": "m-1"}, {"message_id": "m-2"}]
    assert seen == [trace_export.gcloud_args(FILTER, "json")]
    empty, _ = _faked(monkeypatch, "")
    assert empty._turns(FILTER) == []


def test_a_non_zero_gcloud_code_raises_with_its_stderr(monkeypatch: pytest.MonkeyPatch) -> None:
    script, _ = _faked(monkeypatch, "", code=1, stderr="PERMISSION_DENIED\n")
    with pytest.raises(RuntimeError, match="gcloud повернув код 1: PERMISSION_DENIED"):
        script._ids(FILTER)
    with pytest.raises(RuntimeError, match="код 1"):
        script._turns(FILTER)
