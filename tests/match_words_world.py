"""Test helpers of the slice match-words: a real `GoogleWork` over a stand-in transport that answers the Tasks
list, the Calendar zone and the events list (paged, in time order, as Google gives them with
`orderBy=startTime`), and a tool context over it.

Written by the slice tester from the sealed contract `.engine/slices/match-words.md`, without the code.
`NOW` is Monday 9 November 2026, 10:07 Berlin (09:07Z).
"""

import json
from datetime import UTC, datetime, timedelta
from typing import Any

import requests
from google.auth.transport.requests import AuthorizedSession
from google.oauth2.credentials import Credentials

from mamamemory.integrations.google_work import GoogleWork
from mamamemory.integrations.store import InMemoryStore
from mamamemory.tools import Tool, ToolContext
from tests.confirm_core_world import ACTION_PATH, no_model, tool
from tests.test_one_task_google_work import CALL_TIMEOUT_S, T0, Answer, Clock, Transport, path, query
from tests.test_one_task_planning import make_config, make_session

NOW = datetime(2026, 11, 9, 9, 7, tzinfo=UTC)
LATER = datetime(2030, 1, 1, tzinfo=UTC)
BERLIN = "Europe/Berlin"
EVENTS_PATH = "/calendar/v3/calendars/primary/events"
TIME_MIN = datetime(2026, 11, 8, 23, 0, tzinfo=UTC)
TIME_MAX = datetime(2027, 11, 8, 23, 0, tzinfo=UTC)
PROPOSING = ("tasks_delete", "tasks_complete", "calendar_delete")


def task(task_id: str, title: str) -> dict[str, str]:
    return {"kind": "tasks#task", "id": task_id, "title": title, "status": "needsAction"}


def event(event_id: str, summary: str, start: str, end: str, **extra: Any) -> dict[str, Any]:
    """A timed event; `start` / `end` are local Berlin times with their offset."""
    return {
        "id": event_id,
        "status": "confirmed",
        "summary": summary,
        "start": {"dateTime": start},
        "end": {"dateTime": end},
        **extra,
    }


def google(
    tasks: list[dict[str, str]] | None = None, pages: list[list[dict[str, Any]]] | None = None
) -> tuple[GoogleWork, Transport]:
    """Tasks answer `tasks` in one page; events answer `pages` one after another by `nextPageToken`."""
    listed = list(tasks or [])
    paged = pages or [[]]

    def route(request: requests.PreparedRequest) -> Answer:
        where = path(request)
        if where.endswith("/settings/timezone"):
            return 200, {"kind": "calendar#setting", "id": "timezone", "value": BERLIN}
        if where.startswith("/tasks/"):
            return 200, {"kind": "tasks#tasks", "items": listed}
        number = int(query(request).get("pageToken", ["0"])[0])
        page: dict[str, Any] = {"timeZone": BERLIN, "items": paged[number]}
        if number + 1 < len(paged):
            page["nextPageToken"] = str(number + 1)
        return 200, page

    transport = Transport(route)
    session = AuthorizedSession(Credentials("at-test"))
    session.mount("https://tasks.googleapis.com/", transport)
    session.mount("https://www.googleapis.com/", transport)
    work = GoogleWork(
        session, call_timeout_s=CALL_TIMEOUT_S, deadline=T0 + timedelta(seconds=60), now=Clock(T0)
    )
    return work, transport


def event_requests(transport: Transport) -> list[requests.PreparedRequest]:
    return [r for r in transport.sent if path(r) == EVENTS_PATH]


class ToolWorld:
    """One account, one store, a real `GoogleWork` over the stand-in transport."""

    def __init__(self, work: GoogleWork) -> None:
        self.work = work
        self.session = make_session()
        self.store = InMemoryStore()
        self.config = make_config()

    def context(self) -> ToolContext:
        return ToolContext(
            session=self.session,
            text="видали",
            now=NOW,
            deadline=LATER,
            store=self.store,
            calendar=self.work,
            ai=no_model(self.config),
            config=self.config,
            message_id="m-1",
            pending_action=None,
        )

    def run(self, name: str, args: dict[str, Any]) -> str:
        """Runs the tool `name` with `args`; the text of the reply it shows."""
        found: Tool = tool(name)
        result = found.run(self.context(), args)
        assert result.reply is not None
        return result.reply.text

    def proposed(self) -> list[str]:
        """The ids of the items of the current proposal, in its order; empty when there is none."""
        current = self.store.get(self.session.account_id, ACTION_PATH)
        if current is None:
            return []
        return [str(item["id"]) for item in current["items"]]


def tool_text(name: str) -> str:
    """Everything the model reads of a tool: its description and its parameter schema."""
    found: Tool = tool(name)
    return found.description + "\n" + json.dumps(found.parameters_json_schema, ensure_ascii=False)
