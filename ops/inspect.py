"""`mm inspect`: лише **форми** даних у базі — скільки документів, які поля, яких бракує, які значення `kind`, `state`,
`asked`, якого типу `at` і `expire_at`, скільки документів прочитали нові читачі, скільки акаунтів мають токени Google.

Джерело: docs/architecture.md — 2.13 «Пульт» (`mm inspect`, «Продукція»), «Спільні домовленості» («Вивід `mm`»),
3.1 (таблиця й «Терпимість до старих документів»), 3.2, 3.3, 3.4 (правило сумісності), 3.5, 7.2, 9.2 П11,
розділ 8 рядок 03; «перегляд даних… не потрібно», доступ адміністратора «допустимий» [власник, 2026-10-23].

Лише читає: жодного запису й видалення. Не друкує змісту: текстів, назв, описів, id документів і акаунтів, адрес,
токенів — лише назви колекцій і полів, числа, типи й значення з відомих наборів; значення поза набором — лише
лічбою. Колекції поза переліком — лише назва й кількість (aggregation count), без читання документів.
"""

from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from google.cloud import firestore

from mamamemory.store.account import (
    CASES,
    MATERIALS,
    ROOT,
    WORK,
    account_ids,
    read_case,
    read_material,
    read_work,
)

SETTINGS = "settings"
PLANNING = "planning"
PRIVATE = "private"
TALKS = "talks"
TURNS = "turns"
TURNS_PATH = f"{TALKS}/*/{TURNS}"
QUESTIONS = "questions"
KNOWN = (CASES, MATERIALS, WORK, SETTINGS, PLANNING, PRIVATE, TALKS, QUESTIONS)
"""Колекції під акаунтом, документи яких читаються (3.1, 3.2); `talks/*/turns` — під кожною розмовою."""

REQUIRED = {CASES: ("name", "created"), MATERIALS: ("kind", "text", "state", "created")}
"""Обов'язкові поля з «Терпимості до старих документів» (3.1)."""

MATERIAL_SETS: dict[str, tuple[str, ...]] = {
    "kind": ("note", "photo", "file"),
    "state": ("new", "placed", "pending", "unplaced"),
    "asked": ("create", "which"),
}
"""Нинішній набір значень матеріалу — правило сумісності 3.4; поза ним — код виходу 1."""

NEW_SETS: dict[str, dict[str, tuple[str, ...]]] = {
    TURNS: {"kind": ("say", "press", "file", "open"), "state": ("running", "done", "failed")},
    QUESTIONS: {"state": ("shown", "writing", "done", "declined", "replaced", "expired")},
}
"""Значення нових колекцій (3.2): друкуються ті, що з набору; решта — лише лічбою."""

TIME_FIELDS = ("at", "expire_at")
NO_FIELD = "немає поля"
NULL = "null"


@dataclass
class Shape:
    """Форма однієї колекції по всіх акаунтах: лише числа, назви полів, типи й значення з наборів."""

    documents: int = 0
    fields: Counter[str] = field(default_factory=Counter)
    missing: Counter[str] = field(default_factory=Counter)
    incomplete: int = 0
    values: dict[str, Counter[str]] = field(default_factory=dict)
    outside: Counter[str] = field(default_factory=Counter)
    times: dict[str, Counter[str]] = field(default_factory=dict)
    read: int = 0
    skipped: int = 0
    failed: Counter[str] = field(default_factory=Counter)


Reader = Callable[[str, dict[str, Any]], object]
READERS: dict[str, tuple[str, Reader]] = {
    CASES: ("read_case", read_case),
    MATERIALS: ("read_material", read_material),
    WORK: ("read_work", read_work),
}


