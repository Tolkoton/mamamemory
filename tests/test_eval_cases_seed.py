"""Contract tests of the slice eval-cases: the seed (Seam 3) — `evals/recent-turns.jsonl`, `evals/when.jsonl`,
`corpus_cases()`, ids across the whole seed, its replay without a model, and the module's dependencies.

Written by the slice tester from the sealed contract `.engine/slices/eval-cases.md` («Seam (contract)»,
«Hardest seams» Seam 3), without the code. The spike's cases, the owner's answer and the probe's hours are
written out by hand in `tests/eval_cases_world.py`. A `when` case is found by its phrase and the titles of its
draft's tasks, not by its id. The readings that stand on a question to the contract are in
`tests/test_eval_cases_disputed.py`.
"""

import json
import os
import re
import subprocess
import sys
from collections import Counter
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

from google.oauth2.credentials import Credentials

from mamamemory import assistant, dataset, memory, planning
from mamamemory.access import Session
from mamamemory.evaluation import CORPUS
from mamamemory.integrations.store import InMemoryStore
from tests.eval_cases_world import (
    ANSWERED_AT,
    BERLIN,
    CASE_MOVE,
    LETTERS,
    LUZ,
    NOT_ANSWERS,
    NOTARY,
    OWNERS_ANSWER,
    PROBE_HOURS,
    PROBE_TASK,
    PROBED_AT,
    RECENT_TURNS,
    REPO,
    SPIKE_MEMORY,
    UNREAL,
    expected,
    instant,
    parsed_fields,
    replay,
    row_of,
    seed,
    seed_file,
    task_ids,
    the_when_case,
)

NOW_19 = datetime(2026, 11, 19, 9, 0, tzinfo=UTC)


def test_the_seed_loads_without_errors_and_holds_both_files() -> None:
    names = [p.name for p in dataset.seed_paths(REPO)]
    assert {"recent-turns.jsonl", "when.jsonl"} <= set(names), names
    cases = seed()
    assert {c.kind for c in cases} >= {"loop", "when"}, sorted({c.kind for c in cases})


def test_every_spike_case_is_a_loop_case_of_recent_turns_by_its_name() -> None:
    by_id = {c.id: c for c in seed_file("recent-turns.jsonl")}
    missing = [name for name in RECENT_TURNS if name not in by_id]
    assert not missing, f"spike cases missing from evals/recent-turns.jsonl: {missing}; ids: {sorted(by_id)}"
    assert not [name for name in RECENT_TURNS if by_id[name].kind != "loop"]


def test_recent_turns_cases_carry_the_spike_phrase_exchanges_memory_zone_and_now() -> None:
    by_id = {c.id: c for c in seed_file("recent-turns.jsonl")}
    assert set(RECENT_TURNS) <= set(by_id), sorted(set(RECENT_TURNS) - set(by_id))
    for name, (exchanges, phrase, _) in RECENT_TURNS.items():
        case = by_id[name]
        said = [(e["said"], e["answered"]) for e in case.input["exchanges"]]
        assert (case.phrase, said) == (phrase, exchanges), name
        assert case.input["memory"] == SPIKE_MEMORY, name
        assert case.input["zone"] == BERLIN, name
        assert instant(case.input["now"]) == NOW_19, (name, case.input["now"])


def test_recent_turns_expectations_follow_the_spike_answer() -> None:
    by_id = {c.id: c for c in seed_file("recent-turns.jsonl")}
    assert set(RECENT_TURNS) <= set(by_id), sorted(set(RECENT_TURNS) - set(by_id))
    wrong: list[tuple[str, object, object]] = []
    for name, (_, _, want) in RECENT_TURNS.items():
        got = by_id[name].expect
        if want == CASE_MOVE:
            if not isinstance(got, dict) or got.get("tool") != "case_move":
                wrong.append((name, got, "tool case_move"))
        elif got != want:
            wrong.append((name, got, want))
    assert not wrong, wrong


def test_when_seed_owner_answer_gives_all_three_tasks_their_times() -> None:
    case = the_when_case(OWNERS_ANSWER, LUZ, LETTERS, UNREAL)
    assert instant(case.input["now"]) == instant(ANSWERED_AT)
    days = [(t["constraints"] or {}).get("day") for t in _tasks(case)]
    assert days == ["2026-11-20"] * 3, days
    ids = task_ids(case)
    assert case.expect is not None
    times = case.expect["times"]
    assert row_of(times, ids[LUZ.casefold()]) == expected(
        "2026-11-20", "2026-11-20T12:35", "2026-11-20T13:15", True
    )
    assert row_of(times, ids[LETTERS.casefold()]) == expected(
        "2026-11-20", "2026-11-20T13:00", "2026-11-20T15:00"
    )
    assert row_of(times, ids[UNREAL.casefold()]) == expected(
        "2026-11-20", "2026-11-20T15:00", "2026-11-20T18:00"
    )


