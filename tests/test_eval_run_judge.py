"""Contract tests of the slice eval-run: `right` for every form of the expectation (Seam 2), `CaseResult`
and the majority of the judged runs (Seam 3, I2), a failed run is never right (I4), and `run` round by round.

Written by the slice tester from the sealed contract `.engine/slices/eval-run.md`, without the code. Every
expected value is written by hand.
"""

from typing import Any

from mamamemory.dataset import Case
from mamamemory.eval_run import WatchingAI, run
from mamamemory.eval_run import right as judge
from tests.eval_run_world import (
    HELP,
    NO,
    NO_TOOL,
    SERVED,
    YES,
    FakeClient,
    draft_route,
    loop_case,
    outcome,
    result,
    route_case,
    row,
    scripted,
    text_answer,
    tool_case,
    when_case,
)

TIMES_T1 = {"times": {"t1": {"day": "2026-11-20", "start": "2026-11-20T12:30", "end": None}}}
NOT_ANSWER: dict[str, Any] = {"not_answer": True}


def _tool(name: str, **args: Any) -> dict[str, Any]:
    return {"tool": name, "args": args}


def _got_times(**rows: dict[str, Any]) -> dict[str, Any]:
    return {"times": dict(rows)}


# ------------------------------------------------------------------ Seam 2: right for every form


def test_route_is_right_on_the_same_intent_only() -> None:
    case = route_case("route-yes", "так, записуй", YES)
    assert judge(case, outcome({"intent": "yes"})) is True
    assert judge(case, outcome({"intent": "edit"})) is False
    assert judge(case, outcome({"intent": None})) is False


def test_loop_no_tool_is_right_only_when_no_tool_was_called() -> None:
    case = loop_case("loop-nothing", "ну не знаю", NO_TOOL)
    assert judge(case, outcome(NO_TOOL)) is True
    assert judge(case, outcome(HELP)) is False
    assert judge(case, outcome(_tool("tasks_delete", title="мило"))) is False


def test_loop_tool_is_right_on_the_same_tool_and_empty_args_contain_checks_nothing_else() -> None:
    case = tool_case("loop-help", "help", {})
    assert judge(case, outcome(HELP)) is True
    assert judge(case, outcome(_tool("help", topic="будь-що"))) is True
    assert judge(case, outcome(_tool("tasks_list"))) is False
    assert judge(case, outcome(NO_TOOL)) is False


def test_args_contain_needs_every_substring_in_the_argument_without_case() -> None:
    case = tool_case("loop-delete", "tasks_delete", {"title": ["finanzamt", "Miete"]})
    assert judge(case, outcome(_tool("tasks_delete", title="FINANZAMT Umsatzsteuer, miete"))) is True
    assert judge(case, outcome(_tool("tasks_delete", title="Finanzamt Umsatzsteuer"))) is False
    assert judge(case, outcome(_tool("tasks_list", title="Finanzamt Miete"))) is False


def test_the_text_of_an_argument_is_the_string_the_list_joined_by_a_space_or_its_json() -> None:
    # a string as it stands
    strings = tool_case("loop-s", "tasks_delete", {"title": ["купити мило"]})
    assert judge(strings, outcome(_tool("tasks_delete", title="Купити МИЛО"))) is True
    # a list of strings joined by one space: a substring may run across two items
    listed = tool_case("loop-l", "tasks_delete", {"other_titles": ["asxsa зубна", "паста"]})
    assert judge(listed, outcome(_tool("tasks_delete", other_titles=["aSXSA", "Зубна паста"]))) is True
    assert judge(listed, outcome(_tool("tasks_delete", other_titles=["aSXSA", "мило"]))) is False
    # anything else: json.dumps(value, ensure_ascii=False)
    nested = tool_case("loop-j", "calendar_edit", {"when": ['"day": "завтра"'], "count": ["3"]})
    assert judge(nested, outcome(_tool("calendar_edit", when={"day": "завтра"}, count=3))) is True
    assert judge(nested, outcome(_tool("calendar_edit", when={"day": "сьогодні"}, count=3))) is False


