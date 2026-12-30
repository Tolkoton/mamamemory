"""`mm inspect`: лише **форми** даних у базі — скільки документів, які поля, яких бракує, які значення `kind`, `state`,
`asked`, якого типу `at` і `expire_at`, скільки документів прочитали нові читачі, скільки акаунтів мають токени Google.

Джерело: docs/architecture.md — 2.13 «Пульт» (`mm inspect`, «Продукція»), «Спільні домовленості» («Вивід `mm`»),
3.1 (таблиця й «Терпимість до старих документів»), 3.2, 3.3, 3.4 (правило сумісності), 3.5, 7.2, 9.2 П11,
розділ 8 рядок 03; «перегляд даних… не потрібно», доступ адміністратора «допустимий» [власник, 2026-10-23].

Лише читає: жодного запису й видалення. Не друкує змісту: текстів, назв, описів, id документів і акаунтів, адрес,
токенів — лише назви колекцій і полів, числа, типи й значення з відомих наборів; значення поза набором — лише
лічбою. Колекції поза переліком — лише назва й кількість (aggregation count), без читання документів.

`mm inspect --turns` (`turns`) — числа ходів: види, секунди p50 і p90, стани, збої за видом, виклики й токени
моделі, рядок на день, прострочені `expire_at`. Джерело: docs/architecture.md — «Спільні домовленості» («Журнал»,
«Час», «Межа запуску»), 2.13 «Пульт» («Продукція»), 3.2, 3.5, 6.5, 9.1 ризики 3 і 8, 9.2 П1, П9, П12, 9.3 Є-6 і
Є-37, розділ 8 рядок 35; збої за причиною (`reason`, лише тексти коду, решта — «інший») — «Журнал», 3.2, картка 36к. Ходи читаються проєкцією (`select`) лише полів `TURN_FIELDS`: `contents` і `response`
з бази не виходять.

`mm turns export` (`export_turns`) — зміст ходів однієї розмови у файл для розбору скарги; на екран — лише
«ходів: N» і шлях. Джерело: docs/architecture.md — «Спільні домовленості» («Журнал», «Вивід `mm`»), 2.13 «Пульт»
(«Продукція»), 3.2 («Зміст ходів — особисті дані»), 3.5, 6.5, 9.1 ризик 15, 9.3 Є-6, розділ 8 рядок 35а;
«Траси можеш читати. …» [власник, 2026-11-20], «Почитай трасу, встанови, чому так глючить, і давай подумаємо, що ми
будемо зробити.» [власник, 2026-11-27]. Лише читає; у журнал нічого не пише.
"""

import base64
import json
import math
import os
import re
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from google.cloud import firestore

from mamamemory.base import errors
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


TURN_FIELDS = ("kind", "state", "at", "seconds", "calls", "error", "reason", "expire_at")
"""Єдині поля ходу, які `turns` бере з бази (проєкція запиту); `contents` і `response` не читаються."""

TURN_KINDS = NEW_SETS[TURNS]["kind"]
TURN_STATES = NEW_SETS[TURNS]["state"]
OTHER = "інший"

FAILURE_KINDS: dict[str, str] = {
    cls.__name__: cls.kind
    for cls in vars(errors).values()
    if isinstance(cls, type) and issubclass(cls, errors.Failure)
}
"""Назва класу збою з `base/errors.py` → його вид; у `error` ходу лежить назва класу (`talk/turn.py`)."""

REASON = re.compile(
    r"(?:[A-Za-z]+Error \d{3}|понад \d+(?:\.\d)? с|зламаний крок [A-Z_]+|порожня відповідь|\d+ кроків без тексту"
    r"|відповідь не JSON|час ходу вийшов|speak: час вийшов)"
    r"(?:; спроб \d+|; до дедлайну лишилось замало на повтор)?"
)
"""Тексти причин, які складає сам код (`models/gemini.py`, `talk/loop.py`, `voice/speak.py`; «Журнал», картка 36к):
лише такі друкуються в «збої за причиною»; решта — «інший»."""
NOT_RECORDED = "не записано"

PRICE_PER_MILLION: tuple[float, float] | None = None
"""Офіційна ціна моделі розмови в доларах за мільйон токенів (вхід, вихід) — з рядка `docs/facts.md`. На 2026-12-22
такого рядка в `docs/facts.md` немає (картки 12 і 13 ціни не записують), тож ціни немає й суми не рахуються."""
NO_PRICE = "ціни в docs/facts.md немає"


@dataclass
class Day:
    """Один день (дата `at`, UTC): ходи, виклики моделі й токени."""

    turns: int = 0
    calls: int = 0
    tokens_in: int = 0
    tokens_out: int = 0


@dataclass
class Expiry:
    """Строк зберігання однієї колекції: скільки з `expire_at`, скільки вже в минулому, найдовше прострочення."""

    with_field: int = 0
    past: int = 0
    worst_hours: float = 0.0


