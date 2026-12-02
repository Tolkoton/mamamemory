"""Smoke of slice name-by-time (f11 S2) on the walker tag (Google emulator), real loop model.

    BASE_URL=https://<tag>---mamamemory-walker-....run.app WALKER_TOKEN=... SHA7=<sha7> \
        uv run python scripts/smoke_name_by_time.py | tee .engine/artifacts/smoke/name-by-time-tag-<date>.txt

Next week only, so it runs at any hour. Steps (contract `.engine/slices/name-by-time.md`, «Exit criterion»):
1. «що в мене наступного тижня?» — the first hour 9..19 free on both next Tuesday and next Thursday; none —
   `NO FREE HOUR`, exit 2.
2. Two events «перевірка дня <sha7>» on those two days at <H>:00 (proposal → «так» / plan confirm).
3. «що в мене наступного тижня?» → one row at <H>:00 on each of the two days; its `source` goes into `shown`.
4. «допиши до таски на <H>:00 тест» → «Котру: «T», вівторок, чи «T», четвер?», buttons «T, вівторок»,
   «T, четвер».
5. press «T, четвер» (`/api/action/answer`) → «Змінити назву (четвер, <H>:00): «T» на «T, тест»?».
6. «так» → «Змінила назву (четвер): «T, тест».».
7. a fresh «що в мене наступного тижня?» — Thursday's row is «T, тест», Tuesday's is still «T».
8. clean-up: both events deleted.
Prints every step; `SMOKE PASSED` and exit 0 only when every check passes.
"""

import os
import sys
import uuid
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx

ZONE = ZoneInfo("Europe/Berlin")
MONTHS = (
    "січня", "лютого", "березня", "квітня", "травня", "червня",
    "липня", "серпня", "вересня", "жовтня", "листопада", "грудня",
)  # fmt: skip
WEEK = "що в мене наступного тижня?"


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

    def say(self, text: str, reply_to: Any = None) -> dict[str, Any]:
        return self.post("/api/message", {"text": text, "reply_to": reply_to, "message_id": uuid.uuid4().hex})

    def press(self, asked: dict[str, Any], label: str) -> dict[str, Any]:
        return self.post(
            "/api/action/answer", {"action_id": (asked.get("question") or {}).get("id"), "answer": label}
        )

    def check(self, ok: bool, what: str) -> None:
        print(("PASS " if ok else "FAIL ") + what)
        if not ok:
            self.failures.append(what)


def _days() -> tuple[date, date]:
    today = datetime.now(ZONE).date()
    monday = today + timedelta(days=7 - today.weekday())
    return monday + timedelta(days=1), monday + timedelta(days=3)


def _rows_by_day(answer: dict[str, Any]) -> dict[int, list[dict[str, Any]]]:
    """Rows of a week card by the day of the month in the section heading («Вівторок, 8 грудня»)."""
    found: dict[int, list[dict[str, Any]]] = {}
    for section in (answer.get("card") or {}).get("sections", []):
        digits = "".join(c if c.isdigit() else " " for c in str(section.get("heading") or "")).split()
        if digits:
            found.setdefault(int(digits[0]), []).extend(section.get("items", []))
    return found


def _week(smoke: Smoke) -> dict[int, list[dict[str, Any]]]:
    answer = smoke.say(WEEK)
    card = answer.get("card") or {}
    smoke.shown = [{"card_id": "c1", "source": card["source"]}] if card.get("source") else []
    return _rows_by_day(answer)


def _at(rows: list[dict[str, Any]], hour: int) -> list[str]:
    return [str(r.get("text")) for r in rows if str(r.get("time")) == f"{hour:02d}:00"]


def _free_hour(smoke: Smoke, days: tuple[date, date]) -> int | None:
    rows = _week(smoke)
    return next((h for h in range(9, 20) if all(not _at(rows.get(d.day, []), h) for d in days)), None)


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
    tuesday, thursday = _days()
    hour = _free_hour(smoke, (tuesday, thursday))
    if hour is None:
        print("NO FREE HOUR")
        return 2
    title = f"Перевірка дня {sha7}"  # the app capitalises titles
    for day in (tuesday, thursday):
        _settle(smoke, smoke.say(f"додай подію {title} {day.day} {MONTHS[day.month - 1]} о {hour}:00"))
    rows = _week(smoke)
    smoke.check(
        _at(rows.get(tuesday.day, []), hour) == [title] and _at(rows.get(thursday.day, []), hour) == [title],
        f"one row at {hour}:00 on Tuesday and on Thursday",
    )
    if smoke.failures:
        print("SMOKE FAILED: " + "; ".join(smoke.failures))
        return 1
    asked = smoke.say(f"допиши до таски на {hour}:00 тест")
    smoke.check(
        asked.get("text") == f"Котру: «{title}», вівторок, чи «{title}», четвер?", "the choice question"
    )
    smoke.check(
        asked.get("choices") == [f"{title}, вівторок", f"{title}, четвер"], "two buttons with the day"
    )
    confirm = smoke.press(asked, f"{title}, четвер")
    smoke.check(
        confirm.get("text") == f"Змінити назву (четвер, {hour}:00): «{title}» на «{title}, тест»?",
        "the question names Thursday",
    )
    done = smoke.press(confirm, "так")
    smoke.check(done.get("text") == f"Змінила назву (четвер): «{title}, тест».", "the report names the day")
    rows = _week(smoke)
    smoke.check(_at(rows.get(thursday.day, []), hour) == [f"{title}, тест"], "Thursday renamed")
    smoke.check(_at(rows.get(tuesday.day, []), hour) == [title], "Tuesday unchanged")
    smoke.shown = []
    for name in (f"{title}, тест", title):
        _settle(smoke, smoke.say(f"видали подію {name}"))
    if smoke.failures:
        print("SMOKE FAILED: " + "; ".join(smoke.failures))
        return 1
    print("SMOKE PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
