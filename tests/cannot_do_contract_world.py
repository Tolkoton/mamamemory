"""Test helpers of the contract tests of cannot-do (f11 S4), written by the slice tester from the sealed
contract `.engine/slices/cannot-do.md` and the public signatures, without the code (catch-up).

`NOW` is Wednesday 2 December 2026, 9:30 in Berlin (08:30Z). The stand-in Google is the one of the
rename-core contract tests (`tests/rename_contract_world.Google`): `writes` logs every write call.
`RouteLoop` stands in for the model: each `run_tools` runs the next scripted call of a real tool of
`tools.TOOLS` (`None` — no call), and `generate_json` answers from a queue kept per `task_type` (an empty
queue answers `{"intent": "other"}`); every model call is logged in `calls`.
"""

from datetime import datetime
from typing import Any, cast

from fastapi.testclient import TestClient

from mamamemory import access
from mamamemory.config import SCOPES
from mamamemory.http.app import create_app
from mamamemory.integrations.ai import AI
from mamamemory.integrations.google_auth import GoogleAuth, Tokens
from mamamemory.integrations.google_work import GoogleWork
from mamamemory.integrations.store import InMemoryStore
from mamamemory.replies import Reply
from mamamemory.tools import ToolResult
from tests.rename_contract_world import NOW, Ev, Google, View, berlin, tool
from tests.test_one_task_http import MAMA, SUB, Clock, FakeGoogle
from tests.test_one_task_planning import make_config

CANNOT_DO = "Цього я ще не вмію. Можу перенести, змінити назву, позначити виконаною чи видалити."
"""J-2 S17 / AC-57, verbatim (contract «Text»)."""
NOT_UNDERSTOOD = "Не зрозуміла. Скажіть «що ти вмієш?» — розкажу."
"""`CANNOT_TEXT`, unchanged by the slice."""
FLAG = "settings/use_tools"
ACTION_PATH = "actions/current"
DOCTOR = "Лікар"
REPEAT = "зроби лікаря повторюваним щотижня"

Body = dict[str, Any]
Step = tuple[str, dict[str, Any]] | None


def doctor_today() -> Google:
    """One event «Лікар» today, 11:00–12:00 Berlin."""
    return Google(events=[Ev("e-doc", DOCTOR, berlin(11), berlin(12))])


class RouteLoop:
    def __init__(self) -> None:
        self.script: list[Step] = []
        self.calls: list[str] = []
        self.contexts: list[Any] = []
        self.results: list[ToolResult] = []
        self.answers: dict[str, list[dict[str, Any]]] = {}

    def generate_json(self, task_type: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(f"generate_json:{task_type}")
        queue = self.answers.get(task_type) or []
        return queue.pop(0) if queue else {"intent": "other"}

    def run_tools(
        self,
        task_type: str,
        system: str,
        user_text: str,
        declared: list[Any],
        context: Any,
        *,
        max_steps: int | None = None,
    ) -> Reply | None:
        self.calls.append(f"run_tools:{user_text}")
        self.contexts.append(context)
        step = self.script.pop(0) if self.script else None
        if step is None:
            return None
        name, args = step
        result = tool(name).run(context, args)
        self.results.append(result)
        return result.reply

    def routes(self) -> int:
        return self.calls.count("generate_json:route")


class App:
    """The whole app over `Google`: Mama signed in, the tools on, the scripted loop and route."""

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
        self.store.set(SUB, FLAG, {"on": True})
        self.loop = RouteLoop()
        app = create_app(
            self.config,
            self.store,
            cast(GoogleAuth, FakeGoogle()),
            Clock(now),
            ai=cast(AI, self.loop),
            calendar=self._view,
        )
        self.client = TestClient(
            app, base_url="https://testserver", follow_redirects=False, raise_server_exceptions=False
        )
        self.client.cookies.set(
            "mm_session", access.session_cookie_value(SUB, MAMA, now, key=self.config.session_key)
        )
        self.conversation = "conv-cannot-do-contract"
        self.sent = 0

    def _view(self, session: Any, started: datetime) -> GoogleWork:
        return cast(GoogleWork, View(self.google))

    def say(
        self,
        text: str,
        step: Step = None,
        *,
        route: str | None = None,
        reply_to: Body | None = None,
        shown: list[Body] | None = None,
    ) -> Body:
        """`POST /api/message`: the loop, if it runs, makes the call `step`; the route, if asked, answers
        `{"intent": route}`. The answer must be 200."""
        self.loop.script.append(step)
        if route is not None:
            self.loop.answers["route"] = [{"intent": route}]
        self.sent += 1
        body = {
            "text": text,
            "reply_to": reply_to,
            "conversation": self.conversation,
            "message_id": f"m-{self.sent}",
            "shown": shown or [],
        }
        resp = self.client.post("/api/message", json=body)
        assert resp.status_code == 200, resp.text
        found: Body = resp.json()
        self.loop.script.clear()
        self.loop.answers.pop("route", None)
        return found

    def press_yes(self, question: Body, shown: list[Body] | None = None) -> int:
        """«так» pressed under an old question; the status, whatever it is."""
        body = {
            "action_id": question["id"],
            "answer": "так",
            "conversation": self.conversation,
            "shown": shown or [],
        }
        status: int = self.client.post("/api/action/answer", json=body).status_code
        return status

    def proposal(self) -> dict[str, Any] | None:
        return self.store.get(SUB, ACTION_PATH)


def is_cannot_do(body: Body) -> bool:
    """The page's answer is exactly S17: the text, `no-match`, no question, no choices."""
    return (
        body.get("text") == CANNOT_DO
        and body.get("state") == "no-match"
        and body.get("question") is None
        and not body.get("choices")
    )


def action_question(body: Body) -> Body:
    question = body.get("question")
    assert isinstance(question, dict), body
    assert question.get("kind") == "action", body
    return question


def shown_card(body: Body, card_id: str = "c1") -> list[Body]:
    card = body.get("card")
    assert isinstance(card, dict), body
    return [{"card_id": card_id, "source": card["source"]}]


class SealedStore(InMemoryStore):
    """A store any read or write of which fails: a tool that touches it raises."""

    def get(self, account_id: str, path: str) -> dict[str, Any] | None:
        raise AssertionError(f"read {path}")

    def set(self, account_id: str, path: str, data: dict[str, Any]) -> None:
        raise AssertionError(f"write {path}")

    def delete(self, account_id: str, path: str) -> None:
        raise AssertionError(f"delete {path}")
