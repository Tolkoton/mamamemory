"""Вивантаження трас для датасету eval (F8 S4, trace-candidates): рядки `turn` за N днів лише зі сховища
`mamamemory-turns` і лише акаунтів переліку (фільтр у самому запиті журналу); інші акаунти — лише id і
кількість; позначки кандидатів і чернетки випадків з кроку, що вирішив.

Сервер цей модуль не імпортує. Не робить: читання `_Default`; запису поза `root/evals/local/`; жодного рядка
акаунта поза переліком; змін датасету в git.
"""

import dataclasses
import json
import os
import re
import tempfile
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from mamamemory import dataset
from mamamemory.dataset import Case, DatasetError
from mamamemory.walker import WALKER_ACCOUNT

DEFAULT_DAYS = 7
SLOW_S = 15
"""Межа виклику (Build parameters F8): довша репліка — кандидат `slow`."""
NOT_QUESTIONS = ("card", "documents", "choices", "text")
"""Види відповіді, що не є питанням (`http/app.py::_reply_kind`): їх повтор — не `repeat`."""
DRAFT_STEPS = {"route": "route", "loop": "loop", "short": "when"}
REMINDER = "Є траси акаунтів поза переліком — перед читанням переглянути доступ (F8 Deferred: маскування)"
_ID = re.compile(r"[0-9]+")


class ExportError(ValueError):
    """Файл переліку акаунтів не тієї форми; повідомлення починається з місця (`файл:рядок`)."""


def read_accounts(path: Path) -> list[str]:
    """`walker`, далі id файлу в порядку рядків, кожен раз; файлу немає — лише `walker`."""
    accounts = [WALKER_ACCOUNT]
    if not path.exists():
        return accounts
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        words = line.split()
        if not words or words[0].startswith("#"):
            continue
        first = words[0]
        if not (_ID.fullmatch(first) or first == WALKER_ACCOUNT):
            raise ExportError(f"{path}:{number}: перше слово «{first}» — не id (цифри) і не {WALKER_ACCOUNT}")
        if first not in accounts:
            accounts.append(first)
    return accounts


def turns_filter(accounts: Sequence[str], since: datetime) -> str:
    return f"{_window(since)} AND jsonPayload.account=({_quoted(accounts)})"


def others_filter(accounts: Sequence[str], since: datetime) -> str:
    return f"{_window(since)} AND NOT jsonPayload.account=({_quoted(accounts)})"


def gcloud_args(filter: str, form: str) -> list[str]:
    """Читання сховища трас; вікно — лише `timestamp>=` фільтра (без `--freshness` і `--limit`)."""
    return [
        "gcloud",
        "logging",
        "read",
        filter,
        "--bucket=mamamemory-turns",
        "--location=europe-west3",
        "--view=_AllLogs",
        "--project=pocket-lawyer-431614",
        f"--format={form}",
    ]


def flags(turns: Sequence[dict[str, Any]]) -> list[list[str]]:
    """Позначки кожного рядка в порядку входу; `repeat` — щодо попереднього за `at` рядка розмови."""
    found: list[list[str]] = [[] for _ in turns]
    previous: dict[str, dict[str, Any]] = {}
    for index in sorted(range(len(turns)), key=lambda i: _moment(turns[i])):
        row = turns[index]
        conversation = row.get("conversation")
        before = previous.get(conversation) if conversation is not None else None
        if conversation is not None:
            previous[conversation] = row
        if row.get("account") != WALKER_ACCOUNT:
            found[index] = _row_flags(row, before)
    return found


def draft(turn: dict[str, Any]) -> Case | str:
    """Чернетка випадку з останнього кроку з входом або причина, чому її немає."""
    if turn.get("context_cut"):
        return "context_cut"
    decided = _deciding_step(turn.get("path") or [])
    if decided is None:
        return "немає кроку з входом"
    kind = DRAFT_STEPS[decided["step"]]
    value = _route_input(decided["input"]) if kind == "route" else decided["input"]
    message_id = turn.get("message_id")
    obj = {
        "id": f"trace-{message_id}",
        "kind": kind,
        "phrase": turn.get("text"),
        "input": value,
        "expect": None,
        "source": f"trace:{message_id}",
    }
    try:
        return dataset.parse(obj, f"trace:{message_id}")
    except DatasetError as exc:
        return f"форма: {exc}"


