"""Останні обміни розмови для циклу інструментів (recent-turns, J-2 1f, 1g).

Три останні обміни (фраза людини й відповідь застосунку) розмови, що на екрані: id розмови сторінка робить
раз на завантаження, закрила застосунок — нова розмова (рішення власника 3, 2026-11-19). Під акаунтом у
`dialog/recent`; у системну підказку циклу — датованими рядками. Двозначне «його», на яке цикл змовчав, —
текст S14.

Не робить: контексту для маршрутизатора, відповідей на «чому…», нових інструментів.
"""

import json
import re
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from mamamemory.access import Session
from mamamemory.integrations.store import Store
from mamamemory.replies import Reply

RECENT_PATH = "dialog/recent"
KEEP = 3
CHARS = 1500  # [тех] межа фрази й відповіді в підказці
WHICH_TEXT = "Не зрозуміла, котру саме. Скажіть її назву."
ACTS = ("видал", "витр", "зітр", "прибер", "познач", "відміт", "зробил", "перенес", "скасу")
POINTERS = frozenset({"його", "її", "це", "цю", "цей", "той", "ту", "їх"})
HEADER = (
    "Останні обміни розмови (найстаріший перший). «Це», «його», «той» — про задачу чи подію з найновішого "
    "обміну, де щось названо (її фраза так само, як твоя відповідь). Якщо в тому обміні названо кілька, а "
    "фраза не каже, котру, чи в обмінах не названо нічого — фраза двозначна: не викликай інструмент."
)
WORD = re.compile(r"[^\W\d_]+(?:['’ʼ][^\W\d_]+)*")


def remember(
    session: Session,
    store: Store,
    conversation: str,
    said: str,
    reply: Reply,
    at: datetime,
    message_id: str | None = None,
) -> None:
    """Дописати обмін до розмови (інша розмова — з порожнього), лишити останні `KEEP`; повтор того самого
    `message_id` — нічого. Збій — рядок журналу, без винятку."""
    exchange: dict[str, Any] = {"said": cut(said), "answered": cut(reply.text), "at": at.isoformat()}
    card = _agenda_card(reply)
    if card is not None:
        exchange["card"] = card
    if message_id:
        exchange["message_id"] = message_id
    try:
        store.transact(
            session.account_id, RECENT_PATH, lambda current: _appended(current, conversation, exchange)
        )
    except Exception as exc:
        _failed(exc)


def exchanges(session: Session, store: Store, conversation: str | None) -> list[dict[str, Any]]:
    """Обміни розмови від найстарішого; `None`, інша розмова, документ не тієї форми, збій — `[]`."""
    if conversation is None:
        return []
    try:
        document = store.get(session.account_id, RECENT_PATH)
    except Exception as exc:
        _failed(exc)
        return []
    return _items(document, conversation)


def cut(text: str) -> str:
    return text if len(text) <= CHARS else text[: CHARS - 1] + "…"


def prompt_lines(items: list[dict[str, Any]], zone: str) -> str:
    """Заголовок і два датовані рядки на обмін (зона календаря); без обмінів — `""`."""
    if not items:
        return ""
    lines = [HEADER]
    for item in items:
        at = f"{datetime.fromisoformat(item['at']).astimezone(ZoneInfo(zone)):%Y-%m-%d %H:%M}"
        lines += [f"[{at}] Людина: «{item['said']}»", f"[{at}] Ти: «{item['answered']}»"]
    return "\n".join(lines)


def unclear_reference(text: str) -> bool:
    """У фразі є дія над задачею (`ACTS`) і займенник (`POINTERS`) — «його», яке цикл не розв'язав."""
    words = WORD.findall(text.casefold())
    return any(w.startswith(ACTS) for w in words) and any(w in POINTERS for w in words)


def _appended(
    current: dict[str, Any] | None, conversation: str, exchange: dict[str, str]
) -> dict[str, Any] | None:
    items = _items(current, conversation)
    repeated = exchange.get("message_id")
    if repeated and items and items[-1].get("message_id") == repeated:
        return None
    return {"conversation": conversation, "items": [*items, exchange][-KEEP:]}


def _items(document: Any, conversation: str) -> list[dict[str, Any]]:
    """Обміни документа цієї розмови, без обмінів з хибною формою."""
    if not isinstance(document, dict) or document.get("conversation") != conversation:
        return []
    items = document.get("items")
    if not isinstance(items, list):
        return []
    return [_without_bad_card(item) for item in items if _lawful(item)]


def _agenda_card(reply: Reply) -> dict[str, Any] | None:
    """Картка дня чи тижня відповіді в формі контракту rename-core (рядок — `time`, `title`, `row_id`), без
    обрізання; інша відповідь — `None`."""
    card = reply.card
    if card is None or not card.source or card.source.get("kind") != "agenda":
        return None
    sections = [
        {
            "heading": s.heading,
            "rows": [{"time": i.time, "title": i.text, "row_id": i.row_id} for i in s.items],
        }
        for s in card.sections
    ]
    return {"source": dict(card.source), "sections": sections}


def _without_bad_card(item: dict[str, Any]) -> dict[str, Any]:
    """Обмін з карткою не тієї форми — як без картки."""
    if "card" not in item or _card_shape(item["card"]):
        return item
    return {key: value for key, value in item.items() if key != "card"}


def _card_shape(card: Any) -> bool:
    if not isinstance(card, dict) or not isinstance(card.get("source"), dict):
        return False
    sections = card.get("sections")
    if not isinstance(sections, list):
        return False
    for section in sections:
        rows = section.get("rows") if isinstance(section, dict) else None
        if not isinstance(rows, list) or not all(
            isinstance(r, dict) and isinstance(r.get("title"), str) for r in rows
        ):
            return False
    return True


def _lawful(item: Any) -> bool:
    if (
        not isinstance(item, dict)
        or not isinstance(item.get("said"), str)
        or not isinstance(item.get("answered"), str)
    ):
        return False
    try:
        datetime.fromisoformat(str(item["at"]))
    except (KeyError, ValueError):
        return False
    return True


def _failed(exc: Exception) -> None:
    print(json.dumps({"event": "error", "kind": "RecentFailed", "error": type(exc).__name__}))
