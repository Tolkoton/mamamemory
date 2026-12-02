"""Smoke of slice rename-narrow-name (f11 S3a, J-2 S18 / AC-58, AC-60) on the walker tag (Google emulator),
real loop model and the real narrow model.

    BASE_URL=https://<tag>---mamamemory-walker-....run.app WALKER_TOKEN=... SHA7=<sha7> \
        uv run python scripts/smoke_rename_narrow_name.py \
        | tee .engine/artifacts/smoke/rename-narrow-name-tag-<date>.txt

Tomorrow only, so it runs at any hour. Steps (contract `.engine/slices/rename-narrow-name.md`, «Exit
criterion»):
1. «що в мене завтра?» — tomorrow's first free hour 9..19 in Berlin; none — `NO FREE HOUR`, exit 2.
2. An event «Перевірка назви <sha7>» tomorrow at <H>:00 (the app capitalises titles).
3. «перейменуй подію перевірка назви <sha7>» → exactly «Скажіть нову назву для «<title>».», `choices ==
   ["Скасувати"]`, `question.expires_in_s == 600`; «Скасувати» → «Добре, нічого не змінюю.».
4. «допиши до події перевірка назви <sha7>» → «Що дописати до «<title>»?»; «розказати Сему» with `reply_to` →
   «Змінити назву «<title>» на «<title>, розказати Сему»?»; «ні».
5. A fresh «що в мене завтра?» — the title unchanged. 6. Clean-up: the event deleted.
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
TOMORROW = "що в мене завтра?"
NOTHING = "Добре, нічого не змінюю."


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
    title = f"Перевірка назви {sha7}"  # the app capitalises titles
    _settle(smoke, smoke.say(f"додай подію {title} {day.day} {MONTHS[day.month - 1]} о {hour}:00"))
    smoke.check(_at(_tomorrow(smoke), hour) == [title], f"one row at {hour}:00 with the title")
    if smoke.failures:
        print("SMOKE FAILED: " + "; ".join(smoke.failures))
        return 1
    smoke.shown = []
    asked = smoke.say(f"перейменуй подію перевірка назви {sha7}")
    smoke.check(asked.get("text") == f"Скажіть нову назву для «{title}».", "the new-name question exactly")
    smoke.check(asked.get("choices") == ["Скасувати"], "one button «Скасувати»")
    smoke.check((asked.get("question") or {}).get("expires_in_s") == 600, "the question lives 600 s")
    smoke.check(smoke.press(asked, "Скасувати").get("text") == NOTHING, "«Скасувати» changes nothing")
    asked = smoke.say(f"допиши до події перевірка назви {sha7}")
    smoke.check(asked.get("text") == f"Що дописати до «{title}»?", "the append question exactly")
    confirm = smoke.say("розказати Сему", asked.get("question"))
    want = f"Змінити назву «{title}» на «{title}, розказати Сему»?"
    smoke.check(confirm.get("text") == want, "the text leads to the rename question")
    if confirm.get("question"):
        smoke.press(confirm, "ні")
    smoke.shown = []
    smoke.check(_at(_tomorrow(smoke), hour) == [title], "the title unchanged")
    smoke.shown = []
    _settle(smoke, smoke.say(f"видали подію {title}"))
    if smoke.failures:
        print("SMOKE FAILED: " + "; ".join(smoke.failures))
        return 1
    print("SMOKE PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
