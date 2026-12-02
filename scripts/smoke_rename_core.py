"""Smoke of slice rename-core (f11 S1, the tracer) on the walker tag (Google emulator), real loop model.

    BASE_URL=https://rename-<sha7>---mamamemory-walker-....run.app WALKER_TOKEN=... SHA7=<sha7> \
        uv run python scripts/smoke_rename_core.py | tee .engine/artifacts/smoke/rename-core-tag-<date>.txt

Run in the daytime of the calendar's zone (8:00–19:00), or no hour is free today. Steps (contract
`.engine/slices/rename-core.md`, «Exit criterion»):
1. «що в мене сьогодні?» — the first full hour two hours ahead or later with no row in the card;
   none — `NO FREE HOUR` and exit 2 (not PASSED).
2. «додай подію перевірка назви <sha7> сьогодні о <H>:00» → the proposal → «так» (`/api/plan/confirm`).
3. «що в мене сьогодні?» → exactly one row at <H>:00, with the title; its `source` goes into `shown`.
4. «Відредагуй таску на <H>:00, допиши тест» → «Змінити назву «<title>» на «<title>, тест»?».
5. «так» (`/api/action/answer`) → «Змінила назву: «<title>, тест».», the row in `redraw` with it.
6. a new «що в мене сьогодні?» (no own writes — a read of the emulator) — the row at <H>:00 has the new title.
7. «видали подію перевірка назви <sha7>» → «так» (nothing left behind).
Prints every step; `SMOKE PASSED` and exit 0 only when every check passes.
"""

import os
import sys
import uuid
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx

ZONE = ZoneInfo("Europe/Berlin")


class Smoke:
    def __init__(self, base: str, token: str) -> None:
        self.client = httpx.Client(base_url=base, follow_redirects=False, timeout=90)
        login = self.client.post("/walker/login", data={"token": token})
        if login.status_code != 302:
            raise SystemExit(f"walker login: {login.status_code}")
        self.conversation = uuid.uuid4().hex
        self.shown: list[dict[str, Any]] = []
        self.failures: list[str] = []

    def post(self, url: str, body: dict[str, Any]) -> dict[str, Any]:
        full = body | {"conversation": self.conversation, "shown": self.shown}
        answer: dict[str, Any] = self.client.post(url, json=full).raise_for_status().json()
        said = body.get("text") or body.get("answer") or ""
        print(f"{url} «{said}» → {answer.get('text')!r}")
        return answer

    def say(self, text: str, reply_to: Any = None) -> dict[str, Any]:
        return self.post("/api/message", {"text": text, "reply_to": reply_to, "message_id": uuid.uuid4().hex})

    def check(self, ok: bool, what: str) -> None:
        print(("PASS " if ok else "FAIL ") + what)
        if not ok:
            self.failures.append(what)


def _rows(answer: dict[str, Any]) -> list[dict[str, Any]]:
    card = answer.get("card") or {}
    return [item for section in card.get("sections", []) for item in section.get("items", [])]


def _free_hour(smoke: Smoke) -> int | None:
    today = smoke.say("що в мене сьогодні?")
    busy = {str(row.get("time") or "")[:2] for row in _rows(today)}
    first = (datetime.now(ZONE) + timedelta(hours=2)).hour + 1
    return next((h for h in range(first, 23) if f"{h:02d}" not in busy), None)


def _add_event(smoke: Smoke, title: str, hour: int) -> None:
    answer = smoke.say(f"додай подію {title} сьогодні о {hour}:00")
    for _ in range(4):
        plan = answer.get("plan")
        if plan:
            smoke.post("/api/plan/confirm", {"plan_id": plan["plan_id"], "fingerprint": plan["fingerprint"]})
            return
        if not answer.get("question"):
            return
        answer = smoke.say("так", answer.get("question"))


def _today_row(smoke: Smoke, hour: int) -> list[dict[str, Any]]:
    today = smoke.say("що в мене сьогодні?")
    card = today.get("card") or {}
    if card.get("source"):
        smoke.shown = [{"card_id": "c1", "source": card["source"]}]
    return [row for row in _rows(today) if str(row.get("time")) == f"{hour:02d}:00"]


def main() -> int:
    sha7 = os.environ["SHA7"]
    smoke = Smoke(os.environ["BASE_URL"], os.environ["WALKER_TOKEN"])
    print(f"conversation {smoke.conversation}")
    hour = _free_hour(smoke)
    if hour is None:
        print("NO FREE HOUR")
        return 2
    title = f"перевірка назви {sha7}"
    _add_event(smoke, title, hour)
    rows = _today_row(smoke, hour)
    smoke.check(len(rows) == 1 and sha7 in str(rows[0].get("text")), f"one row at {hour}:00 with the title")
    if len(rows) != 1:
        print("SMOKE FAILED: " + "; ".join(smoke.failures))
        return 1
    old = str(rows[0]["text"])
    asked = smoke.say(f"Відредагуй таску на {hour}:00, допиши тест")
    smoke.check(asked.get("text") == f"Змінити назву «{old}» на «{old}, тест»?", "the rename question")
    done = smoke.post(
        "/api/action/answer", {"action_id": (asked.get("question") or {}).get("id"), "answer": "так"}
    )
    smoke.check(done.get("text") == f"Змінила назву: «{old}, тест».", "the report")
    redrawn = [
        item
        for entry in done.get("redraw") or []
        for section in (entry.get("card") or {}).get("sections", [])
        for item in section.get("items", [])
    ]
    smoke.check(
        any(item.get("text") == f"{old}, тест" for item in redrawn), "the card redrawn with the new title"
    )
    smoke.shown = []
    again = _today_row(smoke, hour)
    smoke.check([row.get("text") for row in again] == [f"{old}, тест"], "a fresh read has the new title")
    gone = smoke.say(f"видали подію {title}")
    if gone.get("question"):
        smoke.post("/api/action/answer", {"action_id": gone["question"]["id"], "answer": "так"})
    if smoke.failures:
        print("SMOKE FAILED: " + "; ".join(smoke.failures))
        return 1
    print("SMOKE PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
