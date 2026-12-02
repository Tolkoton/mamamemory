"""Integration tests of the feature f8-eval (`.engine/architecture/feature/f8-eval.md`), its one block: a test
for every line of «Inter-slice contracts» and for every acceptance criterion, across the four slices — the
server's turn line (turn-trace), the export, its flags and its drafts (trace-candidates), the case and the
dataset (eval-cases), the replay and the run (eval-run) — and the feature's tracer: three replies of the
owner become three cases that replay to the server's own decision.

Written by the slice tester from the feature artifact and the public signatures, without the code. The world
is `tests.f8_eval_world`: the server is the whole app over a model that answers by what it is asked (so a
replay reaches the server's decision only when it asks the model the same), the journal holds the printed
lines as Cloud Logging entries, the export runs on a `tmp_path` root. Expected values are written by hand;
where the replay is compared with the server, the server's decision is read from what the server did (its
line, its store), as the agent writes `expect` from it.
"""

import copy
import importlib.util
import subprocess
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from mamamemory import assistant, dataset, eval_run
from mamamemory.config import DEFAULT_MODELS, ModelChoice
from mamamemory.dataset import Case
from mamamemory.eval_run import WatchingAI
from mamamemory.replies import Question
from tests.eval_run_world import NO_CALL, SHA, FakeClient, Sent, by_kind, git_says, read_doc, run_main, served
from tests.eval_run_world import text_answer as model_text
from tests.f6_close_world import task as gtask
from tests.f6_close_world import text_of
from tests.f6_tools_world import NOW
from tests.f8_eval_world import (
    FIELDS,
    LIST_TEXT,
    OTHER,
    OWNER,
    REMINDER,
    WALKER,
    ZONE,
    Journal,
    Server,
    asked_the_same,
    complete,
    export,
    line_of,
    lines_of,
    loop_scene,
    mid,
    replay,
    route_scene,
    step_named,
    steps_of,
    when_scene,
)
from tests.json_retry_world import server_error
from tests.plan_edit_exits_world import NEW_COMMAND
from tests.when_answer_all_world import answer as when_answer

REPO = Path(__file__).resolve().parents[1]
CANNOT = "Не зрозуміла. Скажіть «що ти вмієш?» — розкажу."
FAILED = "Не вдалося, спробуйте ще раз."
MINUTE = timedelta(minutes=1)


def instant(value: Any) -> datetime:
    """An ISO instant in UTC (`Z` or `+00:00`)."""
    assert isinstance(value, str), value
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    offset = parsed.utcoffset()
    assert offset is not None and offset.total_seconds() == 0, value
    return parsed


def by_id(cases: list[Case]) -> dict[str, Case]:
    found = {case.id: case for case in cases}
    assert len(found) == len(cases), [case.id for case in cases]
    return found


def walker_line(line: dict[str, Any], message_id: str) -> dict[str, Any]:
    """The same reply as the walker service writes it: the same app, the test account `walker` (its sign-in
    lives in the walker service and is not part of these tests)."""
    return copy.deepcopy(line) | {
        "account": WALKER,
        "message_id": message_id,
        "revision": "mamamemory-walker-00013-but",
        "conversation": "c-walker",
    }


# ------------------------------------------------------------------ the tracer (Integration exit criterion)


