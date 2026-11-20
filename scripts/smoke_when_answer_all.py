"""Smoke of slice when-answer-all, real models: the owner's day plan of 2026-11-20 and three short cases.

The server's models and flags (`load_config`, secrets stubbed), an in-memory store, the walker's in-memory
Google (no events), the calendar zone Europe/Berlin, `now` = 2026-11-20T11:35:41Z — the moment of the owner's
answer.

(а) The owner's dictation of three tasks for today (real `parse_task`), the question about the first, then
    his answer for all three (real `parse_when`): the plan shows all three, ends 13:15, 15:00 and 18:00, the
    second and the third start at 13:00 and 15:00, the first is «від зараз»; «так» 60 s later writes all
    three.
(б) «12:30» to the same question — no call of the model, the first task's start is today 12:30.
(в) «завтра о дев'ятій» to «Коли «…»?» of a task with no day — tomorrow 09:00.
(г) «які в мене задачі?» and «додай задачу купити хліб» — not an answer (`None`).
Each case RUNS times (3); every one must pass. Nothing touches Google or Firestore.

    RUNS=3 GCP_PROJECT=pocket-lawyer-431614 VERTEX_LOCATION=eu uv run python scripts/smoke_when_answer_all.py
"""

import os
import sys
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from google import genai
from google.genai import types
from google.oauth2.credentials import Credentials

from mamamemory import planning, walker
from mamamemory.access import Session
from mamamemory.config import EU_TTS_ENDPOINT, FIRESTORE_DATABASE, Config, load_config
from mamamemory.integrations.ai import AI
from mamamemory.integrations.google_work import GoogleWork
from mamamemory.integrations.store import InMemoryStore
from mamamemory.replies import Reply

RUNS = int(os.environ.get("RUNS", "3"))
NOW = datetime(2026, 11, 20, 11, 35, 41, tzinfo=UTC)
TZ = ZoneInfo("Europe/Berlin")
DICTATION = (
    "Так, давай так, в нас на сьогодні наступні задачі: мені треба пропрацювати пропрацювати зустріч "
    "з Люцом, проаналізувати, що пройшло так, чи не так. Е-е Дальше мені треба, те що Люц мені "
    "накинув вакансії, мені треба на них підготувати е-е листи з думками, які він може послати, грубо"
    " кажучи, так щоб він не заморачувався. Е-е дальше Дальше мені треба підготувати продумати які "
    "мені скіли потрібно добудувати до Unreal Engine, щоб я міг опрацьовувати а-а аворковські е-е "
    "проекти. Ну, поки що все. Додай в календар на сьогодні."
)
ANSWER = (
    "Давай став від зараз і десь так до 15 по 1:00 опрацювати зустріч з Lutz, проаналізувати. Дальше "
    "від 1:00, скажем так, до 3:00 підготувати презентації мене на вакансії, які мені подав Lutz. І "
    "третя, там, скажем так, з 3:00 до 6:00 зробити ці скіли для апворка, щоби аналізували щоб робити"
    " пропозиції, щоб подаватися на Upwork."
)