def test_when_seed_bare_clock_12_30_already_past_leaves_the_first_task_without_a_time() -> None:
    # Superseded by when-exits (step 5, «час сьогодні, що вже минув … з `_clock_answer` …: задача без часу
    # (`start_local: None`, день — сьогодні знято)»): the owner's `now` is 12:35 Europe/Berlin, so 12:30 today
    # has passed and the first task is expected with no day, no start and no end.
    case = the_when_case("12:30", LUZ, LETTERS, UNREAL)
    assert instant(case.input["now"]) == instant(ANSWERED_AT)
    assert case.expect is not None
    first = task_ids(case)[LUZ.casefold()]
    assert row_of(case.expect["times"], first) == expected(None, None, None)


def test_when_seed_tomorrow_at_nine_on_a_task_with_no_day() -> None:
    case = the_when_case("завтра о дев'ятій", NOTARY)
    assert instant(case.input["now"]) == instant(ANSWERED_AT)
    (task,) = _tasks(case)
    assert not (task["constraints"] or {}).get("day"), task
    assert case.expect is not None
    assert row_of(case.expect["times"], str(task["task_id"])) == expected(
        "2026-11-21", "2026-11-21T09:00", None
    )


def test_when_seed_a_question_and_a_new_request_are_not_answers() -> None:
    for phrase in NOT_ANSWERS:
        case = the_when_case(phrase, LUZ, LETTERS, UNREAL)
        assert instant(case.input["now"]) == instant(ANSWERED_AT), phrase
        assert case.expect == {"not_answer": True}, (phrase, case.expect)


def test_when_seed_hours_in_words_are_the_hours_of_the_probe() -> None:
    for phrase, hour in PROBE_HOURS.items():
        case = the_when_case(phrase, PROBE_TASK)
        assert instant(case.input["now"]) == instant(PROBED_AT), phrase
        (task,) = _tasks(case)
        assert (task["task_id"], (task["constraints"] or {}).get("day")) == ("t2", "2026-11-20"), (
            phrase,
            task,
        )
        assert case.expect is not None
        assert row_of(case.expect["times"], "t2") == expected(hour[:10], hour, None), phrase


def test_corpus_cases_give_a_route_case_for_every_row_with_an_intent() -> None:
    rows = [row for row in CORPUS if row.intent is not None]
    route = [c for c in dataset.corpus_cases() if c.kind == "route"]
    assert len(route) == len(rows), (len(route), len(rows))
    by_phrase = {c.phrase: c for c in route}
    for row in rows:
        case = by_phrase.get(row.phrase)
        assert case is not None, f"no route case for «{row.phrase}»"
        assert case.expect == {"intent": row.intent}, row.phrase
        assert (case.source, re.fullmatch(r"corpus-route-\d+", case.id) is not None) == ("corpus", True), (
            case.id
        )
    plan = by_phrase["так, записуй"].input
    assert (plan["reply_to"], plan["titles"]) == (
        {"kind": "plan", "id": "eval-plan"},
        ["подзвонити нотаріусу", "купити ліки"],
    )
    asked = by_phrase["до пана Коха"].input
    assert (asked["reply_to"], asked["titles"], asked["asked"]) == (
        {"kind": "case", "id": "eval-case"},
        [],
        "Покласти в справу «пані Шмідт»?",
    )
    plain = by_phrase["що в мене завтра?"].input
    assert (plain["reply_to"], plain["titles"]) == (None, [])


def test_corpus_cases_give_a_loop_case_for_every_row_without_reply_to() -> None:
    rows = [row for row in CORPUS if row.reply_to is None]
    loops = [c for c in dataset.corpus_cases() if c.kind == "loop"]
    assert len(loops) == len(rows), (len(loops), len(rows))
    session = Session(account_id="eval-cases", google_credentials=_no_google)
    empty = memory.refresh(session, store=InMemoryStore(), now=NOW_19, zone=BERLIN)
    assert empty.startswith("# MEMORY.md") and "Поки нічого не збережено." in empty, empty
    by_phrase = {c.phrase: c for c in loops}
    for row in rows:
        case = by_phrase.get(row.phrase)
        assert case is not None, f"no loop case for «{row.phrase}»"
        want = {"no_tool": True} if row.tool is None else {"tool": row.tool}
        got = case.expect or {}
        assert {k: got.get(k) for k in want} == want and (row.tool is None) == ("tool" not in got), (
            row.phrase,
            got,
        )
        assert (case.input["memory"], case.input["exchanges"], case.input["zone"]) == (empty, [], BERLIN), (
            row.phrase
        )
        assert instant(case.input["now"]) == NOW_19, (row.phrase, case.input["now"])
        assert (case.source, re.fullmatch(r"corpus-loop-\d+", case.id) is not None) == ("corpus", True), (
            case.id
        )
    assert (by_phrase["що в мене завтра?"].expect or {}).get("tool") == "calendar_list"
    assert (by_phrase["видали задачу купити ліки"].expect or {}).get("tool") == "tasks_delete"
    assert by_phrase["ну не знаю"].expect == {"no_tool": True}


