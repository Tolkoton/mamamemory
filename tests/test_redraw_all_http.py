"""Contract tests of the slice redraw-all on the routes: «так» under a plan (`/api/plan/confirm`) redraws the
shown cards (Seam 3), and a route hands the request's `now` to the redraw (a day card is read from the
request's clock).

Written by the slice tester from the sealed contract `.engine/slices/redraw-all.md`, without the code.
The plan is drafted directly by `planning.start` (the google-tasks world: Monday 9 November 2026, 10:07
Berlin; a 30-minute task lands at 10:15 Berlin), then confirmed through the app. The stand-in Google keeps a
request's writes as the contract names them (`changes`, `event_changes`, `task_inserts`) and, like a Google
that has not caught up, lists neither the plan's new event nor its new task.
"""

from datetime import date, datetime
from typing import Any, cast

from fastapi.testclient import TestClient
from google.oauth2.credentials import Credentials

from mamamemory import access
from mamamemory.access import Session
from mamamemory.config import SCOPES
from mamamemory.http.app import create_app
from mamamemory.integrations.ai import AI
from mamamemory.integrations.google_auth import GoogleAuth, Tokens
from mamamemory.integrations.google_work import AgendaItem, GoogleWork, TaskItem
from tests.google_tasks_world import TasksCalendar, WithTasks, with_tasks
from tests.redraw_all_world import (
    NOW_START,
    TASKS,
    TASKS_HEADING,
    TODAY,
    AgendaApp,
    AgendaGoogle,
    Change,
    agenda,
    drawn,
    task,
    timed,
    utc,
)
from tests.row_press_world import question_id, rows
from tests.several_tasks_world import NOTARY, SEEDS
from tests.several_tasks_world import task as spoken
from tests.test_one_task_http import SUB, Clock, FakeGoogle
from tests.test_one_task_planning import NOW as PLAN_NOW
from tests.test_one_task_planning import shown as plan_of

WEEK_OF_9 = agenda("2026-11-09T08:00:00+01:00", "2026-11-16T00:00:00+01:00", "На цей тиждень")


class PlanCalendar(TasksCalendar):
    """`TasksCalendar` keeping the request's writes as `GoogleWork` does, listing none of its new events."""

    def __init__(self, *open_tasks: TaskItem) -> None:
        super().__init__(*open_tasks)
        self.changes: list[Change] = []
        self.event_changes: list[Change] = []
        self.task_inserts: list[Change] = []
        self.agenda_reads = 0

    def insert_event(self, event_id: str, title: str, start: datetime, end: datetime) -> str:
        found = super().insert_event(event_id, title, start, end)
        self.changes.append(("insert_event", event_id, {}))
        fields = {"title": title, "start": start.isoformat(), "end": end.isoformat()}
        self.event_changes.append(("insert_event", event_id, fields))
        return found

    def insert_task(self, title: str, due: Any = None) -> str:
        found = super().insert_task(title)
        self.changes.append(("insert_task", found, {}))
        self.task_inserts.append(("insert_task", found, {"title": title}))
        return found

    def list_agenda(self, time_min: datetime, time_max: datetime) -> list[AgendaItem]:
        self.agenda_reads += 1
        return []


def confirm_app(w: WithTasks) -> TestClient:
    w.session = Session(account_id=SUB, google_credentials=lambda: Credentials("at-test"))
    w.store.set(
        SUB,
        access.TOKENS_PATH,
        access.tokens_document(
            Tokens(access_token="at-1", refresh_token="rt-1", id_token="idt-1", scopes=frozenset(SCOPES)),
            PLAN_NOW,
        ),
    )
    app = create_app(
        w.config,
        w.store,
        cast(GoogleAuth, FakeGoogle()),
        Clock(PLAN_NOW),
        ai=cast(AI, w.ai),
        calendar=lambda session, started: cast(GoogleWork, w.calendar),
    )
    client = TestClient(
        app, base_url="https://testserver", follow_redirects=False, raise_server_exceptions=False
    )
    client.cookies.set(
        "mm_session", access.session_cookie_value(SUB, "mama@example.com", PLAN_NOW, key=w.config.session_key)
    )
    return client


