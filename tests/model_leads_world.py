"""Test helpers of the slice model-leads (`.engine/slices/model-leads.md`): the Google emulator `walker`, a
scripted fake `google-genai` client, and `lead.turn` / `lead.confirm` with a clock the test moves.

`NOW` is Friday 4 December 2026, 10:00 Berlin (09:00Z).
"""

import dataclasses
import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from google.genai import errors, types

from mamamemory import lead, walker
from mamamemory.config import Config
from mamamemory.integrations.ai import AI
from mamamemory.integrations.google_work import EVENTS_URL, TASKS_URL, GoogleWork
from mamamemory.integrations.store import InMemoryStore
from mamamemory.replies import Question, Reply
from tests.test_one_task_planning import make_config, make_session

NOW = datetime(2026, 12, 4, 9, 0, tzinfo=UTC)
ZONE = "Europe/Berlin"
CONVERSATION = "c1"


def call(name: str, args: dict[str, Any] | None = None, call_id: str = "") -> types.Part:
    return types.Part(function_call=types.FunctionCall(id=call_id or None, name=name, args=args or {}))


def answer(*parts: types.Part) -> types.GenerateContentResponse:
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=list(parts)))]
    )


def says(text: str) -> types.GenerateContentResponse:
    return answer(types.Part(text=text))


def calls(*parts: types.Part) -> types.GenerateContentResponse:
    return answer(*parts)


class Model:
    """Answers each `generate_content` with the next response of the queue; records every request."""

    def __init__(self) -> None:
        self.queue: list[types.GenerateContentResponse | Exception | Callable[[], Any]] = []
        self.sent: list[list[types.Content]] = []

    def then(self, *items: types.GenerateContentResponse | Exception | Callable[[], Any]) -> "Model":
        self.queue += list(items)
        return self

    def generate_content(self, *args: Any, **kwargs: Any) -> types.GenerateContentResponse:
        contents = kwargs.get("contents", args[1] if len(args) > 1 else [])
        listed = contents if isinstance(contents, list) else [contents]
        self.sent.append(
            [types.Content.model_validate(c.model_dump()) for c in listed if isinstance(c, types.Content)]
        )
        if not self.queue:
            raise AssertionError("the model was called with nothing scripted")
        item = self.queue.pop(0)
        if isinstance(item, Exception):
            raise item
        if callable(item) and not isinstance(item, types.GenerateContentResponse):
            return cast(types.GenerateContentResponse, item())
        return item


class Client:
    def __init__(self, model: Model) -> None:
        self.models = model


def server_error() -> errors.ServerError:
    return errors.ServerError(503, {"error": {"code": 503, "message": "busy", "status": "UNAVAILABLE"}})


class Clock:
    def __init__(self, at: datetime = NOW) -> None:
        self.at = at

    def __call__(self) -> datetime:
        return self.at


def lead_config() -> Config:
    return dataclasses.replace(make_config(), lead=True, use_tasks=True)


