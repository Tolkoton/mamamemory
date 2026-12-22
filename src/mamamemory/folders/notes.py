"""Нотатка в наявну папку, перекладання матеріалу й опис папки.

Джерело: docs/architecture.md — 2.8 «Папки й документи» (нотатку в наявну папку кладе без питання; після
«переклади» — описи обох папок двома паралельними викликами `gemini-3.5-flash-lite` у межах ходу; не встигли —
папка `stale`, опис дописується при наступному читанні), 3.1 (`cases`, `materials`, «Ідентифікатори»: нотатка —
`n-` + 32 hex від id ходу й номера виклику), 3.4 (лише поля й значення старої форми), 4.6 п. 1, 3, «Спільні
домовленості» («Інструмент для моделі», «Хто що каже мамі»); docs/essence.md — E-47, E-53, E-55, урок 27;
«сам кладе в відповідну папочку» [власник, 2026-10-23]; основа — `_describe_prompt`, `describe`, `_rebuild`,
`_move_into`, `_first_words` у `src/mamamemory/cases/__init__.py` гілки `backup/before-rewrite-2026-12-17`
(«справа» → «папка»). Картка 18.

Відповідь кожної дії — `{"error": …}` для моделі або `{"shown": текст для людини, "descriptions": {назва папки:
«оновлено» чи «stale»}}`; тексти — з `base/texts.py`.

Нова назва папки (картка 18а): docs/architecture.md — 3.2 (абзац «Питання про папку для внесеного»: питання живе
в самому матеріалі — `state=pending`, `pending_case`, `asked`), 4.5 п. 5–6, абзац під таблицею slice 3 (інструмент
повертає опис питання, Згоди не імпортує); docs/essence.md — E-50, E-51, E-53; основа — `_move_out`,
`decline_case`, `leave_without_case` у `src/mamamemory/cases/__init__.py` гілки `backup/before-rewrite-2026-12-17`.
Нотатка з назвою, якої немає, і перекладання в таку назву — матеріал `pending` з `asked=create` і відповідь
`{"question": {"material": id}}`: питання будує Розмова через `gate/questions.py`.

Не робить: нової папки (її створює лише Згода, `folders/create.py`), видалення, нових полів у `cases` і
`materials`.
"""

import dataclasses
import hashlib
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any

from mamamemory.base import texts
from mamamemory.base.errors import ModelFailed
from mamamemory.folders import named
from mamamemory.models import gemini
from mamamemory.store.account import (
    CASES,
    MATERIALS,
    Account,
    Case,
    Material,
    read_case,
    read_material,
    write_case,
    write_material,
)

PENDING = "pending"
UNPLACED = "unplaced"
CREATE = "create"
WHICH = "which"
WITHOUT_FOLDER = ("new", UNPLACED, PENDING)
"""Стани матеріалу без папки (3.1)."""

UPDATED = "оновлено"
STALE = "stale"
NO_FOLDER = "немає такої папки"
NO_MATERIAL = "немає такого матеріалу"


def note_id(turn: str, call: int) -> str:
    """`n-` + 32 hex sha256 від id ходу й номера виклику: повтор ходу перезаписує той самий документ (3.1)."""
    return "n-" + hashlib.sha256(f"{turn}:{call}".encode()).hexdigest()[:32]


def folder_names(account: Account) -> list[str]:
    """Назви всіх папок — для `{"error", "folders"}` моделі."""
    return [read_case(case_id, data).name for case_id, data in account.list(CASES)]


def no_folder(account: Account) -> dict[str, Any]:
    return {"error": NO_FOLDER, "folders": folder_names(account)}


def held(account: Account, case_id: str) -> list[Material]:
    """Усі матеріали папки за `case_id` (старий `texts`), найстаріші спершу."""
    found = [read_material(material_id, data) for material_id, data in account.list(MATERIALS)]
    return sorted((m for m in found if m.case_id == case_id), key=lambda m: m.created)


