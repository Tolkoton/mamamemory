"""Test helpers of the slice eval-run: a scripted `google-genai` client behind the real `WatchingAI`, cases of
each kind, outcomes and case results written by hand, base documents, and `eval_run.main` on a `tmp_path`
root with a counting client, a fixed `git` and a fixed clock, guarded so that it never touches the
repository's own `evals/local/results/`.

Written by the slice tester from the sealed contract `.engine/slices/eval-run.md` («Seam (contract)»,
«Hardest seams», «Invariants», «Premise verified»), without the code. The `when` cases are the five rows of
`eval_run_when_fixture.jsonl` (the former seed's, task 501); the answers of `parse_when` are in the form of
`planning.WHEN_ALL_SCHEMA`, as `tests.when_answer_all_world.answer` writes them. Case times are in the past
(19–20 November 2026), so a deadline counted from the case's `now` has already passed.
"""

import json
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from google.genai import errors, types

from mamamemory import dataset
from mamamemory.config import EU_TTS_ENDPOINT, FIRESTORE_DATABASE, Config, load_config
from mamamemory.dataset import Case
from mamamemory.eval_run import CaseResult, Outcome, WatchingAI

REPO = Path(__file__).resolve().parents[1]
REPO_RESULTS = REPO / "evals" / "local" / "results"
BERLIN = "Europe/Berlin"
CASE_NOW = "2026-11-19T09:00:00+00:00"
SHA = "0123456789abcdef0123456789abcdef01234567"
SHA7 = "0123456"


def served(request_timeout_s: int = 60, call_timeout_s: int = 15) -> Config:
    """`load_config` over the server's regions, secrets stubbed (as `scripts/eval_tools.py::_config`)."""
    config = load_config(
        {
            "GCP_PROJECT": "eval-run-tests",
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
    return replace(config, request_timeout_s=request_timeout_s, call_timeout_s=call_timeout_s)


SERVED = served()

# ------------------------------------------------------------------ the scripted google-genai client


def server_error(code: int = 503) -> errors.ServerError:
    status = {500: "INTERNAL", 503: "UNAVAILABLE", 504: "DEADLINE_EXCEEDED"}.get(code, "INTERNAL")
    return errors.ServerError(code, {"error": {"code": code, "message": "server side", "status": status}})


def read_timeout() -> httpx.ReadTimeout:
    return httpx.ReadTimeout("the model did not answer in time")


def text_answer(value: dict[str, Any] | str) -> types.GenerateContentResponse:
    """A model answer whose one text part is `value` (a dict as its JSON text)."""
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=[types.Part(text=text)]))]
    )


def call_answer(*calls: tuple[str, dict[str, Any]]) -> types.GenerateContentResponse:
    """A model answer whose parts are these function calls, in order."""
    parts = [
        types.Part(function_call=types.FunctionCall(id=f"call-{n}", name=name, args=args))
        for n, (name, args) in enumerate(calls)
    ]
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=parts))]
    )


NO_CALL = text_answer("Не знаю, що тут зробити.")


@dataclass
class Sent:
    model: str
    contents: Any
    config: Any
    at: datetime

    @property
    def is_tools(self) -> bool:
        return bool(getattr(self.config, "tools", None))

    def text(self) -> str:
        """The contents as text (a JSON call sends its prompt as a string)."""
        return self.contents if isinstance(self.contents, str) else repr(self.contents)


Step = types.GenerateContentResponse | Exception | Callable[[], types.GenerateContentResponse]
Answer = Callable[[int, Sent], types.GenerateContentResponse]


def _play(step: Step) -> types.GenerateContentResponse:
    if isinstance(step, Exception):
        raise step
    if isinstance(step, types.GenerateContentResponse):
        return step
    return step()


def scripted(*steps: Step) -> Answer:
    """The n-th call plays the n-th step (an exception is raised, a callable is called); later calls replay
    the last step."""

    def answer(n: int, sent: Sent) -> types.GenerateContentResponse:
        return _play(steps[min(n, len(steps) - 1)])

    return answer


