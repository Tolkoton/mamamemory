"""Test helpers of the contract tests of rename-narrow-name (f11 S3a), written by the slice tester from the
sealed contract `.engine/slices/rename-narrow-name.md` and the public signatures, without the code.

Built on `tests/rename_contract_world.py` (the stand-in Google, the scripted loop). Here the app's clock moves
(`NarrowApp.clock.at`), the app has a speaker for `/api/speak`, and the model answers the narrow classify call
`generate_json("parse_rename", …)` from a script (`Model.kinds`: a dict, or an exception to raise), logging
each such call with its prompt and schema.
"""

import json
from datetime import datetime, timedelta
from typing import Any, Literal, cast

import httpx
import pytest
from fastapi.testclient import TestClient

from mamamemory import access
from mamamemory.access import Session
from mamamemory.config import SCOPES
from mamamemory.http.app import create_app
from mamamemory.integrations.ai import AI
from mamamemory.integrations.google_auth import GoogleAuth, Tokens
from mamamemory.integrations.google_work import Event, GoogleWork, TaskItem
from mamamemory.integrations.store import InMemoryStore
from tests.read_aloud_world import FakeSpeaker
from tests.rename_contract_world import (
    NOW,
    SAM,
    App,
    Body,
    Ev,
    Google,
    Loop,
    Step,
    Task,
    View,
    berlin,
    question_of,
)
from tests.test_one_task_http import MAMA, SUB, Clock, FakeGoogle
from tests.test_one_task_planning import make_config

CANCEL = "Скасувати"
NOTHING_CHANGED = "Добре, нічого не змінюю."
NOT_ACTUAL = "Питання вже не діє."
YES_NO = ["так", "ні"]
POTATO = "Купити бульбу"


def ask_append(title: str, again: bool = False) -> str:
    """«Що дописати до «<назва>»?», on a re-ask with the example."""
    return f"Що дописати до «{title}»?" + (" Наприклад: «розказати Сему»." if again else "")


def ask_name(title: str, again: bool = False) -> str:
    """«Скажіть нову назву для «<назва>».», on a re-ask with the example."""
    return f"Скажіть нову назву для «{title}»." + (" Наприклад: «Купити картоплю»." if again else "")


def confirm(old: str, new: str) -> str:
    """S1's question."""
    return f"Змінити назву «{old}» на «{new}»?"


