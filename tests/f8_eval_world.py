"""Test helpers of the F8 integration tests (block f8-eval, `.engine/architecture/feature/f8-eval.md`): the
whole server over a model that answers by what it is asked, the journal that keeps the server's turn lines
as Cloud Logging entries and answers the export's filters, the export into a `tmp_path` root, the agent's
`expect` written into a drafts file, and the replay of a case on the same model.

Written by the slice tester from the feature artifact («Acceptance criteria», «Inter-slice contracts»,
«Integration exit criterion») and the public signatures of `trace`, `trace_export`, `dataset` and
`eval_run`, without the code.

- The model (`Oracle`) is deterministic the way a replay needs it to be. On the server it answers from a
  script — a JSON task answers `answers[<task>]`, a step of the tool loop the next planned function call
  (nothing planned: an empty text) — and remembers each answer under what it was asked: the model, the
  contents, the system instruction, the declared tools and the answer's schema. Replaying, it gives a request
  it was asked before the same answer and raises `Unseen` on any other. So a replay reaches the server's
  decision only when it puts the same question to the model as the server did.
- Every model task `t` is the model `m-t`, as in `tests.turn_trace_world`.
- `NOW` is Monday 10 November 2036, 10:07 Berlin (09:07Z); every message moves the server's clock one
  minute on, so the lines' `at` follow the order the messages were sent in.
- The journal gives entries newest write first, as `gcloud logging read` does.
"""

import copy
import json
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

import httpx
import pytest
from fastapi.testclient import TestClient
from google.genai import types
from google.oauth2.credentials import Credentials

from mamamemory import access, assistant, eval_run, planning, trace_export, walker
from mamamemory.access import Session
from mamamemory.config import DEFAULT_MODELS, SCOPES, Config, ModelChoice
from mamamemory.dataset import Case
from mamamemory.eval_run import Outcome, WatchingAI
from mamamemory.http.app import create_app
from mamamemory.integrations.ai import AI
from mamamemory.integrations.google_auth import GoogleAuth, Tokens
from mamamemory.integrations.google_work import GoogleWork
from mamamemory.integrations.store import InMemoryStore
from mamamemory.replies import Question
from tests.f6_close_world import LiveGoogle
from tests.f6_close_world import task as google_task
from tests.f6_tools_world import FLAG, NOW
from tests.several_tasks_world import TasksAI
from tests.several_tasks_world import task as draft_task
from tests.test_one_task_http import MAMA, SUB, FakeGoogle
from tests.test_one_task_http import Clock as AppClock
from tests.test_one_task_planning import make_config
from tests.trace_export_world import OTHERS_RE, TURNS_RE, read_jsonl, repo_local, write_accounts
from tests.turn_trace_world import CountingCalendar, turns
from tests.when_answer_all_world import answer as when_answer

MODEL_PREFIX = "m-"
OWNER = SUB
"""The owner's Google `sub` (digits only); the accounts file names it."""
OTHER = "2000000000000000002"
"""Another person's Google `sub`; the accounts file does not name it."""
WALKER = walker.WALKER_ACCOUNT
TITLE = "подзвонити нотаріусу"
ZONE = "Europe/Berlin"
EXPORT_AT = NOW + timedelta(hours=2)
"""The export's `clock()`: two hours after the first message."""
REMINDER = "Є траси акаунтів поза переліком — перед читанням переглянути доступ (F8 Deferred: маскування)"
FIELDS = {
    "event",
    "at",
    "revision",
    "account",
    "conversation",
    "message_id",
    "text",
    "path",
    "context_cut",
    "intent",
    "tools",
    "reply",
    "calls",
    "seconds",
}
"""The fields of `TurnTrace` the feature's «S1 → S4» line names."""


def mid(n: int) -> str:
    """A message id as the web client makes them: 32 hex digits; ids sort as their numbers."""
    return f"{n:032x}"


def mark(at: datetime) -> str:
    return at.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


# ------------------------------------------------------------------ the model that answers by its request


class Unseen(Exception):
    """The replay asked the model what the server never asked it."""


