"""Нова папка — лише після «так» на «Створити папку «…»?»: для папки, яку просили словами, і для внесеного.

Джерело: docs/architecture.md — 2.6 «Згода» («створює папку після «так»»), 2.8 («нову папку створює лише Згода
(`folders/create.py`)»), 3.1 (`cases/{case_id}`; «Ідентифікатори»: `c-` + 32 hex — hash від id питання, щоб
повторне «так» не створило другу; папка для внесеного — `c-` + id матеріалу), 3.2 (абзац «Питання про папку для
внесеного»), 3.4 (рівно поля старої форми), 4.5 «Де тримається згода», п. 5; docs/essence.md — E-47, E-50;
«система питає, а потім створює сама» [власник, 2026-10-23]; основа — `_case_for`, `_save_case` і `confirm_case` у
`src/mamamemory/cases/__init__.py` гілки `backup/before-rewrite-2026-12-17`.

У продукті цей модуль імпортує лише `gate/apply.py` (контракт у `.importlinter`).
"""

import hashlib
from datetime import datetime
from typing import Any

from mamamemory.folders import named
from mamamemory.store.account import (
    CASES,
    MATERIALS,
    Account,
    Case,
    read_case,
    read_material,
    write_case,
)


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


def place(account: Account, material_id: str, now: datetime) -> tuple[Case | None, bool]:
    """«Так» на «Створити папку «…»?» матеріалу `material_id` (старий `confirm_case`): лише виклик, що в
    транзакції перевів матеріал з `pending` (`asked=create`) у `placed`, бере наявну папку з назвою `pending_case`
    (без різниці регістру) чи створює нову `c-{id матеріалу}` (`name`, `description` "", `created` = `now`,
    `stale` = false). Повертає (папку, чи цей виклик поклав); матеріал уже `placed` — його папку і False без
    запису; інакше — (None, False)."""
    path = f"{MATERIALS}/{material_id}"
    data = account.get(path) if material_id and "/" not in material_id else None
    if data is None:
        return None, False
    found = read_material(material_id, data)
    title = (found.pending_case or "").strip()
    if found.state != "pending" or found.asked != "create" or not title:
        return _placed_in(account, found.state, found.case_id), False
    existing = named(account, title)
    case_id = existing.case_id if existing is not None else f"c-{material_id}"
    took: list[bool] = []

    def take(current: dict[str, Any] | None) -> dict[str, Any] | None:
        took.clear()
        if current is None:
            return None
        now_found = read_material(material_id, current)
        if now_found.state != "pending" or now_found.asked != "create":
            return None
        took.append(True)
        return {
            **current,
            "state": "placed",
            "case_id": case_id,
            "pending_case": None,
            "asked": None,
            "in_description": False,
        }

    written = account.change(path, take)
    if not took or written is None:
        current = account.get(path)
        if current is None:
            return None, False
        again = read_material(material_id, current)
        return _placed_in(account, again.state, again.case_id), False
    if existing is not None:
        return existing, True
    case = Case(case_id=case_id, name=title, description="", created=now, stale=False)
    write_case(account, case)
    return case, True


def _placed_in(account: Account, state: str, case_id: str | None) -> Case | None:
    """Папка покладеного матеріалу; не `placed` чи папки немає — None."""
    if state != "placed" or not case_id or "/" in case_id:
        return None
    data = account.get(f"{CASES}/{case_id}")
    return read_case(case_id, data) if data is not None else None