class Model(Loop):
    """The scripted loop of `rename_contract_world` plus the narrow classify call."""

    def __init__(self) -> None:
        super().__init__()
        self.kinds: list[dict[str, Any] | BaseException] = []
        self.parses: list[tuple[str, dict[str, Any]]] = []
        """(prompt, schema) of every `generate_json("parse_rename", …)`."""

    def generate_json(self, task_type: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        if task_type != "parse_rename":
            return super().generate_json(task_type, prompt, schema)
        self.calls.append("generate_json:parse_rename")
        self.parses.append((prompt, schema))
        found = self.kinds.pop(0) if self.kinds else {"kind": "text"}
        if isinstance(found, BaseException):
            raise found
        return found


class ReadView(View):
    """A request's `GoogleWork` whose reads of one item by id answer `answers` (gone / completed)."""

    def get_task(self, task_id: str) -> TaskItem | Literal["completed", "gone"]:
        said = cast(Any, self.google).read_as.get(task_id)
        if said is not None:
            return cast(Literal["completed", "gone"], said)
        return super().get_task(task_id)

    def get_event(self, event_id: str) -> Event | None:
        if cast(Any, self.google).read_as.get(event_id) == "gone":
            return None
        return super().get_event(event_id)


class ReadGoogle(Google):
    """`Google` whose read by id of an item may answer `"gone"` / `"completed"` while its lists show it."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.read_as: dict[str, str] = {}


class NarrowApp(App):
    """The whole app over `Google` with a moving clock (`clock.at`), a speaker and the `Model`."""

    def __init__(self, google: Google, now: datetime = NOW) -> None:
        self.google = google
        self.config = make_config()
        self.store = InMemoryStore()
        self.store.set(
            SUB,
            access.TOKENS_PATH,
            access.tokens_document(
                Tokens(access_token="at-1", refresh_token="rt-1", id_token="idt-1", scopes=frozenset(SCOPES)),
                now,
            ),
        )
        self.store.set(SUB, "settings/use_tools", {"on": True})
        self.model = Model()
        self.loop = self.model
        self.views: list[View] = []
        self.clock = Clock(now)
        self.speaker = FakeSpeaker()
        app = create_app(
            self.config,
            self.store,
            cast(GoogleAuth, FakeGoogle()),
            self.clock,
            ai=cast(AI, self.model),
            calendar=self._view,
            speaker=self.speaker,
        )
        self.client = TestClient(
            app, base_url="https://testserver", follow_redirects=False, raise_server_exceptions=False
        )
        self.client.cookies.set(
            "mm_session", access.session_cookie_value(SUB, MAMA, now, key=self.config.session_key)
        )
        self.conversation = "conv-rename-narrow-contract"
        self.sent = 0

    def _view(self, session: Session, started: datetime) -> GoogleWork:
        made = ReadView(self.google)
        self.views.append(made)
        return cast(GoogleWork, made)

    def at(self, seconds: float) -> None:
        """Moves the clock to `NOW + seconds`."""
        self.clock.at = NOW + timedelta(seconds=seconds)

    def speak(self, text: str, question_id: Any = None, *, with_id: bool = True) -> httpx.Response:
        """`POST /api/speak` of part 0 of `text`, with `question_id` when `with_id`."""
        body: dict[str, Any] = {"text": text, "part": 0}
        if with_id:
            body["question_id"] = question_id
        resp: httpx.Response = self.client.post("/api/speak", json=body)
        return resp

    def press(self, task_id: str, title: str, kind: str = "delete") -> Body:
        """`POST /api/task/press` (a press in a card); the answer must be 200."""
        body = {"task_id": task_id, "title": title, "press": kind, "conversation": self.conversation}
        resp = self.client.post("/api/task/press", json=body)
        assert resp.status_code == 200, resp.text
        found: Body = resp.json()
        return found

    def told(self, text: str) -> bool:
        """The loop model was run on exactly this phrase."""
        return f"run_tools:{text}" in self.model.calls

    def shown_at(self) -> datetime:
        """`shown_at` of the current proposal, as a moment."""
        proposal = self.proposal()
        assert proposal is not None
        return datetime.fromisoformat(str(proposal["shown_at"]))


def sam_google() -> Google:
    return ReadGoogle(events=[Ev("e-sam", SAM, berlin(16), berlin(16, 30))])


def potato_google() -> Google:
    return ReadGoogle(tasks=[Task("t-potato", POTATO)])


APPEND_STEP: Step = ("rename", {"at_time": "16:00", "ask": "append"})
NAME_STEP: Step = ("rename", {"title": "купити бульбу", "ask": "new_title"})


def narrow_append(app: NarrowApp) -> tuple[Body, Body]:
    """AC-58's start: the day card, then «допиши до таски на 16:00» → «Що дописати до «…»?»; (day, asked)."""
    day = app.say("що в мене сьогодні?", ("calendar_list", {"period": "today"}))
    asked = app.say("допиши до таски на 16:00", APPEND_STEP)
    assert asked["text"] == ask_append(SAM), asked
    return day, asked


def narrow_name(app: NarrowApp) -> Body:
    """AC-60's start: «перейменуй задачу купити бульбу» → «Скажіть нову назву для «Купити бульбу».»."""
    asked = app.say("перейменуй задачу купити бульбу", NAME_STEP)
    assert asked["text"] == ask_name(POTATO), asked
    return asked


def reply_to(body: Body) -> Body:
    """`reply_to` the page sends under the question of `body`."""
    return question_of(body)


def logged(
    caplog: pytest.LogCaptureFixture, capsys: pytest.CaptureFixture[str], kind: str
) -> list[dict[str, Any]]:
    """The journal lines (stdout, stderr, logging) that name `kind`, parsed as JSON objects."""
    out, err = capsys.readouterr()
    lines = (out + err).splitlines() + [record.getMessage() for record in caplog.records]
    found: list[dict[str, Any]] = []
    for line in lines:
        start = line.find("{")
        if kind not in line or start < 0:
            continue
        try:
            parsed = json.loads(line[start:])
        except ValueError:
            continue
        if isinstance(parsed, dict):
            found.append(parsed)
    return found