def _plain(value: Any) -> Any:
    """What was sent to the model, as plain JSON values."""
    if value is None or isinstance(value, str | int | float | bool):
        return value
    if isinstance(value, list | tuple):
        return [_plain(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    dump = getattr(value, "model_dump", None)
    if callable(dump):
        return _plain(dump(mode="json", exclude_none=True))
    return repr(value)


def _config_of(config: Any) -> Any:
    if isinstance(config, dict):
        return types.GenerateContentConfig.model_validate(config)
    return config


def request_key(model: str, contents: Any, config: Any) -> str:
    """Everything the model sees of one request: its model, contents, system, tools and answer schema."""
    seen = {
        "model": model,
        "contents": _plain(contents),
        "system": _plain(getattr(config, "system_instruction", None)),
        "tools": _plain(getattr(config, "tools", None)),
        "schema": _plain(getattr(config, "response_schema", None)),
        "json_schema": _plain(getattr(config, "response_json_schema", None)),
        "mime": getattr(config, "response_mime_type", None),
    }
    return json.dumps(seen, ensure_ascii=False, sort_keys=True)


def text_answer(value: dict[str, Any] | str) -> types.GenerateContentResponse:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=[types.Part(text=text)]))]
    )


def call_answer(name: str, args: dict[str, Any], n: int) -> types.GenerateContentResponse:
    part = types.Part(function_call=types.FunctionCall(id=f"call-{n}", name=name, args=args))
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=[part]))]
    )


class Oracle:
    """The stand-in `google-genai` client (see the module's note)."""

    def __init__(self) -> None:
        self.models = self
        self.answers: dict[str, dict[str, Any]] = {"route": {"intent": "other"}}
        self.planned: list[tuple[str, dict[str, Any]]] = []
        self.fail_once: dict[str, list[Exception]] = {}
        self.fail_always: dict[str, Exception] = {}
        self.remembered: dict[str, types.GenerateContentResponse] = {}
        self.replaying = False
        self.unseen: list[str] = []
        self.calls = 0

    def plan(self, name: str, args: dict[str, Any]) -> None:
        """The next step of the tool loop calls `name` with `args`."""
        self.planned.append((name, args))

    def replay_mode(self) -> None:
        self.replaying = True
        self.unseen.clear()

    def generate_content(self, *args: Any, **kwargs: Any) -> types.GenerateContentResponse:
        model = str(kwargs.get("model", args[0] if args else ""))
        contents = kwargs.get("contents", args[1] if len(args) > 1 else None)
        config = _config_of(kwargs.get("config", args[2] if len(args) > 2 else None))
        task_name = model.removeprefix(MODEL_PREFIX)
        key = request_key(model, contents, config)
        self.calls += 1
        if self.replaying:
            if key not in self.remembered:
                self.unseen.append(key)
                raise Unseen(task_name)
            return self.remembered[key]
        if task_name in self.fail_always:
            raise self.fail_always[task_name]
        queue = self.fail_once.get(task_name)
        if queue:
            raise queue.pop(0)
        if getattr(config, "tools", None):
            if self.planned:
                name, call_args = self.planned.pop(0)
                response = call_answer(name, call_args, self.calls)
            else:
                response = text_answer("")
        else:
            response = text_answer(self.answers.get(task_name, {}))
        self.remembered[key] = response
        return response


# ------------------------------------------------------------------ the server


def loop_config() -> Config:
    """The test config with Google Tasks on and every task its own model `m-<task>`."""
    return replace(
        make_config(),
        use_tasks=True,
        models={name: ModelChoice(MODEL_PREFIX + name) for name in DEFAULT_MODELS},
    )


def router_config() -> Config:
    """The test config without Google Tasks, every task its own model `m-<task>`."""
    return replace(make_config(), models={name: ModelChoice(MODEL_PREFIX + name) for name in DEFAULT_MODELS})


