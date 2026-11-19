"""MEMORY.md акаунта (find-document, власник 2026-11-17: «той файл і є memory MD»).

Фокус — найновіший запис журналу й справа, про яку щойно говорили; що де лежить — справи з описами й файли з
короткими описами. Збирається з бази, без моделі; цикл інструментів читає його з кожною фразою.

Не робить: редагування людиною чи моделлю.
"""

from datetime import datetime
from zoneinfo import ZoneInfo

from mamamemory import cases
from mamamemory.access import Session
from mamamemory.cases import documents, worklog
from mamamemory.integrations.store import Store
from mamamemory.planning.schedule import MONTHS

MEMORY_PATH = "memory/current"
NOTHING = "- Поки нічого не збережено."


def render(session: Session, *, store: Store, now: datetime, zone: str) -> str:
    """MEMORY.md з бази: «Фокус» і «Що де лежить»."""
    tz = ZoneInfo(zone)
    return "\n".join(["# MEMORY.md", "", "## Фокус", *_focus(session, store, now, tz), "", "## Що де лежить",
                      *_places(session, store, tz)])  # fmt: skip


def refresh(session: Session, *, store: Store, now: datetime, zone: str) -> str:
    """`render` і запис у `MEMORY_PATH`, коли текст змінився."""
    text = render(session, store=store, now=now, zone=zone)
    kept = store.get(session.account_id, MEMORY_PATH)
    if kept is None or kept.get("markdown") != text:
        store.set(session.account_id, MEMORY_PATH, {"markdown": text, "updated": now.isoformat()})
    return text


def _focus(session: Session, store: Store, now: datetime, tz: ZoneInfo) -> list[str]:
    lines = []
    entries = worklog.recent(session, store=store, now=now)
    if entries:
        at = entries[0].at.astimezone(tz)
        lines.append(f"Зараз: {entries[0].text} ({at.day} {MONTHS[at.month - 1]}, {at:%H:%M})")
    last = store.get(session.account_id, documents.RECALL_LAST)
    known = {c.case_id: c.name for c in cases.catalogue(session, store)}
    if last and last.get("case_id") in known:
        lines.append(f"Щойно говорили: справа «{known[last['case_id']]}»")
    return lines


def _places(session: Session, store: Store, tz: ZoneInfo) -> list[str]:
    known = cases.catalogue(session, store)
    files = documents.stored_documents(session, store)
    lines = []
    for case in known:
        lines.append(f"- {case.name} — {case.description or '(без опису)'}")
        lines += [_file(m, tz) for m in files if m.case_id == case.case_id]
    loose = [m for m in files if m.case_id not in {c.case_id for c in known}]
    if loose:
        lines.append(f"- {documents.NO_CASE}")
        lines += [_file(m, tz) for m in loose]
    return lines or [NOTHING]


def _file(material: cases.Material, tz: ZoneInfo) -> str:
    kind = cases.KINDS_UK.get(material.kind, material.kind)
    day = material.created.astimezone(tz)
    return f"  · {material.summary or kind} — {kind}, {day.day} {MONTHS[day.month - 1]}"
