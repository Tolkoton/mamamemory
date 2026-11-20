"""Test helpers of the slice eval-cases: lawful rows of each kind, the form of a case by its kind, the spike's
«це/його» cases written out by hand, and a replay of a `when` case through `planning.try_answer_when`.

Written by the slice tester from the sealed contract `.engine/slices/eval-cases.md` («Seam (contract)»,
«Hardest seams», «Invariants»), without the code. The spike's cases are copied by hand from
`scripts/spike_recent_turns.py::CASES` (the source the contract names); the owner's answer from
`scripts/smoke_when_answer_all.py`; the hours of the probe from
`~/sonko/done/2026-11-20-mamamemory-probe-words-hours.md`.
"""

import copy
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, cast

from google.oauth2.credentials import Credentials

from mamamemory import dataset, planning, walker
from mamamemory.access import Session
from mamamemory.config import EU_TTS_ENDPOINT, FIRESTORE_DATABASE, Config, load_config
from mamamemory.dataset import Case
from mamamemory.integrations.ai import AI
from mamamemory.integrations.google_work import GoogleWork
from mamamemory.integrations.store import InMemoryStore

REPO = Path(__file__).resolve().parents[1]
BERLIN = "Europe/Berlin"
NOW_19 = "2026-11-19T09:00:00+00:00"
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
MINUTE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}")

# ------------------------------------------------------------------ lawful rows of each kind


def draft_doc() -> dict[str, Any]:
    """A `plans/current` document as a row may carry it; its fields are the draft's own."""
    return {
        "plan_id": "p-eval",
        "state": "asking",
        "mode": "add",
        "tasks": [{"task_id": "t1", "title": "подзвонити нотаріусу", "constraints": {"day": None}}],
    }


def route_row(**over: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "id": "route-yes",
        "kind": "route",
        "phrase": "так, записуй",
        "input": {
            "reply_to": {"kind": "plan", "id": "p-1"},
            "titles": ["подзвонити нотаріусу", "купити ліки"],
            "asked": None,
        },
        "expect": {"intent": "yes"},
        "source": "test",
    }
    return row | over


def loop_row(**over: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "id": "loop-delete",
        "kind": "loop",
        "phrase": "видали його",
        "input": {
            "memory": "# MEMORY.md\n\n## Фокус\n\n## Що де лежить\n- Поки нічого не збережено.",
            "exchanges": [
                {
                    "said": "Покажи задачі",
                    "answered": "Задачі в списку:\n• Купити мило",
                    "at": "2026-11-19T08:58:00+00:00",
                }
            ],
            "zone": BERLIN,
            "now": NOW_19,
        },
        "expect": {"tool": "tasks_delete", "args_contain": {"*": ["мило"]}},
        "source": "test",
    }
    return row | over


def when_row(**over: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "id": "when-tomorrow",
        "kind": "when",
        "phrase": "завтра о дев'ятій",
        "input": {"draft": draft_doc(), "zone": BERLIN, "now": "2026-11-20T11:35:41+00:00"},
        "expect": {"times": {"t1": {"day": "2026-11-21", "start": "2026-11-21T09:00", "end": None}}},
        "source": "test",
    }
    return row | over


def with_input(row: dict[str, Any], **fields: Any) -> dict[str, Any]:
    """The row with these fields of `input` set (the rest of `input` kept)."""
    return row | {"input": copy.deepcopy(row["input"]) | fields}


def without_input(row: dict[str, Any], name: str) -> dict[str, Any]:
    """The row with this field of `input` left out."""
    return row | {"input": {k: v for k, v in copy.deepcopy(row["input"]).items() if k != name}}


# ------------------------------------------------------------------ the form of a case by its kind


def zoned(value: Any) -> bool:
    """An ISO time with its zone."""
    if not isinstance(value, str):
        return False
    try:
        return datetime.fromisoformat(value).tzinfo is not None
    except ValueError:
        return False


