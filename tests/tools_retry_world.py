"""Test helpers of the slice tools-retry: model steps for the fake `google-genai` client of
`tests.tools_loop_world` — a broken step (a candidate without parts whose `finish_reason` is built by
pydantic from a string, as the SDK does on the server), a text step, the `ServerError` — and the
`tools` lines of the journal.

Written by the slice tester from the sealed contract `.engine/slices/tools-retry.md`, without the code.
"""

import json
import time
import warnings
from collections.abc import Iterable
from typing import Any

import pytest
from google.genai import errors, types

from mamamemory.tools import Tool, ToolResult
from tests.tools_loop_world import CARD, Recorder, Script, answer, call, text_part

Step = types.GenerateContentResponse | Exception

LOOK = answer(call("look", {}, "call-look"))
FINISH = answer(call("finish", {}, "call-finish"))


def server_error() -> errors.ServerError:
    return errors.ServerError(
        503, {"error": {"code": 503, "message": "unavailable", "status": "UNAVAILABLE"}}
    )


def client_error() -> errors.ClientError:
    return errors.ClientError(400, {"error": {"code": 400, "message": "bad", "status": "INVALID_ARGUMENT"}})


def broken(finish: str | None = "MALFORMED_RESPONSE", content: types.Content | None = None) -> Step:
    """A model step with no calls: one candidate with `content` (default `None`) and `finish_reason`
    given as a string, validated by pydantic as `types.Candidate(finish_reason="…")` is. For
    `MALFORMED_RESPONSE` it builds the pseudo-member the SDK builds on the server (with its `UserWarning`,
    silenced here)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        candidate = types.Candidate.model_validate({"content": content, "finish_reason": finish})
    return types.GenerateContentResponse(candidates=[candidate])


def stop_text(text: str = "Не знаю, що тут зробити.") -> Step:
    """The model answered with text and no call, `finish_reason` `STOP`."""
    content = types.Content(role="model", parts=[text_part(text)])
    candidate = types.Candidate(content=content, finish_reason=types.FinishReason.STOP)
    return types.GenerateContentResponse(candidates=[candidate])


def steps(*script: Step) -> Script:
    """The n-th model call gets the n-th step (raised when it is an exception); the last step repeats."""

    def run(n: int) -> types.GenerateContentResponse:
        step = script[min(n, len(script) - 1)]
        if isinstance(step, Exception):
            raise step
        return step

    return run


def slow_first(first: Step, then: Step, seconds: float = 0.6) -> Script:
    """The first model call takes `seconds` and gives `first`; every later call gives `then`."""

    def run(n: int) -> types.GenerateContentResponse:
        step = first if n == 0 else then
        if n == 0:
            time.sleep(seconds)
        if isinstance(step, Exception):
            raise step
        return step

    return run


def look_and_finish() -> tuple[Recorder, list[Tool]]:
    """`look` gives no reply (the loop goes on); `finish` gives the card."""
    rec = Recorder()
    return rec, [rec.tool("look", ToolResult(None, "три події")), rec.tool("finish", ToolResult(CARD, "ok"))]


def _objects(lines: Iterable[str]) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for line in lines:
        start = line.find("{")
        if start < 0:
            continue
        try:
            parsed = json.loads(line[start:])
        except ValueError:
            continue
        if isinstance(parsed, dict):
            found.append(parsed)
    return found


def tools_lines(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> tuple[str, list[dict[str, Any]]]:
    """Everything the run wrote (stdout, stderr, logging) and, in order, its JSON lines with
    `"event": "tools"`. The lines are read from one channel: the printed one when it has them, else the
    logging records."""
    out, err = capsys.readouterr()
    printed = [line for line in _objects((out + err).splitlines()) if line.get("event") == "tools"]
    recorded = [
        line
        for line in _objects(record.getMessage() for record in caplog.records)
        if line.get("event") == "tools"
    ]
    return out + err + caplog.text, printed or recorded


def malformed(lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [line for line in lines if line.get("kind") == "Malformed"]