def test_tracer_a_when_answer_becomes_a_case_that_replays_to_the_servers_task_times(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    scene = when_scene(capsys)
    stored = scene.server.draft()
    assert stored is not None
    (asked,) = stored["tasks"]
    task_id = str(asked["task_id"])
    # What the server decided: the task on Tuesday 11 November, 09:00–10:00 Berlin.
    assert asked["constraints"]["day"] == "2036-11-11"
    assert str(asked["start_local"]).startswith("2036-11-11T09:00")
    assert str(asked["end_local"]).startswith("2036-11-11T10:00")
    assert steps_of(scene.line) == ["short"]

    done = export(tmp_path, Journal.of(*scene.lines), draft=[scene.message_id])
    assert done.code == 0, done.text()
    (drafted,) = dataset.load(dataset.local_paths(tmp_path))
    assert (drafted.id, drafted.kind, drafted.expect) == (f"trace-{scene.message_id}", "when", None)

    times = {task_id: {"day": "2036-11-11", "start": "2036-11-11T09:00", "end": "2036-11-11T10:00"}}
    complete(done.drafts_file, {drafted.id: {"times": times}})
    (case,) = dataset.load(dataset.local_paths(tmp_path))
    outcome = replay(scene.server, case)

    asked_the_same(scene.server)
    assert outcome.error is None, outcome
    assert outcome.got == {
        "times": {
            task_id: {
                "day": "2036-11-11",
                "start": "2036-11-11T09:00",
                "end": "2036-11-11T10:00",
                "from_now": False,
            }
        }
    }
    assert eval_run.right(case, outcome)


def test_tracer_delete_it_after_the_list_becomes_a_case_that_replays_to_the_same_tool_and_args(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    scene = loop_scene(capsys)
    # What the server decided: `tasks_delete` of «Купити ліки», asked before it is done.
    assert scene.line["tools"] == [{"name": "tasks_delete", "args": {"title": "Купити ліки"}}]
    assert steps_of(scene.line) == ["loop"]

    done = export(tmp_path, Journal.of(*scene.lines), draft=[scene.message_id])
    assert done.code == 0, done.text()
    (drafted,) = dataset.load(dataset.local_paths(tmp_path))
    assert (drafted.id, drafted.kind, drafted.phrase, drafted.expect) == (
        f"trace-{scene.message_id}",
        "loop",
        "видали його",
        None,
    )

    complete(
        done.drafts_file, {drafted.id: {"tool": "tasks_delete", "args_contain": {"title": ["купити ліки"]}}}
    )
    (case,) = dataset.load(dataset.local_paths(tmp_path))
    outcome = replay(scene.server, case)

    asked_the_same(scene.server)
    assert outcome.error is None, outcome
    assert outcome.got == {"tool": "tasks_delete", "args": {"title": "Купити ліки"}}
    assert eval_run.right(case, outcome)


def test_tracer_a_non_answer_under_when_becomes_a_route_case_that_replays_to_the_same_intent(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    scene = route_scene(capsys)
    # What the server decided: no answer to «коли?», then the router read `other` — «Не зрозуміла…».
    assert steps_of(scene.line) == ["short", "route"]
    assert scene.line["intent"] == "other"
    assert scene.body is not None and scene.body["text"] == CANNOT

    done = export(tmp_path, Journal.of(*scene.lines))
    assert done.code == 0, done.text()
    assert done.flags() == {scene.message_id: ["not_understood"]}
    (drafted,) = dataset.load(dataset.local_paths(tmp_path))
    assert (drafted.id, drafted.kind, drafted.phrase, drafted.expect) == (
        f"trace-{scene.message_id}",
        "route",
        "ну не знаю",
        None,
    )

    complete(done.drafts_file, {drafted.id: {"intent": "other"}})
    (case,) = dataset.load(dataset.local_paths(tmp_path))
    outcome = replay(scene.server, case)

    asked_the_same(scene.server)
    assert outcome.error is None, outcome
    assert outcome.got == {"intent": "other"}
    assert eval_run.right(case, outcome)


# ------------------------------------------------------------------ Inter-slice contracts


def test_s1_to_s4_the_export_writes_every_server_line_as_it_was_printed_plus_its_flags(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    scenes = [when_scene(capsys, 1), loop_scene(capsys, 2), route_scene(capsys, 4)]
    printed = [line for scene in scenes for line in scene.lines]
    assert [line["message_id"] for line in printed] == [mid(1), mid(2), mid(3), mid(4)]

    done = export(tmp_path, Journal.of(*printed))
    assert done.code == 0, done.text()
    rows = done.rows()
    assert sorted(str(row["message_id"]) for row in rows) == [mid(1), mid(2), mid(3), mid(4)]
    as_printed = {line["message_id"]: line for line in printed}
    for row in rows:
        assert FIELDS <= set(row), sorted(FIELDS - set(row))
        assert row["event"] == "turn"
        assert isinstance(row["flags"], list)
        assert {key: value for key, value in row.items() if key != "flags"} == as_printed[row["message_id"]]


def test_the_step_input_of_every_kind_reaches_the_case_as_the_server_had_it_in_that_moment(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    when = when_scene(capsys, 1)
    loop = loop_scene(capsys, 2)
    # «які в мене задачі?» under the plan the when answer proposed. plan-edit-exits (sealed 2026-11-28):
    # the phrase goes to `planning.answer_plan`; its `parse_edit` reads a new command, so the phrase takes
    # the path without a question — the router gets `reply_to = None` («`None` → `route` з
    # `reply_to = None`»).
    assert when.body is not None and when.body["question"]["kind"] == "plan", when.body
    plan_question = Question(
        when.body["question"]["kind"], when.body["question"]["id"], when.body["question"]["fingerprint"]
    )
    when.server.model.answers["parse_edit"] = NEW_COMMAND
    when.server.model.answers["route"] = {"intent": "tasks"}
    when.server.message("які в мене задачі?", mid(5), reply_to=plan_question, conversation="c-when")
    under_plan = line_of(capsys, mid(5))
    printed = [*when.lines, *loop.lines, under_plan]

    done = export(tmp_path, Journal.of(*printed), draft=[mid(1), mid(3), mid(5)])
    assert done.code == 0, done.text()
    cases = by_id(dataset.load(dataset.local_paths(tmp_path)))

    # `when` — the whole `plans/current` as `try_answer_when` read it, before its write; the zone; now.
    answered = cases[f"trace-{mid(1)}"]
    assert answered.kind == "when"
    assert answered.input["draft"] == when.before
    assert answered.input["zone"] == ZONE
    assert instant(answered.input["now"]) == NOW + MINUTE

    # `loop` — MEMORY.md as the server read it and the exchanges as `recent.exchanges` gave them.
    deleted = cases[f"trace-{mid(3)}"]
    assert deleted.kind == "loop"
    assert deleted.input["memory"] == step_named(loop.line, "loop")["input"]["memory"]
    assert isinstance(deleted.input["memory"], str)
    assert [(e["said"], e["answered"], instant(e["at"])) for e in deleted.input["exchanges"]] == [
        ("які в мене задачі?", LIST_TEXT, NOW + MINUTE)
    ]
    assert deleted.input["zone"] == ZONE
    assert instant(deleted.input["now"]) == NOW + 2 * MINUTE

    # `route` — the reply_to the router got (none: the plan's answer passed the phrase on), its titles and
    # `asked` as the server's route step had them.
    assert [call["type"] for call in under_plan["calls"]][:1] == ["parse_edit"], under_plan["calls"]
    routed_step = step_named(under_plan, "route")["input"]
    assert routed_step["reply_to"] is None, routed_step
    routed = cases[f"trace-{mid(5)}"]
    assert routed.kind == "route"
    assert routed.input["reply_to"] is None
    assert routed.input["titles"] == routed_step["titles"]
    assert routed.input["asked"] == routed_step["asked"]


def test_a_line_over_64_kb_is_cut_to_no_input_and_gives_no_case(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    server = Server(tools=True, tasks=[gtask("t-1", "aSXSA")])
    for n in range(60):
        server.store.set(
            OWNER,
            f"cases/case-{n}",
            {
                "name": f"Справа {n} " + "довга назва " * 10,
                "description": "опис " * 400,
                "created": "2036-11-01T08:00:00+00:00",
                "stale": False,
            },
        )
    server.model.plan("tasks_list", {})
    capsys.readouterr()
    server.message("які в мене задачі?", mid(7), conversation="c-cut")
    line = line_of(capsys, mid(7))
    assert line["context_cut"] is True
    assert [entry["input"] for entry in line["path"]] == [None] * len(line["path"])

    done = export(tmp_path, Journal.of(line), draft=[mid(7)])
    assert done.code == 0, done.text()
    assert [row["message_id"] for row in done.rows()] == [mid(7)]
    assert not done.drafts_file.exists()
    assert dataset.load(dataset.local_paths(tmp_path)) == []
    assert any(mid(7) in said and "context_cut" in said for said in done.said), done.said


def test_s2_to_s4_a_draft_is_a_case_without_expect_from_its_message_that_the_run_skips(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    scenes = [when_scene(capsys, 1), loop_scene(capsys, 2), route_scene(capsys, 4)]
    printed = [line for scene in scenes for line in scene.lines]
    done = export(tmp_path, Journal.of(*printed), draft=[mid(1), mid(3)])
    assert done.code == 0, done.text()

    drafts = by_id(dataset.load(dataset.local_paths(tmp_path)))
    assert sorted(drafts) == [f"trace-{mid(1)}", f"trace-{mid(3)}", f"trace-{mid(4)}"]
    phrases = {mid(1): "завтра о дев'ятій", mid(3): "видали його", mid(4): "ну не знаю"}
    kinds = {mid(1): "when", mid(3): "loop", mid(4): "route"}
    for message_id, phrase in phrases.items():
        case = drafts[f"trace-{message_id}"]
        assert (case.kind, case.phrase, case.expect, case.source) == (
            kinds[message_id],
            phrase,
            None,
            f"trace:{message_id}",
        )

    def no_call(n: int, sent: Sent) -> Any:
        raise AssertionError(f"a draft reached the model: {sent.model}")

    client = FakeClient(no_call)
    said: list[str] = []
    config = served()
    results = eval_run.run(list(drafts.values()), WatchingAI(lambda: client, config), config, 3, said.append)
    assert results == []
    assert client.models.sent == []


def _task_model(sent: Sent) -> str:
    return sent.model.removeprefix("m-")


def factory(client: FakeClient) -> Callable[[], Any]:
    return lambda: client


def test_s2_to_s3_every_seed_case_replays_with_its_input_and_is_judged_by_its_expect() -> None:
    config = replace(served(), models={name: ModelChoice("m-" + name) for name in DEFAULT_MODELS})

    def answer(n: int, sent: Sent) -> Any:
        if sent.is_tools:
            return NO_CALL
        if _task_model(sent) == "parse_when":
            return model_text(when_answer(is_answer=False))
        if _task_model(sent) == "parse_edit":
            return model_text({"kind": "unclear"})
        if _task_model(sent) == "parse_rename":
            return model_text({"kind": "other"})
        return model_text({"intent": "other"})

    cases = dataset.load(dataset.seed_paths(REPO)) + dataset.corpus_cases()
    # plan-edit-exits (sealed 2026-11-28) adds the seed kind `plan_answer` («новий вид `plan_answer` чи
    # наявний `when`»); rename-narrow-name (sealed 2026-12-02) adds `rename_answer` («a new eval kind
    # `rename_answer` (added to `eval_run.KINDS` …)»); every seed case of every kind replays with its input.
    assert {case.kind for case in cases} == {"route", "loop", "when", "plan_answer", "rename_answer"}
    judged: dict[str, bool] = {}
    for case in cases:
        client = FakeClient(answer)
        outcome = eval_run.replay(case, WatchingAI(factory(client), config), config)
        assert outcome.error is None, (case.id, outcome)
        if case.kind == "route":
            assert outcome.got == {"intent": "other"}, (case.id, outcome)
        elif case.kind == "loop":
            assert outcome.got == {"no_tool": True}, (case.id, outcome)
            first = next(sent for sent in client.models.sent if sent.is_tools)
            system = text_of(getattr(first.config, "system_instruction", None))
            assert system == assistant.loop_system(
                case.input["zone"],
                datetime.fromisoformat(case.input["now"]),
                case.input["memory"],
                case.input["exchanges"],
            ), case.id
        elif case.kind == "plan_answer":
            # The phrase under the case's own proposal goes to the one `parse_edit` call; its kind is read.
            assert outcome.got is not None and outcome.got["kind"] == "unclear", (case.id, outcome)
            parsed = [sent for sent in client.models.sent if _task_model(sent) == "parse_edit"]
            assert len(parsed) == 1, (case.id, client.models.sent)
            assert case.phrase in parsed[0].text(), case.id
        elif case.kind == "rename_answer":
            # `parse_answer` on `{stage, item, text}`: a phrase that is neither a stop nor a repeat word goes
            # to the one `parse_rename` call; `other` from it is `{"kind": "other"}`.
            assert outcome.got == {"kind": "other"}, (case.id, outcome)
            parsed = [sent for sent in client.models.sent if _task_model(sent) == "parse_rename"]
            assert len(parsed) == 1, (case.id, client.models.sent)
            assert case.phrase in parsed[0].text(), case.id
        elif outcome.got != {"not_answer": True}:
            # The clock reads some answers without the model: a task's times, in the case's own form.
            assert outcome.got is not None and set(outcome.got) == {"times"}, (case.id, outcome)
            for row in outcome.got["times"].values():
                assert set(row) == {"day", "start", "end", "from_now"}, (case.id, row)
        judged[case.id] = eval_run.right(case, outcome)

    # By hand, from the seed: what a model that hears no answer and calls no tool gets right.
    assert judged["owner-not-an-answer-question"] is True
    assert judged["owner-not-an-answer-new-task"] is True
    assert judged["unrelated"] is True
    assert judged["one-row-card"] is False
    assert judged["unclear-mmm"] is True
    assert judged["spike-add-task"] is False
    assert judged["trace-005-from-11-to-2"] is False
    # rename_answer: correct when `got.kind == expect.kind` — `other` for a new command, not for a text.
    assert judged["rename-answer-9"] is True
    assert judged["rename-answer-27"] is True
    assert judged["rename-answer-1"] is False
    assert judged["rename-answer-18"] is False


# ------------------------------------------------------------------ acceptance criteria


def test_AC1_every_answered_message_leaves_exactly_one_line_and_a_refused_session_none(
    capsys: pytest.CaptureFixture[str],
) -> None:
    router = Server(tools=False)
    capsys.readouterr()
    bodies: dict[str, tuple[str, str | None]] = {}
    router.model.answers["route"] = {"intent": "other"}
    bodies[mid(10)] = (router.message("ну не знаю", mid(10))["text"], None)
    router.model.fail_always["route"] = RuntimeError("model down")
    bodies[mid(11)] = (router.message("ну не знаю", mid(11), conversation="c-1")["text"], "c-1")
    del router.model.fail_always["route"]
    router.model.answers["route"] = {"intent": "unsure", "options": ["tasks", "schedule"]}
    bodies[mid(12)] = (router.message("задачі на завтра", mid(12), conversation="c-1")["text"], "c-1")
    cookie = router.client.cookies.get("mm_session")
    assert cookie is not None
    router.client.cookies.clear()
    assert router.post("ну не знаю", mid(13)).status_code == 401
    router.client.cookies.set("mm_session", cookie)
    printed = lines_of(capsys)
    loop = loop_scene(capsys, 20)
    when = when_scene(capsys, 30)
    printed += [*loop.lines, *when.lines]

    assert sorted(line["message_id"] for line in printed) == [
        mid(10),
        mid(11),
        mid(12),
        mid(20),
        mid(21),
        mid(30),
    ]
    for line in printed:
        assert FIELDS <= set(line), sorted(FIELDS - set(line))
        assert line["event"] == "turn" and line["account"] == OWNER
        assert isinstance(line["revision"], str)
        assert all({"step", "input", "result"} <= set(entry) for entry in line["path"]), line["path"]
        assert all({"type", "model", "seconds", "outcome"} <= set(c) for c in line["calls"]), line["calls"]
        assert all({"name", "args"} <= set(t) for t in line["tools"]), line["tools"]
        assert {"text", "kind"} <= set(line["reply"])
    for line in printed:
        if line["message_id"] in bodies:
            text, conversation = bodies[line["message_id"]]
            assert (line["reply"]["text"], line["conversation"]) == (text, conversation)
    failed = next(line for line in printed if line["message_id"] == mid(11))
    assert failed["reply"]["text"] == FAILED
    assert [(c["type"], c["outcome"]) for c in failed["calls"]] == [("route", "RuntimeError")]


def _export_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "f8_export_turns_script", REPO / "scripts" / "export_turns.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_AC2_the_operators_export_writes_the_listed_accounts_and_only_names_another(
    capsys: pytest.CaptureFixture[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = Server(tools=False, accounts=(OWNER, OTHER))
    server.model.answers["route"] = {"intent": "other"}
    capsys.readouterr()
    server.message("ну не знаю", mid(50), conversation="c-owner")
    owner = line_of(capsys, mid(50))
    server.sign_in(OTHER)
    server.message("секретна фраза мами", mid(51), conversation="c-mama")
    server.message("мамина справа про пані Шмідт", mid(52), conversation="c-mama")
    others = lines_of(capsys)
    assert [line["account"] for line in others] == [OTHER, OTHER]
    walked = walker_line(owner, mid(53))
    journal = Journal.of(owner, *others, walked)

    script = _export_script()
    monkeypatch.setattr(script.subprocess, "run", journal.gcloud)
    done = export(tmp_path, journal, read_turns=script._turns, read_ids=script._ids)

    assert done.code == 1, done.text()
    assert REMINDER in done.said
    # The other account by its id and its two rows' count; no field of those rows (checked below).
    named = [said.replace(OTHER, "", 1) for said in done.said if OTHER in said]
    assert named and all("2" in said for said in named), done.said
    assert done.flags() == {mid(50): ["not_understood"], mid(53): []}
    assert {row["account"] for row in done.rows()} == {OWNER, WALKER}

    written = "\n".join(
        [p.read_text(encoding="utf-8") for p in sorted(tmp_path.rglob("*")) if p.is_file()] + done.said
    )
    for leaked in ("секретна фраза мами", "мамина справа про пані Шмідт", mid(51), mid(52), "c-mama"):
        assert leaked not in written, leaked
    for args in journal.gcloud_calls:
        assert "--bucket=mamamemory-turns" in args and "--location=europe-west3" in args, args
    rows_read = [args for args in journal.gcloud_calls if "--format=json" in args]
    assert rows_read and all(
        OTHER not in [e["jsonPayload"]["account"] for e in journal.matching(args[3])] for args in rows_read
    )


def test_AC3_candidates_of_the_servers_own_lines_are_flagged_by_the_goals_rules_and_walker_never(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    router = Server(tools=False)
    capsys.readouterr()
    router.model.answers["route"] = {"intent": "other"}
    router.message("ну не знаю", mid(10), conversation="c-1")
    router.model.fail_always["route"] = RuntimeError("model down")
    router.message("покажи задачі", mid(11), conversation="c-1")
    lines = lines_of(capsys)
    cannot = next(line for line in lines if line["message_id"] == mid(10))

    loop = Server(tools=True, tasks=[gtask("t-1", "Купити ліки")])
    loop.model.fail_once["tools"] = [server_error(503)]
    loop.model.plan("tasks_list", {})
    loop.message("які в мене задачі?", mid(20), conversation="c-2")
    loop.model.fail_always["tools"] = server_error(503)
    loop.model.answers["route"] = {"intent": "tasks"}
    loop.message("які в мене задачі?", mid(21), conversation="c-3")
    lines += lines_of(capsys)
    lines += when_scene(capsys, 30).lines
    lines.append(walker_line(cannot, mid(40)))

    done = export(tmp_path, Journal.of(*lines))
    assert done.code == 0, done.text()
    assert done.flags() == {
        mid(10): ["not_understood"],
        mid(11): ["failed", "model_error"],
        mid(20): [],
        mid(21): ["model_error"],
        mid(30): [],
        mid(40): [],
    }


def test_AC3_cases_from_real_traces_stay_out_of_git_and_the_seed_is_in_it(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    scene = route_scene(capsys)
    done = export(tmp_path, Journal.of(*scene.lines))
    assert done.code == 0, done.text()
    written = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file())
    assert written, "the export wrote nothing"
    results = eval_run.RESULTS / eval_run.file_name(
        datetime(2036, 11, 10, tzinfo=UTC), "0" * 40, False, False
    )
    paths = [*written, results.as_posix()]

    ignored = subprocess.run(
        ["git", "-C", str(REPO), "check-ignore", "--no-index", *paths],
        capture_output=True,
        text=True,
        check=False,
    )
    assert sorted(ignored.stdout.split()) == sorted(paths), ignored

    seed = [p.relative_to(REPO).as_posix() for p in dataset.seed_paths(REPO)]
    assert seed, "no seed file"
    tracked = subprocess.run(
        ["git", "-C", str(REPO), "ls-files", "--error-unmatch", *seed],
        capture_output=True,
        text=True,
        check=False,
    )
    assert tracked.returncode == 0, tracked.stderr
    assert all(not path.startswith("evals/local/") for path in seed), seed


def test_AC4_one_run_over_the_seed_and_the_exported_cases_names_a_regression_against_the_clean_base(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    scenes = [when_scene(capsys, 1), loop_scene(capsys, 2), route_scene(capsys, 4)]
    done = export(
        tmp_path, Journal.of(*[line for scene in scenes for line in scene.lines]), draft=[mid(1), mid(3)]
    )
    assert done.code == 0, done.text()
    traced = f"trace-{mid(4)}"
    complete(done.drafts_file, {traced: {"intent": "other"}})
    environ = {"GCP_PROJECT": "eval-run-tests", "VERTEX_LOCATION": "eu", "RUNS": "3"}
    first_at = datetime(2036, 11, 10, 12, 0, 0, tzinfo=UTC)

    first = run_main(
        tmp_path,
        by_kind(model_text({"intent": "other"}), NO_CALL),
        environ=environ,
        git=git_says(),
        at=first_at,
    )
    assert first.code == 0, first.text()
    base_name = eval_run.file_name(first_at, SHA, False, False)
    base = read_doc(tmp_path / "evals" / "local" / "results" / base_name)
    by_case = {c["id"]: c for c in base["cases"]}
    assert (by_case[traced]["k"], by_case[traced]["judged"], by_case[traced]["ok"]) == (3, 3, True)
    assert f"trace-{mid(1)}" not in by_case and f"trace-{mid(3)}" not in by_case
    assert f"3/3 {traced}" in first.text()

    second = run_main(
        tmp_path,
        by_kind(model_text({"intent": "tasks"}), NO_CALL),
        environ=environ,
        git=git_says(),
        at=first_at + timedelta(hours=1),
    )
    assert second.code == 1, second.text()
    assert base_name in second.text()
    assert f"0/3 {traced}" in second.text()
    later = read_doc(
        tmp_path
        / "evals"
        / "local"
        / "results"
        / eval_run.file_name(first_at + timedelta(hours=1), SHA, False, False)
    )
    assert later["base"] == base_name
    assert traced in later["regressions"]


def test_AC4_the_operator_rule_names_the_run_before_a_model_prompt_or_schema_deploy() -> None:
    text = (REPO / "docs" / "infra.md").read_text(encoding="utf-8")
    paragraphs = text.split("\n- ")
    rule = [p for p in paragraphs if "scripts/eval_run.py" in p]
    assert rule, "docs/infra.md has no line with scripts/eval_run.py"
    assert any("модель" in p and "підказк" in p and "схем" in p and "викладк" in p for p in rule), rule
    assert any("scripts/export_turns.py" in p for p in paragraphs), "docs/infra.md has no export command"
