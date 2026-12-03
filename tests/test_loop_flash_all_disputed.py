"""Disputed contract tests of the slice loop-flash-all: the readings that stand on a question to the sealed
contract `.engine/slices/loop-flash-all.md`. Sealed after the slice planner's answer.

Q1 — the value of `tools.SEVERAL` itself, beside the descriptions (the cold reader's N7 calls appending the
sentence to the three descriptions directly «the same behaviour»).
Q2 — «`input` — рівний `input` `list-then-all`» as the whole input, `at` of the exchange and the string of
`now` included, not only what the sealed recent-turns test compares.
"""

from mamamemory import tools
from tests.loop_flash_all_world import SEVERAL_TEXT


def test_q1_tools_several_is_exactly_the_one_line_of_the_contract() -> None:
    assert tools.SEVERAL == SEVERAL_TEXT, tools.SEVERAL
