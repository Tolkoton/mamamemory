"""Smoke of slice proposal-content (f10 S4) on the walker tag (real models): any future date, the busy-time
row, «у списку задач» (J-5 AC-16, AC-28, AC-9).

    BASE_URL=https://content-<sha7>---mamamemory-walker-....run.app WALKER_TOKEN=... uv run python \
        scripts/smoke_proposal_content.py

Names the model gives are read back from the replies, never guessed (lesson of `2dc6d64`); only the fixed text
is checked exactly: weekday and date, «10:00–11:00», the prefixes «У цей час уже є «» and «Задачі без часу — у
списку задач:». The person's name is new each run; the date is ~3 weeks ahead plus 0–6 days at random, so a
leftover of an earlier run does not become a clash.
1. «<date> о 10-й до стоматолога з <ім'ям>» → «Пропоную: <weekday>, <date>, 10:00–11:00 — <A>. Записати?» →
   «так» → «Записала в календар: …» with A;
2. «<date> о 10-й до нотаріуса з <ім'ям>» → «У цей час уже є «…».» with A among the quoted names → «ні»;
3. «купити марки для <ім'я>» (no reply_to) → «Пропоную: … Без часу: <B>», no name of step 2 in it → «так» →
   «Задачі без часу — у списку задач: …» with B among the names;
4. clean-up: «видали <A>» → «так» → «Видалила …», then «видали <A>» again → «Не знайшла …»; the task —
   «Видалити» in its row of «Задачі в списку» (`/api/task/press` → «так»), the redrawn card without B.
Prints every step; `SMOKE PASSED` and exit 0 only when every check passes.
"""

import os
import random
import re
import sys
import uuid
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx

NAMES = (
    ("Остапом", "Остапа"),
    ("Мироном", "Мирона"),
    ("Тарасом", "Тараса"),
    ("Богданом", "Богдана"),
    ("Орисею", "Орисі"),
    ("Зеновієм", "Зеновія"),
    ("Яриною", "Ярини"),
    ("Любомиром", "Любомира"),
)
MONTHS = ("січня", "лютого", "березня", "квітня", "травня", "червня", "липня", "серпня", "вересня", "жовтня",
          "листопада", "грудня")  # fmt: skip
WEEKDAYS = ("понеділок", "вівторок", "середа", "четвер", "п'ятниця", "субота", "неділя")
SHOWN = [{"card_id": "c1", "source": {"kind": "tasks"}}]


class Smoke:
    def __init__(self, base: str, token: str) -> None:
        self.client = httpx.Client(base_url=base, follow_redirects=False, timeout=60)
        login = self.client.post("/walker/login", data={"token": token})
        if login.status_code != 302:
            raise SystemExit(f"walker login: {login.status_code}")
        self.conversation = uuid.uuid4().hex
        self.failures: list[str] = []

    def post(self, url: str, body: dict[str, Any]) -> dict[str, Any]:
        answer: dict[str, Any] = (
            self.client.post(url, json=body | {"conversation": self.conversation}).raise_for_status().json()
        )
        said = body.get("text") or body.get("press") or body.get("answer") or ""
        print(f"{url} {said} → {answer.get('text')!r}")
        return answer

    def say(self, text: str, reply_to: Any = None) -> dict[str, Any]:
        return self.post("/api/message", {"text": text, "reply_to": reply_to, "message_id": uuid.uuid4().hex})

    def check(self, ok: bool, what: str) -> None:
        print(("PASS " if ok else "FAIL ") + what)
        if not ok:
            self.failures.append(what)


def _title_after_dash(text: str) -> str:
    """The row's title: «… 10:00–11:00 — <назва>. Записати?» / «… — <назва>.»."""
    found = re.search(r"\d\d:\d\d–\d\d:\d\d — (.+?)\.(?:\s|$)", text)
    return found.group(1) if found else ""


