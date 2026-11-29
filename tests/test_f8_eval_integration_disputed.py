"""Disputed integration tests of the feature f8-eval: each takes one reading of a line of
`.engine/architecture/feature/f8-eval.md` that can be read two ways, the reading the slice contracts took,
and carries its question (Q1–Q3 of the hand-in). Sealed after the planner's answer.

Written by the slice tester from the feature artifact and the public signatures, without the code; the world
is `tests.f8_eval_world`.
"""

from pathlib import Path
from typing import Any

import pytest

from mamamemory import dataset, eval_run
from mamamemory.eval_run import WatchingAI
from mamamemory.replies import Question
from tests.eval_run_world import SERVED, FakeClient, Sent, text_answer
from tests.f8_eval_world import (
    Journal,
    Server,
    export,
    line_of,
    lines_of,
    mid,
    route_scene,
    step_named,
    when_scene,
)
from tests.plan_edit_exits_world import NEW_COMMAND

ROUTE_INPUT = {"reply_to", "titles", "asked"}


def test_q1_the_route_steps_input_and_its_case_carry_reply_to_titles_and_asked_only(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    refused = route_scene(capsys, 4)
    when = when_scene(capsys, 1)
    assert when.body is not None
    asked = when.body["question"]
    # plan-edit-exits (sealed 2026-11-28): a phrase under the plan goes to `planning.answer_plan`; read as a
    # new command (`parse_edit`, `ANSWER_SCHEMA`), it takes the path without a question, to the router.
    when.server.model.answers["parse_edit"] = NEW_COMMAND
    when.server.model.answers["route"] = {"intent": "tasks"}
    when.server.message(
        "які в мене задачі?",
        mid(5),
        reply_to=Question(asked["kind"], asked["id"], asked["fingerprint"]),
        conversation="c-when",
    )
    under_plan = line_of(capsys, mid(5))
    for line in (refused.line, under_plan):
        assert set(step_named(line, "route")["input"]) == ROUTE_INPUT, line["path"]

    done = export(tmp_path, Journal.of(refused.line, under_plan), draft=[mid(5)])
    assert done.code == 0, done.text()
    cases = dataset.load(dataset.local_paths(tmp_path))
    assert sorted(case.id for case in cases) == [f"trace-{mid(4)}", f"trace-{mid(5)}"]
    for case in cases:
        assert case.kind == "route"
        assert set(case.input) == ROUTE_INPUT, case.input


def test_q2_a_case_is_right_by_the_majority_of_its_judged_runs_a_failed_run_is_not_counted() -> None:
    case = dataset.parse(
        {
            "id": "route-under-plan",
            "kind": "route",
            "phrase": "так, записуй",
            "input": {
                "reply_to": {"kind": "plan", "id": "p-1"},
                "titles": ["подзвонити нотаріусу"],
                "asked": None,
            },
            "expect": {"intent": "yes"},
            "source": "test",
        },
        "test",
    )

    def first_right_then_down(n: int, sent: Sent) -> Any:
        if n == 0:
            return text_answer({"intent": "yes"})
        raise RuntimeError("model down")

    client = FakeClient(first_right_then_down)
    said: list[str] = []
    (result,) = eval_run.run([case], WatchingAI(lambda: client, SERVED), SERVED, 3, said.append)

    assert [outcome.error is None for outcome in result.outcomes] == [True, False, False]
    assert (result.k, result.judged) == (1, 1)
    assert result.ok is True


def test_q3_repeat_is_the_assistants_question_asked_again_not_the_persons_phrase_said_again(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    server = Server(tools=False)
    capsys.readouterr()
    server.model.answers["route"] = {"intent": "unsure", "options": ["tasks", "schedule"]}
    first = server.message("задачі на завтра", mid(12), conversation="c-1")
    again = server.message("що там на завтра", mid(13), conversation="c-1")
    assert first["question"]["kind"] == "clarify" and again["text"] == first["text"], (first, again)
    server.model.answers["route"] = {"intent": "tasks"}
    said = server.message("які в мене задачі?", mid(16), conversation="c-1")
    said_again = server.message("які в мене задачі?", mid(17), conversation="c-1")
    assert said["question"] is None and said_again["text"] == said["text"], (said, said_again)
    done = export(tmp_path, Journal.of(*lines_of(capsys)))
    assert done.code == 0, done.text()
    assert done.flags() == {mid(12): [], mid(13): ["repeat"], mid(16): [], mid(17): []}
