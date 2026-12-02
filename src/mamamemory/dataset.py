"""Датасет eval (F8 S2, eval-cases): один тип випадку, файли `evals/*.jsonl` (посів, у git) і
`evals/local/*.jsonl` (з реальних трас, поза git), посів з `evaluation.CORPUS`.

Сервер цей модуль не імпортує. Не робить: прогону (S3), вивантаження трас (S4), викликів моделей.
"""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Literal, cast
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from mamamemory import evaluation

KINDS = ("route", "loop", "when", "plan_answer", "rename_answer")
TOP_KEYS = {"id", "kind", "phrase", "input", "expect", "source"}
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
MINUTE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}")
CORPUS_ZONE = "Europe/Berlin"
CORPUS_NOW = "2026-11-19T09:00:00+00:00"
EMPTY_MEMORY = "# MEMORY.md\n\n## Фокус\n\n## Що де лежить\n- Поки нічого не збережено."
"""MEMORY.md, який `memory.refresh` рендерить для порожнього сховища (як сервер і eval-switch)."""


class DatasetError(ValueError):
    """Випадок чи файл не тієї форми; повідомлення починається з місця (`файл:рядок`)."""


@dataclass(frozen=True)
class Case:
    id: str
    kind: Literal["route", "loop", "when", "plan_answer", "rename_answer"]
    phrase: str
    input: dict[str, Any]
    expect: dict[str, Any] | None
    source: str


def parse(obj: dict[str, Any], where: str) -> Case:
    """Випадок з об'єкта рядка; хибна форма — `DatasetError` з `where`."""
    problem = _problem(obj)
    if problem is not None:
        raise DatasetError(f"{where}: {problem}")
    kind = cast(Literal["route", "loop", "when", "plan_answer", "rename_answer"], obj["kind"])
    return Case(obj["id"], kind, obj["phrase"], obj["input"], obj["expect"], obj["source"])


def load(paths: Sequence[Path]) -> list[Case]:
    """Усі випадки файлів JSONL у порядку файлів і рядків; порожні рядки пропущено; повтор `id` — помилка."""
    cases: list[Case] = []
    places: dict[str, str] = {}
    for path in paths:
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            where = f"{path}:{number}"
            try:
                obj = json.loads(line)
            except ValueError as exc:
                raise DatasetError(f"{where}: рядок не JSON ({exc.__class__.__name__})") from exc
            case = parse(obj, where)
            if case.id in places:
                raise DatasetError(f"{where}: id «{case.id}» уже є в {places[case.id]}")
            places[case.id] = where
            cases.append(case)
    return cases


def corpus_cases() -> list[Case]:
    """Випадки `route` (рядки з наміром) і `loop` (рядки без `reply_to`) з `evaluation.CORPUS`."""
    cases: list[Case] = []
    for number, row in enumerate(evaluation.CORPUS, start=1):
        if row.intent is not None:
            reply_to = {"kind": row.reply_to, "id": f"eval-{row.reply_to}"} if row.reply_to else None
            route = {"reply_to": reply_to, "titles": list(row.titles), "asked": row.asked or None}
            cases.append(
                Case(f"corpus-route-{number}", "route", row.phrase, route, {"intent": row.intent}, "corpus")
            )
        if row.reply_to is None:
            loop = {"memory": EMPTY_MEMORY, "exchanges": [], "zone": CORPUS_ZONE, "now": CORPUS_NOW}
            expect = {"tool": row.tool, "args_contain": {}} if row.tool else {"no_tool": True}
            cases.append(Case(f"corpus-loop-{number}", "loop", row.phrase, loop, expect, "corpus"))
    return cases


def seed_paths(root: Path) -> list[Path]:
    """Файли посіву `root/evals/*.jsonl` за назвою."""
    return sorted((root / "evals").glob("*.jsonl"))


def local_paths(root: Path) -> list[Path]:
    """Файли з реальних трас `root/evals/local/*.jsonl` за назвою."""
    return sorted((root / "evals" / "local").glob("*.jsonl"))


def _problem(obj: Any) -> str | None:
    """Що не так з рядком (перше знайдене) чи `None`."""
    if not isinstance(obj, dict):
        return "рядок — не об'єкт"
    extra = sorted(set(obj) - TOP_KEYS)
    if extra:
        return f"невідомі ключі {extra}"
    missing = sorted(TOP_KEYS - set(obj))
    if missing:
        return f"бракує {missing}"
    if not all(isinstance(obj[key], str) for key in ("id", "phrase", "source")):
        return "id, phrase, source — рядки"
    if obj["kind"] not in KINDS:
        return f"невідомий вид {obj['kind']!r}"
    if not isinstance(obj["input"], dict):
        return "input — не об'єкт"
    return _input_problem(obj["kind"], obj["input"]) or _expect_problem(obj["kind"], obj["expect"])


