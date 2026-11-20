"""Contract tests of the slice json-retry: a structured model call repeats once after a Vertex 5xx while
the request chain's deadline has not passed (Seam 1), the owner's case through `/api/message` (Seam 2),
and I1.

Written by the slice tester from the sealed contract `.engine/slices/json-retry.md`, without the code.
Every test runs both JSON calls of `AI` (`generate_json`, `generate_json_with_file`) on the fake client of
`tests.json_retry_world`. Tests marked `keeps` in the hand-in hold behaviour the contract keeps «як досі»:
they pass before the change and after it.
"""

import contextlib
import json
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest
from google.genai import errors, types

from mamamemory.integrations.ai import request_deadline
from tests.json_retry_world import (
    FAILED,
    FIRST,
    FUTURE_NOW,
    METHODS,
    NOT_JSON,
    PAST_NOW,
    SECOND,
    SECRETS,
    TITLE,
    OwnerCase,
    Step,
    model_lines,
    parsed_when,
    retried,
    scripted_ai,
    server_error,
)
from tests.json_retry_world import client_error as client_error_of

BERLIN = ZoneInfo("Europe/Berlin")


def _future_deadlines() -> list[tuple[str, datetime]]:
    """Deadlines not yet passed: the retry may go."""
    return [
        ("in a minute", datetime.now(UTC) + timedelta(minutes=1)),
        ("in 2036, Berlin time", datetime(2036, 11, 10, 10, 7, tzinfo=BERLIN)),
    ]


# --- Seam 1: the retry ------------------------------------------------------------------------------


def test_seam1_server_error_then_an_answer_gives_the_second_answer_after_two_identical_calls() -> None:
    for method in METHODS:
        for code in (504, 503, 500):
            ai, client = scripted_ai(server_error(code), SECOND)
            assert method.call(ai) == SECOND, (method.name, code)
            sent = client.models.sent
            assert len(sent) == 2, (method.name, code, len(sent))
            assert sent[1].model == sent[0].model, method.name
            assert sent[1].contents == sent[0].contents, method.name
            assert sent[1].config == sent[0].config, method.name