def test_ids_do_not_repeat_across_the_whole_seed() -> None:
    ids = Counter(c.id for c in [*seed(), *dataset.corpus_cases()])
    assert ids, "the seed is empty"
    assert not [i for i, n in ids.items() if n > 1], [i for i, n in ids.items() if n > 1]


def test_every_when_of_the_seed_but_add_reaches_parse_when_and_12_30_its_times_by_the_clock() -> None:
    whens = [c for c in seed() if c.kind == "when"]
    assert whens, "the seed has no when case"
    stopped = []
    for case in whens:
        if case.phrase.casefold().startswith("додай"):
            continue
        calls, tasks = replay(case)
        if case.phrase == "12:30":
            # The clock takes a bare «12:30» without the model. Superseded by when-exits (step 5): when the
            # case's `now` in its zone is already past 12:30 on the task's day, the task is left without a
            # time and without today's day; an hour still ahead goes on to its `times` by the clock below.
            assert calls == [], f"«12:30» called the model: {calls}"
            local = instant(str(case.input["now"])).astimezone(ZoneInfo(str(case.input["zone"])))
            if local.strftime("%H:%M") > "12:30":
                past = {k: v for k, v in parsed_fields(tasks.get("t1", {})).items() if k != "from_now"}
                assert past == {"day": None, "start": None, "end": None}, (case.id, past)
                continue
        if "parse_when" in calls:
            continue
        times = (case.expect or {}).get("times")
        clock = (
            calls == []
            and isinstance(times, dict)
            and all(t in tasks and parsed_fields(tasks[t]) == row_of(times, t) for t in times)
        )
        if not clock:
            stopped.append((case.id, case.phrase, calls, {t: parsed_fields(v) for t, v in tasks.items()}))
    assert not stopped, f"neither parse_when nor the clock to its times: {stopped}"


def test_loop_system_takes_the_input_of_every_loop_of_the_seed() -> None:
    loops = [c for c in [*seed(), *dataset.corpus_cases()] if c.kind == "loop"]
    assert loops, "the seed has no loop case"
    for case in loops:
        value = case.input
        text = assistant.loop_system(
            str(value["zone"]), instant(value["now"]), value["memory"], value["exchanges"]
        )
        assert all(e["said"] in text for e in value["exchanges"]), case.id
        assert value["memory"] is None or value["memory"] in text, case.id


IMPORTS = """
import json, os, sys, sysconfig
from pathlib import Path
before = set(sys.modules)
from mamamemory import dataset
dataset.corpus_cases()
dataset.load(dataset.seed_paths(Path(sys.argv[1])))
own = {"mamamemory", "mamamemory.dataset", "mamamemory.evaluation"}
homes = tuple(os.path.realpath(sysconfig.get_paths()[k]) + os.sep for k in ("stdlib", "platstdlib"))


def standard(name):
    # by name, or a file of the standard library's own folder (`_sysconfigdata_…` is named by the platform);
    # tzdata: the data `zoneinfo` falls back to where the system has none
    if name.split(".")[0] in sys.stdlib_module_names or name.split(".")[0] == "tzdata":
        return True
    found = getattr(sys.modules.get(name), "__file__", None)
    real = os.path.realpath(found) if found else ""
    return real.startswith(homes) and "-packages" not in real


print(json.dumps([m for m in sorted(set(sys.modules) - before) if m not in own and not standard(m)]))
"""


def test_the_module_needs_only_the_standard_library_and_evaluation() -> None:
    env = os.environ | {"PYTHONPATH": str(REPO / "src")}
    done = subprocess.run(
        [sys.executable, "-c", IMPORTS, str(REPO)],
        cwd=REPO,
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert done.returncode == 0, done.stderr[-2000:]
    outside = json.loads(done.stdout.strip().splitlines()[-1])
    assert outside == [], (
        f"mamamemory.dataset loads modules beyond the standard library and evaluation: {outside}"
    )


def _tasks(case: dataset.Case) -> list[dict[str, Any]]:
    return planning.tasks_of(case.input["draft"])


def _no_google() -> Credentials:
    raise RuntimeError("the eval-cases tests sign in to no Google account")