def add_note(
    account: Account, text: str, folder: str, turn: str, call: int, *, now: datetime, deadline: datetime
) -> dict[str, Any]:
    """Нотатка `text` у наявну папку `folder` (без різниці регістру): `materials/n-…` з `kind=note`,
    `state=placed`, тоді опис папки до `deadline`; та сама нотатка вже є (без різниці пробілів і регістру) —
    нічого не пише. Папки з такою назвою немає — нотатка без папки: `state=pending`, `pending_case` = назва,
    `asked=create`, і `{"question": {"material": id}}`."""
    said = text.strip()
    if not said:
        return {"error": "немає тексту нотатки"}
    case = named(account, folder)
    if case is None:
        waiting = Material(
            material_id=note_id(turn, call),
            kind="note",
            text=said,
            state=PENDING,
            case_id=None,
            pending_case=folder.strip(),
            gs_uri=None,
            mime=None,
            created=now,
            in_description=False,
            asked=CREATE,
            summary=None,
        )
        write_material(account, waiting)
        return {"question": {"material": waiting.material_id}}
    wanted = _same(said)
    if any(m.kind == "note" and _same(m.text) == wanted for m in held(account, case.case_id)):
        return {"shown": texts.NOTE_THERE.text.format(name=case.name), "descriptions": {}}
    note = Material(
        material_id=note_id(turn, call),
        kind="note",
        text=said,
        state="placed",
        case_id=case.case_id,
        pending_case=None,
        gs_uri=None,
        mime=None,
        created=now,
        in_description=False,
        asked=None,
        summary=None,
    )
    write_material(account, note)
    status = refresh(account, case, [note], deadline)
    return {"shown": texts.NOTE_SAVED.text.format(name=case.name), "descriptions": {case.name: status}}


def move(account: Account, material: str, folder: str, *, deadline: datetime) -> dict[str, Any]:
    """Перекласти матеріал з id `material` у наявну папку `folder`: матеріал дістає `case_id` адресата й
    `in_description=false`, джерело — `stale`; тоді описи адресата (з цим матеріалом) і джерела (наново з решти)
    двома паралельними викликами до `deadline` (старий `_move_into`). Матеріал без папки (`new`, `unplaced`,
    `pending`) — `placed` у адресаті й «Поклав у «…».». Папки з такою назвою немає — матеріал виходить зі своєї
    папки й чекає «так» (`_move_out`): `{"question": {"material": id}}`."""
    data = account.get(f"{MATERIALS}/{material}") if material and "/" not in material else None
    if data is None:
        return {"error": NO_MATERIAL}
    found = read_material(material, data)
    folder = folder.strip()
    if not folder:
        return {"error": "немає назви папки"}
    target = named(account, folder)
    if target is None:
        return _move_out(account, found, folder, deadline)
    if found.state in WITHOUT_FOLDER:
        placed = dataclasses.replace(
            found, state="placed", case_id=target.case_id, pending_case=None, asked=None, in_description=False
        )
        write_material(account, placed)
        status = refresh(account, target, [placed], deadline)
        return {"shown": texts.PLACED.text.format(name=target.name), "descriptions": {target.name: status}}
    if found.case_id == target.case_id:
        return {"shown": texts.ALREADY_THERE.text.format(name=target.name), "descriptions": {}}
    source = _case(account, found.case_id)
    if source is not None:
        source = dataclasses.replace(source, stale=True)
        write_case(account, source)
    moved = dataclasses.replace(
        found, state="placed", case_id=target.case_id, pending_case=None, asked=None, in_description=False
    )
    write_material(account, moved)
    with ThreadPoolExecutor(max_workers=2) as pool:
        into = pool.submit(refresh, account, target, [moved], deadline)
        out = pool.submit(rebuild, account, source, deadline) if source is not None else None
        descriptions = {target.name: into.result()}
        if source is not None and out is not None:
            descriptions[source.name] = out.result()
    shown = texts.MOVED.text.format(what=_first_words(found.text), name=target.name)
    return {"shown": shown, "descriptions": descriptions}


def _move_out(account: Account, found: Material, name: str, deadline: datetime) -> dict[str, Any]:
    """Матеріал виходить з папки й чекає «так» на нову назву: `pending`, без `case_id`, `pending_case` = назва,
    `asked=create`; джерело — `stale` і опис наново з решти (старий `_move_out`)."""
    source = _case(account, found.case_id)
    if source is not None:
        source = dataclasses.replace(source, stale=True)
        write_case(account, source)
    waiting = dataclasses.replace(
        found, state=PENDING, case_id=None, pending_case=name, asked=CREATE, in_description=False
    )
    write_material(account, waiting)
    if source is not None:
        rebuild(account, source, deadline)
    return {"question": {"material": found.material_id}}


