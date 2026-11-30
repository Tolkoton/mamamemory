"""Smoke of slice plan-edit-exits on the walker tag (real models): every phrase under «Пропоную … Записати?»
has a way out (J-5 AC-2, AC-3, AC-7, AC-8; the owner's feedback 005).

    BASE_URL=https://edit-<sha7>---mamamemory-walker-....run.app WALKER_TOKEN=... uv run python \
        scripts/smoke_plan_edit_exits.py

1. «В неділю об 11-й зустріч з Ганною, ми їдемо у Фрайбург» → one proposal 11:00–12:00 →
   «Ні, з 11-ї до 14-ї» → the proposal 11:00–14:00 → «так» → «Записала в календар: неділя, … 11:00–14:00 — …».
2. A new proposal → «що в мене завтра?» → not a plan reply (no «Не зрозуміла правку»), nothing new written.
3. A new proposal → «ні» → «Добре, нічого не записую.» → «купити хліб» → a proposal with the bread only.
Prints every step; `SMOKE PASSED` and exit 0 only when every check passes. The conversation id is printed
for the `turn` traces.
"""

import os
import sys
import uuid
from typing import Any

import httpx

MEETING = "В неділю об 11-й зустріч з Ганною, ми їдемо у Фрайбург"


class Smoke:
    def __init__(self, base: str, token: str) -> None:
        self.client = httpx.Client(base_url=base, follow_redirects=False, timeout=60)
        login = self.client.post("/walker/login", data={"token": token})
        if login.status_code != 302:
            raise SystemExit(f"walker login: {login.status_code}")
        self.conversation = uuid.uuid4().hex
        self.failures: list[str] = []

    def say(self, text: str, reply_to: Any = None) -> dict[str, Any]:
        body = {"text": text, "reply_to": reply_to, "conversation": self.conversation}
        answer: dict[str, Any] = self.client.post("/api/message", json=body).raise_for_status().json()
        print(f"«{text}» → {answer.get('text')!r}")
        return answer

    def check(self, ok: bool, what: str) -> None:
        print(("PASS " if ok else "FAIL ") + what)
        if not ok:
            self.failures.append(what)


def _proposal(smoke: Smoke) -> dict[str, Any]:
    shown = smoke.say(MEETING)
    smoke.check(
        bool(shown.get("plan")) and "11:00–12:00" in str(shown.get("text")), "one meeting 11:00–12:00"
    )
    return shown


def main() -> int:
    smoke = Smoke(os.environ["BASE_URL"], os.environ["WALKER_TOKEN"])
    print(f"conversation {smoke.conversation}")
    shown = _proposal(smoke)
    edited = smoke.say("Ні, з 11-ї до 14-ї", shown.get("question"))
    smoke.check(
        "11:00–14:00" in str(edited.get("text")) and bool(edited.get("plan")), "«Ні, з 11-ї до 14-ї» edits"
    )
    plan = edited.get("plan") or {}
    done = smoke.client.post(
        "/api/plan/confirm", json={"plan_id": plan.get("plan_id"), "fingerprint": plan.get("fingerprint")}
    )
    written = str(done.json().get("text"))
    print(f"«так» → {written!r}")
    smoke.check(
        written.startswith("Записала в календар: неділя") and "11:00–14:00" in written, "report with the row"
    )
    shown = _proposal(smoke)
    other = smoke.say("що в мене завтра?", shown.get("question"))
    smoke.check(
        "Не зрозуміла правку" not in str(other.get("text")) and not other.get("plan"), "new command passes"
    )
    shown = _proposal(smoke)
    declined = smoke.say("ні", shown.get("question"))
    smoke.check(
        declined.get("text") == "Добре, нічого не записую." and not declined.get("plan"),
        "«ні» declines (since plan-edit-more the reply keeps the proposal's question, no plan)",
    )
    bread = smoke.say("купити хліб", None)
    titles = " ".join(str(i.get("title")) for i in (bread.get("plan") or {}).get("untimed", []))
    smoke.check(
        "хліб" in titles.casefold() and "Ганн" not in str(bread.get("text")), "bread alone after «ні»"
    )
    if smoke.failures:
        print("SMOKE FAILED: " + "; ".join(smoke.failures))
        return 1
    print("SMOKE PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
