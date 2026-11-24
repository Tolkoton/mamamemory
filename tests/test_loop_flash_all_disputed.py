"""Disputed contract tests of the slice loop-flash-all: the readings that stand on a question to the sealed
contract `.engine/slices/loop-flash-all.md`. Sealed after the slice planner's answer.

Q1 — the value of `tools.SEVERAL` itself, beside the descriptions (the cold reader's N7 calls appending the
sentence to the three descriptions directly «the same behaviour»).
Q2 — «`input` — рівний `input` `list-then-all`» as the whole input, `at` of the exchange and the string of
`now` included, not only what the sealed recent-turns test compares.
"""

from mamamemory import tools
from tests.loop_flash_all_world import NEW_CASES, SEVERAL_TEXT, list_then_all, new_case


def test_q1_tools_several_is_exactly_the_one_line_of_the_contract() -> None:
    assert tools.SEVERAL == SEVERAL_TEXT, tools.SEVERAL


def test_q2_the_three_inputs_equal_the_whole_input_of_list_then_all() -> None:
    base = list_then_all().input
    wrong = {name: new_case(name).input for name in NEW_CASES if new_case(name).input != base}
    assert not wrong, (base, wrong)
