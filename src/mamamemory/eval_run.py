"""Прогін датасету eval (F8 S3, eval-run): кожен випадок `route`, `loop`, `when` відтворюється на моделях
сервера RUNS разів, оцінюється більшістю оцінених прогонів і порівнюється з базою —
найновішим чистим прогоном у `evals/local/results/`; регресії бази переносяться, доки їх не виправлено.

Сервер цей модуль не імпортує. Не робить: виклику Google, Firestore чи журналу; зміни датасету; паралельних
викликів.
"""

import copy
import dataclasses
import json
import math
import os
import re
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from google.oauth2.credentials import Credentials

from mamamemory import actions, assistant, dataset, planning, tools, walker
from mamamemory.access import Session
from mamamemory.config import EU_TTS_ENDPOINT, FIRESTORE_DATABASE, Config, load_config
from mamamemory.dataset import Case, DatasetError
from mamamemory.integrations.ai import AI, request_deadline
from mamamemory.integrations.google_work import GoogleWork
from mamamemory.integrations.store import InMemoryStore
from mamamemory.replies import Question, Reply
from mamamemory.tools import Tool, ToolContext, ToolResult

RESULTS = Path("evals") / "local" / "results"
CLEAN_NAME = re.compile(r"\d{8}T\d{6}Z-[0-9a-f]{7}\.json")
KINDS = ("route", "loop", "when", "plan_answer", "rename_answer")


class BaseError(ValueError):
    """Файл бази не читається: не JSON, без `"format": 1` чи без `cases`/`regressions`."""


class WatchingAI(AI):
    """Той самий `AI`, що записує підсумок кожного виклику моделі: `"ok"` чи назва класу винятку."""

    def __init__(self, client_factory: Callable[[], Any], config: Config) -> None:
        super().__init__(client_factory, config)
        self._outcomes: list[str] = []

    def forget(self) -> None:
        self._outcomes = []

    def outcomes(self) -> list[str]:
        return list(self._outcomes)

    def _traced(self, task_type: str, model: str, contents: Any, config: Any) -> Any:
        try:
            response = super()._traced(task_type, model, contents, config)
        except Exception as exc:
            self._outcomes.append(type(exc).__name__)
            raise
        self._outcomes.append("ok")
        return response


@dataclass(frozen=True)
class Outcome:
    got: dict[str, Any] | None
    seconds: float
    error: str | None
    said: str | None = None


@dataclass(frozen=True)
class CaseResult:
    case: Case
    outcomes: tuple[Outcome, ...]

    @property
    def judged(self) -> int:
        return sum(1 for outcome in self.outcomes if outcome.error is None)

    @property
    def k(self) -> int:
        return sum(1 for outcome in self.outcomes if outcome.error is None and right(self.case, outcome))

    @property
    def ok(self) -> bool | None:
        return None if self.judged == 0 else 2 * self.k > self.judged


def replay(case: Case, ai: WatchingAI, config: Config) -> Outcome:
    """Flow: забути виклики → крок випадку під дедлайном справжнього годинника → рішення і збій кроку."""
    ai.forget()
    started = time.monotonic()
    deadline = datetime.now(UTC) + timedelta(seconds=config.request_timeout_s - 2 * config.call_timeout_s)
    try:
        with request_deadline(deadline):
            got, said = _STEPS[case.kind](case, ai, config, deadline)
    except Exception as exc:
        return Outcome(None, time.monotonic() - started, type(exc).__name__)
    return Outcome(got, time.monotonic() - started, _failure(case.kind, ai.outcomes()), said)


def _failure(kind: str, outcomes: list[str]) -> str | None:
    """Останній виклик моделі не `"ok"` — його підсумок; `route`/`loop` без жодного виклику —
    `"NoModelCall"`."""
    if outcomes and outcomes[-1] != "ok":
        return outcomes[-1]
    if not outcomes and kind in ("route", "loop"):
        return "NoModelCall"
    return None


Step = tuple[dict[str, Any], str | None]


def _route(case: Case, ai: WatchingAI, config: Config, deadline: datetime) -> Step:
    value = case.input
    asked = value["reply_to"]
    reply_to = Question(asked["kind"], asked["id"], None) if asked else None
    prompt = assistant._route_prompt(case.phrase, reply_to, list(value["titles"]), value["asked"])
    intent = ai.generate_json("route", prompt, assistant.route_schema(reply_to)).get("intent")
    return {"intent": intent if isinstance(intent, str) else None}, None


