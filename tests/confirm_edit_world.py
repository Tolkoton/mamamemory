"""Test helpers of the slice confirm-edit: a fake Google that records the arguments of every move and patch, a
model fake that answers `parse_when` from what the test put there, a world that runs the editing tools and
answers by word (`handle_message`) and by button (`POST /api/action/answer`).

Written by the slice tester from the sealed contract `.engine/slices/confirm-edit.md`, without the code.
`NOW` is Monday 9 November 2026, 10:07 Berlin (09:07Z); Europe/Berlin is UTC+1 in November.
"""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any, cast

from fastapi.testclient import TestClient
from google.oauth2.credentials import Credentials

from mamamemory import access, assistant, tools
from mamamemory.access import Session
from mamamemory.config import SCOPES
from mamamemory.http.app import create_app
from mamamemory.integrations.ai import AI
from mamamemory.integrations.google_auth import GoogleAuth, Tokens
from mamamemory.integrations.google_work import AgendaItem, GoogleWork, TaskItem
from mamamemory.integrations.store import InMemoryStore
from mamamemory.replies import Question, Reply
from mamamemory.tools import Tool, ToolContext
from tests.confirm_core_world import FakeWork, no_model
from tests.test_one_task_http import MAMA, SUB, Clock, FakeGoogle
from tests.test_one_task_planning import make_config
from tests.tools_loop_world import ToolsAI

NOW = datetime(2026, 11, 9, 9, 7, tzinfo=UTC)
LATER = datetime(2030, 1, 1, tzinfo=UTC)
FLAG = "settings/use_tools"
ACTION_PATH = "actions/current"
NOT_ACTUAL = "Питання вже не діє."
FAILED = "Не вдалося змінити, спробуйте ще раз."
NOTHING_CHANGED = "Добре, нічого не змінюю."
YES_NO = ["так", "ні"]
DOCTOR = "Лікар"
MEDS = "Купити ліки"