def test_star_looks_in_the_texts_of_all_arguments() -> None:
    case = tool_case("loop-all", "tasks_delete", {"*": ["мило", "asxsa", "паста", '"day": "завтра"']})
    args = {"title": "Купити мило", "other_titles": ["aSXSA", "Зубна паста"], "when": {"day": "завтра"}}
    assert judge(case, outcome({"tool": "tasks_delete", "args": args})) is True
    assert judge(case, outcome(_tool("tasks_delete", title="Купити мило", other_titles=["aSXSA"]))) is False
    assert judge(tool_case("loop-none", "help", {"*": ["мило"]}), outcome(HELP)) is False


def test_a_named_argument_missing_from_the_call_is_not_right() -> None:
    case = tool_case("loop-delete", "tasks_delete", {"title": ["мило"]})
    assert judge(case, outcome(_tool("tasks_delete", other_titles=["Купити мило"]))) is False
    empty = tool_case("loop-empty", "tasks_delete", {"title": []})
    assert judge(empty, outcome(_tool("tasks_delete", other_titles=["Купити мило"]))) is False
    assert judge(empty, outcome(_tool("tasks_delete", title="Купити мило"))) is True


def test_when_not_answer_is_right_only_on_not_answer() -> None:
    case = when_case("when-not", NOT_ANSWER)
    assert judge(case, outcome(NOT_ANSWER)) is True
    assert judge(case, outcome(_got_times(t1=row("2026-11-20", None, None)))) is False


def test_when_times_compares_day_start_end_and_from_now_of_every_expected_task() -> None:
    case = when_case("when-t1", TIMES_T1)
    same = row("2026-11-20", "2026-11-20T12:30", None)
    other = row("2026-11-21", "2026-11-21T09:00", "2026-11-21T10:00", True)
    # from_now absent from the expected row is false; tasks the expectation does not name are not checked
    assert judge(case, outcome(_got_times(t1=same, t2=other, t3=other))) is True
    assert judge(case, outcome(_got_times(t1=row("2026-11-20", "2026-11-20T12:30", None, True)))) is False
    assert judge(case, outcome(_got_times(t1=row("2026-11-21", "2026-11-20T12:30", None)))) is False
    assert judge(case, outcome(_got_times(t1=row("2026-11-20", "2026-11-20T12:35", None)))) is False
    assert (
        judge(case, outcome(_got_times(t1=row("2026-11-20", "2026-11-20T12:30", "2026-11-20T13:30"))))
        is False
    )

    from_now = when_case(
        "when-now",
        {"times": {"t1": {"day": "2026-11-20", "start": "2026-11-20T12:35", "end": None, "from_now": True}}},
    )
    assert judge(from_now, outcome(_got_times(t1=row("2026-11-20", "2026-11-20T12:35", None, True)))) is True
    assert judge(from_now, outcome(_got_times(t1=row("2026-11-20", "2026-11-20T12:35", None)))) is False


def test_when_times_is_not_right_when_an_expected_task_is_missing_or_not_answer() -> None:
    case = when_case("when-t1", TIMES_T1)
    assert judge(case, outcome(_got_times(t2=row("2026-11-20", "2026-11-20T12:30", None)))) is False
    assert judge(case, outcome(NOT_ANSWER)) is False


def test_got_none_is_never_right() -> None:
    for case in (
        route_case("route-yes", "так, записуй", YES),
        loop_case("loop-nothing", "ну не знаю", NO_TOOL),
        tool_case("loop-help", "help", {}),
        when_case("when-not", NOT_ANSWER),
        when_case("when-t1", TIMES_T1),
    ):
        assert judge(case, outcome(None)) is False, case.id


def test_I4_a_run_with_a_failed_step_is_never_right() -> None:
    t1 = row("2026-11-20", "2026-11-20T12:30", None)
    # (case, a got that would be right without the failure)
    right_looking: list[tuple[Case, dict[str, Any]]] = [
        (route_case("route-yes", "так, записуй", YES), YES),
        (loop_case("loop-nothing", "ну не знаю", NO_TOOL), NO_TOOL),
        (tool_case("loop-help", "help", {}), HELP),
        (tool_case("loop-delete", "tasks_delete", {"*": ["мило"]}), _tool("tasks_delete", title="мило")),
        (when_case("when-not", NOT_ANSWER), NOT_ANSWER),
        (when_case("when-t1", TIMES_T1), _got_times(t1=t1)),
    ]
    for case, got in right_looking:
        assert judge(case, outcome(got)) is True, ("right without the failure", case.id)
        # the last model call of the step ended not "ok": the step still decided `got`
        for error in ("ServerError", "ReadTimeout", "ClientError"):
            assert judge(case, outcome(got, error)) is False, (case.id, error)
        # an exception left the step: no got
        assert judge(case, outcome(None, "KeyError")) is False, case.id
        # a route or a loop with no model call at all
        if case.kind in ("route", "loop"):
            assert judge(case, outcome(got, "NoModelCall")) is False, case.id


