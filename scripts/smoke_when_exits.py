"""Smoke of slice when-exits on the walker tag (real models): every «Коли…?» and «Яку задачу додати?» has a
way out (J-5 AC-10, AC-15, AC-17, AC-24; f10 S3).

    BASE_URL=https://when-<sha7>---mamamemory-walker-....run.app WALKER_TOKEN=... uv run python \
        scripts/smoke_when_exits.py

1. «додай задачу зателефонувати сестрі» → «Коли …?» with «Скасувати» → «не знаю» → the question with the
   example → «колись» → «Записати без часу, у список задач?» with «так» «ні» → «так» → written, no question
   left.
2. «додай задачу подзвонити нотаріусу» (needs a time, J-5 AC-10) → «Коли …?» → «скасувати» →
   «Добре, нічого не записую.», no question.
3. «додай задачу» → «Яку задачу додати?» (question `which_task`, «Скасувати») → «скасувати» → declined.
4. «додай задачу аптека сьогодні о <an hour ago>» → «<H:MM> сьогодні вже минула. На коли «…»?», nothing
   written (skipped before 01:00 Berlin, when an hour ago is yesterday).
Prints every step; `SMOKE PASSED` and exit 0 only when every check passes. The conversation id is printed for
the `turn` traces.
"""

import os
import sys
import uuid
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx

ZONE = ZoneInfo("Europe/Berlin")
DECLINED = "Добре, нічого не записую."


class Smoke:
    def __init__(self, base: str, token: str) -> None:
        self.client = httpx.Client(base_url=base, follow_redirects=False, timeout=60)
        login = self.client.post("/walker/login", data={"token": token})
        if login.status_code != 302:
            raise SystemExit(f"walker login: {login.status_code}")
        self.conversation = uuid.uuid4().hex
        self.failures: list[str] = []

    def say(self, text: str, reply_to: Any = None) -> dict[str, Any]:
        body = {
            "text": text,
            "reply_to": reply_to,
            "conversation": self.conversation,
            "message_id": uuid.uuid4().hex,
        }
        answer: dict[str, Any] = self.client.post("/api/message", json=body).raise_for_status().json()
        print(f"«{text}» → {answer.get('text')!r} choices={answer.get('choices')}")
        return answer

    def check(self, ok: bool, what: str) -> None:
        print(("PASS " if ok else "FAIL ") + what)
        if not ok:
            self.failures.append(what)


def _kind(answer: dict[str, Any]) -> str | None:
    question = answer.get("question") or {}
    return question.get("kind") if isinstance(question, dict) else None


def _untimed(smoke: Smoke) -> None:
    asked = smoke.say("додай задачу зателефонувати сестрі")
    smoke.check(
        str(asked.get("text")).startswith("Коли «") and asked.get("choices") == ["Скасувати"],
        "«Коли…?» + Cancel",
    )
    example = smoke.say("не знаю", asked.get("question"))
    smoke.check("наприклад" in str(example.get("text")) and _kind(example) == "when", "miss 1: the example")
    offer = smoke.say("колись", example.get("question"))
    smoke.check(
        "без часу" in str(offer.get("text")) and offer.get("choices") == ["так", "ні"], "miss 2: the offer"
    )
    written = smoke.say("так", offer.get("question"))
    smoke.check(
        written.get("text") == "Задачі без часу — у Tasks." and not written.get("question"),
        "«так» writes it to the list (the report «Задачі без часу — у Tasks.», as today)",
    )


def _cancel(smoke: Smoke) -> None:
    asked = smoke.say("додай задачу подзвонити нотаріусу")
    smoke.check(str(asked.get("text")).startswith("Коли «"), "a task that needs a time asks «Коли…?»")
    gone = smoke.say("скасувати", asked.get("question"))
    smoke.check(gone.get("text") == DECLINED and not gone.get("question"), "«скасувати» under «Коли…?»")


def _which(smoke: Smoke) -> None:
    asked = smoke.say("додай задачу")
    smoke.check(
        asked.get("text") == "Яку задачу додати?" and _kind(asked) == "which_task"
        and asked.get("choices") == ["Скасувати"],
        "«Яку задачу додати?» with its own kind and Cancel",
    )  # fmt: skip
    gone = smoke.say("скасувати", asked.get("question"))
    smoke.check(gone.get("text") == DECLINED and not gone.get("question"), "«скасувати» under which_task")


def _past(smoke: Smoke) -> None:
    now = datetime.now(ZONE)
    if now.hour < 1:
        print("SKIP past time: an hour ago is yesterday")
        return
    ago = now - timedelta(hours=1)
    said = smoke.say(f"додай задачу аптека сьогодні о {ago.hour}:{ago:%M}")
    smoke.check(
        f"{ago.hour}:{ago:%M} сьогодні вже минула" in str(said.get("text")) and not said.get("plan"),
        "a time already past today asks again",
    )
    smoke.say("скасувати", said.get("question"))


def main() -> int:
    smoke = Smoke(os.environ["BASE_URL"], os.environ["WALKER_TOKEN"])
    print(f"conversation {smoke.conversation}")
    for step in (_untimed, _cancel, _which, _past):
        step(smoke)
    if smoke.failures:
        print("SMOKE FAILED: " + "; ".join(smoke.failures))
        return 1
    print("SMOKE PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