def _loop(case: Case, ai: WatchingAI, config: Config, deadline: datetime) -> Step:
    value = case.input
    now = datetime.fromisoformat(value["now"])
    system = assistant.loop_system(value["zone"], now, value["memory"], value["exchanges"])
    called: list[tuple[str, dict[str, Any]]] = []
    context = ToolContext(
        _session(),
        case.phrase,
        now,
        deadline,
        InMemoryStore(),
        _calendar(now, value["zone"], config),
        ai,
        config,
        exchanges=list(value["exchanges"]),
    )
    ai.run_tools("tools", system, case.phrase, [_recording(t, called) for t in tools.TOOLS], context)
    return ({"tool": called[0][0], "args": called[0][1]} if called else {"no_tool": True}), None


def _when(case: Case, ai: WatchingAI, config: Config, deadline: datetime) -> Step:
    value = case.input
    now = datetime.fromisoformat(value["now"])
    session, store = _session(), InMemoryStore()
    draft = copy.deepcopy(value["draft"])
    store.set(session.account_id, planning.DRAFT_PATH, draft)
    reply = planning.try_answer_when(
        session, str(draft["plan_id"]), case.phrase, ai=ai, calendar=_calendar(now, value["zone"], config),
        store=store, now=now, config=config,
    )  # fmt: skip
    if reply is None:
        return {"not_answer": True}, None
    after = store.get(session.account_id, planning.DRAFT_PATH) or {}
    tasks = planning.tasks_of(after) if after else []
    return {"times": {str(t["task_id"]): _times_row(t) for t in tasks}}, reply.text


def _plan_answer(case: Case, ai: WatchingAI, config: Config, deadline: datetime) -> Step:
    """Розбір фрази під показаною пропозицією (plan-edit-exits): той самий `parse_edit`, підказка й схема, що
    `planning.answer_plan`, над чернеткою випадку."""
    value = case.input
    now = datetime.fromisoformat(value["now"])
    prompt = planning._answer_prompt(value["draft"], case.phrase, now, ZoneInfo(value["zone"]))
    answer = ai.generate_json("parse_edit", prompt, planning.ANSWER_SCHEMA)
    edited = planning._edited(value["draft"], answer) if answer.get("kind") == "edit" else None
    applied = {str(t["task_id"]): _applied_row(t) for t in edited} if edited is not None else None
    return dict(answer) | {"applied": applied}, None


def _applied_row(task: dict[str, Any]) -> Any:
    """Задача після правки: прибрана — `"removed"`; інакше початок до хвилини й тривалість."""
    if task.get("constraints", {}).get("removed"):
        return "removed"
    start = task.get("start_local")
    return {"start": start[:16] if isinstance(start, str) else None, "minutes": task.get("duration_min")}


def _rename_answer(case: Case, ai: WatchingAI, config: Config, deadline: datetime) -> Step:
    """Відповідь під вужчим питанням зміни назви (rename-narrow-name): той самий `actions.parse_answer`."""
    value = case.input
    now = datetime.fromisoformat(value["now"])
    return actions.parse_answer(value["stage"], case.phrase, dict(value["item"]), now, ai=ai), None


_STEPS: dict[str, Callable[[Case, WatchingAI, Config, datetime], Step]] = {
    "route": _route, "loop": _loop, "when": _when, "plan_answer": _plan_answer,
    "rename_answer": _rename_answer,
}  # fmt: skip


def _times_row(task: dict[str, Any]) -> dict[str, Any]:
    """Поля, які пише `try_answer_when`, у формі рядка `times`."""
    start, end = task.get("start_local"), task.get("end_local")
    return {
        "day": (task.get("constraints") or {}).get("day"),
        "start": str(start)[:16] if start else None,
        "end": str(end)[:16] if end else None,
        "from_now": bool(task.get("from_now")),
    }


def _recording(tool: Tool, called: list[tuple[str, dict[str, Any]]]) -> Tool:
    """Те саме оголошення; `run` записує ім'я й аргументи і відповідає `Reply(ім'я)`."""

    def run(context: ToolContext, args: dict[str, Any]) -> ToolResult:
        called.append((tool.name, dict(args)))
        return ToolResult(Reply(tool.name), tool.name)

    return dataclasses.replace(tool, run=run)


def _no_google() -> Credentials:
    raise RuntimeError("the eval run signs in to no Google account")


def _session() -> Session:
    return Session(account_id="eval-run", google_credentials=_no_google)