@dataclasses.dataclass
class World:
    memory: walker.MemoryGoogle = dataclasses.field(default_factory=lambda: walker.MemoryGoogle(NOW, ZONE))
    store: InMemoryStore = dataclasses.field(default_factory=InMemoryStore)
    model: Model = dataclasses.field(default_factory=Model)
    clock: Clock = dataclasses.field(default_factory=Clock)
    config: Config = dataclasses.field(default_factory=lead_config)
    numbered: int = 0

    def __post_init__(self) -> None:
        self.session = make_session("acc-lead")
        self.ai = AI(lambda: Client(self.model), self.config)

    def work(self) -> GoogleWork:
        return GoogleWork(
            self.memory, call_timeout_s=10, deadline=self.clock.at + timedelta(hours=1), now=self.clock
        )

    def say(
        self,
        text: str,
        reply_to: Question | None = None,
        *,
        message_id: str | None = None,
        conversation: str | None = CONVERSATION,
        deadline: datetime | None = None,
    ) -> Reply:
        self.numbered += 1
        return lead.turn(
            self.session, text, reply_to, ai=self.ai, calendar=self.work(), store=self.store,
            config=self.config,
            now=self.clock.at, deadline=deadline or self.clock.at + timedelta(seconds=20),
            conversation=conversation, message_id=message_id or f"m{self.numbered}", clock=self.clock,
            sleep=lambda seconds: None,
        )  # fmt: skip

    def press(self, reply: Reply, fingerprint: str | None = None) -> Reply:
        assert reply.plan is not None
        return lead.confirm(
            self.session, reply.plan.plan_id, fingerprint or reply.plan.fingerprint, calendar=self.work(),
            store=self.store, now=self.clock.at,
        )  # fmt: skip

    # --- the emulator -------------------------------------------------------------------------------------

    def event(self, title: str, start_local: str, minutes: int = 60) -> str:
        start = datetime.fromisoformat(start_local).replace(tzinfo=_tz())
        body = {
            "summary": title,
            "start": {"dateTime": start.isoformat()},
            "end": {"dateTime": (start + timedelta(minutes=minutes)).isoformat()},
        }
        return str(self.memory.request("POST", EVENTS_URL, json=body).json()["id"])

    def task(self, title: str, due: str | None = None, *, monthly: bool = False) -> str:
        body = {"title": title} | ({"due": f"{due}T00:00:00.000Z"} if due else {})
        task_id = str(self.memory.request("POST", TASKS_URL, json=body).json()["id"])
        if monthly:
            self.memory.repeat_monthly(task_id)
        return task_id

    def google(self) -> dict[str, list[str]]:
        events = self.memory.request("GET", EVENTS_URL).json().get("items", [])
        tasks = self.memory.request("GET", TASKS_URL).json().get("items", [])
        return {
            "calendar": sorted(f"{e['start']['dateTime']} {e.get('summary')}" for e in events),
            "tasks": sorted(f"{t.get('title')} {t.get('status')} {t.get('due', '')}" for t in tasks),
        }

    # --- what the model was sent --------------------------------------------------------------------------

    def last_sent(self) -> list[types.Content]:
        return self.model.sent[-1]

    def stored_history(self) -> list[dict[str, Any]]:
        doc = self.store.get(self.session.account_id, f"{lead.LEAD}/{CONVERSATION}") or {}
        return list(json.loads(doc.get("history") or "[]"))

    def plan_state(self, plan_id: str) -> str:
        doc = self.store.get(self.session.account_id, f"{lead.PLANS}/{plan_id}") or {}
        return str(doc.get("state"))


def _tz() -> Any:
    from zoneinfo import ZoneInfo

    return ZoneInfo(ZONE)


def texts_of(contents: list[types.Content]) -> list[str]:
    return [part.text for content in contents for part in (content.parts or []) if part.text]


def names_called(contents: list[types.Content]) -> list[str]:
    return [
        str(part.function_call.name)
        for content in contents
        for part in (content.parts or [])
        if part.function_call is not None
    ]


def names_answered(contents: list[types.Content]) -> list[str]:
    return [
        str(part.function_response.name)
        for content in contents
        for part in (content.parts or [])
        if part.function_response is not None
    ]


def well_formed(contents: list[types.Content]) -> bool:
    """Roles alternate, starting with `user`; each step's calls are answered by the next `user` content."""
    roles = [content.role for content in contents]
    if not roles or roles[0] != "user" or any(a == b for a, b in zip(roles, roles[1:], strict=False)):
        return False
    for index, content in enumerate(contents):
        asked = [p.function_call.name for p in (content.parts or []) if p.function_call is not None]
        if asked:
            following = contents[index + 1] if index + 1 < len(contents) else None
            got = [p.function_response.name for p in ((following.parts or []) if following else [])
                   if p.function_response is not None]  # fmt: skip
            if sorted(str(a) for a in asked) != sorted(str(g) for g in got):
                return False
    return True


ADD_MEETING = {
    "changes": [{"op": "calendar_add", "title": "Зустріч з Шарлоттою", "start": "2026-12-06T11:00"}]
}
