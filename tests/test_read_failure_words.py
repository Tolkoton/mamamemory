"""Contract tests of the slice read-failure-words: a calendar that does not answer is named in the reply
(Seam 1, through the app without the tool flag and with it, and at the level of `schedule.show`).

Written by the slice tester from the sealed contract `.engine/slices/read-failure-words.md` and the public
signatures, without the code. The app is the whole app as deployed (`tests/f6_close_world.CloseApp`) with
the real `GoogleWork` over a stand-in Google; a failure is that Google answering 500. Which other failures
of a calendar read count (a dropped connection, a timeout, a passed deadline, a malformed answer) is the
question Q1, tested in `test_read_failure_words_disputed.py` only. Every expected text is written by hand.
"""

from typing import Any

import pytest

from mamamemory.errors import LoginExpired, MissingScopes, NotSignedIn
from mamamemory.replies import Reply
from tests.f6_close_world import CloseApp, card_rows
from tests.read_failure_words_world import (
    CALENDAR_FAILED_TEXT,
    GENERAL_FAILED_TEXT,
    PERIOD_PHRASES,
    WEEK_PHRASE,
    FailingCalendar,
    google,
    journal,
    outcome,
    show,
)
from tests.test_one_task_http import SUB

ROUTE_SCHEDULE = {"intent": "schedule"}


def assert_calendar_failed(reply: dict[str, Any]) -> None:
    """The reply names the calendar: the words of `CALENDAR_FAILED`, no card, no question."""
    assert reply["text"] == CALENDAR_FAILED_TEXT, reply
    assert reply.get("card") is None, reply
    assert reply.get("question") is None, reply


# --- Seam 1 (а): only the events answer 500 ---------------------------------------------------------------


def test_seam1_a_without_the_flag_events_that_answer_500_give_the_calendar_failure_words() -> None:
    app = CloseApp(google("events"), flags=())
    app.model.answers["route"] = ROUTE_SCHEDULE

    assert_calendar_failed(app.message(WEEK_PHRASE, "m-1"))


def test_seam1_a_with_the_flag_calendar_list_answers_the_failure_itself_without_tool_failed_or_the_router(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG")
    app = CloseApp(google("events"))
    app.model.answers["route"] = ROUTE_SCHEDULE
    app.model.plan("calendar_list", {"period": "week"})

    reply = app.message(WEEK_PHRASE, "m-1")

    assert_calendar_failed(reply)
    assert app.model.tool_configs, "the tool loop did not run"
    assert app.model.planned == [], "the loop did not call calendar_list"
    assert "route" not in app.model.asked, "the router answered, not calendar_list"
    written = journal(capsys, caplog)
    assert "ToolFailed" not in written, written


# --- Seam 1 (б): every call to Google answers 500, the time zone too ---------------------------------------


def test_seam1_b_without_the_flag_every_google_call_500_gives_the_calendar_failure_words() -> None:
    app = CloseApp(google("timezone", "events", "tasks"), flags=())
    app.model.answers["route"] = ROUTE_SCHEDULE

    assert_calendar_failed(app.message(WEEK_PHRASE, "m-1"))


def test_seam1_b_with_the_flag_a_time_zone_that_fails_skips_the_loop_and_the_router_names_the_failure() -> (
    None
):
    for down in (("timezone", "events", "tasks"), ("timezone",)):
        app = CloseApp(google(*down))
        app.model.answers["route"] = ROUTE_SCHEDULE
        app.model.plan("calendar_list", {"period": "week"})

        reply = app.message(WEEK_PHRASE, "m-1")

        assert reply["text"] == CALENDAR_FAILED_TEXT, (down, reply)
        assert reply.get("card") is None and reply.get("question") is None, (down, reply)
        assert app.model.tool_configs == [], (down, "the tool loop ran")
        assert app.model.asked.get("route"), (down, "the phrase did not go through the router")


# --- schedule.show itself ---------------------------------------------------------------------------------


def test_show_any_calendar_read_that_answers_500_gives_reply_calendar_failed_for_every_period() -> None:
    expected = Reply(CALENDAR_FAILED_TEXT)
    for down in (("timezone",), ("events",), ("timezone", "events", "tasks")):
        for text in PERIOD_PHRASES:
            for use_tasks in (False, True):
                found = outcome(text, google(*down).work(), use_tasks=use_tasks)
                assert found == expected, (down, text, use_tasks, found)


def test_show_login_expired_missing_scopes_and_not_signed_in_go_up_from_either_calendar_read() -> None:
    errors: tuple[Exception, ...] = (
        LoginExpired("refresh refused"),
        MissingScopes(frozenset({"https://www.googleapis.com/auth/calendar"})),
        NotSignedIn("no session"),
    )
    for fails_on in ("timezone", "list_agenda"):
        for error in errors:
            for use_tasks in (False, True):
                with pytest.raises(type(error)):
                    show(WEEK_PHRASE, FailingCalendar(fails_on, error), use_tasks=use_tasks)


# --- what stays as it was ---------------------------------------------------------------------------------


def test_seam1_tasks_not_read_and_calendar_read_still_show_the_card_with_the_events() -> None:
    for flags in ((), (SUB,)):
        app = CloseApp(google("tasks"), flags=flags)
        app.model.answers["route"] = ROUTE_SCHEDULE
        app.model.plan("calendar_list", {"period": "week"})

        reply = app.message(WEEK_PHRASE, "m-1")

        assert reply.get("card") is not None, (flags, reply)
        rows = [(time, text) for _, section in card_rows(reply) for time, text, _ in section]
        assert ("14:00", "Лікар") in rows, (flags, rows)
        assert reply["text"] != CALENDAR_FAILED_TEXT, (flags, reply)


def test_a_failure_of_the_model_keeps_the_general_words() -> None:
    def broken(prompt: str) -> dict[str, Any]:
        raise RuntimeError("the model does not answer")

    app = CloseApp(google(), flags=())
    app.model.answers["route"] = broken

    reply = app.message(WEEK_PHRASE, "m-1")

    assert reply["text"] == GENERAL_FAILED_TEXT, reply
    assert reply.get("card") is None and reply.get("question") is None, reply
