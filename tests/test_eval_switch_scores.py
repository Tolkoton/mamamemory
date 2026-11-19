"""Contract tests of the slice eval-switch: `timed_out`, the counting `scores`, the `report` (Seams 2, 3; I1).

Written by the slice tester from the sealed contract `.engine/slices/eval-switch.md` («Seam (contract)»,
«Hardest seams» Seams 2 and 3, «Invariants» I1), without the code. Every expected number is counted by hand
from the runs written beside it. The readings that stand on a question to the contract are in
`tests/test_eval_switch_disputed.py`.
"""

import re

from mamamemory.evaluation import Case, Run, Score, report, scores, timed_out

TOOL_ROW = Case("додай задачу купити хліб", "new_task", "tasks_add")
SILENT_ROW = Case("ну не знаю", "other", None)
NO_INTENT_ROW = Case("видали задачу купити ліки", None, "tasks_delete")
CASE_ROW = Case("ні", "no", None, reply_to="case", asked="Створити справу «Пенсія»?")
PLAN_ROW = Case("так", "yes", None, reply_to="plan", titles=("Купити ліки", "Подзвонити в банк"))

Pair = tuple[str, str]


def loop(case: Case, model: str, got: str | None, seconds: float, cut: bool = False) -> Run:
    return Run(case=case, kind="loop", model=model, got=got, seconds=seconds, timed_out=cut)


def route(case: Case, model: str, got: str | None, seconds: float, cut: bool = False) -> Run:
    return Run(case=case, kind="route", model=model, got=got, seconds=seconds, timed_out=cut)


def only(runs: list[Run]) -> Score:
    found = scores(runs)
    assert len(found) == 1, f"one (kind, model) in the runs, the scores are {found}"
    return found[0]


def by_pair(found: list[Score]) -> dict[Pair, Score]:
    return {(score.kind, score.model): score for score in found}


# --- timed_out ------------------------------------------------------------------------------------


def test_timed_out_is_nothing_got_at_or_over_the_limit() -> None:
    for got, seconds, limit_s, expected in (
        (None, 15.0, 15.0, True),
        (None, 14.9, 15.0, False),
        ("tasks_add", 20.0, 15.0, False),
        (None, 23.7, 15.0, True),
        ("", 20.0, 15.0, False),
        (None, 29.99, 30.0, False),
        (None, 30.0, 30.0, True),
    ):
        assert timed_out(got, seconds, limit_s) is expected, (got, seconds, limit_s)


# --- scores: the loop -----------------------------------------------------------------------------


def test_loop_right_is_the_expected_tool_and_not_timed_out() -> None:
    score = only(
        [
            loop(TOOL_ROW, "a", "tasks_add", 2.0),  # right
            loop(TOOL_ROW, "a", "calendar_list", 3.0),  # another tool
            loop(TOOL_ROW, "a", None, 4.0),  # nothing called where a tool was expected
            loop(TOOL_ROW, "a", "tasks_add", 16.0, cut=True),  # the same tool, but timed_out
            loop(SILENT_ROW, "a", None, 5.0),  # silent, as expected: right
            loop(SILENT_ROW, "a", None, 15.0, cut=True),  # silent because the call was cut
            loop(SILENT_ROW, "a", "help", 6.0),  # a tool where none was expected
        ]
    )
    assert (score.right, score.total) == (2, 7)


def test_loop_rows_with_reply_to_are_not_counted_anywhere() -> None:
    score = only(
        [
            loop(TOOL_ROW, "a", "tasks_add", 2.0),
            loop(CASE_ROW, "a", None, 99.0, cut=True),
            loop(PLAN_ROW, "a", None, 50.0),
            loop(SILENT_ROW, "a", None, 15.0, cut=True),
        ]
    )
    assert (score.runs, score.total, score.right, score.timeouts) == (2, 2, 1, 1)
    assert (score.p50_s, score.p90_s) == (2.0, 15.0)


def test_loop_plain_is_its_right_and_total() -> None:
    score = only(
        [
            loop(TOOL_ROW, "a", "tasks_add", 1.0),
            loop(SILENT_ROW, "a", "help", 2.0),
            loop(CASE_ROW, "a", None, 3.0),
            loop(TOOL_ROW, "a", "tasks_add", 4.0),
        ]
    )
    assert (score.plain_right, score.plain_total) == (2, 3)
    assert (score.plain_right, score.plain_total) == (score.right, score.total)


# --- scores: the router ---------------------------------------------------------------------------