def main(
    root: Path,
    environ: Mapping[str, str],
    read_turns: Callable[[str], list[dict[str, Any]]],
    read_ids: Callable[[str], list[str]],
    clock: Callable[[], datetime],
    say: Callable[[str], None],
) -> int:
    """Flow: вікно й перелік → інші акаунти → рядки переліку → позначки → чернетки → файли → підсумок."""
    try:
        return _main(root, environ, read_turns, read_ids, clock, say)
    except ExportError as exc:
        say(str(exc))
        return 2
    except Exception as exc:  # будь-який інший збій: клас і текст оператору, код 3
        say(f"{exc.__class__.__name__}: {exc}")
        return 3


def _main(
    root: Path,
    environ: Mapping[str, str],
    read_turns: Callable[[str], list[dict[str, Any]]],
    read_ids: Callable[[str], list[str]],
    clock: Callable[[], datetime],
    say: Callable[[str], None],
) -> int:
    days = _days(environ.get("DAYS"))
    if days is None:
        say(f"DAYS — ціле число від 1: {environ.get('DAYS')!r}")
        return 2
    wanted = _draft_ids(environ.get("DRAFT", ""))
    local = root / "evals" / "local"
    accounts = read_accounts(local / "accounts.txt")
    now = clock()
    since = now - timedelta(days=days)
    others = Counter(str(account) for account in read_ids(others_filter(accounts, since)))
    rows, strays = _split(read_turns(turns_filter(accounts, since)), accounts)
    others.update(strays)
    rows.sort(key=_moment)
    found = flags(rows)
    known = {case.id for case in dataset.load(dataset.local_paths(root))}
    cases, notes = _drafts(rows, found, wanted, known)
    mark = now.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    turns_path = local / "turns" / f"turns-{mark}.jsonl"
    if not _write_new(turns_path, [row | {"flags": f} for row, f in zip(rows, found, strict=True)], say):
        return 3
    drafts_path = local / f"drafts-{mark}.jsonl"
    if cases and not _write_new(drafts_path, [dataclasses.asdict(case) for case in cases], say):
        return 3
    _report(rows, found, notes, turns_path, drafts_path if cases else None, say)
    for account, count in sorted(others.items()):
        say(f"Інший акаунт {account}: {count} рядків")
    if others:
        say(REMINDER)
        return 1
    return 0


def _window(since: datetime) -> str:
    return f'jsonPayload.event="turn" AND timestamp>="{since.astimezone(UTC).isoformat()}"'


def _quoted(accounts: Sequence[str]) -> str:
    return " OR ".join('"' + account.replace("\\", "\\\\").replace('"', '\\"') + '"' for account in accounts)


def _moment(row: dict[str, Any]) -> tuple[datetime, str]:
    """Хронологія — лише за `at`, рівні `at` — за `message_id`."""
    return datetime.fromisoformat(row["at"]), str(row.get("message_id"))


def _row_flags(row: dict[str, Any], before: dict[str, Any] | None) -> list[str]:
    reply = row.get("reply") or {}
    text = reply.get("text") or ""
    found = []
    if text.startswith("Не зрозуміла"):
        found.append("not_understood")
    if text.startswith("Не вдалося"):
        found.append("failed")
    if _model_failed(row):
        found.append("model_error")
    if (row.get("seconds") or 0) > SLOW_S:
        found.append("slow")
    if _repeated(row, before):
        found.append("repeat")
    return found


def _model_failed(row: dict[str, Any]) -> bool:
    """Останній виклик якогось типу не вдався, чи в рядку є `error`."""
    last: dict[Any, Any] = {}
    for call in row.get("calls") or []:
        last[call.get("type")] = call.get("outcome")
    return any(outcome != "ok" for outcome in last.values()) or row.get("error") is not None