# ------------------------------------------------------------------ CaseResult: judged, k, ok


def test_judged_counts_the_runs_without_an_error() -> None:
    case = loop_case("loop-nothing", "ну не знаю", NO_TOOL)
    failed = outcome(NO_TOOL, "ServerError")
    assert result(case, outcome(NO_TOOL), outcome(HELP), failed).judged == 2
    assert result(case, failed, failed, failed).judged == 0
    assert result(case, outcome(HELP)).judged == 1


def test_k_counts_the_judged_runs_that_are_right() -> None:
    case = loop_case("loop-nothing", "ну не знаю", NO_TOOL)
    failed = outcome(NO_TOOL, "ServerError")
    assert result(case, outcome(NO_TOOL), outcome(HELP), failed).k == 1
    assert result(case, outcome(NO_TOOL), outcome(NO_TOOL), outcome(NO_TOOL)).k == 3
    assert result(case, failed, failed, failed).k == 0
    assert result(case, outcome(HELP), failed).k == 0


def test_I2_a_case_is_ok_by_the_majority_of_its_judged_runs_and_none_without_any() -> None:
    case = loop_case("loop-nothing", "ну не знаю", NO_TOOL)
    marks = {
        "R": outcome(NO_TOOL),  # right
        "W": outcome(HELP),  # wrong
        "F": outcome(NO_TOOL, "ServerError"),  # a failure that looks like no_tool
    }
    table = {
        "R": True,
        "W": False,
        "F": None,
        "RW": False,
        "RRW": True,
        "RWW": False,
        "WWR": False,
        "RRWW": False,
        "RRRW": True,
        "FRW": False,
        "FRR": True,
        "FFF": None,
        "FFR": True,
        "FFW": False,
        "FWW": False,
        "RWFF": False,
        "RRRWW": True,
        "RRWWF": False,
    }
    for runs, ok in table.items():
        got = result(case, *(marks[m] for m in runs)).ok
        assert got is ok, (runs, got, ok)


# ------------------------------------------------------------------ run: round by round


def test_run_skips_drafts_and_gives_one_result_per_case_in_order_with_runs_outcomes() -> None:
    alpha = route_case("alpha", "альфа-фраза", YES)
    draft = draft_route("draft")
    beta = route_case("beta", "бета-фраза", NO)
    client = FakeClient(scripted(text_answer({"intent": "yes"})))
    results = run([alpha, draft, beta], WatchingAI(lambda: client, SERVED), SERVED, 3, lambda line: None)
    assert [r.case.id for r in results] == ["alpha", "beta"]
    assert [len(r.outcomes) for r in results] == [3, 3]
    assert [r.ok for r in results] == [True, False]
    assert len(client.models.sent) == 6, "a draft reached the model"


def test_run_goes_round_by_round_and_says_after_each_round() -> None:
    alpha = route_case("alpha", "альфа-фраза", YES)
    beta = route_case("beta", "бета-фраза", YES)
    log: list[str] = []
    client = FakeClient(scripted(text_answer({"intent": "yes"})), log)

    def say(line: str) -> None:
        log.append("say: " + line)

    run([alpha, beta], WatchingAI(lambda: client, SERVED), SERVED, 2, say)
    rounds = {"say: коло 1 з 2", "say: коло 2 з 2"}
    order = []
    for entry in log:
        if entry in rounds:
            order.append(entry)
        elif entry.startswith("call: "):
            order.append(
                "call: альфа" if "альфа-фраза" in entry else "call: бета" if "бета-фраза" in entry else entry
            )
    assert order == [
        "call: альфа",
        "call: бета",
        "say: коло 1 з 2",
        "call: альфа",
        "call: бета",
        "say: коло 2 з 2",
    ], log