def test_route_right_is_the_intent_and_never_on_a_row_without_one() -> None:
    score = only(
        [
            route(TOOL_ROW, "r", "new_task", 1.0),  # right
            route(TOOL_ROW, "r", "note", 1.1),  # another intent
            route(TOOL_ROW, "r", None, 15.0, cut=True),  # nothing
            route(NO_INTENT_ROW, "r", None, 1.2),  # no intent serves the phrase: wrong, even with nothing
            route(NO_INTENT_ROW, "r", "other", 1.3),  # wrong
            route(SILENT_ROW, "r", "other", 1.4),  # right
        ]
    )
    assert (score.right, score.total) == (2, 6)


def test_route_counts_every_row() -> None:
    score = only(
        [
            route(CASE_ROW, "r", "no", 1.0),
            route(PLAN_ROW, "r", None, 15.0, cut=True),
            route(TOOL_ROW, "r", "new_task", 2.0),
        ]
    )
    assert (score.runs, score.total, score.right, score.timeouts) == (3, 3, 2, 1)
    assert (score.p50_s, score.p90_s) == (2.0, 15.0)


def test_route_plain_counts_only_the_rows_without_reply_to() -> None:
    score = only(
        [
            route(TOOL_ROW, "r", "new_task", 1.0),  # right, plain
            route(SILENT_ROW, "r", "unsure", 1.0),  # wrong, plain
            route(NO_INTENT_ROW, "r", None, 1.0),  # wrong, plain
            route(CASE_ROW, "r", "no", 1.0),  # right, under a case question
            route(PLAN_ROW, "r", "yes", 1.0),  # right, under a plan
        ]
    )
    assert (score.right, score.total, score.plain_right, score.plain_total) == (3, 5, 1, 3)


# --- scores: timeouts, percentiles, order ---------------------------------------------------------


def test_timeouts_are_the_counted_rows_that_timed_out() -> None:
    found = by_pair(
        scores(
            [
                loop(TOOL_ROW, "a", None, 15.0, cut=True),
                loop(SILENT_ROW, "a", None, 15.5, cut=True),
                loop(CASE_ROW, "a", None, 15.0, cut=True),  # not counted: the loop skips it
                loop(TOOL_ROW, "a", "tasks_add", 1.0),
                route(CASE_ROW, "a", None, 15.0, cut=True),  # counted: the router takes every row
                route(TOOL_ROW, "a", None, 15.0, cut=True),
                route(SILENT_ROW, "a", "other", 1.0),
            ]
        )
    )
    assert found[("loop", "a")].timeouts == 2
    assert found[("route", "a")].timeouts == 2


def test_percentiles_by_nearest_rank_on_one_two_and_ten_samples() -> None:
    one = only([loop(TOOL_ROW, "one", "tasks_add", 7.5)])
    assert (one.p50_s, one.p90_s) == (7.5, 7.5)

    two = only([loop(TOOL_ROW, "two", "tasks_add", 9.0), loop(TOOL_ROW, "two", "tasks_add", 3.0)])
    assert (two.p50_s, two.p90_s) == (3.0, 9.0)

    # sorted: 0.6 1.1 2.2 3.3 5.5 6.6 7.7 8.8 15.0 16.0 — p50 is the 5th, p90 the 9th; cut calls count too
    ten = only(
        [
            loop(TOOL_ROW, "ten", None, 15.0, cut=True),
            loop(TOOL_ROW, "ten", "tasks_add", 0.6),
            loop(TOOL_ROW, "ten", None, 16.0, cut=True),
            loop(TOOL_ROW, "ten", "tasks_add", 2.2),
            loop(TOOL_ROW, "ten", "tasks_add", 7.7),
            loop(TOOL_ROW, "ten", "tasks_add", 1.1),
            loop(TOOL_ROW, "ten", "tasks_add", 5.5),
            loop(TOOL_ROW, "ten", "tasks_add", 3.3),
            loop(TOOL_ROW, "ten", "tasks_add", 8.8),
            loop(TOOL_ROW, "ten", "tasks_add", 6.6),
        ]
    )
    assert (ten.p50_s, ten.p90_s) == (5.5, 15.0)


def test_scores_come_in_the_order_kind_and_model_first_appear() -> None:
    found = scores(
        [
            loop(TOOL_ROW, "flash", "tasks_add", 1.0),
            route(TOOL_ROW, "hydrogen", "new_task", 1.0),
            loop(TOOL_ROW, "hydrogen", "tasks_add", 1.0),
            loop(SILENT_ROW, "flash", None, 1.0),
            route(SILENT_ROW, "lite", "other", 1.0),
            route(TOOL_ROW, "hydrogen", "new_task", 1.0),
        ]
    )
    assert [(score.kind, score.model) for score in found] == [
        ("loop", "flash"),
        ("route", "hydrogen"),
        ("loop", "hydrogen"),
        ("route", "lite"),
    ]
    assert scores([]) == [], "no (kind, model) in the runs, no score"