def confirm(client: TestClient, w: WithTasks, sources: list[dict[str, Any]]) -> dict[str, Any]:
    plan_id, fingerprint = plan_of(w.start())
    shown_cards = [{"card_id": f"c{n}", "source": s} for n, s in enumerate(sources, start=1)]
    resp = client.post(
        "/api/plan/confirm", json={"plan_id": plan_id, "fingerprint": fingerprint, "shown": shown_cards}
    )
    assert resp.status_code == 200, (resp.status_code, resp.text)
    body: dict[str, Any] = resp.json()
    return body


# ------------------------------------------------------------------ Seam 3: «так» under a plan redraws


def test_seam3_yes_under_a_plan_redraws_the_week_card_with_the_plans_event_calendar_does_not_list_yet() -> (
    None
):
    w = with_tasks(spoken(NOTARY), ask_priorities=False)
    calendar = PlanCalendar()
    w.calendar = calendar
    client = confirm_app(w)
    body = confirm(client, w, [WEEK_OF_9])
    assert calendar.insert_calls, "the plan wrote no event"
    event_id = calendar.insert_calls[0]
    redraw = body.get("redraw")
    assert isinstance(redraw, list), body
    card, text = drawn(redraw, "c1")
    assert card == (
        "На цей тиждень",
        [("Понеділок, 9 листопада", [("10:15", NOTARY, event_id)])],
        agenda("2026-11-09T10:07:00+01:00", "2026-11-16T00:00:00+01:00", "На цей тиждень"),
    )
    assert text == f"На цей тиждень:\nПонеділок, 9 листопада:\n• 10:15 {NOTARY}"


def test_seam3_yes_under_a_plan_that_adds_a_task_redraws_the_tasks_card_with_it_at_the_end() -> None:
    w = with_tasks(spoken(SEEDS, needs_time=False, duration_min=None), ask_priorities=False)
    calendar = PlanCalendar()
    w.calendar = calendar
    client = confirm_app(w)
    plan_id, fingerprint = plan_of(w.start())
    calendar.open_tasks = [TaskItem("tk-9", "Полити квіти")]
    resp = client.post(
        "/api/plan/confirm",
        json={"plan_id": plan_id, "fingerprint": fingerprint, "shown": [{"card_id": "c1", "source": TASKS}]},
    )
    body = resp.json()
    assert calendar.inserted == [SEEDS], calendar.inserted
    redraw = body.get("redraw")
    assert isinstance(redraw, list) and len(redraw) == 1, body
    assert redraw[0]["card_id"] == "c1"
    assert rows(redraw[0]["card"]) == [
        ("Полити квіти", None, "tk-9"),
        (SEEDS, None, calendar.task_inserts[0][1]),
    ]
    assert SEEDS in redraw[0]["text"]


# ------------------------------------------------------------------ the request's now reaches the redraw


def test_the_answer_route_redraws_a_today_card_from_the_requests_clock() -> None:
    breakfast = timed("ev-b", "Сніданок", utc(11, 20, 8), utc(11, 20, 8, 30), date(2026, 11, 20))
    doctor = timed("ev-doc", "Лікар", utc(11, 20, 14), utc(11, 20, 15), date(2026, 11, 20))
    google = AgendaGoogle(
        open=[
            task("t-1", "Купити мило", date(2026, 11, 20)),
            task("t-2", "Полити квіти", date(2026, 11, 20)),
        ],
        events=[breakfast, doctor],
    )
    app = AgendaApp(google)
    pressed = app.press("t-1", "Купити мило", "delete", shown=[{"card_id": "c1", "source": TODAY}])
    answered = app.answer(question_id(pressed), "так", shown=[{"card_id": "c1", "source": TODAY}])
    redraw = answered.get("redraw")
    assert isinstance(redraw, list), answered
    card, text = drawn(redraw, "c1")
    assert card == (
        "На сьогодні",
        [(None, [("15:00", "Лікар", "ev-doc")]), (TASKS_HEADING, [(None, "Полити квіти", "t-2")])],
        agenda(NOW_START, "2026-11-21T00:00:00+01:00", "На сьогодні"),
    )
    assert text == "На сьогодні:\n• 15:00 Лікар\nЗадачі без часу:\n• Полити квіти"