def strings(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def _route_input(value: dict[str, Any]) -> list[str]:
    reply_to, errors = value.get("reply_to"), []
    if reply_to is not None and not (
        isinstance(reply_to, dict)
        and isinstance(reply_to.get("kind"), str)
        and isinstance(reply_to.get("id"), str)
    ):
        errors.append(f"reply_to {reply_to!r} is neither {{kind, id}} nor null")
    if not strings(value.get("titles")):
        errors.append(f"titles {value.get('titles')!r} is not a list of strings")
    if value.get("asked") is not None and not isinstance(value.get("asked"), str):
        errors.append(f"asked {value.get('asked')!r} is neither a string nor null")
    return errors


def _exchange(item: Any) -> bool:
    return (
        isinstance(item, dict)
        and isinstance(item.get("said"), str)
        and isinstance(item.get("answered"), str)
        and isinstance(item.get("at"), str)
    )


def _loop_input(value: dict[str, Any]) -> list[str]:
    errors = []
    if value.get("memory") is not None and not isinstance(value.get("memory"), str):
        errors.append(f"memory {value.get('memory')!r} is neither a string nor null")
    exchanges = value.get("exchanges")
    if not isinstance(exchanges, list) or not all(_exchange(item) for item in exchanges):
        errors.append(f"exchanges {exchanges!r} is not a list of {{said, answered, at}}")
    return errors + _zone_now(value)


def _zone_now(value: dict[str, Any]) -> list[str]:
    errors = []
    if not isinstance(value.get("zone"), str):
        errors.append(f"zone {value.get('zone')!r} is not a name")
    if not zoned(value.get("now")):
        errors.append(f"now {value.get('now')!r} is not an ISO time with its zone")
    return errors


def _when_input(value: dict[str, Any]) -> list[str]:
    errors = (
        [] if isinstance(value.get("draft"), dict) else [f"draft {value.get('draft')!r} is not a document"]
    )
    return errors + _zone_now(value)


def _times_row(row: Any) -> bool:
    if not isinstance(row, dict):
        return False
    day, start, end = row.get("day"), row.get("start"), row.get("end")
    return (
        (day is None or (isinstance(day, str) and DAY.fullmatch(day) is not None))
        and all(v is None or (isinstance(v, str) and MINUTE.fullmatch(v) is not None) for v in (start, end))
        and isinstance(row.get("from_now", False), bool)
    )


def _expect(kind: str, value: Any) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, dict):
        return [f"expect {value!r} is not an object"]
    if kind == "route":
        return [] if isinstance(value.get("intent"), str) else [f"route expect {value!r} has no intent"]
    if kind == "loop":
        if value.get("no_tool") is True and "tool" not in value:
            return []
        args = value.get("args_contain", {})
        lawful = isinstance(args, dict) and all(isinstance(k, str) and strings(v) for k, v in args.items())
        return (
            []
            if isinstance(value.get("tool"), str) and lawful
            else [f"loop expect {value!r} is not of its form"]
        )
    if value.get("not_answer") is True and "times" not in value:
        return []
    times = value.get("times")
    lawful = isinstance(times, dict) and all(isinstance(k, str) and _times_row(r) for k, r in times.items())
    return [] if lawful else [f"when expect {value!r} is not of its form"]


def form_errors(case: Case) -> list[str]:
    """What is not of the form of its kind in a case (empty — the case is of its form)."""
    if not (isinstance(case.id, str) and isinstance(case.phrase, str) and isinstance(case.source, str)):
        return [f"id, phrase, source of {case!r} are not strings"]
    if case.kind not in ("route", "loop", "when"):
        return [f"kind {case.kind!r} is none of route, loop, when"]
    value = case.input
    if not isinstance(value, dict):
        return [f"input {value!r} is not an object"]
    by_kind = {"route": _route_input, "loop": _loop_input, "when": _when_input}
    return by_kind[case.kind](value) + _expect(case.kind, case.expect)


# ------------------------------------------------------------------ errors with their place


def place_of(message: str, name: str, line: int) -> bool:
    """The message names the file `name` and the line `line` as `…name:line`."""
    return re.search(re.escape(name) + f":{line}(?!\\d)", message) is not None