# --- report ---------------------------------------------------------------------------------------


def lines_of(text: str, kind: str, model: str) -> list[str]:
    return [line for line in text.splitlines() if kind in line and model in line]


def has_fraction(line: str, top: int, bottom: int) -> bool:
    return re.search(rf"(?<!\d){top}\s*/\s*{bottom}(?!\d)", line) is not None


def has_count(line: str, count: int) -> bool:
    return re.search(rf"(?<![\d.,/]){count}(?![\d.,/])", line) is not None


def has_seconds(line: str, whole: int, tenth: int, exact: bool) -> bool:
    tail = r"(?!\d)" if exact else r"\d*"
    return re.search(rf"(?<![\d.,]){whole}[.,]{tenth}{tail}", line) is not None


def test_report_gives_a_line_per_score_with_all_its_numbers() -> None:
    text = report(
        [
            Score("loop", "hydrogen", 9, 7, 9, 7, 9, 3, 12.3, 20.1),
            Score("route", "hydrogen", 15, 11, 15, 6, 8, 0, 1.2, 2.4),
            Score("loop", "flash", 8, 4, 8, 4, 8, 2, 8.5, 14.2),
        ]
    )
    for kind, model, right, plain, timeouts, p50, p90 in (
        ("loop", "hydrogen", (7, 9), (7, 9), 3, (12, 3), (20, 1)),
        ("route", "hydrogen", (11, 15), (6, 8), 0, (1, 2), (2, 4)),
        ("loop", "flash", (4, 8), (4, 8), 2, (8, 5), (14, 2)),
    ):
        lines = lines_of(text, kind, model)
        assert len(lines) == 1, f"one line for {kind} {model}, the report has {lines}:\n{text}"
        line = lines[0]
        assert has_fraction(line, *right), f"right/total {right}: {line}"
        assert has_fraction(line, *plain), f"plain_right/plain_total {plain}: {line}"
        assert has_count(line, timeouts), f"timeouts {timeouts}: {line}"
        assert has_seconds(line, *p50, exact=False), f"p50_s {p50}: {line}"
        assert has_seconds(line, *p90, exact=False), f"p90_s {p90}: {line}"


def test_report_gives_the_seconds_with_one_digit_after_the_comma() -> None:
    text = report([Score("loop", "lite", 4, 1, 4, 1, 4, 1, 3.14159, 15.0)])
    lines = lines_of(text, "loop", "lite")
    assert len(lines) == 1, text
    assert has_seconds(lines[0], 3, 1, exact=True), f"p50_s 3.14159 as 3.1: {lines[0]}"
    assert has_seconds(lines[0], 15, 0, exact=True), f"p90_s 15.0 as 15.0: {lines[0]}"


def test_report_leaves_out_a_kind_and_model_with_no_counted_rows() -> None:
    text = report(
        scores(
            [
                loop(TOOL_ROW, "flash", "tasks_add", 1.0),
                loop(CASE_ROW, "lite", None, 2.0),
                loop(PLAN_ROW, "lite", None, 3.0),
                route(CASE_ROW, "server", "no", 1.0),
            ]
        )
    )
    assert [line for line in text.splitlines() if "lite" in line] == [], text
    assert len(lines_of(text, "loop", "flash")) == 1, text
    assert len(lines_of(text, "route", "server")) == 1, text


# --- I1 -------------------------------------------------------------------------------------------

Sample = tuple[str, list[Run], dict[Pair, list[float]]]