def by_kind(json_step: Step, tools_step: Step) -> Answer:
    """A JSON call (route, parse_when) plays `json_step`; a step of the tool loop plays `tools_step`."""

    def answer(n: int, sent: Sent) -> types.GenerateContentResponse:
        return _play(tools_step if sent.is_tools else json_step)

    return answer


def slow(seconds: float, step: Step) -> Callable[[], types.GenerateContentResponse]:
    """The step played after `seconds` of sleep."""

    def play() -> types.GenerateContentResponse:
        time.sleep(seconds)
        return _play(step)

    return play


class FakeModels:
    def __init__(self, answer: Answer, log: list[str] | None = None) -> None:
        self.answer = answer
        self.sent: list[Sent] = []
        self.log = log

    def generate_content(self, *, model: str, contents: Any, config: Any) -> types.GenerateContentResponse:
        sent = Sent(model, contents, config, datetime.now(UTC))
        self.sent.append(sent)
        if self.log is not None:
            self.log.append("call: " + sent.text())
        return self.answer(len(self.sent) - 1, sent)


class FakeClient:
    def __init__(self, answer: Answer, log: list[str] | None = None) -> None:
        self.models = FakeModels(answer, log)


def watching(answer: Answer, config: Config = SERVED) -> tuple[WatchingAI, FakeClient]:
    """The real `WatchingAI` over a scripted client."""
    client = FakeClient(answer)
    return WatchingAI(lambda: client, config), client


# ------------------------------------------------------------------ cases written by hand


def route_case(
    case_id: str = "route-yes",
    phrase: str = "так, записуй",
    expect: dict[str, Any] | None = None,
    *,
    reply_to: dict[str, str] | None = None,
    titles: list[str] | None = None,
    asked: str | None = None,
) -> Case:
    value: dict[str, Any] = {
        "reply_to": {"kind": "plan", "id": "p-1"} if reply_to is None else reply_to,
        "titles": ["подзвонити нотаріусу", "купити ліки"] if titles is None else titles,
        "asked": asked,
    }
    return Case(case_id, "route", phrase, value, {"intent": "yes"} if expect is None else expect, "test")


def draft_route(case_id: str, phrase: str = "чернетка без очікуваного") -> Case:
    value: dict[str, Any] = {"reply_to": None, "titles": [], "asked": None}
    return Case(case_id, "route", phrase, value, None, "test")


ONE_ROW = "Задачі в списку:\n• Купити мило"


def loop_case(
    case_id: str = "loop-no-tool",
    phrase: str = "ну не знаю",
    expect: dict[str, Any] | None = None,
    *,
    exchanges: list[dict[str, Any]] | None = None,
    memory: str | None = dataset.EMPTY_MEMORY,
    now: str = CASE_NOW,
) -> Case:
    value: dict[str, Any] = {
        "memory": memory,
        "exchanges": (
            [{"said": "Покажи задачі", "answered": ONE_ROW, "at": "2026-11-19T08:58:00+00:00"}]
            if exchanges is None
            else exchanges
        ),
        "zone": BERLIN,
        "now": now,
    }
    return Case(case_id, "loop", phrase, value, {"no_tool": True} if expect is None else expect, "test")


def tool_case(case_id: str, tool: str, contain: dict[str, list[str]] | None = None) -> Case:
    return loop_case(case_id, "видали його", {"tool": tool, "args_contain": contain or {}})


def when_case(case_id: str, expect: dict[str, Any]) -> Case:
    """A `when` case on the seed's three-task draft with this expectation."""
    seed = seed_when("owner-twelve-thirty")
    return Case(case_id, "when", "12:30", seed.input, expect, "test")


WHEN_FIXTURE = Path(__file__).with_name("eval_run_when_fixture.jsonl")
"""The five `when` rows the eval-run tests replay — copied from the former seed `evals/when.jsonl` when task
501 (owner 2026-12-03) emptied the seed: a fixture of the step replay, not a case of the eval dataset."""


