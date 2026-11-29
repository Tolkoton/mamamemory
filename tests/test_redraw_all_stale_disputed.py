"""Disputed contract tests of the slice redraw-all (question Q1), sealed after the slice planner's answer.

Q1: a request whose only shown cards are stale day or week cards (no «Задачі в списку», no agenda card whose
day lasts), with `config.use_tasks` on — is `list_open_tasks` called? The contract names `timezone()` and
`list_agenda` as not called for a stale card and says «застаріла гілка не перечитує»; it says tasks are read
«один `list_open_tasks` на запит» and are not read «без `config.use_tasks` і без картки задач». The reading
taken: the stale branch reads nothing, so with only stale cards shown the tasks are not read either.

Written by the slice tester from the sealed contract `.engine/slices/redraw-all.md`, without the code.
"""

from datetime import date

from tests.redraw_all_world import STALE_NEXT_WEEK, STALE_TODAY, STALE_TOMORROW, Calendar, redraw, shown, task


def test_q1_with_only_stale_cards_shown_the_tasks_are_not_read() -> None:
    calendar = Calendar(tasks=(task("t-doc", "Лікар", date(2026, 11, 19)),)).wrote(
        ("delete_task", "t-doc", {"due": ""})
    )
    found = redraw(calendar, shown(STALE_TODAY, STALE_TOMORROW, STALE_NEXT_WEEK))
    assert sorted(e["card_id"] for e in found) == ["c1", "c2", "c3"], found
    assert calendar.count("list_open_tasks") == 0, calendar.log
    assert calendar.log == [], calendar.log