def test_seam1_the_retry_writes_one_retried_line_with_its_task_type_and_no_prompt_text(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG")
    for method in METHODS:
        model_lines(capsys, caplog)
        ai, _ = scripted_ai(server_error(504), SECOND)
        assert method.call(ai) == SECOND, method.name
        found = retried(model_lines(capsys, caplog))
        assert len(found) == 1, (method.name, found)
        line = found[0]
        assert line.get("event") == "model", line
        assert line.get("kind") == "retried", line
        assert line.get("task_type") == method.task_type, line
        written = json.dumps(line, ensure_ascii=False)
        for secret in SECRETS:
            assert secret not in written, (method.name, secret, line)


def test_seam1_server_error_twice_raises_after_exactly_two_calls() -> None:
    for method in METHODS:
        ai, client = scripted_ai(server_error(504), server_error(504), SECOND)
        with pytest.raises(errors.ServerError):
            method.call(ai)
        assert len(client.models.sent) == 2, (method.name, len(client.models.sent))


def test_seam1_a_client_error_is_not_retried() -> None:
    for method in METHODS:
        for code in (400, 429):
            ai, client = scripted_ai(client_error_of(code), SECOND)
            with pytest.raises(errors.ClientError):
                method.call(ai)
            assert len(client.models.sent) == 1, (method.name, code, len(client.models.sent))


def test_seam1_another_exception_and_a_client_timeout_are_not_retried() -> None:
    for method in METHODS:
        others: list[Exception] = [
            ValueError("модель"),
            RuntimeError("мережа"),
            httpx.ReadTimeout("timed out"),
        ]
        for error in others:
            ai, client = scripted_ai(error, SECOND)
            with pytest.raises(type(error)):
                method.call(ai)
            assert len(client.models.sent) == 1, (method.name, error, len(client.models.sent))


def test_seam1_a_first_success_is_one_call_and_no_retried_line(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG")
    for method in METHODS:
        model_lines(capsys, caplog)
        ai, client = scripted_ai(FIRST, SECOND)
        assert method.call(ai) == FIRST, method.name
        assert len(client.models.sent) == 1, method.name
        assert retried(model_lines(capsys, caplog)) == [], method.name


def test_seam1_a_passed_deadline_stops_the_retry() -> None:
    for method in METHODS:
        for label, deadline in (
            ("a second ago", datetime.now(UTC) - timedelta(seconds=1)),
            ("in 2020", datetime(2020, 1, 1, tzinfo=UTC)),
        ):
            ai, client = scripted_ai(server_error(504), SECOND)
            with request_deadline(deadline), pytest.raises(errors.ServerError):
                method.call(ai)
            assert len(client.models.sent) == 1, (method.name, label, len(client.models.sent))

        # the deadline is ahead when the call starts and passes while the first call runs: no retry
        def slow_failure(n: int) -> types.GenerateContentResponse:
            if n == 0:
                time.sleep(0.6)
                raise server_error(504)
            raise AssertionError("a second call after the deadline passed")

        ai, client = scripted_ai()
        client.models.script = slow_failure
        with request_deadline(datetime.now(UTC) + timedelta(seconds=0.3)), pytest.raises(errors.ServerError):
            method.call(ai)
        assert len(client.models.sent) == 1, (method.name, "passed during the first call")


def test_seam1_a_deadline_in_the_future_lets_the_retry_through() -> None:
    for method in METHODS:
        for label, deadline in _future_deadlines():
            ai, client = scripted_ai(server_error(504), SECOND)
            with request_deadline(deadline):
                assert method.call(ai) == SECOND, (method.name, label)
            assert len(client.models.sent) == 2, (method.name, label, len(client.models.sent))


def test_seam1_the_deadline_holds_only_inside_its_with() -> None:
    for method in METHODS:
        ai, client = scripted_ai(server_error(504), server_error(504), SECOND)
        with request_deadline(datetime(2020, 1, 1, tzinfo=UTC)), pytest.raises(errors.ServerError):
            method.call(ai)
        assert len(client.models.sent) == 1, method.name
        # the deadline is closed: no deadline, so the next ServerError is retried
        assert method.call(ai) == SECOND, method.name
        assert len(client.models.sent) == 3, (method.name, len(client.models.sent))


# --- Seam 2: the owner's case through /api/message -------------------------------------------------


def test_seam2_the_owners_when_answer_survives_one_server_error_on_parse_when() -> None:
    owner = OwnerCase(
        FUTURE_NOW,
        server_error(504),
        parsed_when("2036-11-11", "2036-11-11T10:00"),
    )
    question = owner.ask_when()
    reply = owner.answer("завтра о десятій", question)
    assert reply["text"] != FAILED, reply
    plan = reply["plan"]
    assert plan is not None and plan["title"] == TITLE, reply
    # Tuesday 11 November 2036, 10:00 Berlin = 09:00Z
    assert datetime.fromisoformat(plan["start"]) == datetime(2036, 11, 11, 9, 0, tzinfo=UTC), plan


def test_seam2_message_opens_the_request_deadline_so_a_passed_one_stops_the_retry() -> None:
    owner = OwnerCase(
        PAST_NOW,
        server_error(504),
        parsed_when("2026-11-10", "2026-11-10T10:00"),
    )
    question = owner.ask_when()
    reply = owner.answer("завтра о десятій", question)
    assert reply["text"] == FAILED, reply
    assert len(owner.client.models.sent) == 1, len(owner.client.models.sent)


# --- I1 ----------------------------------------------------------------------------------------------

# The first step of a call, by family; the second step never changes the count. Each step is made anew
# for every case, so no exception is raised twice.
FIRST_STEPS: dict[str, list[Callable[[], Step]]] = {
    "answer": [lambda: FIRST],
    "not json": [lambda: NOT_JSON],
    "server": [lambda: server_error(500), lambda: server_error(503), lambda: server_error(504)],
    "client": [lambda: client_error_of(400), lambda: client_error_of(429)],
    "other": [lambda: ValueError("x"), lambda: RuntimeError("y"), lambda: httpx.ReadTimeout("timed out")],
}
SECOND_STEPS: list[Callable[[], Step]] = [
    lambda: SECOND,
    lambda: NOT_JSON,
    lambda: server_error(504),
    lambda: client_error_of(400),
    lambda: RuntimeError("z"),
]

# Calls of `generate_content` for one JSON call, by hand from the Seam: (first step, deadline) -> calls.
EXPECTED_CALLS: dict[tuple[str, str], int] = {
    ("answer", "not open"): 1,
    ("answer", "future"): 1,
    ("answer", "past"): 1,
    ("not json", "not open"): 1,
    ("not json", "future"): 1,
    ("not json", "past"): 1,
    ("server", "not open"): 2,
    ("server", "future"): 2,
    ("server", "past"): 1,
    ("client", "not open"): 1,
    ("client", "future"): 1,
    ("client", "past"): 1,
    ("other", "not open"): 1,
    ("other", "future"): 1,
    ("other", "past"): 1,
}


def _deadlines() -> list[tuple[str, datetime | None]]:
    now = datetime.now(UTC)
    return [
        ("not open", None),
        ("future", now + timedelta(minutes=1)),
        ("future", datetime(2036, 11, 10, 10, 7, tzinfo=BERLIN)),
        ("past", now - timedelta(seconds=1)),
        ("past", datetime(2020, 1, 1, tzinfo=UTC)),
    ]


def _calls(script: list[Step], deadline: datetime | None, method_index: int) -> int:
    ai, client = scripted_ai(*script)
    with contextlib.ExitStack() as stack:
        if deadline is not None:
            stack.enter_context(request_deadline(deadline))
        with contextlib.suppress(Exception):
            METHODS[method_index].call(ai)
    return len(client.models.sent)


def test_I1_generate_content_is_called_at_most_twice_and_again_only_after_a_server_error() -> None:
    for index, method in enumerate(METHODS):
        for family, firsts in FIRST_STEPS.items():
            for first in firsts:
                for second in SECOND_STEPS:
                    for kind, deadline in _deadlines():
                        script = [first(), second()]
                        label = (method.name, family, repr(script), kind, deadline)
                        calls = _calls(script, deadline, index)
                        assert calls == EXPECTED_CALLS[(family, kind)], (label, calls)

    # a repeat on the same AI: each call has its own one retry
    for method in METHODS:
        ai, client = scripted_ai(server_error(504), FIRST, server_error(504), SECOND)
        assert method.call(ai) == FIRST, method.name
        assert method.call(ai) == SECOND, method.name
        assert len(client.models.sent) == 4, (method.name, "repeat", len(client.models.sent))

    # a lawful call after one that was refused: a ClientError, then a ServerError that is retried
    for method in METHODS:
        ai, client = scripted_ai(client_error_of(400), server_error(504), SECOND)
        with pytest.raises(errors.ClientError):
            method.call(ai)
        assert len(client.models.sent) == 1, method.name
        assert method.call(ai) == SECOND, method.name
        assert len(client.models.sent) == 3, (method.name, "after a refused call", len(client.models.sent))

    # the two calls combined on one AI, a deadline in the future open over both
    ai, client = scripted_ai(server_error(503), FIRST, server_error(504), SECOND)
    with request_deadline(datetime.now(UTC) + timedelta(minutes=1)):
        assert METHODS[0].call(ai) == FIRST
        assert METHODS[1].call(ai) == SECOND
    assert len(client.models.sent) == 4, ("both methods", len(client.models.sent))