def seed_when(case_id: str) -> Case:
    """A `when` row of the fixture by its id."""
    found = [c for c in dataset.load([WHEN_FIXTURE]) if c.id == case_id]
    assert found, f"{WHEN_FIXTURE.name} has no case {case_id}"
    return found[0]


def instant(value: str) -> datetime:
    return datetime.fromisoformat(value)


# ------------------------------------------------------------------ the answers of parse_when, by hand

# The owner's answer of 20 November 2026 (12:35:41 Berlin): t1 from now to 13:15, t2 13:00–15:00,
# t3 15:00–18:00.
THREE_TASKS_ANSWER: dict[str, Any] = {
    "is_answer": True,
    "day": "2026-11-20",
    "start_local": "2026-11-20T12:35",
    "end_local": "2026-11-20T13:15",
    "from_now": True,
    "others": [
        {
            "task_id": "t2",
            "day": "2026-11-20",
            "start_local": "2026-11-20T13:00",
            "end_local": "2026-11-20T15:00",
            "from_now": False,
        },
        {
            "task_id": "t3",
            "day": "2026-11-20",
            "start_local": "2026-11-20T15:00",
            "end_local": "2026-11-20T18:00",
            "from_now": False,
        },
    ],
}
TOMORROW_AT_NINE_ANSWER: dict[str, Any] = {
    "is_answer": True,
    "day": "2026-11-21",
    "start_local": "2026-11-21T09:00",
    "end_local": None,
    "from_now": False,
    "others": [],
}


def row(day: str | None, start: str | None, end: str | None, from_now: bool = False) -> dict[str, Any]:
    """One task of `got["times"]`."""
    return {"day": day, "start": start, "end": end, "from_now": from_now}


# ------------------------------------------------------------------ outcomes and case results by hand


def outcome(
    got: dict[str, Any] | None, error: str | None = None, seconds: float = 1.0, said: str | None = None
) -> Outcome:
    return Outcome(got=got, seconds=seconds, error=error, said=said)


YES = {"intent": "yes"}
NO = {"intent": "no"}
NO_TOOL: dict[str, Any] = {"no_tool": True}
HELP: dict[str, Any] = {"tool": "help", "args": {}}


def result(case: Case, *outcomes: Outcome) -> CaseResult:
    return CaseResult(case=case, outcomes=tuple(outcomes))


def route_result(case_id: str, *marks: str, seconds: float = 1.0) -> CaseResult:
    """A route case expecting `yes` with runs marked R (right), W (wrong) or F (a failure: no got)."""
    by_mark = {"R": (YES, None), "W": (NO, None), "F": (None, "ServerError")}
    return result(route_case(case_id), *(outcome(by_mark[m][0], by_mark[m][1], seconds) for m in marks))


# ------------------------------------------------------------------ base documents by hand


def base_case(case_id: str, ok: bool | None, kind: str = "route") -> dict[str, Any]:
    judged = 0 if ok is None else 1
    return {
        "id": case_id,
        "kind": kind,
        "k": 1 if ok else 0,
        "judged": judged,
        "runs": 1,
        "ok": ok,
        "seconds": [1.0],
        "got": [None if ok is None else (YES if ok else NO)],
        "error": ["ServerError" if ok is None else None],
    }


def base_doc(cases: list[tuple[str, bool | None]], regressions: list[str] | None = None) -> dict[str, Any]:
    """A results document of format 1 with these (id, ok) cases and these regressions."""
    return {
        "format": 1,
        "at": "2026-11-20T08:00:00+00:00",
        "commit": "abcdef0123456789abcdef0123456789abcdef01",
        "dirty": False,
        "runs": 1,
        "models": {"route": "gemini-3.5-flash-lite"},
        "wall_seconds": 12.0,
        "base": None,
        "regressions": list(regressions or []),
        "unjudged": [cid for cid, ok in cases if ok is None],
        "cases": [base_case(cid, ok) for cid, ok in cases],
    }