def unplace(account: Account, material: str) -> bool:
    """«Ні» кнопкою чи «Не треба»: матеріал `pending` у транзакції стає `unplaced` без `pending_case` і `asked`
    (старий `leave_without_case`) — нічого не видалено. False — матеріал уже не `pending`."""
    return _from_pending(account, material, {"state": UNPLACED, "pending_case": None, "asked": None})


def ask_which(account: Account, material: str) -> bool:
    """Сказане «ні» під «Створити папку «…»?»: матеріал `pending` у транзакції дістає `asked=which` (старий
    `decline_case`). False — матеріал уже не `pending`."""
    return _from_pending(account, material, {"asked": WHICH})


def _from_pending(account: Account, material: str, change: dict[str, Any]) -> bool:
    if not material or "/" in material:
        return False
    moved: list[bool] = []

    def decide(current: dict[str, Any] | None) -> dict[str, Any] | None:
        moved.clear()
        if current is None or current.get("state") != PENDING:
            return None
        moved.append(True)
        return {**current, **change}

    account.change(f"{MATERIALS}/{material}", decide)
    return bool(moved)


def refresh(account: Account, case: Case, added: list[Material], deadline: datetime) -> str:
    """Опис папки після нових матеріалів `added`: папка вже `stale` — наново з усіх (`rebuild`), інакше — старий
    опис і нові матеріали. «оновлено» чи «stale»."""
    if case.stale:
        return rebuild(account, case, deadline)
    return describe(account, case, added, deadline, fresh=False)


def rebuild(account: Account, case: Case, deadline: datetime) -> str:
    """Опис папки наново з усіх її матеріалів, без старого опису; порожня — опис "" без моделі (старий
    `_rebuild`). «оновлено» чи «stale»."""
    left = held(account, case.case_id)
    if not left:
        write_case(account, dataclasses.replace(case, description="", stale=False))
        return UPDATED
    return describe(account, case, left, deadline, fresh=True)


def describe(account: Account, case: Case, materials: list[Material], deadline: datetime, *, fresh: bool) -> str:
    """Перед викликом моделі папка `stale`; вийшло до `deadline` — `description`, `stale=false`, матеріалам
    `in_description=true` і «оновлено»; не вийшло — папка лишається `stale` і «stale» (урок 27)."""
    marked = dataclasses.replace(case, stale=True)
    write_case(account, marked)
    if datetime.now(UTC) >= deadline:
        return STALE
    old = dataclasses.replace(case, description="") if fresh else case
    try:
        description = gemini.write_text(_describe_prompt(old, materials), deadline)
    except ModelFailed:
        return STALE
    if not description:
        return STALE
    write_case(account, dataclasses.replace(case, description=description, stale=False))
    for material in materials:
        write_material(account, dataclasses.replace(material, in_description=True))
    return UPDATED


def _case(account: Account, case_id: str | None) -> Case | None:
    if not case_id or "/" in case_id:
        return None
    data = account.get(f"{CASES}/{case_id}")
    return read_case(case_id, data) if data is not None else None


def _same(text: str) -> str:
    """Текст для порівняння нотаток: без різниці пробілів і регістру."""
    return " ".join(text.split()).casefold()


def _first_words(text: str) -> str:
    """Перші 40 знаків з «…» (старий `_first_words`)."""
    return text if len(text) <= 40 else text[:40].rstrip() + "…"


def _describe_prompt(case: Case, materials: list[Material]) -> str:
    """Підказка опису папки — старий `_describe_prompt`, «справа» → «папка»; останнє речення просить простий
    текст замість поля `description` схеми (`write_text` повертає текст, картка 18)."""
    added = "\n".join(f"- {m.text}" for m in materials)
    return (
        f"Папка «{case.name}». Її теперішній опис: {case.description or '(порожньо)'}\n"
        f"Нові матеріали:\n{added}\n"
        "Напиши новий короткий опис папки простим текстом: хто це чи що це, і головні відомості з усіх матеріалів, "
        "щоб за ним можна було впізнати папку серед схожих."
    )