def samples() -> list[Sample]:
    """Sets of runs from the I1 «Domain», each with its counted rows' seconds per (kind, model), by hand."""
    same = loop(TOOL_ROW, "e", "tasks_add", 5.0)
    parts: list[Sample] = [
        ("empty", [], {}),
        ("one model", [loop(TOOL_ROW, "a", "tasks_add", 3.0)], {("loop", "a"): [3.0]}),
        (
            "several models, both kinds",
            [
                loop(TOOL_ROW, "a", "tasks_add", 4.4),
                route(TOOL_ROW, "a", "new_task", 0.9),
                loop(TOOL_ROW, "a", "help", 0.6),
                loop(SILENT_ROW, "b", None, 2.5),
                loop(TOOL_ROW, "a", "tasks_add", 9.1),
                route(CASE_ROW, "a", "no", 1.9),
                loop(TOOL_ROW, "a", None, 2.2),
                loop(TOOL_ROW, "b", "help", 3.5),
                loop(TOOL_ROW, "a", "tasks_add", 7.7),
                loop(TOOL_ROW, "a", "tasks_add", 1.1),
                route(PLAN_ROW, "a", "yes", 2.9),
                loop(TOOL_ROW, "a", "calendar_list", 5.5),
                loop(NO_INTENT_ROW, "b", "tasks_delete", 4.5),
                loop(TOOL_ROW, "a", "tasks_add", 3.3),
                loop(TOOL_ROW, "a", "tasks_add", 8.8),
                route(SILENT_ROW, "a", "unsure", 3.9),
                loop(TOOL_ROW, "a", "tasks_add", 6.6),
            ],
            {
                ("loop", "a"): [4.4, 0.6, 9.1, 2.2, 7.7, 1.1, 5.5, 3.3, 8.8, 6.6],
                ("loop", "b"): [2.5, 3.5, 4.5],
                ("route", "a"): [0.9, 1.9, 2.9, 3.9],
            },
        ),
        (
            "all timed_out",
            [
                loop(TOOL_ROW, "t", None, 15.0, cut=True),
                loop(SILENT_ROW, "t", None, 15.2, cut=True),
                route(TOOL_ROW, "t", None, 15.0, cut=True),
                route(CASE_ROW, "t", None, 16.0, cut=True),
            ],
            {("loop", "t"): [15.0, 15.2], ("route", "t"): [15.0, 16.0]},
        ),
        (
            "loop rows with reply_to",
            [
                loop(CASE_ROW, "s", None, 99.0, cut=True),
                loop(PLAN_ROW, "s", None, 0.01),
                loop(TOOL_ROW, "s", "tasks_add", 2.0),
                loop(SILENT_ROW, "s", None, 4.0),
            ],
            {("loop", "s"): [2.0, 4.0]},
        ),
        (
            "no row without reply_to",
            [
                loop(CASE_ROW, "n", None, 7.0),
                route(CASE_ROW, "n", "no", 1.0),
                loop(PLAN_ROW, "n", None, 8.0),
                route(PLAN_ROW, "n", "yes", 2.0),
            ],
            {("route", "n"): [1.0, 2.0]},
        ),
        (
            "the same seconds, a repeated run",
            [
                same,
                same,
                loop(SILENT_ROW, "e", "help", 5.0),
                loop(TOOL_ROW, "e", None, 5.0),
                route(TOOL_ROW, "e", "new_task", 5.0),
                route(TOOL_ROW, "e", "new_task", 5.0),
                route(SILENT_ROW, "e", None, 5.0),
            ],
            {("loop", "e"): [5.0, 5.0, 5.0, 5.0], ("route", "e"): [5.0, 5.0, 5.0]},
        ),
        (
            "intent None",
            [
                route(NO_INTENT_ROW, "i", None, 1.0),
                route(NO_INTENT_ROW, "i", "other", 2.0),
                loop(NO_INTENT_ROW, "i", "tasks_delete", 3.0),
                route(NO_INTENT_ROW, "i", None, 15.0, cut=True),
            ],
            {("route", "i"): [1.0, 2.0, 15.0], ("loop", "i"): [3.0]},
        ),
    ]
    runs: list[Run] = []
    counted: dict[Pair, list[float]] = {}
    for _, part_runs, part_counted in parts:
        runs += part_runs
        for pair, seconds in part_counted.items():
            counted[pair] = counted.get(pair, []) + seconds
    return [*parts, ("all of them together", runs, counted)]


def test_I1_every_score_stays_inside_its_counted_rows() -> None:
    for label, runs, counted in samples():
        for score in scores(runs):
            seconds = counted.get((score.kind, score.model), [])
            where = f"{label}: {score}"
            assert score.runs == len(seconds), (
                f"runs is the number of counted rows ({len(seconds)}) — {where}"
            )
            assert 0 <= score.right <= score.total == score.runs, where
            assert 0 <= score.plain_right <= score.plain_total <= score.total, where
            assert score.timeouts <= score.runs, where
            assert score.p50_s <= score.p90_s, where
            if seconds:
                assert score.p50_s in seconds and score.p90_s in seconds, (
                    f"percentile outside {seconds} — {where}"
                )
            else:
                assert (score.p50_s, score.p90_s) == (0.0, 0.0), where
