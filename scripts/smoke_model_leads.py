"""Smoke of slice model-leads (task 504) on the walker revision (Google emulator), the real lead model.

    WALKER_TOKEN=... SHA7=<sha7> uv run python scripts/smoke_model_leads.py \
        https://<tag>---mamamemory-walker-....run.app \
        | tee .engine/artifacts/smoke/model-leads-<date>.txt

Steps (contract `.engine/slices/model-leads.md`, «Exit criterion» (a)); the name carries a 6-character uuid
token, so the smoke repeats on the same warm instance; a row is matched by the token
(the model inflects the name):
1. «Додай зустріч з Шарлотта <t> в неділю об 11-й» → «Записати?» and a `plan`.
2. «Що в мене в неділю?» → a `card` without the token (the plan was dropped, nothing written).
3. The same phrase again → a `plan`; the press «так» (`/api/plan/confirm`) → the summary names the token.
4. «Що в мене в неділю?» → a `card` with a row of the token at 11:00.
5. «Які в мене задачі?» → a `card`.
Prints every step; `SMOKE PASSED <SHA7>` and exit 0 only when every check passes.
"""

import os
import sys
import uuid
from typing import Any

import httpx


class Smoke:
    def __init__(self, base: str, token: str) -> None:
        self.client = httpx.Client(base_url=base, follow_redirects=False, timeout=90)
        login = self.client.post("/walker/login", data={"token": token})
        if login.status_code != 302:
            raise SystemExit(f"walker login: {login.status_code}")
        self.conversation = uuid.uuid4().hex
        self.last: dict[str, Any] | None = None
        self.failures: list[str] = []

    def say(self, text: str) -> dict[str, Any]:
        question = (self.last or {}).get("question")
        reply_to = {k: question.get(k) for k in ("kind", "id", "fingerprint")} if question else None
        body = {
            "text": text,
            "reply_to": reply_to,
            "message_id": uuid.uuid4().hex,
            "conversation": self.conversation,
        }
        answer: dict[str, Any] = self.client.post("/api/message", json=body).raise_for_status().json()
        print(f"«{text}» → {answer.get('text')!r}")
        self.last = answer
        return answer

    def press(self, reply: dict[str, Any]) -> dict[str, Any]:
        plan = reply["plan"]
        body = {"plan_id": plan["plan_id"], "fingerprint": plan["fingerprint"]}
        answer: dict[str, Any] = self.client.post("/api/plan/confirm", json=body).raise_for_status().json()
        print(f"[так] → {answer.get('text')!r}")
        self.last = answer
        return answer

    def check(self, ok: bool, what: str) -> None:
        print(("PASS " if ok else "FAIL ") + what)
        if not ok:
            self.failures.append(what)


def rows(answer: dict[str, Any]) -> list[dict[str, Any]]:
    card = answer.get("card") or {}
    return [item for section in card.get("sections", []) for item in section.get("items", [])]


def main(base: str) -> int:
    smoke = Smoke(base, os.environ["WALKER_TOKEN"])
    token = uuid.uuid4().hex[:6]
    add = f"Додай зустріч з Шарлотта {token} в неділю об 11-й"
    first = smoke.say(add)
    smoke.check(
        "Записати?" in str(first.get("text")) and bool(first.get("plan")), "1. a plan waits for «так»"
    )
    sunday = smoke.say("Що в мене в неділю?")
    found = [r for r in rows(sunday) if token in str(r.get("text"))]
    smoke.check(
        bool(sunday.get("card")) and not found, "2. the card has no row of the token (nothing written)"
    )
    again = smoke.say(add)
    smoke.check(bool(again.get("plan")), "3. the plan again")
    if again.get("plan"):
        done = smoke.press(again)
        smoke.check(token in str(done.get("text")), "3. the summary after «так» names the token")
    sunday = smoke.say("Що в мене в неділю?")
    at = [r for r in rows(sunday) if token in str(r.get("text")) and str(r.get("time")) == "11:00"]
    smoke.check(len(at) == 1, "4. the card has the token's row at 11:00")
    listed = smoke.say("Які в мене задачі?")
    smoke.check(bool(listed.get("card")), "5. the tasks card")
    if smoke.failures:
        print(f"SMOKE FAILED: {smoke.failures}")
        return 1
    print(f"SMOKE PASSED {os.environ.get('SHA7', '')}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
