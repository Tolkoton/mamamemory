"""Smoke of slice redraw-all on the walker tag: one «так» redraws both the week card and «Задачі в списку».

    BASE_URL=https://redraw-<sha7>---mamamemory-walker-....run.app WALKER_TOKEN=... \
        uv run python scripts/smoke_redraw_all.py

Steps (contract `.engine/slices/redraw-all.md`, «Exit criterion»):
1. «додай задачу подзвонити <ім'я> про перевірку карток» (a matter that asks «Коли…?»; the name — new each
   run, so leftovers of an earlier run give no second row; the title is read back from «Коли «…»?») →
   «сьогодні» → «О котрій годині…?» → «не знаю» until «Записати в список задач до …, без години?» → «так»:
   a task due today, inside «На цей тиждень»;
2. «що в мене на цей тиждень?» — a card with `source.kind == "agenda"` and the task's row with a `row_id`;
3. «які в мене задачі?» — «Задачі в списку» with the task's `task_id`;
4. «Видалити» in its row with `shown` of both cards → «так» → `redraw` has both cards, the task in neither.
Prints every step; exit 0 and `SMOKE PASSED` only when all pass.
"""

import os
import random
import re
import sys
import uuid
from typing import Any

import httpx

NAMES = (
    "Остапу",
    "Мирону",
    "Тарасу",
    "Богдану",
    "Орисі",
    "Зеновію",
    "Ярині",
    "Любомиру",
    "Северину",
    "Устимові",
)


class Smoke:
    def __init__(self, base: str, token: str) -> None:
        self.client = httpx.Client(base_url=base, follow_redirects=False, timeout=60)
        login = self.client.post("/walker/login", data={"token": token})
        if login.status_code != 302:
            raise SystemExit(f"walker login: {login.status_code}")
        self.conversation = uuid.uuid4().hex
        self.shown: list[dict[str, Any]] = []
        self.failures: list[str] = []

    def post(self, url: str, body: dict[str, Any]) -> dict[str, Any]:
        response = self.client.post(url, json=body | {"conversation": self.conversation, "shown": self.shown})
        response.raise_for_status()
        answer: dict[str, Any] = response.json()
        said = body.get("text") or body.get("press") or body.get("answer") or ""
        print(f"{url} {said} → {answer.get('text')!r}")
        return answer

    def say(self, text: str, reply_to: Any = None) -> dict[str, Any]:
        return self.post("/api/message", {"text": text, "reply_to": reply_to, "message_id": uuid.uuid4().hex})

    def check(self, ok: bool, what: str) -> None:
        print(("PASS " if ok else "FAIL ") + what)
        if not ok:
            self.failures.append(what)


def _rows(card: dict[str, Any] | None) -> list[dict[str, Any]]:
    return [item for section in (card or {}).get("sections", []) for item in section.get("items", [])]


def _add_due_today(smoke: Smoke, said: str) -> str:
    """The when-exits path to a task due today: «Коли…?» → «сьогодні», the hour question → «не знаю»,
    the offer → «так». Returns the title as the app named it in «Коли «…»?» (the model may drop words)."""
    answer = smoke.say(f"додай задачу {said}")
    named = re.search(r"«([^»]+)»", str(answer.get("text")))
    title = named.group(1) if named else said
    for _ in range(6):
        plan, question, text = answer.get("plan"), answer.get("question"), str(answer.get("text"))
        if plan:
            answer = smoke.post(
                "/api/plan/confirm", {"plan_id": plan["plan_id"], "fingerprint": plan["fingerprint"]}
            )
        elif question and answer.get("choices") == ["так", "ні"]:
            answer = smoke.say("так", question)
        elif question:
            answer = smoke.say("сьогодні" if text.startswith("Коли «") else "не знаю", question)
        else:
            break
    return title


def _card_with(smoke: Smoke, said: str, title: str, field: str) -> dict[str, Any] | None:
    """The answer's card, registered in `shown`, and the task's row in it (by `field`), or `None`."""
    answer = smoke.say(said)
    card = answer.get("card")
    if not card or not card.get("source"):
        return None
    smoke.shown.append({"card_id": f"c{len(smoke.shown) + 1}", "source": card["source"]})
    wanted = title.casefold()
    return next(
        (row for row in _rows(card) if wanted in str(row.get("text")).casefold() and row.get(field)), None
    )


def main() -> int:
    smoke = Smoke(os.environ["BASE_URL"], os.environ["WALKER_TOKEN"])
    print(f"conversation {smoke.conversation}")
    # A person's name the model keeps in the title (it drops codes like «<sha7>-1a2b»), new each run.
    who = random.choice(NAMES)
    title = _add_due_today(smoke, f"подзвонити {who} про перевірку карток")
    week = _card_with(smoke, "що в мене на цей тиждень?", title, "row_id")
    smoke.check(
        week is not None and smoke.shown[-1]["source"].get("kind") == "agenda", "week card: source and row_id"
    )
    listed = _card_with(smoke, "які в мене задачі?", title, "task_id")
    smoke.check(listed is not None, "«Задачі в списку» has the task with its task_id")
    if week is None or listed is None:
        print("SMOKE FAILED: " + "; ".join(smoke.failures))
        return 1
    smoke.check(week["row_id"] == listed["task_id"], "the same task id in both cards")
    asked = smoke.post(
        "/api/task/press", {"task_id": listed["task_id"], "title": listed["text"], "press": "delete"}
    )
    done = smoke.post("/api/action/answer", {"action_id": asked["question"]["id"], "answer": "так"})
    redraw = done.get("redraw") or []
    ids = {entry.get("card_id") for entry in redraw if entry.get("card")}
    smoke.check(ids == {entry["card_id"] for entry in smoke.shown}, "redraw has both cards")
    left = [
        entry["card_id"]
        for entry in redraw
        if any(
            listed["task_id"] in (row.get("task_id"), row.get("row_id")) for row in _rows(entry.get("card"))
        )
    ]
    smoke.check(not left, f"the deleted task is in no redrawn card {left}")
    if smoke.failures:
        print("SMOKE FAILED: " + "; ".join(smoke.failures))
        return 1
    print("SMOKE PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
