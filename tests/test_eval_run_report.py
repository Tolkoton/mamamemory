"""Contract tests of the slice eval-run: the printed summary `report`.

Written by the slice tester from the sealed contract `.engine/slices/eval-run.md`, without the code. The
contract fixes what each part of the summary holds, not how a number or a `got` is spelled: a number is
read with a dot or a comma, and `got`, `error` and the expectation are looked for by their own words
(plain ASCII, so that any way of printing them shows them).
"""

import re
from dataclasses import replace

from mamamemory.eval_run import report
from tests.eval_run_world import (
    NO_TOOL,
    YES,
    loop_case,
    outcome,
    result,
    route_case,
    route_result,
    tool_case,
)

NUMBER = r"(\d+(?:[.,]\d+)?)"


def kind_line(text: str, kind: str) -> str:
    lines = [line for line in text.splitlines() if re.search(rf"\b{kind}: \d+/\d+", line)]
    assert len(lines) == 1, (kind, text)
    return lines[0]


def percentiles(line: str) -> tuple[float, float]:
    found = re.search(rf"p50 {NUMBER} с, p90 {NUMBER} с", line)
    assert found, line
    return float(found[1].replace(",", ".")), float(found[2].replace(",", "."))


def test_a_kind_line_holds_right_of_all_unjudged_failures_and_its_percentiles() -> None:
    results = [
        route_result("route-right", "R", seconds=1.0),
        route_result("route-wrong", "W", seconds=2.0),
        result(loop_case("loop-right", "ну не знаю", NO_TOOL), outcome(NO_TOOL, None, 3.0)),
    ]
    text = report(results, None, [], 0)
    route = kind_line(text, "route")
    assert re.search(r"route: 1/2, не оцінено 0, збоїв моделі 0, p50 \S+ с, p90 \S+ с", route), route
    assert percentiles(route) == (1.0, 2.0)
    loop = kind_line(text, "loop")
    assert re.search(r"loop: 1/1, не оцінено 0, збоїв моделі 0, p50 \S+ с, p90 \S+ с", loop), loop
    assert percentiles(loop) == (3.0, 3.0)


def test_p50_and_p90_are_the_nearest_rank_over_all_seconds_of_the_kind() -> None:
    results = [
        result(
            route_case("route-a", "так", YES), *(outcome(YES, None, s) for s in (10.0, 3.0, 7.0, 1.0, 5.0))
        ),
        result(
            route_case("route-b", "так", YES), *(outcome(YES, None, s) for s in (2.0, 9.0, 4.0, 8.0, 6.0))
        ),
        result(loop_case("loop-c", "ну не знаю", NO_TOOL), outcome(NO_TOOL, None, 100.0)),
    ]
    text = report(results, None, [], 0)
    # ten seconds 1..10: the 5th and the 9th of them
    assert percentiles(kind_line(text, "route")) == (5.0, 9.0)
    assert percentiles(kind_line(text, "loop")) == (100.0, 100.0)


def test_each_case_has_a_line_of_k_of_judged_and_its_failures_when_there_are_any() -> None:
    results = [
        route_result("case-alpha", "R", "R", "W"),
        route_result("case-delta", "F", "R", "R"),
        route_result("case-gamma", "F", "F", "F"),
    ]
    text = report(results, None, [], 0)
    assert "2/3 case-alpha" in text, text
    alpha = [line for line in text.splitlines() if "2/3 case-alpha" in line]
    assert all("збоїв" not in line for line in alpha), alpha
    assert "2/2 case-delta, збоїв 1" in text, text
    assert "0/0 case-gamma, збоїв 3" in text, text


def test_each_failed_case_shows_its_phrase_expectation_and_every_run() -> None:
    expecting = tool_case("case-beta", "tasks_delete", {"*": ["soapbar"]})
    beta = replace(expecting, phrase="прибери мильницю з полиці")
    failed = result(
        beta,
        outcome({"tool": "calendar_list", "args": {"period": "tomorrow"}}),
        outcome(NO_TOOL, "ServerError"),
        outcome({"tool": "tasks_delete", "args": {"title": "toothpaste"}}),
    )
    text = report([failed, route_result("case-fine", "R")], None, [], 0)
    for part in (
        "case-beta",
        "прибери мильницю з полиці",
        "soapbar",
        "calendar_list",
        "tomorrow",
        "toothpaste",
        "ServerError",
    ):
        assert part in text, (part, text)


def test_each_unjudged_case_shows_the_error_of_every_run() -> None:
    gamma = result(
        route_case("case-gamma", "так", YES),
        outcome(None, "ReadTimeout"),
        outcome(None, "NoModelCall"),
        outcome(None, "ConnectError"),
    )
    text = report([gamma, route_result("case-fine", "R")], None, [], 0)
    for part in ("case-gamma", "ReadTimeout", "NoModelCall", "ConnectError"):
        assert part in text, (part, text)


def test_the_base_is_named_or_there_is_none() -> None:
    results = [route_result("case-fine", "R")]
    assert "20261120T080000Z-abcdef0.json" in report(results, "20261120T080000Z-abcdef0.json", [], 0)
    assert "бази немає" in report(results, None, [], 0).casefold()


def test_each_regression_is_named() -> None:
    results = [route_result("case-lost", "W"), route_result("case-fine", "R")]
    named = report(results, "20261120T080000Z-abcdef0.json", ["case-lost"], 0)
    unnamed = report(results, "20261120T080000Z-abcdef0.json", [], 0)
    assert named.count("case-lost") > unnamed.count("case-lost"), named


def test_the_number_of_skipped_drafts_is_shown() -> None:
    results = [route_result("case-fine", "R")]
    standalone = r"(?<![\d.,])37(?![\d.,])"
    assert re.search(standalone, report(results, None, [], 37)), report(results, None, [], 37)
    assert not re.search(standalone, report(results, None, [], 0))
