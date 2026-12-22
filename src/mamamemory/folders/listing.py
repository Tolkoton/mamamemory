"""Перелік папок і файлів, папка цілою для розповіді й рядки «Що де лежить» для інструкції.

Джерело: docs/architecture.md — 2.8 «Папки й документи» (перелічує папки й файли; віддає моделі папку цілою),
2.7 (інструменти `folder_list`, `folder_read`; «Що де лежить» — папки з описами), 4.7 крок 1, 3.1 (`cases`,
`materials`), «Спільні домовленості» («Час»: моделі — місцевий час `YYYY-MM-DDTHH:MM` через `clock`);
docs/essence.md — E-48, E-55, E-61, E-64, урок 27; «взяти всю історію… час не треба обмежувати» [власник,
2026-11-12]; «той файл і є memory MD» [власник, 2026-11-17]; основа — `case_list` і `case_read` у
`src/mamamemory/lead.py`, `_places` і `_file` у `src/mamamemory/memory.py` гілки `backup/before-rewrite-2026-12-17`.
Картка 18.

Картка «Папки й файли», документ, рядки вибору з кількох і байти файла (картка 20): docs/architecture.md — 2.8
(«складає картку «Папки й файли», де кожен рядок — кнопка»; «показує документ»), 2.7 (`documents_list`,
`document_show`, `offer_choice`), 2.11 (`GET /api/files/{id}`, `GET /api/card`), 3.1 (`materials`, бакет), 4.7
кроки 2–3 і «Запис» (опис старого файла без опису дописується при пошуку), «Спільні домовленості» («Хід і
відповідь»: рядок `{id, text, actions}`, «показати» в рядку файла), 9.3 Є-31 (усі рядки, без стелі);
docs/essence.md — E-57, E-58, E-59, E-60; docs/journeys/J-3-pokazaty-dokument.md S3, S5, S11, крок 2f; основа —
`catalogue`, `_catalogue_text`, `ensure_summaries`, `_found_reply`, `_label`, `_day`, `_one`, `_numbered`,
`stored_file` у `src/mamamemory/cases/documents.py` гілки `backup/before-rewrite-2026-12-17`.

Нічого не пише, крім опису `stale`-папки, яку читають (`notes.rebuild`), і короткого опису файла без нього
(`ensure_summaries`, лише поле `summary`).
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from mamamemory.base import clock, texts
from mamamemory.base.errors import ModelFailed
from mamamemory.folders import named, notes
from mamamemory.models import gemini
from mamamemory.store import files
from mamamemory.store.account import CASES, MATERIALS, Account, Case, Material, read_case, read_material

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


FILES = "files"
"""Id картки «Папки й файли»."""
DOCUMENT_ROW = "d:"
"""Префікс id рядка файла в картці й у виборі: `d:{id матеріалу}`; натиск `show` показує документ без моделі."""
DOCUMENT = "doc:"
"""Префікс id елемента документа: `doc:{id матеріалу}`."""
FOLDER_ROW = "c:"
"""Префікс id рядка-заголовка папки (без дій) і рядка «лише записи»."""
LOOSE_ROW = FOLDER_ROW + "none"
SHOW: dict[str, Any] = {"id": "show", "label": texts.SHOW.text}
"""Дія рядка файла: «показати», без дієслова (натиск відповідає одразу, без моделі)."""


def files_card(account: Account, zone: str, deadline: datetime) -> dict[str, Any]:
    """Картка «Папки й файли» (J-3 S11, старий `catalogue`): на кожну папку рядок-заголовок без дій і під ним рядок
    `d:{id}` «опис · дата» на кожен файл (матеріал з `gs_uri`); папка без файлів — «лише записи»; файли без папки —
    під «Без папки»; нотаток немає. Файлу без опису спершу опис (`ensure_summaries`, до `deadline`). Ні папок, ні
    файлів — елемент `text` «Поки немає жодного файла…»."""
    cases = _cases(account)
    stored = [m for m in _all(account) if m.gs_uri]
    if not cases and not stored:
        text = texts.NO_FILES.text
        return {"id": FILES, "kind": "text", "state": "live", "text": text, "actions": [], "speech": text}
    stored = ensure_summaries(account, stored, deadline)
    known = {case.case_id for case in cases}
    groups: list[tuple[str, str, list[dict[str, Any]]]] = []
    for case in cases:
        own = [_file_row(m, zone) for m in stored if m.case_id == case.case_id]
        notes_only = {"id": f"{FOLDER_ROW}{case.case_id}:notes", "text": texts.NOTES_ONLY.text, "actions": []}
        groups.append((f"{FOLDER_ROW}{case.case_id}", case.name, own or [notes_only]))
    loose = [_file_row(m, zone) for m in stored if m.case_id not in known]
    if loose:
        groups.append((LOOSE_ROW, texts.NO_FOLDER.text, loose))
    rows: list[dict[str, Any]] = []
    spoken = [texts.FILES_TITLE.text + "."]
    for heading_id, heading, lines in groups:
        rows.append({"id": heading_id, "text": heading, "actions": []})
        rows.extend(lines)
        spoken.append(f"{heading}: " + "; ".join(str(line["text"]) for line in lines) + ".")
    return {
        "id": FILES,
        "kind": "card",
        "state": "live",
        "text": texts.FILES_TITLE.text,
        "rows": rows,
        "actions": [],
        "speech": "\n".join(spoken),
    }


def document(account: Account, material_id: str, zone: str) -> dict[str, Any] | None:
    """Елемент документа (J-3 S3, старий `_one`): `doc:{id}`, текст і `speech` «папка (чи «Без папки») · дата»,
    `file` — адреса `GET /api/files/{id}`, `mime`. Нотатка, чужий чи неіснуючий id — None."""
    found = stored_file(account, material_id)
    if found is None:
        return None
    title = f"{_folder_name(account, found) or texts.NO_FOLDER.text} · {_day(found, zone)}"
    return {
        "id": DOCUMENT + found.material_id,
        "kind": "document",
        "state": "live",
        "text": title,
        "actions": [],
        "speech": title,
        "file": f"/api/files/{found.material_id}",
        "mime": found.mime or "",
    }


def choice_rows(account: Account, material_ids: Sequence[str], zone: str) -> list[dict[str, Any]]:
    """Рядки вибору документа (J-3 S5, старий `_found_reply`): `d:{id}` «папка (чи «без папки») · опис · дата» з дією
    «показати», лише для файлів цього акаунта, без повторів id; однакові написи — « (1)», « (2)»… (старий
    `_numbered`)."""
    found: list[Material] = []
    for material_id in material_ids:
        material = stored_file(account, material_id)
        if material is not None and all(m.material_id != material.material_id for m in found):
            found.append(material)
    names = {case.case_id: case.name for case in _cases(account)}
    labels = _numbered([f"{names.get(m.case_id or '', texts.NO_FOLDER_WORD.text)} · {_label(m, zone)}" for m in found])
    return [
        {"id": DOCUMENT_ROW + m.material_id, "text": label, "actions": [dict(SHOW)]}
        for m, label in zip(found, labels, strict=True)
    ]


def file_of(account: Account, material_id: str) -> tuple[bytes, str] | None:
    """Байти й `Content-Type` файла лише для матеріалу цього акаунта з оригіналом; нотатка, чужий чи неіснуючий id —
    None, однаково для всіх (E-60)."""
    found = stored_file(account, material_id)
    if found is None:
        return None
    try:
        return files.open_own(account.sub, found.material_id)
    except FileNotFoundError:
        return None


def stored_file(account: Account, material_id: str) -> Material | None:
    """Матеріал акаунта з оригіналом (`gs_uri`), інакше None (старий `stored_file`); id не сегмент шляху — None."""
    try:
        data = account.get(f"{MATERIALS}/{material_id}")
    except ValueError:
        return None
    if data is None:
        return None
    found = read_material(material_id, data)
    return found if found.gs_uri else None


def ensure_summaries(account: Account, materials: list[Material], deadline: datetime) -> list[Material]:
    """Короткий опис файлам без нього (`gemini.summarize` за прочитаним текстом), поки не минув `deadline`; кожен
    опис зберігається одразу — лише поле `summary`, і лише коли його досі немає (старий `ensure_summaries`).
    Не встиг, збій моделі чи тексту ще немає — опису немає, у рядку «фото» / «файл»."""
    done = []
    for material in materials:
        if material.summary is None and material.text and datetime.now(UTC) < deadline:
            word = texts.KIND["photo"].text if material.kind == "photo" else texts.KIND["file"].text
            try:
                summary = gemini.summarize(material.text, word, material.mime or "", deadline)
            except ModelFailed:
                summary = ""
            if summary:
                written = account.change(f"{MATERIALS}/{material.material_id}", _with_summary(summary))
                if written is not None:
                    material = read_material(material.material_id, written)
        done.append(material)
    return done


def _with_summary(summary: str) -> Any:
    def decide(current: dict[str, Any] | None) -> dict[str, Any] | None:
        if current is None or current.get("summary") is not None:
            return None
        return {**current, "summary": summary}

    return decide


def _file_row(material: Material, zone: str) -> dict[str, Any]:
    return {"id": DOCUMENT_ROW + material.material_id, "text": _label(material, zone), "actions": [dict(SHOW)]}


def _label(material: Material, zone: str) -> str:
    """«опис · дата»; без опису — «фото · дата» / «файл · дата» (старий `_label`)."""
    kind = texts.KIND.get(material.kind)
    return f"{material.summary or (kind.text if kind else material.kind)} · {_day(material, zone)}"


def _day(material: Material, zone: str) -> str:
    """«13 листопада» — частина після коми `clock.day_words` (старий `_day`)."""
    return clock.day_words(material.created, zone).split(", ", 1)[-1]


def _folder_name(account: Account, material: Material) -> str | None:
    if not material.case_id:
        return None
    try:
        data = account.get(f"{CASES}/{material.case_id}")
    except ValueError:
        return None
    return read_case(material.case_id, data).name if data is not None else None


def _numbered(raw: list[str]) -> list[str]:
    """Однакові написи — « (1)», « (2)»… між собою за порядком (старий `_numbered`)."""
    seen: dict[str, int] = {}
    labels = []
    for label in raw:
        if raw.count(label) == 1:
            labels.append(label)
            continue
        seen[label] = seen.get(label, 0) + 1
        labels.append(f"{label} ({seen[label]})")
    return labels


def _cases(account: Account) -> list[Case]:
    return sorted((read_case(case_id, data) for case_id, data in account.list(CASES)), key=lambda case: case.created)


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
