"""Disputed contract test of the slice read-failure-words: it depends on the question Q1 to the contract and
is sealed after the planner's answer.

Written by the slice tester from the sealed contract `.engine/slices/read-failure-words.md`, without the code.

Q1: the line of «Seam (contract)» «`schedule.show`: збій будь-якого читання календаря в ньому
(`calendar.timezone()`, `calendar.list_agenda`) — `Reply(CALENDAR_FAILED)`» speaks of every failure while
«Invariants» says None, and Seam 1 shows only Google answering 500. Reading taken: every exception either
read raises, other than `LoginExpired`, `MissingScopes` and `NotSignedIn`, is such a failure — a dropped
connection, a timeout, the passed deadline of `GoogleWork` (`DeadlinePassed`), a malformed answer
(`ValueError`, `KeyError`), any other error — and gives `Reply(CALENDAR_FAILED)`, as `schedule.tasks` gives
`TASKS_FAILED` for any error of the tasks.
"""

import requests

from mamamemory.integrations.google_work import DeadlinePassed
from mamamemory.replies import Reply
from tests.read_failure_words_world import (
    CALENDAR_FAILED_TEXT,
    PERIOD_PHRASES,
    FailingCalendar,
    outcome,
)


def test_q1_any_other_error_of_either_calendar_read_gives_reply_calendar_failed() -> None:
    expected = Reply(CALENDAR_FAILED_TEXT)
    errors: tuple[Exception, ...] = (
        requests.ConnectionError("connection dropped"),
        requests.Timeout("read timed out"),
        DeadlinePassed("GET calendar"),
        ValueError("bad json"),
        KeyError("items"),
        RuntimeError("calendar down"),
    )
    for fails_on in ("timezone", "list_agenda"):
        for error in errors:
            for text in (PERIOD_PHRASES[0], PERIOD_PHRASES[2]):
                for use_tasks in (False, True):
                    found = outcome(text, FailingCalendar(fails_on, error), use_tasks=use_tasks)
                    assert found == expected, (fails_on, repr(error), text, use_tasks, found)
