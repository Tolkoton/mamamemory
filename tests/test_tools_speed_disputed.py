"""Disputed contract tests of the slice tools-speed: they stand on a question to the contract (Q1) and
are sealed only after the slice planner answers it.

Q1: does the retry of a failed model call take one of `max_steps`, or does it come on top of them
(«не більше ніж `max_steps + 1` раз»)? Reading taken: on top — the retry is not a step.

Written by the slice tester from the sealed contract `.engine/slices/tools-speed.md`, without the code.
"""

from google.genai import errors, types

from mamamemory.tools import ToolResult
from tests.tools_loop_world import CARD, Recorder, Script, answer, call, context, real_ai

Step = types.GenerateContentResponse | Exception

LOOK = answer(call("look", {}, "call-look"))
FINISH = answer(call("finish", {}, "call-finish"))


def server_error() -> errors.ServerError:
    return errors.ServerError(
        503, {"error": {"code": 503, "message": "unavailable", "status": "UNAVAILABLE"}}
    )


def steps(*script: Step) -> Script:
    def run(n: int) -> types.GenerateContentResponse:
        step = script[min(n, len(script) - 1)]
        if isinstance(step, Exception):
            raise step
        return step

    return run


def test_q1_the_retry_does_not_take_one_of_max_steps() -> None:
    for label, script, max_steps, calls in (
        ("one step: server error, then the card", (server_error(), FINISH), 1, 2),
        ("last of four steps fails, the retry answers", (LOOK, LOOK, LOOK, server_error(), FINISH), 4, 5),
    ):
        rec = Recorder()
        tools = [rec.tool("look", ToolResult(None, "ще")), rec.tool("finish", ToolResult(CARD, "ok"))]
        ai, client = real_ai(steps(*script))
        assert ai.run_tools("tools", "system", "що там?", tools, context(), max_steps=max_steps) is CARD, (
            label
        )
        assert len(client.models.sent) == calls, label
