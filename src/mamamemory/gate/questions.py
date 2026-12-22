"""Один конструктор питання Згоди: документ `questions/{id}`, живе питання розмови й елемент `question` ходу.

Джерело: docs/architecture.md — 2.6 «Згода» (кожне питання має «Так» і «Ні» — без виходу питання не будується),
«Спільні домовленості» («Хід і відповідь»: «Питання будує один конструктор у Згоді, і без дії «Ні» він не
працює»; «Час»: `expire_at` — Firestore Timestamp), 3.2 (`questions/{id}`, `talks/{talk}.live`, таблиця станів:
рядок «показала»), абзац під таблицею slice 3; docs/essence.md — E-17, E-20; «Ні має бути кнопкою»
[власник, 2026-12-04]. Дієслово «Записую…» — з картки 16 (кнопка стає реплікою з дієсловом — 2.12, урок 23).

Не робить: нічого не пише в папки й Google; згоди не приймає (це `consent.py`) і не записує (це `apply.py`).
"""

import secrets
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from mamamemory.base import config, texts
from mamamemory.store.account import Account

QUESTIONS = "questions"
TALKS = "talks"
"""Та сама колекція розмов, що `talk.turn.TALKS` (Згода не імпортує Розмову — напрям залежностей)."""

SHOWN = "shown"
WRITING = "writing"
DONE = "done"

WRITING_VERB = "Записую…"
YES: dict[str, Any] = {"id": "yes", "label": texts.YES.text, "verb": WRITING_VERB}
NO: dict[str, Any] = {"id": "no", "label": texts.NO.text}
ACTIONS: tuple[dict[str, Any], ...] = (YES, NO)


class NoWayOut(ValueError):
    """Питання без дії «Ні» не будується (2.6)."""


def build(
    account: Account,
    talk: str,
    turn: str,
    steps: list[dict[str, Any]],
    actions: Sequence[dict[str, Any]] = ACTIONS,
) -> dict[str, Any]:
    """Пише `questions/{id}` (id — 32 hex) у стані `shown` і id у `talks/{talk}.live`; повертає елемент
    `question` у стані `live` з діями й текстом першого кроку. Без дії `no` — `NoWayOut`, нічого не написано."""
    if not any(action.get("id") == NO["id"] for action in actions):
        raise NoWayOut("питання без дії «Ні»")
    if not steps:
        raise ValueError("питання без кроків")
    question_id = secrets.token_hex(16)
    now = datetime.now(UTC)
    account.set(
        f"{QUESTIONS}/{question_id}",
        {
            "talk": talk,
            "turn": turn,
            "steps": steps,
            "cursor": 0,
            "shown_at": now.isoformat(),
            "state": SHOWN,
            "writing_at": None,
            "expire_at": now + timedelta(days=config.TALK_KEEP_DAYS),
        },
    )

    def live(current: dict[str, Any] | None) -> dict[str, Any]:
        return {**(current or {}), "live": question_id}

    account.change(f"{TALKS}/{talk}", live)
    text = str(steps[0]["text"])
    return item(question_id, "live", text, [dict(action) for action in actions])


def item(question_id: str, state: str, text: str, actions: list[dict[str, Any]]) -> dict[str, Any]:
    """Елемент питання у відповіді ходу (форма «Хід і відповідь»)."""
    return {"id": question_id, "kind": "question", "state": state, "text": text, "actions": actions, "speech": text}