def inspect(client: firestore.Client) -> int:
    """Друкує форми даних бази `client`; код 1 — значення матеріалу поза нинішнім набором або помилка читача."""
    order = (CASES, MATERIALS, WORK, SETTINGS, PLANNING, PRIVATE, TALKS, TURNS_PATH, QUESTIONS)
    shapes: dict[str, Shape] = {name: Shape() for name in order}
    others: Counter[str] = Counter()
    subs = account_ids(client)
    with_tokens = 0
    for sub in subs:
        account = client.collection(ROOT).document(sub)
        google = account.collection(PRIVATE).document("google").get()
        if google.exists and (google.to_dict() or {}).get("refresh_token"):
            with_tokens += 1
        for collection in account.collections():
            name = collection.id
            if name not in KNOWN:
                others[name] += _count(collection)
                continue
            _take(name, shapes[name], collection.stream())
            if name == TALKS:
                for talk in collection.list_documents():
                    _take(TURNS, shapes[TURNS_PATH], talk.collection(TURNS).stream())

    print(f"акаунтів: {len(subs)}")
    print(f"з токенами Google (private/google з refresh_token): {with_tokens}")
    code = 0
    for name, shape in shapes.items():
        if not _show(name, shape):
            code = 1
    if others:
        print("інші колекції (лише кількість, документи не читались):")
        for name, number in sorted(others.items()):
            print(f"  {name}: {number}")
    else:
        print("інших колекцій немає")
    print("форми: усе в нинішньому наборі, читачі без помилок" if code == 0 else "форми: є розбіжність (вище)")
    return code


def _count(collection: firestore.CollectionReference) -> int:
    result = collection.count().get()
    return int(result[0][0].value)


def _take(name: str, shape: Shape, snapshots: Iterable[firestore.DocumentSnapshot]) -> None:
    sets: dict[str, tuple[str, ...]] = MATERIAL_SETS if name == MATERIALS else NEW_SETS.get(name, {})
    reader = READERS.get(name)
    for snapshot in snapshots:
        data = snapshot.to_dict() or {}
        shape.documents += 1
        shape.fields.update(data.keys())
        absent = [required for required in REQUIRED.get(name, ()) if data.get(required) is None]
        shape.missing.update(absent)
        shape.incomplete += bool(absent)
        for key, allowed in sets.items():
            value = _value(data, key)
            if value in allowed or value in (NO_FIELD, NULL):
                shape.values.setdefault(key, Counter())[value] += 1
            else:
                shape.outside[key] += 1
        for key in TIME_FIELDS:
            if key in data:
                shape.times.setdefault(key, Counter())[_type(data[key])] += 1
        if reader is not None:
            try:
                result = reader[1](snapshot.id, data)
            except Exception as error:  # noqa: BLE001 — будь-яка помилка читача лише лічиться, без тексту (у ньому id)
                shape.failed[type(error).__name__] += 1
            else:
                if result is None:
                    shape.skipped += 1
                else:
                    shape.read += 1


def _value(data: dict[str, Any], key: str) -> str:
    """Значення поля для лічби: рядок як є (друкується лише з набору), відсутнє — «немає поля», None — «null»;
    не рядок — позначка типу, яка в жоден набір не потрапляє."""
    if key not in data:
        return NO_FIELD
    value = data[key]
    if value is None:
        return NULL
    return value if isinstance(value, str) else f"<{type(value).__name__}>"


def _type(value: Any) -> str:
    if isinstance(value, bool):
        return "так/ні"
    if isinstance(value, str):
        return "рядок"
    if isinstance(value, int):
        return "ціле"
    if isinstance(value, datetime):
        return "Timestamp"
    if value is None:
        return NULL
    return type(value).__name__


def _show(name: str, shape: Shape) -> bool:
    """Друкує форму колекції; False — значення матеріалу поза нинішнім набором або помилка читача."""
    print(f"{name}: документів {shape.documents}")
    if shape.documents == 0:
        if name in READERS:
            print(f"  прочитано {READERS[name][0]}: 0 з 0")
        return True
    print("  поля: " + ", ".join(f"{key} {number}" for key, number in sorted(shape.fields.items())))
    if name in REQUIRED:
        missing = ", ".join(f"без {key} {shape.missing[key]}" for key in REQUIRED[name])
        print(f"  без обов'язкових полів: {shape.incomplete} ({missing})")
    for key, counts in shape.values.items():
        print(f"  {key}: " + ", ".join(f"{value} {number}" for value, number in sorted(counts.items())))
    ok = True
    for key, number in shape.outside.items():
        print(f"  {key} поза нинішнім набором: {number}")
        if name == MATERIALS:
            ok = False
    for key, counts in shape.times.items():
        print(f"  тип {key}: " + ", ".join(f"{kind} {number}" for kind, number in sorted(counts.items())))
    if name in READERS:
        label = READERS[name][0]
        print(f"  прочитано {label}: {shape.read} з {shape.documents}")
        if shape.skipped:
            print(f"  пропущено {label} (запис без чинного at — так і задумано): {shape.skipped}")
        for error, number in sorted(shape.failed.items()):
            print(f"  помилка {label} {error}: {number}")
            ok = False
    return ok