def _calendar(now: datetime, zone: str, config: Config) -> GoogleWork:
    google = walker.MemoryGoogle(now, zone=zone)
    return GoogleWork(
        google, call_timeout_s=config.call_timeout_s, deadline=now + timedelta(hours=1), now=lambda: now
    )


def right(case: Case, outcome: Outcome) -> bool:
    """Чи прогін дав очікуване; збій кроку не правильний ніколи."""
    got, expect = outcome.got, case.expect
    if outcome.error is not None or got is None or expect is None:
        return False
    if case.kind == "route":
        return bool(got.get("intent") == expect["intent"])
    if case.kind == "loop":
        return _loop_right(got, expect)
    if case.kind == "plan_answer":
        return _plan_answer_right(got, expect)
    if case.kind == "rename_answer":
        return bool(
            got.get("kind") == expect["kind"]
            and (expect["kind"] != "text" or got.get("text") == expect["text"])
        )
    return _when_right(got, expect)


def _plan_answer_right(got: dict[str, Any], expect: dict[str, Any]) -> bool:
    """Вид, вид правки (коли названо), кожне назване поле (час — до хвилини) і, коли названо, задачі після
    правки (`applied`: те, що побачить мама, хоч яким `op` модель її назвала)."""
    kinds = expect.get("kind_in") or [expect.get("kind")]
    if got.get("kind") not in kinds or (expect.get("op") and got.get("op") != expect["op"]):
        return False
    applied = got.get("applied") or {}
    if any(applied.get(task_id) == "removed" for task_id in expect.get("keep") or []):
        return False
    if got.get("kind") == "add" and expect.get("keep") and "add" not in kinds:
        return False
    if any(applied.get(task_id) != row for task_id, row in (expect.get("applied") or {}).items()):
        return False
    for key, want in (expect.get("fields") or {}).items():
        value = got.get(key)
        if isinstance(want, str) and isinstance(value, str):
            if value[:16] != want[:16]:
                return False
        elif value != want:
            return False
    return True


def _loop_right(got: dict[str, Any], expect: dict[str, Any]) -> bool:
    if expect.get("no_tool") is True:
        return got == {"no_tool": True}
    if got.get("tool") != expect["tool"]:
        return False
    args = got.get("args") or {}
    if any(_text(args.get(key) or "").strip() for key in expect.get("args_empty") or []):
        return False  # rename-narrow-name: без тексту — жодного вигаданого
    return all(_holds(args, key, parts) for key, parts in expect["args_contain"].items())


def _holds(args: dict[str, Any], key: str, parts: list[str]) -> bool:
    """Кожен підрядок (без регістру) — у тексті аргументу `key` (`"*"` — усіх аргументів); ключа немає —
    ні."""
    if key != "*" and key not in args:
        return False
    text = " ".join(_text(v) for v in args.values()) if key == "*" else _text(args[key])
    return all(part.casefold() in text.casefold() for part in parts)


def _text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return " ".join(value)
    return json.dumps(value, ensure_ascii=False)


def _when_right(got: dict[str, Any], expect: dict[str, Any]) -> bool:
    if expect.get("not_answer") is True:
        return got == {"not_answer": True}
    times = got.get("times")
    if not isinstance(times, dict):
        return False
    return all(
        task_id in times and _same_row(times[task_id], row) for task_id, row in expect["times"].items()
    )


def _same_row(got: dict[str, Any], expected: dict[str, Any]) -> bool:
    want = {"day": expected["day"], "start": expected["start"], "end": expected["end"]}
    return {key: got.get(key) for key in want} == want and bool(got.get("from_now")) == expected.get(
        "from_now", False
    )


def run(
    cases: Sequence[Case], ai: WatchingAI, config: Config, runs: int, say: Callable[[str], None]
) -> list[CaseResult]:
    """Коло за колом: у кожному — кожен випадок з очікуваним по порядку; чернетки пропущено."""
    judged = [case for case in cases if case.expect is not None]
    outcomes: list[list[Outcome]] = [[] for _ in judged]
    for round_ in range(1, runs + 1):
        for n, case in enumerate(judged):
            outcomes[n].append(replay(case, ai, config))
        say(f"коло {round_} з {runs}")
    return [CaseResult(case, tuple(done)) for case, done in zip(judged, outcomes, strict=True)]


