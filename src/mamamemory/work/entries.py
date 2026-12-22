"""Записи «працюю над»: `work/{entry_id}` рівно з полями `text` і `at`; до 100 найновіших.

Джерело: docs/architecture.md — 2.9 «Працюю над», 3.1 (`work/{entry_id}`, «Терпимість до старих документів»,
«Ідентифікатори»), 3.4 (нових полів у `work` не додавати), «Спільні домовленості» («Інструмент для моделі»: id того,
що пишеться одразу, — з id ходу й номера виклику; «Час»); docs/essence.md — E-62, E-63, урок 28; основа — `add`,
`recent`, `RECENT_LIMIT` у `src/mamamemory/cases/worklog.py` гілки `backup/before-rewrite-2026-12-17`.

Не робить: прив'язки до папок (урок 28), видалення, нічого в Google.
"""

import hashlib
from datetime import UTC, datetime

from mamamemory.store.account import WORK, Account, WorkEntry, read_work

RECENT_LIMIT = 100
"""До 100 найновіших записів (поріг, затверджений власником 2026-11-12; essence E-63)."""


def entry_id(turn: str, call: int) -> str:
    """32 hex sha256 від id ходу й номера виклику інструмента: повтор ходу перезаписує той самий документ (3.1)."""
    return hashlib.sha256(f"{turn}:{call}".encode()).hexdigest()[:32]


def add(account: Account, text: str, entry_id: str, now: datetime) -> WorkEntry:
    """Пише `work/{entry_id}` рівно `{text, at}`; `at` — ISO 8601 UTC."""
    said = text.strip()
    at = now.astimezone(UTC)
    account.set(f"{WORK}/{entry_id}", {"text": said, "at": at.isoformat()})
    return WorkEntry(entry_id=entry_id, text=said, at=at)


def recent(account: Account) -> list[WorkEntry]:
    """До `RECENT_LIMIT` найновіших записів, найновіші спершу; запис без чинного `at` пропускається."""
    entries = [entry for doc_id, data in account.list(WORK) if (entry := read_work(doc_id, data)) is not None]
    return sorted(entries, key=lambda entry: entry.at, reverse=True)[:RECENT_LIMIT]