class CountingAI(AI):
    """The real `AI`, with the task type of every structured call written down."""

    def __init__(self, client: Callable[[], Any], config: Config) -> None:
        super().__init__(client, config)
        self.calls: list[str] = []

    def generate_json(self, task_type: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(task_type)
        return super().generate_json(task_type, prompt, schema)


def _no_google() -> Credentials:
    raise RuntimeError("the smoke signs in to no Google account")


def _config() -> Config:
    """`load_config` over the server's regions and timeouts, secrets stubbed: models and flags as served."""
    return load_config(
        {
            "GCP_PROJECT": os.environ["GCP_PROJECT"],
            "VERTEX_LOCATION": os.environ.get("VERTEX_LOCATION", "eu"),
            "FIRESTORE_DATABASE": FIRESTORE_DATABASE, "TTS_ENDPOINT": EU_TTS_ENDPOINT,
            "REGION": "europe-west3",
            "OAUTH_CLIENT_ID": "-", "OAUTH_CLIENT_SECRET": "-", "SESSION_KEY": "-", "SESSION_MAX_AGE_S": "1",
            "LOGIN_MAX_AGE_S": "1", "BASE_URL": "-", "REQUEST_TIMEOUT_S": "60", "CALL_TIMEOUT_S": "15",
        }
    )  # fmt: skip


class World:
    """One account: the store, the in-memory Google and the counting model, on a fixed clock."""

    def __init__(self, client: Callable[[], Any], config: Config) -> None:
        self.session = Session(account_id="smoke-when-all", google_credentials=_no_google)
        self.store, self.config, self.ai = InMemoryStore(), config, CountingAI(client, config)
        self.google = walker.MemoryGoogle(NOW)

    def calendar(self, now: datetime) -> GoogleWork:
        return GoogleWork(self.google, call_timeout_s=15, deadline=now + timedelta(hours=1), now=lambda: now)

    def start(self, text: str) -> Reply:
        return planning.start(
            self.session, text, ai=self.ai, calendar=self.calendar(NOW), store=self.store, now=NOW,
            config=self.config, week=False, replace_asking=True,
        )  # fmt: skip

    def answer(self, plan_id: str, text: str) -> Reply | None:
        return planning.try_answer_when(
            self.session, plan_id, text, ai=self.ai, calendar=self.calendar(NOW), store=self.store,
            now=NOW, config=self.config,
        )  # fmt: skip

    def confirm(self, plan_id: str, fingerprint: str, now: datetime) -> Reply:
        return planning.confirm(
            self.session, plan_id, fingerprint, calendar=self.calendar(now), store=self.store, now=now,
            config=self.config,
        )  # fmt: skip

    def tasks(self) -> list[dict[str, Any]]:
        draft = self.store.get(self.session.account_id, planning.DRAFT_PATH) or {}
        return planning.tasks_of(draft) if draft else []


def _hhmm(value: str) -> str:
    return datetime.fromisoformat(value).astimezone(TZ).strftime("%H:%M")


def owner_case(ai: Callable[[], Any], config: Config) -> tuple[bool, str]:
    w = World(ai, config)
    asked = w.start(DICTATION)
    if asked.question is None or asked.question.kind != "when":
        return False, f"no «коли?» after the dictation: {asked.text!r}"
    shown = w.answer(asked.question.id, ANSWER)
    if shown is None or shown.plan is None:
        return False, f"no plan after the answer: {shown.text if shown else None!r}; tasks {w.tasks()}"
    plan = shown.plan
    spans = sorted((_hhmm(i["start"]), _hhmm(i["end"])) for i in plan.items)
    ends = sorted(end for _, end in spans)
    starts = {start for start, _ in spans}
    from_now = [t["title"] for t in w.tasks() if t.get("from_now")]
    seen = f"spans {spans}, unplaced {plan.unplaced}, from_now {from_now}"
    if (
        len(spans) != 3
        or plan.unplaced
        or ends != ["13:15", "15:00", "18:00"]
        or not {"13:00", "15:00"} <= starts
    ):
        return False, seen
    if len(from_now) != 1:
        return False, seen
    written = w.confirm(plan.plan_id, plan.fingerprint, NOW + timedelta(seconds=60))
    events = w.google._events
    if len(events) != 3:
        return False, f"{seen}; after «так» {len(events)} events: {written.text!r}"
    return True, f"{seen}; «так» → {written.text!r}"


def bare_clock(ai: Callable[[], Any], config: Config) -> tuple[bool, str]:
    w = World(ai, config)
    asked = w.start(DICTATION)
    if asked.question is None or asked.question.kind != "when":
        return False, f"no «коли?» after the dictation: {asked.text!r}"
    before = len(w.ai.calls)
    w.answer(asked.question.id, "12:30")
    calls = w.ai.calls[before:]
    starts = [t.get("start_local") for t in w.tasks()]
    ok = calls == [] and "2026-11-20T12:30:00" in starts
    return ok, f"model calls {calls}, starts {starts}"


def no_day(ai: Callable[[], Any], config: Config) -> tuple[bool, str]:
    w = World(ai, config)
    asked = w.start("додай задачу подзвонити нотаріусу")
    if asked.question is None or asked.question.kind != "when":
        return False, f"no «коли?»: {asked.text!r}"
    w.answer(asked.question.id, "завтра о дев'ятій")
    starts = [t.get("start_local") for t in w.tasks()]
    return "2026-11-21T09:00:00" in starts, f"starts {starts}"


def not_answers(ai: Callable[[], Any], config: Config) -> tuple[bool, str]:
    results = []
    for text in ("які в мене задачі?", "додай задачу купити хліб"):
        w = World(ai, config)
        asked = w.start(DICTATION)
        if asked.question is None:
            return False, f"no question: {asked.text!r}"
        before = [dict(t) for t in w.tasks()]
        got = w.answer(asked.question.id, text)
        results.append((text, got is None and w.tasks() == before))
    return all(ok for _, ok in results), str(results)


def main() -> int:
    config = _config()
    client = genai.Client(
        vertexai=True, project=config.gcp_project, location=config.vertex_location,
        http_options=types.HttpOptions(timeout=config.call_timeout_s * 1000),
    )  # fmt: skip

    def ai() -> Any:
        return client

    print(f"parse_when model: {config.models['parse_when']}", flush=True)
    cases: list[tuple[str, Callable[[Callable[[], Any], Config], tuple[bool, str]]]] = [
        ("(а) owner's day", owner_case), ("(б) «12:30»", bare_clock), ("(в) no day", no_day),
        ("(г) not an answer", not_answers),
    ]  # fmt: skip
    failed = 0
    for name, case in cases:
        for n in range(1, RUNS + 1):
            ok, seen = case(ai, config)
            failed += not ok
            print(f"{'PASS' if ok else 'FAIL'}  {name} #{n}: {seen}", flush=True)
    print("SMOKE PASSED" if failed == 0 else f"SMOKE FAILED: {failed} of {len(cases) * RUNS}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