def record(
    results: Sequence[CaseResult],
    at: datetime,
    commit: str,
    dirty: bool,
    models: dict[str, str],
    base: str | None,
    regressed: Sequence[str],
    wall_seconds: float,
) -> dict[str, Any]:
    """Документ файлу результатів, формат 1."""
    return {
        "format": 1, "at": at.astimezone(UTC).isoformat(), "commit": commit, "dirty": dirty,
        "runs": max((len(r.outcomes) for r in results), default=0), "models": models,
        "wall_seconds": round(wall_seconds, 3), "base": base, "regressions": list(regressed),
        "unjudged": [r.case.id for r in results if r.ok is None],
        "cases": [_case_record(r) for r in results],
    }  # fmt: skip


def _case_record(result: CaseResult) -> dict[str, Any]:
    outcomes = result.outcomes
    return {
        "id": result.case.id, "kind": result.case.kind, "k": result.k, "judged": result.judged,
        "runs": len(outcomes), "ok": result.ok, "seconds": [round(o.seconds, 3) for o in outcomes],
        "got": [o.got for o in outcomes], "error": [o.error for o in outcomes],
    }  # fmt: skip


def file_name(at: datetime, commit: str, dirty: bool, unjudged: bool) -> str:
    marks = ("-dirty" if dirty else "") + ("-unjudged" if unjudged else "")
    return f"{at.astimezone(UTC):%Y%m%dT%H%M%SZ}-{commit[:7]}{marks}.json"


def baseline(directory: Path) -> Path | None:
    """Найновіший за назвою чистий прогін (без `-dirty` і `-unjudged`) чи `None`."""
    if not directory.is_dir():
        return None
    clean = sorted(p.name for p in directory.iterdir() if p.is_file() and CLEAN_NAME.fullmatch(p.name))
    return directory / clean[-1] if clean else None


def regressions(base: dict[str, Any], results: Sequence[CaseResult]) -> list[str]:
    """Id, що тепер `ok` false і в базі були `ok` true чи названі її регресіями (Q7)."""
    was_ok = {c.get("id") for c in base.get("cases", []) if isinstance(c, dict) and c.get("ok") is True}
    named = set(base.get("regressions", []))
    return [r.case.id for r in results if r.ok is False and (r.case.id in was_ok or r.case.id in named)]