class Server:
    """The whole app with the real `AI` over `Oracle`. `tools` — the accounts' tools mode is on and Google is
    `LiveGoogle(tasks)` (the tool loop's world); otherwise the router answers and the calendar is the
    counting Calendar-and-Tasks fake (the «коли?» world). Every account of `accounts` has its Google tokens
    and has seen the guide; the first is signed in."""

    def __init__(
        self,
        *,
        tools: bool,
        tasks: Sequence[dict[str, Any]] = (),
        accounts: Sequence[str] = (OWNER,),
    ) -> None:
        self.config = loop_config() if tools else router_config()
        self.store = InMemoryStore()
        self.model = Oracle()
        self.ai = AI(lambda: self.model, self.config)
        if tools:
            self.google: LiveGoogle | None = LiveGoogle(list(tasks), [])
            self.work: GoogleWork = self.google.work()
        else:
            self.google = None
            self.work = cast(GoogleWork, CountingCalendar())
        self.clock = AppClock(NOW)
        for account in accounts:
            self.store.set(
                account,
                access.TOKENS_PATH,
                access.tokens_document(
                    Tokens(
                        access_token="at-1", refresh_token="rt-1", id_token="idt-1", scopes=frozenset(SCOPES)
                    ),
                    NOW,
                ),
            )
            self.store.set(account, assistant.GUIDE_PATH, {"shown": "2036-11-01T09:00:00+00:00"})
            self.store.set(account, FLAG, {"on": tools})
        app = create_app(
            self.config,
            self.store,
            cast(GoogleAuth, FakeGoogle()),
            self.clock,
            ai=self.ai,
            calendar=lambda session, started: self.work,
        )
        self.client = TestClient(
            app, base_url="https://testserver", follow_redirects=False, raise_server_exceptions=False
        )
        self.account = accounts[0]
        self.sign_in(self.account)

    def sign_in(self, account: str) -> None:
        self.account = account
        self.client.cookies.set(
            "mm_session", access.session_cookie_value(account, MAMA, NOW, key=self.config.session_key)
        )

    def session(self) -> Session:
        return Session(account_id=self.account, google_credentials=lambda: Credentials("at-test"))

    def post(
        self,
        text: str,
        message_id: str,
        reply_to: Question | dict[str, Any] | None = None,
        conversation: str | None = None,
    ) -> httpx.Response:
        self.clock.at = self.clock.at + timedelta(minutes=1)
        body: dict[str, Any] = {"text": text, "reply_to": None, "message_id": message_id}
        if isinstance(reply_to, Question):
            body["reply_to"] = {"kind": reply_to.kind, "id": reply_to.id, "fingerprint": reply_to.fingerprint}
        elif reply_to is not None:
            body["reply_to"] = {
                "kind": reply_to["kind"],
                "id": reply_to["id"],
                "fingerprint": reply_to.get("fingerprint"),
            }
        if conversation is not None:
            body["conversation"] = conversation
        resp: httpx.Response = self.client.post("/api/message", json=body)
        return resp

    def message(
        self,
        text: str,
        message_id: str,
        reply_to: Question | dict[str, Any] | None = None,
        conversation: str | None = None,
    ) -> dict[str, Any]:
        resp = self.post(text, message_id, reply_to, conversation)
        assert resp.status_code == 200, resp.text
        answer: dict[str, Any] = resp.json()
        return answer

    def ask_when(self) -> Question:
        """A draft of one task without its time is put to the signed-in account (the task parse is a
        stand-in, not the model): the open question is «коли?»."""
        reply = planning.start(
            self.session(),
            f"додай задачу {TITLE}",
            ai=cast(AI, TasksAI(draft_task(TITLE, duration_min=None))),
            calendar=self.work,
            store=self.store,
            now=self.clock.at,
            config=self.config,
            week=False,
        )
        assert reply.question is not None and reply.question.kind == "when", reply
        return reply.question

    def draft(self) -> dict[str, Any] | None:
        """The signed-in account's `plans/current` as the store holds it now (a copy)."""
        return copy.deepcopy(self.store.get(self.account, planning.DRAFT_PATH))


def lines_of(capture: pytest.CaptureFixture[str]) -> list[dict[str, Any]]:
    """The turn lines printed since the last read."""
    return turns(capture.readouterr())


def line_of(capture: pytest.CaptureFixture[str], message_id: str) -> dict[str, Any]:
    """The one turn line printed since the last read, of this message."""
    printed = lines_of(capture)
    assert [line["message_id"] for line in printed] == [message_id], printed
    return printed[0]


# ------------------------------------------------------------------ the journal and the export


