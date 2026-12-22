"""Перелік папок і файлів, папка цілою для розповіді й рядки «Що де лежить» для інструкції.

Джерело: docs/architecture.md — 2.8 «Папки й документи» (перелічує папки й файли; віддає моделі папку цілою),
2.7 (інструменти `folder_list`, `folder_read`; «Що де лежить» — папки з описами), 4.7 крок 1, 3.1 (`cases`,
`materials`), «Спільні домовленості» («Час»: моделі — місцевий час `YYYY-MM-DDTHH:MM` через `clock`);
docs/essence.md — E-48, E-55, E-61, E-64, урок 27; «взяти всю історію… час не треба обмежувати» [власник,
2026-11-12]; «той файл і є memory MD» [власник, 2026-11-17]; основа — `case_list` і `case_read` у
`src/mamamemory/lead.py`, `_places` і `_file` у `src/mamamemory/memory.py` гілки `backup/before-rewrite-2026-12-17`.
Картка 18.

Нічого не пише, крім опису `stale`-папки, яку читають (`notes.rebuild`).
"""

from datetime import datetime
from typing import Any

from mamamemory.base import clock
from mamamemory.folders import named, notes
from mamamemory.store.account import CASES, MATERIALS, Account, Material, read_case, read_material

KINDS = {"note": "нотатка", "photo": "фото", "file": "файл"}
"""Вид матеріалу словом (старий `KINDS_UK`)."""
NO_DESCRIPTION = "(без опису)"


def overview(account: Account, zone: str) -> dict[str, Any]:
    """Папки з описами, кількістю нотаток і файлами (id, `summary` чи вид, дата); файли без папки — окремо."""
    cases = sorted((read_case(case_id, data) for case_id, data in account.list(CASES)), key=lambda case: case.created)
    materials = _all(account)
    known = {case.case_id for case in cases}
    folders = [
        {
            "name": case.name,
            "description": case.description,
            "notes": sum(1 for m in materials if m.case_id == case.case_id and m.kind == "note"),
            "files": [_file(m, zone) for m in materials if m.case_id == case.case_id and m.kind != "note"],
        }
        for case in cases
    ]
    loose = [_file(m, zone) for m in materials if m.kind != "note" and m.case_id not in known]
    return {"folders": folders, "files_without_folder": loose}


def content(account: Account, folder: str, zone: str, deadline: datetime) -> dict[str, Any]:
    """Папка цілою, без межі часу: опис і всі матеріали з id і датою, текст нотаток, `summary` і текст файлів.
    Папка `stale` — спершу опис наново з усіх матеріалів (`notes.rebuild`, до `deadline`)."""
    case = named(account, folder)
    if case is None:
        return notes.no_folder(account)
    if case.stale:
        notes.rebuild(account, case, deadline)
        case = named(account, folder) or case
    found = []
    for m in notes.held(account, case.case_id):
        entry: dict[str, Any] = {"id": m.material_id, "kind": KINDS.get(m.kind, m.kind), "date": _date(m, zone)}
        if m.kind != "note":
            entry["summary"] = m.summary or KINDS.get(m.kind, m.kind)
        entry["text"] = m.text
        found.append(entry)
    return {"folder": case.name, "description": case.description, "materials": found}


def where_things_are(account: Account) -> str:
    """Рядки «- назва — опис» усіх папок (старий `_places`, без файлів); папок немає — порожньо."""
    cases = sorted((read_case(case_id, data) for case_id, data in account.list(CASES)), key=lambda case: case.created)
    return "\n".join(f"- {case.name} — {case.description or NO_DESCRIPTION}" for case in cases)


def _all(account: Account) -> list[Material]:
    found = [read_material(material_id, data) for material_id, data in account.list(MATERIALS)]
    return sorted(found, key=lambda m: m.created)


def _file(material: Material, zone: str) -> dict[str, Any]:
    kind = KINDS.get(material.kind, material.kind)
    return {
        "id": material.material_id,
        "summary": material.summary or kind,
        "kind": kind,
        "date": _date(material, zone),
    }


def _date(material: Material, zone: str) -> str:
    """Дата й час матеріалу в поясі людини, `YYYY-MM-DDTHH:MM` (`clock.to_local`)."""
    return clock.to_local(material.created.isoformat(), zone)
