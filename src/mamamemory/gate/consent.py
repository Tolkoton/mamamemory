"""Що Згода визнає згодою: поки — лише натиск «Так» саме цього питання цієї розмови.

Джерело: docs/architecture.md — 2.6 «Згода» («згодою визнає лише натиск «Так» цього питання … під живим питанням
цієї розмови»), 3.2 (таблиця станів: рядок «Так»), 4.5 «Де тримається згода»; docs/essence.md — E-17, E-20;
уроки 14–16. Слова згоди й відмови, «Ні», «повтори» і 10 хвилин — картка 17.
"""

from typing import Any

from mamamemory.gate import apply
from mamamemory.gate.questions import DONE, QUESTIONS, SHOWN, TALKS, WRITING, YES
from mamamemory.store.account import Account


class NotHere(LookupError):
    """Такого питання в цій розмові немає."""


class NotYet(ValueError):
    """Дія, якої Згода ще не приймає (поки — лише `yes`)."""


def press(account: Account, talk: str, item_id: str, action: str) -> dict[str, Any]:
    """Натиск `action` на питання `item_id` розмови `talk` → відповідь ходу `{items, live}`. «Так» на питання в
    стані `shown` пише (`apply`); на вже `writing` чи `done` — той самий підсумок без запису; питання, що
    скінчилось інакше, — його елемент як є, без дій."""
    question = account.get(f"{QUESTIONS}/{item_id}")
    if question is None or question.get("talk") != talk:
        raise NotHere(item_id)
    if action != YES["id"]:
        raise NotYet(action)
    if question.get("state") in (SHOWN, WRITING, DONE):
        shown = apply.apply(account, item_id)
    else:
        shown = apply.summary(question, item_id)
    live = (account.get(f"{TALKS}/{talk}") or {}).get("live")
    return {"items": [shown], "live": live}