def write_json(path: Path, value: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    return path


# ------------------------------------------------------------------ eval_run.main on a tmp_path root


def dataset_row(
    case_id: str, kind: str, expect: dict[str, Any] | None, phrase: str = "так"
) -> dict[str, Any]:
    """A lawful row of a seed file of kind `route` or `loop`."""
    if kind == "route":
        value: dict[str, Any] = {"reply_to": None, "titles": [], "asked": None}
    else:
        value = {"memory": None, "exchanges": [], "zone": BERLIN, "now": CASE_NOW}
    return {"id": case_id, "kind": kind, "phrase": phrase, "input": value, "expect": expect, "source": "test"}


def write_rows(path: Path, *rows: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return path


def a_seed(root: Path) -> None:
    """`root/evals/seed.jsonl`: a route case expecting `yes` (the fake answers `other`: wrong) and a loop case
    expecting no tool (the fake calls none: right)."""
    write_rows(
        root / "evals" / "seed.jsonl",
        dataset_row("seed-route", "route", {"intent": "yes"}),
        dataset_row("seed-loop", "loop", {"no_tool": True}, "ну не знаю"),
    )


def results_dir(root: Path) -> Path:
    return root / "evals" / "local" / "results"


def answering() -> Answer:
    """Every JSON call answers `{"intent": "other"}`; every step of the loop calls no tool."""
    return by_kind(text_answer({"intent": "other"}), NO_CALL)


def failing() -> Answer:
    """Every call raises a Vertex 5xx."""
    return scripted(server_error(503))


ENVIRON: dict[str, str] = {"GCP_PROJECT": "eval-run-tests", "VERTEX_LOCATION": "eu", "RUNS": "1"}


def clock_at(value: datetime) -> Callable[[], datetime]:
    return lambda: value


def git_says(commit: str = SHA, dirty: bool = False) -> Callable[[Path], tuple[str, bool]]:
    def git(root: Path) -> tuple[str, bool]:
        return commit, dirty

    return git


@dataclass
class MainRun:
    code: int
    said: list[str]
    client: FakeClient
    configs: list[Config] = field(default_factory=list)

    @property
    def calls(self) -> int:
        return len(self.client.models.sent)

    def text(self) -> str:
        return "\n".join(self.said)


def snapshot(directory: Path) -> list[tuple[str, int, int]] | None:
    """Every entry of the directory: (name, size, mtime_ns); `None` when there is no directory."""
    if not directory.exists():
        return None
    return sorted((p.name, p.stat().st_size, p.stat().st_mtime_ns) for p in directory.iterdir())


@contextmanager
def repository_untouched() -> Iterator[None]:
    """The repository's own `evals/local/results/` is the same after the block as before it."""
    before = snapshot(REPO_RESULTS)
    yield
    after = snapshot(REPO_RESULTS)
    assert after == before, f"the repository's evals/local/results changed: {before} -> {after}"


def run_main(
    root: Path,
    answer: Answer,
    *,
    environ: Mapping[str, str] | None = None,
    git: Callable[[Path], tuple[str, bool]] | None = None,
    at: datetime = datetime(2026, 11, 21, 10, 0, 0, tzinfo=UTC),
) -> MainRun:
    """`eval_run.main` on `root` with a counting client, a fixed git and a fixed clock; the repository's own
    results folder is checked untouched."""
    from mamamemory import eval_run

    client = FakeClient(answer)
    said: list[str] = []
    configs: list[Config] = []

    def make_client(config: Config) -> Any:
        configs.append(config)
        return client

    with repository_untouched():
        code = eval_run.main(
            root,
            dict(ENVIRON if environ is None else environ),
            make_client,
            git or git_says(),
            clock_at(at),
            said.append,
        )
    return MainRun(code, said, client, configs)


def read_doc(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(value, dict), f"{path.name} is not a JSON object"
    return value


def case_ids(doc: dict[str, Any]) -> list[str]:
    return [str(c["id"]) for c in doc["cases"]]