def turns(client: firestore.Client) -> int:
    """Друкує числа ходів бази `client` — лише назви полів і видів, числа й дати; нічого не пише. Код 0."""
    now = datetime.now(UTC)
    kinds: Counter[str] = Counter()
    states: Counter[str] = Counter()
    failures: Counter[str] = Counter()
    reasons: Counter[str] = Counter()
    seconds: dict[str, list[float]] = {kind: [] for kind in TURN_KINDS}
    days: dict[str, Day] = {}
    no_day = 0
    calls = tokens_in = tokens_out = tokens_thought = 0
    expiry = {TALKS: Expiry(), TURNS: Expiry(), QUESTIONS: Expiry()}
    for sub in account_ids(client):
        account = client.collection(ROOT).document(sub)
        for name in (TALKS, QUESTIONS):
            for snapshot in account.collection(name).select(["expire_at"]).stream():
                _expire(expiry[name], (snapshot.to_dict() or {}).get("expire_at"), now)
        for talk in account.collection(TALKS).list_documents():
            for snapshot in talk.collection(TURNS).select(list(TURN_FIELDS)).stream():
                data = snapshot.to_dict() or {}
                _expire(expiry[TURNS], data.get("expire_at"), now)
                kind = _value(data, "kind")
                kind = kind if kind in TURN_KINDS else OTHER
                kinds[kind] += 1
                state = _value(data, "state")
                states[state if state in TURN_STATES else OTHER] += 1
                if isinstance(data.get("seconds"), int | float) and kind in seconds:
                    seconds[kind].append(float(data["seconds"]))
                if data.get("error") is not None:
                    failures[_failure(data["error"])] += 1
                    reasons[_reason(data.get("reason"))] += 1
                turn_calls = [call for call in data.get("calls") or [] if isinstance(call, dict)]
                turn_in = sum(_tokens(call, "tokens_in") for call in turn_calls)
                turn_thought = sum(_tokens(call, "tokens_thought") for call in turn_calls)
                turn_out = sum(_tokens(call, "tokens_out") for call in turn_calls) + turn_thought
                calls += len(turn_calls)
                tokens_in += turn_in
                tokens_out += turn_out
                tokens_thought += turn_thought
                day_key = _day(data.get("at"))
                if day_key is None:
                    no_day += 1
                    continue
                day = days.setdefault(day_key, Day())
                day.turns += 1
                day.calls += len(turn_calls)
                day.tokens_in += turn_in
                day.tokens_out += turn_out

    total = sum(kinds.values())
    print(f"ходів: {total}")
    print("  вид: " + ", ".join(f"{kind} {kinds[kind]}" for kind in (*TURN_KINDS, OTHER) if kinds[kind] or kind != OTHER))
    for kind in TURN_KINDS:
        values = sorted(seconds[kind])
        if values:
            print(
                f"  секунди {kind}: p50 {_percentile(values, 0.5):.1f}, p90 {_percentile(values, 0.9):.1f} "
                f"(ходів із секундами {len(values)}, найдовший {values[-1]:.1f})"
            )
        else:
            print(f"  секунди {kind}: ходів із секундами немає")
    print("  state: " + ", ".join(f"{state} {number}" for state, number in sorted(states.items())))
    if failures:
        print("  збій за видом: " + ", ".join(f"{kind} {number}" for kind, number in sorted(failures.items())))
    else:
        print("  збій за видом: немає")
    if reasons:
        print("  збої за причиною: " + "; ".join(f"«{reason}» {number}" for reason, number in sorted(reasons.items())))
    else:
        print("  збої за причиною: немає")
    print(f"  виклики моделі: {calls}")
    print(f"  токени: вхід {tokens_in}, вихід {tokens_out} (з них думок {tokens_thought})")
    if total:
        print(f"  токенів на хід: вхід {tokens_in / total:.0f}, вихід {tokens_out / total:.0f}")
    print(f"за днями (дата at, UTC), ціна: {_price_note()}")
    for day_key, day in sorted(days.items()):
        line = (
            f"  {day_key}: ходів {day.turns}, викликів {day.calls}, токени вхід {day.tokens_in}, "
            f"вихід {day.tokens_out}"
        )
        if PRICE_PER_MILLION is not None:
            price_in, price_out = PRICE_PER_MILLION
            line += f", сума ${(day.tokens_in * price_in + day.tokens_out * price_out) / 1_000_000:.2f}"
        print(line)
    if no_day:
        print(f"  без чинного at: {no_day}")
    print("строк зберігання (expire_at):")
    for name, item in expiry.items():
        label = TURNS_PATH if name == TURNS else name
        print(
            f"  {label}: з expire_at {item.with_field}, уже в минулому {item.past}"
            + (f", найдовше прострочення {item.worst_hours:.1f} год" if item.past else "")
        )
    return 0