def _repeated(row: dict[str, Any], before: dict[str, Any] | None) -> bool:
    """Те саме питання, що й попередній рядок розмови; той самий `message_id` — повтор клієнта."""
    reply = row.get("reply") or {}
    if before is None or reply.get("kind") in NOT_QUESTIONS:
        return False
    if before.get("message_id") == row.get("message_id"):
        return False
    return bool((before.get("reply") or {}).get("text") == reply.get("text"))


def _deciding_step(path: Sequence[dict[str, Any]]) -> dict[str, Any] | None:
    for item in list(path)[::-1]:
        if item.get("step") in DRAFT_STEPS and item.get("input"):
            return item
    return None


def _route_input(value: dict[str, Any]) -> dict[str, Any]:
    """Вхід маршрутизатора: `reply_to` — лише `{kind, id}`."""
    reply_to = value.get("reply_to")
    if isinstance(reply_to, dict):
        reply_to = {"kind": reply_to.get("kind"), "id": reply_to.get("id")}
    return {"reply_to": reply_to, "titles": value.get("titles"), "asked": value.get("asked")}


def _days(value: str | None) -> int | None:
    if value is None:
        return DEFAULT_DAYS
    text = value.strip()
    return int(text) if text.isdigit() and int(text) >= 1 else None


def _draft_ids(value: str) -> list[str]:
    return [part.strip() for part in value.split(",") if part.strip()]


def _split(rows: Sequence[dict[str, Any]], accounts: Sequence[str]) -> tuple[list[dict[str, Any]], list[str]]:
    """Рядки переліку; з рядка поза переліком (запит не мав би його дати) лишається тільки `account`."""
    listed = set(accounts)
    mine = [row for row in rows if row.get("account") in listed]
    strays = [str(row.get("account")) for row in rows if row.get("account") not in listed]
    return mine, strays


def _drafts(
    rows: Sequence[dict[str, Any]], found: Sequence[list[str]], wanted: Sequence[str], known: set[str]
) -> tuple[list[Case], list[str]]:
    """Чернетки кандидатів і `DRAFT`, по одній на `message_id`, з найранішого рядка (`rows` — за `at`)."""
    candidates = {row["message_id"] for row, f in zip(rows, found, strict=True) if f}
    present = {row["message_id"] for row in rows}
    notes = [
        f"DRAFT {message_id}: немає у вивантаженні" for message_id in wanted if message_id not in present
    ]
    chosen = candidates | set(wanted)
    cases: list[Case] = []
    seen: set[str] = set()
    for row in rows:
        message_id = row["message_id"]
        if message_id not in chosen:
            continue
        name = f"trace-{message_id}"
        if message_id in seen or name in known:
            notes.append(f"{name}: уже є")
            continue
        seen.add(message_id)
        made = draft(row)
        if isinstance(made, Case):
            cases.append(made)
            notes.append(f"{name}: нова чернетка ({made.kind})")
        else:
            notes.append(f"{name}: пропущено — {made}")
    return cases, notes


def _write_new(path: Path, lines: Sequence[dict[str, Any]], say: Callable[[str], None]) -> bool:
    """Атомарно й без перезапису: тимчасовий файл і `os.link` на назву; назва вже є — `False`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".export-", suffix=".part")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.writelines(json.dumps(line, ensure_ascii=False) + "\n" for line in lines)
        os.link(temporary, path)
    except FileExistsError:
        say(f"Файл уже є, нічого не записано: {path}")
        return False
    finally:
        os.unlink(temporary)
    return True


def _report(
    rows: Sequence[dict[str, Any]],
    found: Sequence[list[str]],
    notes: Sequence[str],
    turns_path: Path,
    drafts_path: Path | None,
    say: Callable[[str], None],
) -> None:
    say("Рядків за акаунтами:")
    for account, count in sorted(Counter(str(row.get("account")) for row in rows).items()):
        say(f"  {account}: {count}")
    marks = Counter(flag for row_flags in found for flag in row_flags)
    detail = ", ".join(f"{flag} {count}" for flag, count in sorted(marks.items()))
    say(f"Кандидатів: {sum(1 for f in found if f)}" + (f" ({detail})" if detail else ""))
    for note in notes:
        say(f"  {note}")
    say(f"Траси: {turns_path}")
    say(f"Чернетки: {drafts_path}" if drafts_path is not None else "Нових чернеток немає.")
