"""Smoke of slice row-press on the walker tag: «Видалити» and «Зроблено» in a row of «Задачі в списку».

Run by the operator against the tagged walker revision (no traffic), with the walker's token:

    BASE_URL=https://press-<sha7>---mamamemory-walker-....run.app WALKER_TOKEN=... SHA7=<sha7> \
        uv run python scripts/smoke_row_press.py

Steps (contract `.engine/slices/row-press.md`, «Exit criterion»); titles carry `SHA7`, so leftovers of an
earlier run of the emulator (it is not reset) give no duplicate title and no `when`:
1. «додай задачу перевірка кнопок <sha7> без терміну» and the same for «… друга …», answering up to 3
   questions («коли?» — «без терміну», a plan — `POST /api/plan/confirm`), until each is listed;
2. «які в мене задачі?» with `conversation` — the card has the first task's row with a `task_id`;
3. press «Видалити» on it → «Видалити задачу «<title>»?»; «так» with the same `shown` → «Видалила «…».» and
   `redraw[0]` without the row; press it again → «Вже немає «…».» and a `redraw`;
4. the same with «Зроблено» on the second task → «Позначила «…» виконаною.» and the card without it.
The emulator's «Купити ліки» and «Подзвонити нотаріусу» are not touched (e2e reads them).
Prints every step; exit 0 and `SMOKE PASSED` only when all pass. After it, the operator reads the `turn`
traces of the printed conversation (`gcloud logging read`): the press rows have `text` «Видалити «<title>»».
"""

import os
import sys
import uuid
from typing import Any

import httpx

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
        response = self.client.post(url, json=body)
        response.raise_for_status()
        answer: dict[str, Any] = response.json()
        said = body.get("text") or body.get("press") or body.get("answer") or ""
        print(f"{url} {said} → {answer.get('text')!r}")
        return answer

    def say(self, text: str, reply_to: Any = None) -> dict[str, Any]:
        body = {"text": text, "reply_to": reply_to, "conversation": self.conversation, "shown": SHOWN}
        return self.post("/api/message", body)

    def check(self, ok: bool, what: str) -> None:
        print(("PASS " if ok else "FAIL ") + what)
        if not ok:
            self.failures.append(what)


def _rows(answer: dict[str, Any]) -> list[dict[str, Any]]:
    card = answer.get("card") or {}
    return [item for section in card.get("sections", []) for item in section.get("items", [])]


def _add(smoke: Smoke, title: str) -> dict[str, Any] | None:
    """Add the task, answering up to 3 questions; its row in «які в мене задачі?», or `None`."""
    answer = smoke.say(f"додай задачу {title} без терміну")
    for _ in range(3):
        plan, question = answer.get("plan"), answer.get("question")
        if plan:
            answer = smoke.post(
                "/api/plan/confirm", {"plan_id": plan["plan_id"], "fingerprint": plan["fingerprint"]}
            )
        elif question:
            answer = smoke.say("без терміну", question)
        else:
            break
    listed = smoke.say("які в мене задачі?")
    return next(
        (row for row in _rows(listed) if title.casefold() in str(row.get("text", "")).casefold()), None
    )


def _press(smoke: Smoke, row: dict[str, Any], press: str) -> dict[str, Any]:
    body = {
        "task_id": row["task_id"],
        "title": row["text"],
        "press": press,
        "conversation": smoke.conversation,
    }
    return smoke.post("/api/task/press", body | {"shown": SHOWN})


def _yes(smoke: Smoke, asked: dict[str, Any]) -> dict[str, Any]:
    body = {"action_id": asked["question"]["id"], "answer": "так", "conversation": smoke.conversation}
    return smoke.post("/api/action/answer", body | {"shown": SHOWN})


def _redrawn_without(answer: dict[str, Any], row: dict[str, Any]) -> bool:
    redraw = answer.get("redraw") or []
    if not redraw or "card" not in redraw[0]:
        return False
    ids = [item.get("task_id") for section in redraw[0]["card"]["sections"] for item in section["items"]]
    return row["task_id"] not in ids and row["text"] not in redraw[0]["text"]


def main() -> int:
    sha7 = os.environ["SHA7"]
    smoke = Smoke(os.environ["BASE_URL"], os.environ["WALKER_TOKEN"])
    print(f"conversation {smoke.conversation}")
    first = _add(smoke, f"перевірка кнопок {sha7}")
    second = _add(smoke, f"перевірка кнопок друга {sha7}")
    smoke.check(first is not None and bool(first.get("task_id")), "the first task's row has a task_id")
    smoke.check(second is not None and bool(second.get("task_id")), "the second task's row has a task_id")
    if first is None or second is None:
        print("SMOKE FAILED: " + "; ".join(smoke.failures))
        return 1
    asked = _press(smoke, first, "delete")
    smoke.check(asked.get("text") == f"Видалити задачу «{first['text']}»?", "«Видалити» asks about that task")
    done = _yes(smoke, asked)
    smoke.check(str(done.get("text", "")).startswith(f"Видалила «{first['text']}»."), "«так» deletes it")
    smoke.check(_redrawn_without(done, first), "the redrawn card has no row of it")
    again = _press(smoke, first, "delete")
    smoke.check(again.get("text") == f"Вже немає «{first['text']}».", "pressed again — «Вже немає»")
    smoke.check(bool(again.get("redraw")), "pressed again — the card is redrawn")
    asked = _press(smoke, second, "complete")
    smoke.check(asked.get("text") == f"Позначити «{second['text']}» виконаною?", "«Зроблено» asks about it")
    done = _yes(smoke, asked)
    smoke.check(
        str(done.get("text", "")).startswith(f"Позначила «{second['text']}» виконаною."), "«так» completes"
    )
    smoke.check(_redrawn_without(done, second), "the redrawn card has no row of the completed task")
    if smoke.failures:
        print("SMOKE FAILED: " + "; ".join(smoke.failures))
        return 1
    print("SMOKE PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