def _quoted(text: str, prefix: str) -> list[str]:
    line = next((row for row in text.splitlines() if row.startswith(prefix)), "")
    return re.findall(r"«([^»]+)»", line)


def main() -> int:
    smoke = Smoke(os.environ["BASE_URL"], os.environ["WALKER_TOKEN"])
    print(f"conversation {smoke.conversation}")
    with_whom, of_whom = random.choice(NAMES)
    day = datetime.now(ZoneInfo("Europe/Berlin")).date() + timedelta(days=21 + random.randint(0, 6))
    said_day = f"{day.day} {MONTHS[day.month - 1]}"
    shown = smoke.say(f"{said_day} о 10-й до стоматолога з {with_whom}")
    text = str(shown.get("text"))
    when = f"{WEEKDAYS[day.weekday()]}, {day.day} {MONTHS[day.month - 1]}, 10:00–11:00 — "
    smoke.check(text.startswith(f"Пропоную: {when}") and bool(shown.get("plan")), "a far date at its hour")
    first = _title_after_dash(text)
    plan = shown.get("plan") or {}
    written = smoke.post(
        "/api/plan/confirm", {"plan_id": plan.get("plan_id"), "fingerprint": plan.get("fingerprint")}
    )
    report_text = str(written.get("text"))
    smoke.check(
        report_text.startswith("Записала в календар") and first in report_text, "«так» writes the far event"
    )
    clash = smoke.say(f"{said_day} о 10-й до нотаріуса з {with_whom}")
    names = _quoted(str(clash.get("text")), "У цей час уже є «")
    smoke.check(first in names, f"the busy-time row names «{first}»")
    second = _title_after_dash(str(clash.get("text")))
    smoke.say("ні", clash.get("question"))
    bread = smoke.say(f"купити марки для {of_whom}")
    text = str(bread.get("text"))
    untimed = (bread.get("plan") or {}).get("untimed") or []
    stamp = str(untimed[0].get("title")) if untimed else ""
    smoke.check(
        bool(stamp) and (not second or second.casefold() not in text.casefold()),
        "a task alone, a new proposal",
    )
    plan = bread.get("plan") or {}
    report = smoke.post(
        "/api/plan/confirm", {"plan_id": plan.get("plan_id"), "fingerprint": plan.get("fingerprint")}
    )
    listed = str(report.get("text"))
    smoke.check(
        listed.startswith("Задачі без часу — у списку задач:") and stamp in listed, "«у списку задач: …»"
    )
    asked = smoke.say(f"видали {first}")
    gone = smoke.say("так", asked.get("question"))
    smoke.check(str(gone.get("text")).startswith("Видалила"), "the far event is deleted")
    again = smoke.say(f"видали {first}")
    smoke.check(str(again.get("text")).casefold().startswith("не знайшла"), "and it is not found again")
    tasks = smoke.post(
        "/api/message", {"text": "які в мене задачі?", "message_id": uuid.uuid4().hex, "shown": SHOWN}
    )
    rows = [i for s in (tasks.get("card") or {}).get("sections", []) for i in s.get("items", [])]
    row = next(
        (r for r in rows if stamp.casefold() in str(r.get("text")).casefold() and r.get("task_id")), None
    )
    if row is None:
        smoke.check(False, "the task row to clean up")
    else:
        press = {"task_id": row["task_id"], "title": row["text"], "press": "delete", "shown": SHOWN}
        sure = smoke.post("/api/task/press", press)
        done = smoke.post(
            "/api/action/answer", {"action_id": sure["question"]["id"], "answer": "так", "shown": SHOWN}
        )
        redraw = done.get("redraw") or []
        ids = [
            i.get("task_id")
            for e in redraw
            for s in (e.get("card") or {}).get("sections", [])
            for i in s["items"]
        ]
        smoke.check(row["task_id"] not in ids, "the task is deleted")
    if smoke.failures:
        print("SMOKE FAILED: " + "; ".join(smoke.failures))
        return 1
    print("SMOKE PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
