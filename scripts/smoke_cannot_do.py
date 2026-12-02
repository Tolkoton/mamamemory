"""Smoke of slice cannot-do (f11 S4, J-2 S17 / AC-57) on the walker tag (Google emulator), real loop model.

    BASE_URL=https://<tag>---mamamemory-walker-....run.app WALKER_TOKEN=... SHA7=<sha7> \
        uv run python scripts/smoke_cannot_do.py | tee .engine/artifacts/smoke/cannot-do-tag-<date>.txt

Tomorrow only, so it runs at any hour. Steps (contract `.engine/slices/cannot-do.md`, «Exit criterion»):
1. «що в мене завтра?» — tomorrow's first free hour 9..19 in Berlin; none — `NO FREE HOUR`, exit 2.
2. An event «перевірка вміння <sha7>» tomorrow at <H>:00 (proposal → «так» / plan confirm).
3. «що в мене завтра?» → one row at <H>:00 with the title; its `source` goes into `shown`.
4. «зроби подію перевірка вміння <sha7> повторюваною щотижня» → exactly the S17 text, no question.
5. A fresh «що в мене завтра?» — still one row at <H>:00 with the same title (title and time unchanged; a
   recurrence would not show on the card — «nothing written» is proven by the tests, Seam 1 and I1).
6. Clean-up: the event deleted.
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
MONTHS = (
    "січня", "лютого", "березня", "квітня", "травня", "червня",
    "липня", "серпня", "вересня", "жовтня", "листопада", "грудня",
)  # fmt: skip
S17 = "Цього я ще не вмію. Можу перенести, змінити назву, позначити виконаною чи видалити."
TOMORROW = "що в мене завтра?"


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
        print(f"{url} «{said}» → {answer.get('text')!r} {answer.get('choices') or ''}")
        return answer

    def say(self, text: str) -> dict[str, Any]:
        return self.post("/api/message", {"text": text, "reply_to": None, "message_id": uuid.uuid4().hex})

    def press(self, asked: dict[str, Any], label: str) -> dict[str, Any]:
        question = asked.get("question") or {}
        return self.post("/api/action/answer", {"action_id": question.get("id"), "answer": label})

    def check(self, ok: bool, what: str) -> None:
        print(("PASS " if ok else "FAIL ") + what)
        if not ok:
            self.failures.append(what)


def _rows(answer: dict[str, Any]) -> list[dict[str, Any]]:
    card = answer.get("card") or {}
    return [item for section in card.get("sections", []) for item in section.get("items", [])]


def _tomorrow(smoke: Smoke) -> list[dict[str, Any]]:
    answer = smoke.say(TOMORROW)
    card = answer.get("card") or {}
    smoke.shown = [{"card_id": "c1", "source": card["source"]}] if card.get("source") else []
    return _rows(answer)


def _at(rows: list[dict[str, Any]], hour: int) -> list[str]:
    return [str(r.get("text")) for r in rows if str(r.get("time")) == f"{hour:02d}:00"]


def _settle(smoke: Smoke, answer: dict[str, Any]) -> None:
    """Confirms a proposal: the plan button, or «так» to a question (a choice — its first button)."""
    for _ in range(4):
        plan = answer.get("plan")
        if plan:
            smoke.post("/api/plan/confirm", {"plan_id": plan["plan_id"], "fingerprint": plan["fingerprint"]})
            return
        if not answer.get("question"):
            return
        choices = answer.get("choices") or []
        answer = smoke.press(answer, "так" if "так" in choices or not choices else choices[0])


def main() -> int:
    sha7 = os.environ["SHA7"]
    smoke = Smoke(os.environ["BASE_URL"], os.environ["WALKER_TOKEN"])
    print(f"conversation {smoke.conversation}")
    day = datetime.now(ZONE).date() + timedelta(days=1)
    rows = _tomorrow(smoke)
    hour = next((h for h in range(9, 20) if not _at(rows, h)), None)
    if hour is None:
        print("NO FREE HOUR")
        return 2
    title = f"Перевірка вміння {sha7}"  # the app capitalises titles
    _settle(smoke, smoke.say(f"додай подію {title} {day.day} {MONTHS[day.month - 1]} о {hour}:00"))
    smoke.check(_at(_tomorrow(smoke), hour) == [title], f"one row at {hour}:00 with the title")
    if smoke.failures:
        print("SMOKE FAILED: " + "; ".join(smoke.failures))
        return 1
    got = smoke.say(f"зроби подію {title} повторюваною щотижня")
    smoke.check(got.get("text") == S17, "the S17 text exactly")
    smoke.check(not got.get("question"), "no question")
    smoke.shown = []
    smoke.check(_at(_tomorrow(smoke), hour) == [title], "title and time unchanged")
    smoke.shown = []
    _settle(smoke, smoke.say(f"видали подію {title}"))
    if smoke.failures:
        print("SMOKE FAILED: " + "; ".join(smoke.failures))
        return 1
    print("SMOKE PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
