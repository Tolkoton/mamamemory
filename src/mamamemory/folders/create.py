"""Нова папка, яку просили словами, — лише після «так» на «Створити папку «…»?».

Джерело: docs/architecture.md — 2.6 «Згода» («створює папку після «так»»), 2.8 («нову папку створює лише Згода
(`folders/create.py`)»), 3.1 (`cases/{case_id}`; «Ідентифікатори»: `c-` + 32 hex — hash від id питання, щоб
повторне «так» не створило другу), 3.4 (рівно поля старої форми), 4.5 «Де тримається згода»; docs/essence.md —
E-47, E-50; «система питає, а потім створює сама» [власник, 2026-10-23]; основа — `_case_for` і `_save_case` у
`src/mamamemory/cases/__init__.py` гілки `backup/before-rewrite-2026-12-17`.

У продукті цей модуль імпортує лише `gate/apply.py` (контракт у `.importlinter`).
"""

import hashlib
from datetime import datetime

from mamamemory.folders import named
from mamamemory.store.account import Account, Case, write_case


def create(account: Account, name: str, question_id: str, now: datetime) -> str:
    """Id папки з назвою `name`: наявної (без різниці регістру) або нової `c-` + 32 hex sha256 від id питання,
    записаної `write_case` з порожнім описом, `created` = `now`, `stale` = false."""
    title = name.strip()
    if not title:
        raise ValueError("папка без назви")
    found = named(account, title)
    if found is not None:
        return found.case_id
    case_id = "c-" + hashlib.sha256(question_id.encode()).hexdigest()[:32]
    write_case(account, Case(case_id=case_id, name=title, description="", created=now, stale=False))
    return case_id