def _instant(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


@dataclass
class Journal:
    """The bucket `mamamemory-turns` as `gcloud logging read` answers it: every turn line is the
    `jsonPayload` of an entry whose `timestamp` is the end of its request (`at` + `seconds`)."""

    entries: list[dict[str, Any]]
    filters: list[str]
    gcloud_calls: list[list[str]]

    @classmethod
    def of(cls, *lines: dict[str, Any]) -> "Journal":
        journal = cls([], [], [])
        journal.add(*lines)
        return journal

    def add(self, *lines: dict[str, Any]) -> None:
        for line in lines:
            end = _instant(str(line["at"])) + timedelta(seconds=float(line["seconds"]))
            n = len(self.entries)
            self.entries.append(
                {
                    "insertId": f"entry-{n}",
                    "jsonPayload": copy.deepcopy(line),
                    "labels": {"instanceId": "instance-1"},
                    "logName": "projects/pocket-lawyer-431614/logs/run.googleapis.com%2Fstdout",
                    "resource": {"type": "cloud_run_revision", "labels": {"service_name": "mamamemory"}},
                    "timestamp": end.astimezone(UTC).isoformat().replace("+00:00", "Z"),
                }
            )

    def matching(self, filter: str) -> list[dict[str, Any]]:
        """The entries the filter of the contract's form selects, newest write first."""
        self.filters.append(filter)
        listed = TURNS_RE.fullmatch(filter)
        others = OTHERS_RE.fullmatch(filter)
        found = listed or others
        assert found is not None, f"not a filter of the contract's form: {filter}"
        since = _instant(found.group(1))
        ids = set(json.loads("[" + found.group(2).replace(" OR ", ",") + "]"))
        chosen = [
            e
            for e in self.entries
            if _instant(e["timestamp"]) >= since
            and (e["jsonPayload"]["account"] in ids) == (listed is not None)
        ]
        return sorted(chosen, key=lambda e: _instant(e["timestamp"]), reverse=True)

    def read_turns(self, filter: str) -> list[dict[str, Any]]:
        return [copy.deepcopy(e["jsonPayload"]) for e in self.matching(filter)]

    def read_ids(self, filter: str) -> list[str]:
        return [str(e["jsonPayload"]["account"]) for e in self.matching(filter)]

    def gcloud(self, args: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        """`subprocess.run` of `gcloud logging read FILTER … --format=…` on this journal."""
        self.gcloud_calls.append(list(args))
        assert args[:3] == ["gcloud", "logging", "read"], args
        form = next(a.removeprefix("--format=") for a in args if a.startswith("--format="))
        chosen = self.matching(args[3])
        if form == "json":
            out = json.dumps(chosen, ensure_ascii=False)
        else:
            assert form == "value(jsonPayload.account)", form
            out = "".join(f"{e['jsonPayload']['account']}\n" for e in chosen)
        return subprocess.CompletedProcess(args, 0, out, "")


@dataclass
class Export:
    code: int
    said: list[str]
    root: Path
    mark: str

    def text(self) -> str:
        return "\n".join(self.said)

    @property
    def turns_file(self) -> Path:
        return self.root / "evals" / "local" / "turns" / f"turns-{self.mark}.jsonl"

    @property
    def drafts_file(self) -> Path:
        return self.root / "evals" / "local" / f"drafts-{self.mark}.jsonl"

    def rows(self) -> list[dict[str, Any]]:
        return read_jsonl(self.turns_file)

    def flags(self) -> dict[str, list[str]]:
        """The flags of every row of the turns file, by message id, each list sorted."""
        return {str(row["message_id"]): sorted(row["flags"]) for row in self.rows()}


def export(
    root: Path,
    journal: Journal,
    *,
    draft: Sequence[str] = (),
    at: datetime = EXPORT_AT,
    accounts: Sequence[str] = (OWNER,),
    read_turns: Callable[[str], list[dict[str, Any]]] | None = None,
    read_ids: Callable[[str], list[str]] | None = None,
) -> Export:
    """`trace_export.main` on `root` (its accounts file names `accounts`; `walker` is always listed) over
    the journal; `DAYS` 7, `DRAFT` the `draft` ids. The repository's own `evals/local/` is checked
    untouched."""
    write_accounts(root, *(f"{account} власник 2036-11-10" for account in accounts))
    (root / "evals" / "local" / "turns").mkdir(parents=True, exist_ok=True)
    environ: dict[str, str] = {"DAYS": "7"}
    if draft:
        environ["DRAFT"] = ",".join(draft)
    said: list[str] = []
    before = repo_local()
    code = trace_export.main(
        root,
        environ,
        read_turns or journal.read_turns,
        read_ids or journal.read_ids,
        lambda: at,
        said.append,
    )
    assert repo_local() == before, "a test run wrote into the repository's own evals/local/"
    return Export(code, said, root, mark(at))


def complete(path: Path, expects: Mapping[str, dict[str, Any]]) -> None:
    """The agent writes `expect` into the drafts of these ids; every other line stays as it was."""
    lines = path.read_text(encoding="utf-8").splitlines()
    done: list[str] = []
    for line in lines:
        if line.strip():
            row = json.loads(line)
            if row["id"] in expects:
                row["expect"] = expects[row["id"]]
                line = json.dumps(row, ensure_ascii=False)
        done.append(line)
    path.write_text("".join(f"{line}\n" for line in done), encoding="utf-8")


def replay(server: Server, case: Case) -> Outcome:
    """One replay of the case on the server's own model, now answering only what it was asked before."""
    server.model.replay_mode()
    ai = WatchingAI(lambda: server.model, server.config)
    return eval_run.replay(case, ai, server.config)


def steps_of(line: dict[str, Any]) -> list[str]:
    return [str(entry["step"]) for entry in line["path"]]


def step_named(line: dict[str, Any], name: str) -> dict[str, Any]:
    found = [entry for entry in line["path"] if entry["step"] == name]
    assert len(found) == 1, (name, line["path"])
    entry: dict[str, Any] = found[0]
    return entry


# ------------------------------------------------------------------ the three replies of the feature's tracer


@dataclass
class Scene:
    """A run of the server: every turn line it printed, in order (the last one is the reply the scene is
    about), and `plans/current` as it was before that reply (`None` where no draft was open)."""

    server: Server
    lines: list[dict[str, Any]]
    before: dict[str, Any] | None = None
    body: dict[str, Any] | None = None

    @property
    def line(self) -> dict[str, Any]:
        return self.lines[-1]

    @property
    def message_id(self) -> str:
        return str(self.line["message_id"])


def when_scene(capture: pytest.CaptureFixture[str], n: int = 1) -> Scene:
    """The answer «завтра о дев'ятій» to «коли?»: the model reads 2036-11-11, 09:00–10:00."""
    server = Server(tools=False)
    question = server.ask_when()
    before = server.draft()
    server.model.answers["parse_when"] = when_answer(
        day="2036-11-11", start_local="2036-11-11T09:00", end_local="2036-11-11T10:00"
    )
    capture.readouterr()
    body = server.message("завтра о дев'ятій", mid(n), reply_to=question, conversation="c-when")
    return Scene(server, [line_of(capture, mid(n))], before, body)


LIST_TEXT = "Задачі в списку:\n• aSXSA\n• Купити ліки"


def loop_scene(capture: pytest.CaptureFixture[str], n: int = 2) -> Scene:
    """«які в мене задачі?» answered by the list, then «видали його» in the same conversation: the model
    calls `tasks_delete` for «Купити ліки». The lines of both replies; `line` is the second."""
    server = Server(tools=True, tasks=[google_task("t-1", "aSXSA"), google_task("t-2", "Купити ліки")])
    capture.readouterr()
    server.model.plan("tasks_list", {})
    listed = server.message("які в мене задачі?", mid(n), conversation="c-loop")
    assert listed["text"] == LIST_TEXT, listed
    first = line_of(capture, mid(n))
    server.model.plan("tasks_delete", {"title": "Купити ліки"})
    asked = server.message("видали його", mid(n + 1), conversation="c-loop")
    assert asked["text"] == "Видалити задачу «Купити ліки»?", asked
    return Scene(server, [first, line_of(capture, mid(n + 1))], None, asked)


def route_scene(capture: pytest.CaptureFixture[str], n: int = 4) -> Scene:
    """«ну не знаю» under «коли?»: the model reads no answer in it, and the router reads `other`."""
    server = Server(tools=False)
    question = server.ask_when()
    before = server.draft()
    server.model.answers["parse_when"] = when_answer(is_answer=False)
    server.model.answers["route"] = {"intent": "other"}
    capture.readouterr()
    body = server.message("ну не знаю", mid(n), reply_to=question, conversation="c-route")
    return Scene(server, [line_of(capture, mid(n))], before, body)


def asked_the_same(server: Server) -> None:
    """The replay put to the model only requests the server had put to it."""
    unseen = server.model.unseen
    assert unseen == [], (
        f"the replay asked the model {len(unseen)} request(s) the server never did: {unseen[0][:600]}"
    )
