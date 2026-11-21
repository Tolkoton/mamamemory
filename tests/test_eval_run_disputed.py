"""Disputed contract tests of the slice eval-run: each takes one reading of a line of `report` that can be
read two ways (questions Q1, Q2 of the hand-in). Sealed only after the slice planner answers.

Written by the slice tester from the sealed contract `.engine/slices/eval-run.md`, without the code.
"""

import re

from mamamemory.eval_run import report
from tests.eval_run_world import NO_TOOL, loop_case, outcome, result, route_result


def test_q1_a_kind_line_counts_right_cases_of_all_cases_unjudged_cases_and_failed_runs() -> None:
    results = [
        route_result("case-a", "R", "R", "W"),  # ok
        route_result("case-b", "R", "W", "W"),  # not ok
        route_result("case-c", "F", "F", "F"),  # unjudged: 3 failed runs
        route_result("case-d", "F", "R", "R"),  # ok: 1 failed run
    ]
    text = report(results, None, [], 0)
    lines = [line for line in text.splitlines() if re.search(r"\broute: \d+/\d+", line)]
    assert len(lines) == 1, text
    # right = cases with ok true, all = every case of the kind (unjudged too), failures = runs with an error
    assert re.search(r"route: 2/4, не оцінено 1, збоїв моделі 4, p50 \S+ с, p90 \S+ с", lines[0]), lines[0]


def test_q2_the_whole_time_of_the_run_is_the_sum_of_the_seconds_of_every_run() -> None:
    results = [
        route_result("case-a", "R", seconds=12.0),
        result(route_result("case-b", "R").case, outcome({"intent": "yes"}, None, 30.0)),
        result(loop_case("case-c", "ну не знаю", NO_TOOL), outcome(NO_TOOL, None, 41.0)),
    ]
    text = report(results, None, [], 0)
    assert re.search(r"(?<![\d.,])83(?:[.,]0+)?(?![\d.,])", text), text