def _expire(item: Expiry, value: Any, now: datetime) -> None:
    if not isinstance(value, datetime):
        return
    item.with_field += 1
    if value < now:
        item.past += 1
        item.worst_hours = max(item.worst_hours, (now - value).total_seconds() / 3600)


def _failure(value: Any) -> str:
    """Лише вид збою з `base/errors.py`; назва класу поза ним чи будь-що інше — «інший» (текст не друкується)."""
    if isinstance(value, str):
        if value in FAILURE_KINDS:
            return FAILURE_KINDS[value]
        if value in FAILURE_KINDS.values():
            return value
    if isinstance(value, dict) and value.get("kind") in FAILURE_KINDS.values():
        return str(value["kind"])
    return OTHER


def _reason(value: Any) -> str:
    """Причина збою ходу: текст коду (`REASON`) — як є; немає — «не записано»; будь-що інше — «інший» (не
    друкується)."""
    if value is None:
        return NOT_RECORDED
    if isinstance(value, str) and REASON.fullmatch(value):
        return value
    return OTHER


def _tokens(call: dict[str, Any], key: str) -> int:
    value = call.get(key)
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _day(value: Any) -> str | None:
    if isinstance(value, datetime):
        moment = value
    elif isinstance(value, str):
        try:
            moment = datetime.fromisoformat(value)
        except ValueError:
            return None
    else:
        return None
    if moment.tzinfo is None:
        return None
    return moment.astimezone(UTC).date().isoformat()


def _percentile(values: list[float], share: float) -> float:
    """Найближчий ранг: значення, не менше за `share` усіх відсортованих `values`."""
    return values[max(0, math.ceil(share * len(values)) - 1)]


def _price_note() -> str:
    if PRICE_PER_MILLION is None:
        return NO_PRICE
    price_in, price_out = PRICE_PER_MILLION
    return f"${price_in} вхід і ${price_out} вихід за мільйон токенів (docs/facts.md)"


PROJECT = Path(__file__).resolve().parent.parent
"""Тека проєкту: усередині неї зміст розмов пишеться лише в `.cache/` (вона в `.gitignore`)."""
CACHE = PROJECT / ".cache"
EXPORT_FIELDS = ("kind", "state", "at", "contents", "response", "calls", "tools", "seconds", "error", "revision")
"""Поля ходу у файлі вивантаження (3.2), після id ходу."""
NOT_IN_GIT = "зміст розмов не пишеться туди, звідки його бере git"
NO_TALK = "розмову не знайдено"


def export_target(out: Path) -> Path | None:
    """Куди писати: поза текою проєкту — куди сказано; усередині — лише в `.cache/`; інакше None (відмова)."""
    target = out.expanduser().resolve()
    if target.is_relative_to(PROJECT) and not target.is_relative_to(CACHE):
        return None
    return target


def export_turns(client: firestore.Client, talk: str, out: Path) -> int:
    """Пише в `out` JSON-список ходів розмови `talk` (за `at`): id ходу і поля `EXPORT_FIELDS`; час — рядком ISO 8601,
    байти — base64. На екран — лише «ходів: N» і шлях; ні змісту, ні id акаунта, ні повідомлень помилок. Код 1 —
    `out` у теці проєкту поза `.cache/` (нічого не прочитано) або розмова знайшлась не рівно під одним акаунтом
    (файл не пишеться)."""
    target = export_target(out)
    if target is None:
        print(f"відмова: {NOT_IN_GIT}")
        return 1
    found = [
        reference
        for sub in account_ids(client)
        if (reference := client.collection(ROOT).document(sub).collection(TALKS).document(talk)).get().exists
    ]
    if len(found) != 1:
        print(NO_TALK)
        return 1
    snapshots = sorted(found[0].collection(TURNS).stream(), key=lambda snapshot: _order(snapshot.to_dict() or {}))
    records = [
        {"id": snapshot.id, **{key: _plain((snapshot.to_dict() or {}).get(key)) for key in EXPORT_FIELDS}}
        for snapshot in snapshots
    ]
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as file:
        json.dump(records, file, ensure_ascii=False, indent=1)
    print(f"ходів: {len(records)}")
    print(f"файл: {target}")
    return 0


def _order(data: dict[str, Any]) -> tuple[int, float]:
    """Ключ сортування за `at`; хід без чинного `at` — наприкінці."""
    value = data.get("at")
    return (0, value.timestamp()) if isinstance(value, datetime) else (1, 0.0)


def _plain(value: Any) -> Any:
    """Значення Firestore → JSON: Timestamp і час — ISO 8601, байти (thought signatures) — base64, решта — як є."""
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, bytes):
        return base64.b64encode(value).decode("ascii")
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_plain(item) for item in value]
    if value is None or isinstance(value, str | int | float | bool):
        return value
    return str(value)