def _input_problem(kind: str, value: dict[str, Any]) -> str | None:
    if kind == "route":
        reply_to = value.get("reply_to", "missing")
        if reply_to is not None and not (
            isinstance(reply_to, dict) and _strings(reply_to.get("kind"), reply_to.get("id"))
        ):
            return "input.reply_to — {kind, id} або null"
        if not (isinstance(value.get("titles"), list) and all(isinstance(t, str) for t in value["titles"])):
            return "input.titles — список рядків"
        if "asked" not in value or not (value["asked"] is None or isinstance(value["asked"], str)):
            return "input.asked — рядок або null"
        return None
    zone_now = _zone_now_problem(value)
    if kind == "loop":
        if "memory" not in value or not (value["memory"] is None or isinstance(value["memory"], str)):
            return "input.memory — рядок або null"
        exchanges = value.get("exchanges")
        if not (isinstance(exchanges, list) and all(_exchange(item) for item in exchanges)):
            return "input.exchanges — список {said, answered, at}"
        return zone_now
    if kind == "rename_answer":
        item = value.get("item")
        if value.get("stage") not in ("rename_text", "rename_name"):
            return "input.stage — rename_text чи rename_name"
        if not (isinstance(item, dict) and isinstance(item.get("title"), str)):
            return "input.item — {title}"
        return zone_now
    if not isinstance(value.get("draft"), dict):
        return "input.draft — документ plans/current"
    return zone_now


def _zone_now_problem(value: dict[str, Any]) -> str | None:
    zone, now = value.get("zone"), value.get("now")
    if not isinstance(zone, str) or not _iana(zone):
        return "input.zone — назва поясу IANA"
    if not isinstance(now, str) or not _zoned(now):
        return "input.now — ISO-час із зоною"
    return None


def _expect_problem(kind: str, value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        return "expect — об'єкт або null"
    if kind == "route":
        return (
            None
            if set(value) == {"intent"} and isinstance(value["intent"], str)
            else "expect route — {intent}"
        )
    if kind == "loop":
        if value == {"no_tool": True}:
            return None
        contain = value.get("args_contain")
        lawful = (
            set(value) - {"args_empty"} == {"tool", "args_contain"}
            and isinstance(value["tool"], str)
            and isinstance(contain, dict)
            and all(_substrings(parts) for parts in contain.values())
            and _substrings(value.get("args_empty", []))
        )
        return (
            None
            if lawful
            else "expect loop — {tool, args_contain: {arg: [підрядки]}, args_empty?: [arg]} "
            "або {no_tool: true}"
        )
    if kind == "rename_answer":
        lawful = (
            value.get("kind") == "other"
            and set(value) == {"kind"}
            or (
                value.get("kind") == "text"
                and set(value) == {"kind", "text"}
                and isinstance(value["text"], str)
            )
        )
        return None if lawful else "expect rename_answer — {kind: other} або {kind: text, text}"
    if kind == "plan_answer":
        return _plan_answer_problem(value)
    if value == {"not_answer": True}:
        return None
    times = value.get("times")
    if (
        set(value) != {"times"}
        or not isinstance(times, dict)
        or not all(_times_row(r) for r in times.values())
    ):
        return "expect when — {times: {task_id: {day, start, end, from_now?}}} або {not_answer: true}"
    return None


def _times_row(row: Any) -> bool:
    if not isinstance(row, dict) or not {"day", "start", "end"} <= set(row) <= {
        "day",
        "start",
        "end",
        "from_now",
    }:
        return False
    day_ok = row["day"] is None or (isinstance(row["day"], str) and DAY.fullmatch(row["day"]) is not None)
    hours_ok = all(
        row[k] is None or (isinstance(row[k], str) and MINUTE.fullmatch(row[k]) is not None)
        for k in ("start", "end")
    )
    return day_ok and hours_ok and isinstance(row.get("from_now", False), bool)


def _substrings(parts: Any) -> bool:
    return isinstance(parts, list) and all(isinstance(p, str) for p in parts)


def _exchange(item: Any) -> bool:
    return (
        isinstance(item, dict) and _strings(item.get("said"), item.get("answered")) and _zoned(item.get("at"))
    )


def _strings(*values: Any) -> bool:
    return all(isinstance(v, str) for v in values)


def _zoned(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        return datetime.fromisoformat(value).tzinfo is not None
    except ValueError:
        return False


def _iana(name: str) -> bool:
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return False
    return True


PLAN_ANSWER_KINDS = ("edit", "add", "new_command", "unclear")


def _kinds(value: Any, *, any_string: bool = False) -> bool:
    """Непорожній список видів відповіді (чи, з `any_string`, будь-яких рядків — `task_id`)."""
    return (
        isinstance(value, list)
        and bool(value)
        and all(isinstance(v, str) and (any_string or v in PLAN_ANSWER_KINDS) for v in value)
    )


def _plan_answer_problem(value: dict[str, Any]) -> str | None:
    """`expect plan_answer` — `{kind}` чи `{kind: edit, op?, fields?, applied?}` (`applied` — задачі після
    правки: `{task_id: {start, minutes} | "removed"}`); `kind_in` — один з кількох видів, `keep` — задачі, що
    лишаються в пропозиції (для нерозбірливої фрази, де безпечних прочитань кілька); `fields` — значення полів
    відповіді `parse_edit` (рядок часу порівнюється за першими 16 символами, `YYYY-MM-DDTHH:MM`)."""
    lawful = (
        (value.get("kind") in PLAN_ANSWER_KINDS or _kinds(value.get("kind_in")))
        and set(value) <= {"kind", "kind_in", "keep", "op", "fields", "applied"}
        and (value.get("keep") is None or _kinds(value["keep"], any_string=True))
        and (value.get("applied") is None or isinstance(value["applied"], dict))
        and (value.get("op") is None or isinstance(value["op"], str))
        and (value.get("fields") is None or isinstance(value["fields"], dict))
    )
    return None if lawful else "expect plan_answer — {kind, op?, fields?, applied?}"
