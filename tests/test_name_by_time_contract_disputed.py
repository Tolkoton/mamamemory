"""Disputed contract tests of name-by-time (f11 S2): each takes a reading of a line the contract lets two
ways, named by its question id; sealed after the slice planner answers.

Written by the slice tester from the sealed contract `.engine/slices/name-by-time.md`, without the code.
"""

from datetime import date

from mamamemory.tools import Row, _shown_card, resolve_by_time
from tests.name_by_time_contract_world import BERLIN, NOW_TUE, SHOWN_MON, CGoogle, context, ev, shown
from tests.rename_contract_world import tool


def test_q1_day_label_of_a_morning_row_says_the_hour_without_a_leading_zero() -> None:
    google = CGoogle(events=[ev("e-wed", "Зарядка", 12, 2, 9)])
    exchanges = shown(google, "week", SHOWN_MON)
    assert resolve_by_time(_shown_card(exchanges), "09:00", "", NOW_TUE, BERLIN) == Row(
        "e-wed", date(2026, 12, 2), "середа, 9:00", ""
    )
    result = tool("rename").run(context(google, exchanges, NOW_TUE), {"at_time": "9:00", "append": "вода"})
    assert result.reply is not None
    assert result.reply.text == "Змінити назву (середа, 9:00): «Зарядка» на «Зарядка, вода»?", result
