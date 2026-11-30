"""Smoke of slice plan-edit-more (f10 S2) on the walker tag (real models): merge, rename, «ні» keeps the
proposal alive, an edit after «ні», and the spoken «А, так, записуй» writes it (J-5 AC-5, AC-20, AC-25).

    BASE_URL=https://more-<sha7>---mamamemory-walker-....run.app WALKER_TOKEN=... uv run python \
        scripts/smoke_plan_edit_more.py

1. «В неділю об 11-й зустріч з <ім'ям> і о 12-й поїздка в Donaueschingen» → two rows → «це одна зустріч» → one
   row 11:00–13:00 → «назви «Обід з <ім'ям>»» → the new name;
2. «ні» → «Добре, нічого не записую.» with the proposal's `plan` question and `state: ideal`;
3. «з 11-ї до 14-ї» (`reply_to` — that question) → «Пропоную … 11:00–14:00»; «ні» → «А, так, записуй» →
   «Записала в календар: …» with the new name and 11:00–14:00;
4. «що в мене на цей (наступний) тиждень?» (the week of the proposal's date) — one row of the new name
   11:00–14:00, no Donaueschingen row; then «видали обід з <ім'ям>» → «так» → «Видалила …» (the walker's
   calendar does not grow from runs).
The name is new each run (leftovers of an earlier run give no second row). Prints every step;
`SMOKE PASSED` and exit 0 only when every check passes.
"""

import os
import random
import sys
import uuid
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx

NAMES = (
    "Остапом",
    "Мироном",
    "Тарасом",
    "Богданом",
    "Орисею",
    "Зеновієм",
    "Яриною",
    "Любомиром",
    "Северином",
)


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
        said = body.get("text") or body.get("answer") or ""
        print(f"{url} {said} → {answer.get('text')!r}")
        return answer

    def say(self, text: str, reply_to: Any = None) -> dict[str, Any]:
        return self.post("/api/message", {"text": text, "reply_to": reply_to, "message_id": uuid.uuid4().hex})

    def check(self, ok: bool, what: str) -> None:
        print(("PASS " if ok else "FAIL ") + what)
        if not ok:
            self.failures.append(what)


def _rows(answer: dict[str, Any]) -> list[str]:
    return [str(item.get("title")) for item in ((answer.get("plan") or {}).get("items") or [])]


def _week_phrase(shown: dict[str, Any]) -> str:
    """«що в мене на цей тиждень?» or «… на наступний тиждень?» — the week of the shown proposal's start."""
    plan = (shown.get("plan") or {}).get("items") or []
    start = str(plan[0].get("start")) if plan else ""
    try:
        day = datetime.fromisoformat(start).date()
    except ValueError:
        return "що в мене на цей тиждень?"
    today = datetime.now(ZoneInfo("Europe/Berlin")).date()
    week_end = today + timedelta(days=7 - today.weekday())
    return "що в мене на цей тиждень?" if day < week_end else "що в мене на наступний тиждень?"


def main() -> int:
    smoke = Smoke(os.environ["BASE_URL"], os.environ["WALKER_TOKEN"])
    who = random.choice(NAMES)
    print(f"conversation {smoke.conversation}")
    two = smoke.say(f"В неділю об 11-й зустріч з {who} і о 12-й поїздка в Donaueschingen")
    smoke.check(len(_rows(two)) == 2, "two rows")
    one = smoke.say("це одна зустріч", two.get("question"))
    smoke.check(
        len(_rows(one)) == 1 and "11:00–13:00" in str(one.get("text")), "«це одна зустріч» — one row 11–13"
    )
    title = f"Обід з {who}"
    named = smoke.say(f"назви «{title}»", one.get("question"))
    smoke.check(_rows(named) == [title], "«назви …» — the new name")
    no = smoke.say("ні", named.get("question"))
    question = no.get("question") or {}
    smoke.check(
        no.get("text") == "Добре, нічого не записую." and question.get("kind") == "plan"
        and no.get("state") == "ideal" and not no.get("plan"),
        "«ні» — the proposal's question, state ideal, no plan",
    )  # fmt: skip
    edited = smoke.say("з 11-ї до 14-ї", question)
    smoke.check("11:00–14:00" in str(edited.get("text")) and bool(edited.get("plan")), "an edit after «ні»")
    again = smoke.say("ні", edited.get("question"))
    written = smoke.say("А, так, записуй", again.get("question"))
    text = str(written.get("text"))
    smoke.check(
        text.startswith("Записала в календар") and title in text and "11:00–14:00" in text,
        "«А, так, записуй»",
    )
    # The week card that holds the event's date (on a Sunday «в неділю» may mean today or the next one).
    sunday = str(smoke.say(_week_phrase(edited)).get("text"))
    smoke.check(sunday.count(title) == 1 and "Donaueschingen" not in sunday, "one event of the name, no trip")
    asked = smoke.say(f"видали {title.casefold()}")
    gone = smoke.say("так", asked.get("question"))
    smoke.check(str(gone.get("text")).startswith("Видалила"), "the event is deleted")
    if smoke.failures:
        print("SMOKE FAILED: " + "; ".join(smoke.failures))
        return 1
    print("SMOKE PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
