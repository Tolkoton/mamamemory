"""Test helpers of the slice read-failure-words: a stand-in Google whose time zone can be down too, a calendar
fake whose `timezone()` or `list_agenda` raises a given error, and the call of `schedule.show` that hands back
the reply or the exception it raised (so a test fails on its assertion, not on the code's exception).

Written by the slice tester from the sealed contract `.engine/slices/read-failure-words.md` and the public
signatures, without the code. The app and its stand-in Google are those of `tests/f6_close_world.py`: `NOW`
is Monday 10 November 2036, 10:07 Berlin (09:07Z); the week is Monday 10 – Sunday 16 November.
"""

from dataclasses import replace
from datetime import date, datetime
from typing import Any, cast

import pytest
import requests

from mamamemory.integrations.google_work import AgendaItem, GoogleWork
from mamamemory.planning import schedule
from mamamemory.replies import Reply
from tests.f6_close_world import LiveGoogle, event, task
from tests.f6_tools_world import BERLIN, BROKEN_500, NOW
from tests.show_schedule_world import AgendaCalendar
from tests.test_one_task_google_work import Answer, path
from tests.test_one_task_planning import make_config, make_session

CALENDAR_FAILED_TEXT = "Не вдалося прочитати календар, спробуйте ще раз."
"""The words of the contract, written by hand: `schedule.CALENDAR_FAILED`."""
GENERAL_FAILED_TEXT = "Не вдалося, спробуйте ще раз."
"""The general words of `http._answer` that other failures keep."""
WEEK_PHRASE = "що в мене на цей тиждень?"
PERIOD_PHRASES = (
    "що в мене сьогодні?",
    "що в мене завтра?",
    "що в мене на цей тиждень?",
    "що в мене наступного тижня?",
)
"""One phrase of each period `schedule.period` knows: today, tomorrow, week, next week."""

# Tuesday 11 November 2036, 14:00-15:00 Berlin: inside the week of `NOW`.
DOCTOR_TUE = event("e-1", "Лікар", "2036-11-11T14:00:00+01:00", "2036-11-11T15:00:00+01:00")
BILL_TASK = task("t-1", "Оплатити світло", date(2036, 11, 12))


class DownGoogle(LiveGoogle):
    """`LiveGoogle` whose `down` may also hold `"timezone"`: the calendar's time-zone setting answers 500."""

    def route(self, request: requests.PreparedRequest) -> Answer:
        if "timezone" in self.down and path(request).endswith("/settings/timezone"):
            return BROKEN_500
        return super().route(request)


def google(*down: str) -> DownGoogle:
    """Mama's Google with one task due Wednesday and the doctor on Tuesday; `down` names what answers 500
    (`"timezone"`, `"events"`, `"tasks"`)."""
    found = DownGoogle([BILL_TASK], [DOCTOR_TUE])
    found.down.update(down)
    return found


class FailingCalendar(AgendaCalendar):
    """`AgendaCalendar` in Berlin with the doctor on Tuesday whose read `fails_on` (`"timezone"` or
    `"list_agenda"`) raises `error`; every other read answers."""

    def __init__(self, fails_on: str, error: BaseException) -> None:
        super().__init__(BERLIN)
        self.fails_on = fails_on
        self.error = error

    def timezone(self) -> str:
        if self.fails_on == "timezone":
            self.log.append("timezone")
            raise self.error
        return super().timezone()

    def list_agenda(self, time_min: datetime, time_max: datetime) -> list[AgendaItem]:
        if self.fails_on == "list_agenda":
            self.log.append("list_agenda")
            raise self.error
        return super().list_agenda(time_min, time_max)


def show(text: str, calendar: Any, *, use_tasks: bool) -> Reply:
    """`schedule.show` at `NOW` with `use_tasks` as given."""
    return schedule.show(
        make_session(),
        text,
        calendar=cast(GoogleWork, calendar),
        now=NOW,
        config=replace(make_config(), use_tasks=use_tasks),
    )


def outcome(text: str, calendar: Any, *, use_tasks: bool) -> Reply | Exception:
    """What `show` gave: its reply, or the exception it raised."""
    try:
        return show(text, calendar, use_tasks=use_tasks)
    except Exception as exc:
        return exc


def journal(capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture) -> str:
    """Everything the run wrote: stdout, stderr and the logging records."""
    out, err = capsys.readouterr()
    return out + err + caplog.text
