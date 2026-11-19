"""Disputed contract tests of the slice tools-retry: they stand on questions to the contract (Q1, Q2) and
are sealed only after the slice planner answers them.

Q1: a broken step whose answer arrives after `context.deadline` has passed is not retried and the loop
gives `None` — is that step still «такий крок» that writes a line `{"event": "tools", "kind": "Malformed",
…, "retried": false}`, or may the loop give `None` on the deadline before it looks at the step, with no
line? Reading taken: the line is written, `retried: false` (every such step writes a line; the Exit
criterion reads `retried: false` lines «коли бюджет повтору й дедлайн були вільні», so such a line may
also stand where the deadline was not free).

Q2: a step whose content holds a text part and no call, with `finish_reason` `MALFORMED_RESPONSE` /
`MALFORMED_FUNCTION_CALL` — is it «крок моделі, де немає викликів (`content` `None`, `parts` `None` чи
порожні)» and retried, or is the parenthesis the definition, so that it is «текст без виклику» of «Does NOT
do: повтору на текст без виклику» and gives `None` after one call, as before? Reading taken: the
parenthesis is the definition — a step with a text part is not retried, whatever its `finish_reason`.

Written by the slice tester from the sealed contract `.engine/slices/tools-retry.md`, without the code.
"""

from datetime import UTC, datetime, timedelta

import pytest
from google.genai import types

from tests.tools_loop_world import context, real_ai, text_part
from tests.tools_retry_world import FINISH, broken, look_and_finish, malformed, slow_first, steps, tools_lines


def test_q1_a_broken_step_after_the_deadline_writes_a_malformed_line_retried_false(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG")
    _, tools = look_and_finish()
    ai, client = real_ai(slow_first(broken("MALFORMED_RESPONSE"), FINISH))
    deadline = datetime.now(UTC) + timedelta(seconds=0.3)
    assert (
        ai.run_tools("tools", "system", "видали задачу купити ліки", tools, context(deadline=deadline))
        is None
    )
    assert len(client.models.sent) == 1
    _, lines = tools_lines(capsys, caplog)
    found = malformed(lines)
    assert [line.get("retried") for line in found] == [False], lines
    assert str(found[0].get("finish")).endswith("MALFORMED_RESPONSE"), found


def test_q2_a_text_part_without_a_call_is_not_retried_even_with_a_malformed_finish_reason() -> None:
    _, tools = look_and_finish()
    for finish in ("MALFORMED_RESPONSE", "MALFORMED_FUNCTION_CALL"):
        content = types.Content(role="model", parts=[text_part("Видалити задачу «купити ліки»?")])
        ai, client = real_ai(steps(broken(finish, content), FINISH))
        assert ai.run_tools("tools", "system", "видали задачу купити ліки", tools, context()) is None, finish
        assert len(client.models.sent) == 1, finish
