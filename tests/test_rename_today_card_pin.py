"""Pin of the today-card-by-time behaviour that `tools._row_at` carried in rename-core (f11 S1).

name-by-time (f11 S2) replaced `_row_at` with `tools.resolve_by_time`. These tests pass on the code before
that replacement and after it (`bugfix.py pins`): today's card shown, one row at the time, gives the plain
question with no day, and a time with no row on today's card proposes nothing.
"""

from typing import Any

from mamamemory.integrations.store import InMemoryStore
from tests.rename_core_world import SAM, Ev, RenameGoogle, at, context, today_card_exchange, tool


def _sam() -> RenameGoogle:
    return RenameGoogle(events=[Ev("e16", SAM, at(16), at(17)), Ev("e17", "ping Lutz", at(17), at(18))])


def _run(google: RenameGoogle, args: dict[str, Any], exchanges: list[dict[str, Any]]) -> Any:
    return tool("rename").run(context(google, InMemoryStore(), exchanges), args).reply


def test_row_at_today_card_one_row_asks_the_plain_question() -> None:
    google = _sam()
    card = today_card_exchange(("16:00", SAM, "e16"), ("17:00", "ping Lutz", "e17"))
    got = _run(google, {"at_time": "16:00", "append": "слайди"}, [card])
    assert got is not None and got.text == f"Змінити назву «{SAM}» на «{SAM}, слайди»?"
    assert got.choices == ["так", "ні"]
    assert google.writes == []


def test_row_at_today_card_no_row_at_the_time_proposes_nothing() -> None:
    google = _sam()
    card = today_card_exchange(("17:00", "ping Lutz", "e17"))
    got = _run(google, {"at_time": "16:00", "append": "слайди"}, [card])
    assert got is not None and got.question is None
    assert google.writes == []
