"""Disputed contract tests of the slice json-retry: each depends on a question to the contract and is
sealed only after the slice planner answers it.

Q1 — «Повтор пише рядок журналу `{"event": "model", "kind": "retried", …}`»: does a retry that fails too
(a `ServerError`, then a second `ServerError` or any other exception) write that line? The reading taken:
yes — every retry made writes its one line, whatever the retry itself gives.

Written by the slice tester from the sealed contract `.engine/slices/json-retry.md`, without the code.
"""

import json

import pytest
from google.genai import errors

from tests.json_retry_world import (
    METHODS,
    SECOND,
    SECRETS,
    Step,
    client_error,
    model_lines,
    retried,
    scripted_ai,
    server_error,
)


def test_q1_a_retry_that_fails_too_writes_its_one_retried_line(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG")
    for method in METHODS:
        failures: list[Step] = [server_error(504), client_error(400), RuntimeError("мережа")]
        for second in failures:
            model_lines(capsys, caplog)
            ai, client = scripted_ai(server_error(504), second, SECOND)
            # the call fails; which of the two exceptions goes on is not this question
            with pytest.raises((errors.ServerError, errors.ClientError, RuntimeError)):
                method.call(ai)
            assert len(client.models.sent) == 2, (method.name, second, len(client.models.sent))
            found = retried(model_lines(capsys, caplog))
            assert len(found) == 1, (method.name, second, found)
            assert found[0].get("event") == "model", found
            assert found[0].get("task_type") == method.task_type, found
            written = json.dumps(found[0], ensure_ascii=False)
            assert not any(secret in written for secret in SECRETS), found