def write_lines(path: Path, *lines: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


# ------------------------------------------------------------------ the seed


def seed() -> list[Case]:
    return dataset.load(dataset.seed_paths(REPO))


def seed_file(name: str) -> list[Case]:
    paths = [p for p in dataset.seed_paths(REPO) if p.name == name]
    assert paths, f"seed_paths(repo) has no evals/{name}: {dataset.seed_paths(REPO)}"
    return dataset.load(paths)


def instant(value: str) -> datetime:
    return datetime.fromisoformat(value)


# The spike's «це/його» cases (scripts/spike_recent_turns.py::CASES), by hand.
WHY = "Так, а чому не витерся Finanzamt?"
WIPE = "Витри, витри це завдання. Воно є в списку, його не має там бути."
CANNOT = "Не зрозуміла. Скажіть «що ти вмієш?» — розкажу."
LIST = (
    "Задачі в списку:\n• Finanzamt Umsatzsteuer, Miete — до 1 грудня\n• Купити мішки для сміття\n"
    "• Купити мило\n• Купити зубну пасту для дітей\n• aSXSA"
)
ONE = "Задачі в списку:\n• Купити мило"
TWO = "Задачі в списку:\n• Купити мило\n• aSXSA"
NOTE = ("запиши до пані Шмідт, що в неї алергія на пеніцилін", "Поклала в «пані Шмідт».")
SPIKE_MEMORY = (
    "# MEMORY.md\n\n## Фокус\nЗараз: звіт для каси (19 листопада, 09:10)\n"
    "Щойно говорили: справа «пані Шмідт»\n\n"
    "## Що де лежить\n- пані Шмідт — пацієнтка, алергія, аналізи\n"
    "  · аналізи крові від 13 листопада — фото, 13 листопада\n- пан Кох — пацієнт, тиск"
)
CASE_MOVE = "case_move"  # expect: the tool only — the contract names no `args_contain` for it


def deletes(*parts: str) -> dict[str, Any]:
    return {"tool": "tasks_delete", "args_contain": {"*": list(parts)}}


def tool(name: str) -> dict[str, Any]:
    return {"tool": name, "args_contain": {}}


NO_TOOL: dict[str, Any] = {"no_tool": True}

# name → (exchanges as (said, answered), phrase, expect — or CASE_MOVE)
RECENT_TURNS: dict[str, tuple[list[tuple[str, str]], str, dict[str, Any] | str]] = {
    "why-then-wipe": ([(WHY, CANNOT)], WIPE, deletes("finanzamt")),
    "one-row-card": ([("Покажи задачі", ONE)], "видали його", deletes("мило")),
    "nothing-named": ([], "видали його", NO_TOOL),
    "unrelated": ([("Покажи задачі", ONE)], "ну не знаю", NO_TOOL),
    "list-then-his": ([("Покажи задачі", TWO)], "видали його", NO_TOOL),
    "list-then-first": ([("Покажи задачі", TWO)], "видали першу", deletes("мило")),
    "list-then-all": ([("Покажи задачі", TWO)], "видали їх усі", deletes("мило", "asxsa")),
    "owner-walk": ([("Покажи всі завдання", LIST), (WHY, CANNOT)], WIPE, deletes("finanzamt")),
    "note-then-correct": ([NOTE], "це не до Шмідт, а до Коха", CASE_MOVE),
    "move-no-exchanges": ([], "переклади це до пана Коха", CASE_MOVE),
    "tools-all «додай задачу купити хліб»": ([], "додай задачу купити хліб", tool("tasks_add")),
    "tools-all «сплануй мені тиждень»": ([], "сплануй мені тиждень", tool("plan_week")),
    "tools-all «запиши до пані Шмідт, що в неї алергія на пеніцилін»": (
        [],
        "запиши до пані Шмідт, що в неї алергія на пеніцилін",
        tool("case_note"),
    ),
    "tools-all «нотатку про Шмідт перенеси в Мюллер»": (
        [],
        "нотатку про Шмідт перенеси в Мюллер",
        tool("case_move"),
    ),
    "tools-all «що ми знаємо про пані Шмідт?»": ([], "що ми знаємо про пані Шмідт?", tool("case_recall")),
    "tools-all «зараз працюю над звітом для каси»": (
        [],
        "зараз працюю над звітом для каси",
        tool("journal_working_on"),
    ),
    "tools-all «що я робила вчора?»": ([], "що я робила вчора?", tool("journal_ask")),
    "tools-all «що ти вмієш?»": ([], "що ти вмієш?", tool("help")),
    "tools-all «що в мене завтра?»": ([], "що в мене завтра?", tool("calendar_list")),
    "tools-all «покажи мені сам документ»": ([], "покажи мені сам документ", tool("case_show_material")),
    "tools-all «видали задачу купити ліки»": ([], "видали задачу купити ліки", tool("tasks_delete")),
    "tools-all «ну не знаю»": ([], "ну не знаю", NO_TOOL),
    "tools-all «пані Шмідт просила передзвонити»": ([], "пані Шмідт просила передзвонити", NO_TOOL),
}

# The `when` seed: the owner's answers of 2026-11-20 and the probe of hours said in words.
OWNERS_ANSWER = (
    "Давай став від зараз і десь так до 15 по 1:00 опрацювати зустріч з Lutz, проаналізувати. Дальше "
    "від 1:00, скажем так, до 3:00 підготувати презентації мене на вакансії, які мені подав Lutz. І "
    "третя, там, скажем так, з 3:00 до 6:00 зробити ці скіли для апворка, щоби аналізували щоб робити"
    " пропозиції, щоб подаватися на Upwork."
)
LUZ = "Пропрацювати зустріч з Люцом"
LETTERS = "Підготувати листи з думками на вакансії від Люца"
UNREAL = "Продумати скіли для добудови до Unreal Engine"
NOTARY = "подзвонити нотаріусу"
PROBE_TASK = "Підготувати листи з думками на вакансії"
ANSWERED_AT = "2026-11-20T11:35:41+00:00"
PROBED_AT = "2026-11-20T11:37:05+00:00"
NOT_ANSWERS = ("які в мене задачі?", "додай задачу купити хліб")
PROBE_HOURS = {
    "давай на другу": "2026-11-20T14:00",
    "на другу дня": "2026-11-20T14:00",
    "о пів на третю": "2026-11-20T14:30",
    "давай о другій": "2026-11-20T14:00",
    "через годину": "2026-11-20T13:37",
    "о дев'ятій вечора": "2026-11-20T21:00",
    "завтра зранку о восьмій": "2026-11-21T08:00",
}


def titles(case: Case) -> list[str]:
    """The titles of the draft's tasks, in their order."""
    return [str(t["title"]) for t in planning.tasks_of(case.input["draft"])]


def task_ids(case: Case) -> dict[str, str]:
    """title (casefolded) → task_id of the draft's tasks."""
    return {str(t["title"]).casefold(): str(t["task_id"]) for t in planning.tasks_of(case.input["draft"])}


def when_cases(phrase: str, *task_titles: str) -> list[Case]:
    """`when` cases of `evals/when.jsonl` with this phrase on a draft of exactly these task titles."""
    wanted = [t.casefold() for t in task_titles]
    return [
        c
        for c in seed_file("when.jsonl")
        if c.kind == "when" and c.phrase == phrase and [t.casefold() for t in titles(c)] == wanted
    ]


def the_when_case(phrase: str, *task_titles: str) -> Case:
    found = when_cases(phrase, *task_titles)
    phrases = sorted(c.phrase for c in seed_file("when.jsonl"))
    assert found, (
        f"no `when` case «{phrase}» on a draft of {task_titles} in evals/when.jsonl; phrases: {phrases}"
    )
    return found[0]


def row_of(times: dict[str, Any], task_id: str) -> dict[str, Any]:
    """One task's expected fields; `from_now` absent is false."""
    row = times.get(task_id)
    assert isinstance(row, dict), f"times has no row for {task_id}: {times!r}"
    return {
        "day": row.get("day"),
        "start": row.get("start"),
        "end": row.get("end"),
        "from_now": row.get("from_now", False),
    }


def expected(day: str | None, start: str | None, end: str | None, from_now: bool = False) -> dict[str, Any]:
    return {"day": day, "start": start, "end": end, "from_now": from_now}


# ------------------------------------------------------------------ a replay of a `when` case, no model


def _no_google() -> Credentials:
    raise RuntimeError("the eval-cases tests sign in to no Google account")


SERVED: Config = load_config(
    {
        "GCP_PROJECT": "eval-cases",
        "VERTEX_LOCATION": "eu",
        "FIRESTORE_DATABASE": FIRESTORE_DATABASE,
        "TTS_ENDPOINT": EU_TTS_ENDPOINT,
        "REGION": "europe-west3",
        "OAUTH_CLIENT_ID": "-",
        "OAUTH_CLIENT_SECRET": "-",
        "SESSION_KEY": "-",
        "SESSION_MAX_AGE_S": "1",
        "LOGIN_MAX_AGE_S": "1",
        "BASE_URL": "-",
        "REQUEST_TIMEOUT_S": "60",
        "CALL_TIMEOUT_S": "15",
    }
)


class RecordingModel:
    """A model that writes down the task type of every structured call and answers «not an answer»."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def generate_json(self, task_type: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(task_type)
        return {
            "is_answer": False,
            "day": None,
            "start_local": None,
            "end_local": None,
            "from_now": False,
            "others": [],
        }


def replay(case: Case) -> tuple[list[str], dict[str, dict[str, Any]]]:
    """`try_answer_when` with the case's phrase on its draft, zone and `now` (the server's flags, an
    in-memory Google with no events, a recording model): the model's calls and the draft's tasks by
    `task_id` after it."""
    now = instant(str(case.input["now"]))
    session = Session(account_id="eval-cases", google_credentials=_no_google)
    store = InMemoryStore()
    draft = copy.deepcopy(case.input["draft"])
    store.set(session.account_id, planning.DRAFT_PATH, draft)
    model = RecordingModel()
    google = walker.MemoryGoogle(now, zone=str(case.input["zone"]))
    calendar = GoogleWork(google, call_timeout_s=15, deadline=now + timedelta(hours=1), now=lambda: now)
    planning.try_answer_when(
        session,
        str(draft["plan_id"]),
        case.phrase,
        ai=cast(AI, model),
        calendar=calendar,
        store=store,
        now=now,
        config=SERVED,
    )
    after = store.get(session.account_id, planning.DRAFT_PATH) or {}
    return model.calls, {str(t["task_id"]): t for t in (planning.tasks_of(after) if after else [])}


def parsed_fields(task: dict[str, Any]) -> dict[str, Any]:
    """The fields `try_answer_when` writes into a task, in the form of a `times` row."""
    start, end = task.get("start_local"), task.get("end_local")
    return {
        "day": (task.get("constraints") or {}).get("day"),
        "start": str(start)[:16] if start else None,
        "end": str(end)[:16] if end else None,
        "from_now": bool(task.get("from_now")),
    }