def read_base(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise BaseError(f"{path}: не JSON ({exc.__class__.__name__})") from exc
    if not isinstance(value, dict) or value.get("format") != 1:
        raise BaseError(f"{path}: не формат 1")
    if not isinstance(value.get("cases"), list) or not isinstance(value.get("regressions"), list):
        raise BaseError(f"{path}: без cases чи regressions")
    return value


def report(
    results: Sequence[CaseResult], base_name: str | None, regressed: Sequence[str], drafts: int
) -> str:
    """Підсумок прогону для оператора."""
    lines = ["Підсумок за видами:"]
    lines += [
        _kind_line(kind, [r for r in results if r.case.kind == kind]) for kind in KINDS if _of(results, kind)
    ]
    lines += ["", "Випадки:"] + [_case_line(r) for r in results]
    failed = [r for r in results if r.ok is False]
    if failed:
        lines += ["", "Провали:"] + [line for r in failed for line in _failed_lines(r)]
    unjudged = [r for r in results if r.ok is None]
    if unjudged:
        lines += ["", "Не оцінено:"] + [line for r in unjudged for line in _unjudged_lines(r)]
    lines += ["", f"База: {base_name}" if base_name else "Порівняти нема з чим — бази немає."]
    lines += [f"Регресії: {', '.join(regressed)}" if regressed else "Регресій немає."]
    total = sum(o.seconds for r in results for o in r.outcomes)
    lines += [f"Пропущено чернеток: {drafts}", f"Увесь час прогону: {total:.1f} с"]
    return "\n".join(lines)


def _of(results: Sequence[CaseResult], kind: str) -> bool:
    return any(r.case.kind == kind for r in results)


def _kind_line(kind: str, results: list[CaseResult]) -> str:
    seconds = sorted(o.seconds for r in results for o in r.outcomes)
    good = sum(1 for r in results if r.ok is True)
    unjudged = sum(1 for r in results if r.ok is None)
    failures = sum(1 for r in results for o in r.outcomes if o.error is not None)
    p50, p90 = _nearest_rank(seconds, 50), _nearest_rank(seconds, 90)
    return (
        f"{kind}: {good}/{len(results)}, не оцінено {unjudged}, збоїв моделі {failures}, "
        f"p50 {p50:.1f} с, p90 {p90:.1f} с"
    )


def _nearest_rank(ordered: list[float], percent: int) -> float:
    """Найближчий ранг: ⌈P/100·N⌉-й з упорядкованих; немає замірів — 0.0."""
    if not ordered:
        return 0.0
    return ordered[max(1, math.ceil(percent / 100 * len(ordered))) - 1]


def _case_line(result: CaseResult) -> str:
    failures = sum(1 for o in result.outcomes if o.error is not None)
    return f"{result.k}/{result.judged} {result.case.id}" + (f", збоїв {failures}" if failures else "")


def _failed_lines(result: CaseResult) -> list[str]:
    expect = json.dumps(result.case.expect, ensure_ascii=False)
    lines = [f"- {result.case.id} «{result.case.phrase}» — очікувано {expect}"]
    for n, o in enumerate(result.outcomes, start=1):
        said = f", відповідь «{o.said}»" if o.said else ""
        lines.append(f"  прогін {n}: got {json.dumps(o.got, ensure_ascii=False)}, error {o.error}{said}")
    return lines


def _unjudged_lines(result: CaseResult) -> list[str]:
    errors = ", ".join(str(o.error) for o in result.outcomes)
    return [f"- {result.case.id}: error {errors}"]


def main(
    root: Path,
    environ: Mapping[str, str],
    make_client: Callable[[Config], Any],
    git: Callable[[Path], tuple[str, bool]],
    clock: Callable[[], datetime],
    say: Callable[[str], None],
) -> int:
    """Увесь прогін; коди: 0 — чисто, 1 — названо в підсумку, 2 — датасет чи RUNS, 3 — прогін упав."""
    try:
        return _main(root, environ, make_client, git, clock, say)
    except Exception as exc:
        say(f"Прогін упав: {type(exc).__name__}: {exc}")
        return 3


def _main(
    root: Path,
    environ: Mapping[str, str],
    make_client: Callable[[Config], Any],
    git: Callable[[Path], tuple[str, bool]],
    clock: Callable[[], datetime],
    say: Callable[[str], None],
) -> int:
    runs = _runs(environ.get("RUNS", "3"))
    if runs is None:
        say(f"RUNS має бути цілим ≥ 1, а не {environ.get('RUNS')!r}")
        return 2
    try:
        cases = dataset.load(dataset.seed_paths(root) + dataset.local_paths(root)) + dataset.corpus_cases()
    except DatasetError as exc:
        say(str(exc))
        return 2
    folder = root / RESULTS
    base_path = baseline(folder)
    try:
        base = read_base(base_path) if base_path is not None else None
    except BaseError as exc:
        say(f"{exc}. Відкладіть названий файл з теки {folder}, тоді прогін візьме попередню базу.")
        return 3
    commit, dirty = git(root)
    config = _config(environ)
    ai = WatchingAI(lambda: make_client(config), config)
    started = clock()
    results = run(cases, ai, config, runs, say)
    wall = (clock() - started).total_seconds()
    regressed = regressions(base, results) if base is not None else []
    unjudged = any(r.ok is None for r in results)
    base_name = base_path.name if base_path is not None else None
    doc = record(results, started, commit, dirty, _models(config), base_name, regressed, wall)
    _write(folder / file_name(started, commit, dirty, unjudged), doc)
    say(report(results, base_name, regressed, sum(1 for c in cases if c.expect is None)))
    return 1 if regressed or unjudged else 0


def _runs(value: str) -> int | None:
    text = value.strip()
    return int(text) if text.isdecimal() and int(text) >= 1 else None


def _config(environ: Mapping[str, str]) -> Config:
    """`load_config` над регіонами й межами сервера, секрети заглушено: моделі — як на сервері."""
    return load_config(
        {
            "GCP_PROJECT": environ["GCP_PROJECT"], "VERTEX_LOCATION": environ.get("VERTEX_LOCATION", "eu"),
            "FIRESTORE_DATABASE": FIRESTORE_DATABASE, "TTS_ENDPOINT": EU_TTS_ENDPOINT,
            "REGION": "europe-west3",
            "OAUTH_CLIENT_ID": "-", "OAUTH_CLIENT_SECRET": "-", "SESSION_KEY": "-", "SESSION_MAX_AGE_S": "1",
            "LOGIN_MAX_AGE_S": "1", "BASE_URL": "-", "REQUEST_TIMEOUT_S": "60", "CALL_TIMEOUT_S": "15",
        }
    )  # fmt: skip


def _models(config: Config) -> dict[str, str]:
    return {
        task: f"{choice.model}:{choice.thinking_level}" if choice.thinking_level else choice.model
        for task, choice in config.models.items()
    }


def _write(path: Path, doc: dict[str, Any]) -> None:
    """Атомарно: тимчасовий файл у тій самій теці й перейменування."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(temporary, path)