def utc(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


def not_found(title: str) -> str:
    return (
        f"Не знайшла задачі чи події «{title}». Скажіть назву інакше чи спитайте «які в мене задачі?», щоб "
        "побачити список."
    )


def event(event_id: str, title: str, start: datetime, end: datetime) -> AgendaItem:
    """A timed event; `day` is its UTC date (no event of these tests crosses midnight in Berlin)."""
    return AgendaItem(title=title, start=start, day=start.date(), all_day=False, id=event_id, end=end)


def all_day(event_id: str, title: str, day: date) -> AgendaItem:
    return AgendaItem(title=title, start=None, day=day, all_day=True, id=event_id, end=None)


def task(task_id: str, title: str, due: date | None = None) -> TaskItem:
    return TaskItem(id=task_id, title=title, due=due)


# Tuesday 10 November 14:00-15:00 Berlin; Wednesday 11 November 12:00-13:00; Friday 13 November 9:00-10:00.
DOCTOR_TUE = event("e-1", DOCTOR, utc(2026, 11, 10, 13), utc(2026, 11, 10, 14))
DOCTOR_WED = event("e-3", DOCTOR, utc(2026, 11, 11, 11), utc(2026, 11, 11, 12))
DOCTOR_FRI = event("e-2", DOCTOR, utc(2026, 11, 13, 8), utc(2026, 11, 13, 9))


@dataclass
class EditWork(FakeWork):
    """`FakeWork` of confirm-core whose `move_event` and `patch_task` also keep their arguments."""

    moves: list[tuple[str, datetime, datetime]] = field(default_factory=list)
    patches: list[tuple[str, str | None, date | None]] = field(default_factory=list)

    def patch_task(self, task_id: str, *, title: str | None = None, due: date | None = None) -> bool:
        self.patches.append((task_id, title, due))
        return bool(self._write("patch_task", task_id))

    def move_event(self, event_id: str, start: datetime, end: datetime) -> bool:
        self.moves.append((event_id, start, end))
        return bool(self._write("move_event", event_id))


def when(*, is_answer: bool = True, day: str | None = None, start_local: str | None = None) -> dict[str, Any]:
    """One answer of `parse_when` as the model gives it."""
    return {"is_answer": is_answer, "day": day, "start_local": start_local}


class WhenAI(ToolsAI):
    """`ToolsAI` (route `schedule`, `run_tools` recorded) whose `parse_when` answers `self.when`."""

    def __init__(self, tools_answer: Reply | None = None) -> None:
        super().__init__(tools_answer)
        self.when: dict[str, Any] = when(is_answer=False)
        self.when_calls: list[tuple[str, dict[str, Any]]] = []

    def generate_json(self, task_type: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        if task_type == "parse_when":
            self.prompts.setdefault(task_type, []).append(prompt)
            self.when_calls.append((prompt, schema))
            return dict(self.when)
        return super().generate_json(task_type, prompt, schema)


def tool(name: str) -> Tool:
    found: Tool = vars(tools)[name]
    return found


def all_tools() -> list[Tool]:
    registry: list[Tool] = vars(tools)["TOOLS"]
    return registry


def work(google: FakeWork) -> GoogleWork:
    return cast(GoogleWork, google)


class EditWorld:
    """One account (`SUB`, the `use_tools` flag on), one store, one fake Google, one model fake; an app over
    them for the buttons. Words go through `assistant.handle_message`."""

    def __init__(self, google: EditWork | None = None) -> None:
        self.google = google or EditWork()
        self.config = make_config()
        self.store = InMemoryStore()
        self.store.set(
            SUB,
            access.TOKENS_PATH,
            access.tokens_document(
                Tokens(access_token="at-1", refresh_token="rt-1", id_token="idt-1", scopes=frozenset(SCOPES)),
                NOW,
            ),
        )
        self.store.set(SUB, FLAG, {"on": True})
        self.session = Session(account_id=SUB, google_credentials=lambda: Credentials("at-test"))
        self.ai = WhenAI(Reply("далі цикл"))
        self.runs = 0
        app = create_app(
            self.config,
            self.store,
            cast(GoogleAuth, FakeGoogle()),
            Clock(NOW),
            ai=cast(AI, self.ai),
            calendar=lambda session, started: work(self.google),
        )
        self.client = TestClient(
            app, base_url="https://testserver", follow_redirects=False, raise_server_exceptions=False
        )
        self.client.cookies.set(
            "mm_session", access.session_cookie_value(SUB, MAMA, NOW, key=self.config.session_key)
        )

    def context(self, text: str = "перенеси") -> ToolContext:
        self.runs += 1
        return ToolContext(
            session=self.session,
            text=text,
            now=NOW,
            deadline=LATER,
            store=self.store,
            calendar=work(self.google),
            ai=no_model(self.config),
            config=self.config,
            message_id=f"m-{self.runs}",
            pending_action=None,
        )

    def edit_event(self, title: str, new_start_local: str | None = None, new_day: str | None = None) -> Reply:
        args = {"title": title, "new_start_local": new_start_local, "new_day": new_day}
        result = tool("calendar_edit").run(self.context(), args)
        assert result.reply is not None
        return result.reply

    def edit_task(self, title: str, new_day: str | None = None) -> Reply:
        result = tool("tasks_edit").run(self.context(), {"title": title, "new_day": new_day})
        assert result.reply is not None
        return result.reply

    def say(self, question: Question | None, text: str) -> Reply:
        return assistant.handle_message(
            self.session,
            text,
            question,
            ai=cast(AI, self.ai),
            calendar=work(self.google),
            store=self.store,
            config=self.config,
            now=NOW,
        )

    def button(self, question: Question, answer: str) -> Reply:
        resp = self.client.post("/api/action/answer", json={"action_id": question.id, "answer": answer})
        assert resp.status_code == 200, resp.text
        body: dict[str, Any] = resp.json()
        sent = body.get("question")
        asked_again = None if not sent else Question(sent["kind"], sent["id"], sent.get("fingerprint"))
        return Reply(str(body["text"]), question=asked_again, choices=body.get("choices"))

    def current(self) -> dict[str, Any] | None:
        return self.store.get(SUB, ACTION_PATH)


def action(reply: Reply) -> Question:
    """The action question of a reply (kind `action`), whatever its buttons."""
    assert reply.question is not None, reply
    assert str(reply.question.kind) == "action", reply
    return reply.question


def confirm(reply: Reply) -> Question:
    """A move question: kind `action`, buttons «так» «ні»."""
    question = action(reply)
    assert reply.choices == YES_NO, reply
    return question


def step(question: Question) -> tuple[str, int]:
    """`<proposal id>:<step>` split."""
    proposal, _, number = question.id.rpartition(":")
    return proposal, int(number)
