"""Contract tests of the slice row-press on `_redraw` of the HTTP layer (Seam 3: the overlay of the reread
list with the writes of this request), on `schedule.tasks_card`, and the invariant I2.

Written by the slice tester from the sealed contract `.engine/slices/row-press.md`, without the code.
`_redraw(reply, shown, calendar, config)` is called as the contract names it, over one view of the stand-in
Google whose `changes` are set by hand (what the writes of a request would have left) and whose
`list_open_tasks` answers a chosen reread list. A card in an answer is read whether it is a `Card` or its
JSON (`rows`); dates are written by hand («до 1 грудня» is 1 December).
"""

from datetime import date
from typing import Any

from mamamemory.http import app as http_app
from mamamemory.planning import schedule
from tests.row_press_world import (
    NO_OPEN,
    SHOWN,
    TASKS_TITLE,
    Change,
    Google,
    Work,
    config,
    new,
    reply,
    rows,
    task,
    work,
)
from tests.tasks_list_world import ListCalendar, listed

FIN = "Finanzamt"
DOCTOR = "Лікар"


def redraw(
    reread: list[Any],
    changes: list[Change],
    *,
    stale_row: bool = False,
    shown: list[Any] | None = None,
    google: Google | None = None,
) -> Any:
    state = google if google is not None else Google(reread=list(reread))
    view = Work(state)
    view.changes = list(changes)
    answered = reply("Видалила «Finanzamt».", stale_row=stale_row)
    return new(http_app, "_redraw")(answered, SHOWN if shown is None else shown, work(view), config())


def one_card(found: Any) -> list[tuple[str, str | None, str | None]]:
    assert isinstance(found, list) and len(found) == 1, found
    entry = found[0]
    assert entry["card_id"] == "c1", entry
    assert isinstance(entry["text"], str), entry
    return rows(entry["card"])


# ------------------------------------------------------------------ Seam 3: the overlay


def test_seam3_a_deleted_task_google_still_lists_is_left_out() -> None:
    found = redraw([task("t-1", "Купити мило"), task("t-2", DOCTOR)], [("delete_task", "t-1", {"due": ""})])
    assert one_card(found) == [(DOCTOR, None, "t-2")]
    assert "Купити мило" not in found[0]["text"]


def test_seam3_the_next_repeating_task_with_a_new_id_is_in_the_card() -> None:
    reread = [task("t-fin", FIN, date(2026, 11, 1)), task("t-fin-2", FIN, date(2026, 12, 1))]
    found = redraw(reread, [("delete_task", "t-fin", {"due": "2026-11-01"})])
    assert one_card(found) == [(FIN, "до 1 грудня", "t-fin-2")]


def test_seam3_completed_with_a_due_the_same_id_with_a_later_due_stays_with_the_reread_due() -> None:
    found = redraw(
        [task("t-fin", FIN, date(2026, 12, 1))], [("complete_task", "t-fin", {"due": "2026-11-01"})]
    )
    assert one_card(found) == [(FIN, "до 1 грудня", "t-fin")]
    assert "1 грудня" in found[0]["text"]


def test_seam3_completed_with_a_due_the_same_id_with_the_same_due_is_left_out() -> None:
    found = redraw(
        [task("t-fin", FIN, date(2026, 11, 1)), task("t-2", DOCTOR)],
        [("complete_task", "t-fin", {"due": "2026-11-01"})],
    )
    assert one_card(found) == [(DOCTOR, None, "t-2")]


def test_seam3_deleted_with_a_due_the_same_id_later_stays_the_same_due_is_left_out() -> None:
    found = redraw([task("t-fin", FIN, date(2026, 12, 1))], [("delete_task", "t-fin", {"due": "2026-11-01"})])
    assert one_card(found) == [(FIN, "до 1 грудня", "t-fin")]
    found = redraw(
        [task("t-fin", FIN, date(2026, 11, 1)), task("t-2", DOCTOR)],
        [("delete_task", "t-fin", {"due": "2026-11-01"})],
    )
    assert one_card(found) == [(DOCTOR, None, "t-2")]


def test_seam3_deleted_without_a_due_is_left_out_with_any_reread_due() -> None:
    for reread_due in (None, date(2026, 11, 1), date(2026, 12, 1)):
        found = redraw(
            [task("t-x", "Купити мило", reread_due), task("t-2", DOCTOR)],
            [("delete_task", "t-x", {"due": ""})],
        )
        assert one_card(found) == [(DOCTOR, None, "t-2")], reread_due


def test_seam3_patch_task_shows_the_new_due_and_the_new_title() -> None:
    found = redraw([task("t-1", DOCTOR, date(2026, 11, 24))], [("patch_task", "t-1", {"due": "2026-12-05"})])
    assert one_card(found) == [(DOCTOR, "до 5 грудня", "t-1")]
    found = redraw(
        [task("t-1", DOCTOR, date(2026, 11, 24))], [("patch_task", "t-1", {"title": "Лікар Шмідт"})]
    )
    assert one_card(found) == [("Лікар Шмідт", "до 24 листопада", "t-1")]


def test_seam3_one_read_for_every_shown_tasks_card() -> None:
    google = Google(reread=[task("t-1", "Купити мило"), task("t-2", DOCTOR)])
    shown = [
        {"card_id": "c1", "source": {"kind": "tasks"}},
        {"card_id": "c2", "source": {"kind": "tasks"}},
        {"card_id": "c3", "source": {"kind": "tasks"}},
    ]
    found = redraw([], [("delete_task", "t-1", {"due": ""})], shown=shown, google=google)
    assert sorted(entry["card_id"] for entry in found) == ["c1", "c2", "c3"]
    for entry in found:
        assert rows(entry["card"]) == [(DOCTOR, None, "t-2")]
    assert google.reads.count("list_open_tasks") == 1, google.reads


def test_seam3_stale_row_without_writes_redraws_the_reread_list() -> None:
    found = redraw([task("t-2", DOCTOR)], [], stale_row=True)
    assert one_card(found) == [(DOCTOR, None, "t-2")]


def test_seam3_neither_writes_nor_stale_row_is_none() -> None:
    google = Google(reread=[task("t-2", DOCTOR)])
    assert redraw([], [], google=google) is None
    assert google.reads == []


def test_seam3_without_a_tasks_card_in_shown_is_none_and_changes_are_not_touched() -> None:
    class NoChanges:
        """A test fake of an older slice: no `changes` at all."""

        def list_open_tasks(self) -> list[Any]:
            raise AssertionError("read without a tasks card in shown")

    for shown in ([], [{"card_id": "c2", "source": {"kind": "agenda"}}]):
        answered = reply("Видалила «Лікар».", stale_row=True)
        assert new(http_app, "_redraw")(answered, shown, NoChanges(), config()) is None, shown


def test_seam3_a_failed_read_is_failed_for_the_cards() -> None:
    google = Google(list_error=RuntimeError("tasks down"))
    shown = [{"card_id": "c1", "source": {"kind": "tasks"}}, {"card_id": "c2", "source": {"kind": "tasks"}}]
    found = redraw([], [("delete_task", "t-1", {"due": ""})], shown=shown, google=google)
    assert sorted(found, key=lambda e: e["card_id"]) == [
        {"card_id": "c1", "failed": True},
        {"card_id": "c2", "failed": True},
    ]


def test_seam3_an_empty_reread_is_the_one_row_card_without_task_id() -> None:
    found = redraw([], [("delete_task", "t-1", {"due": ""})])
    assert one_card(found) == [(NO_OPEN, None, None)]


# ------------------------------------------------------------------ tasks_card


def test_tasks_card_rows_carry_task_id_and_the_card_its_source() -> None:
    made, text = new(schedule, "tasks_card")(
        [task("t1", "оплатити світло"), task("t2", "нотаріус", date(2026, 11, 13))]
    )
    assert made.title == TASKS_TITLE
    assert new(made, "source") == {"kind": "tasks"}
    assert rows(made) == [("оплатити світло", None, "t1"), ("нотаріус", "до 13 листопада", "t2")]
    assert "оплатити світло" in text and "нотаріус" in text


def test_tasks_card_of_an_empty_list_is_one_row_without_task_id() -> None:
    made, _ = new(schedule, "tasks_card")([])
    assert rows(made) == [(NO_OPEN, None, None)]


def test_tasks_reply_card_rows_carry_task_id() -> None:
    shown = listed(ListCalendar(task("t1", "оплатити світло"), task("t2", "нотаріус", date(2026, 11, 13))))
    assert shown.card is not None
    assert new(shown.card, "source") == {"kind": "tasks"}
    assert rows(shown.card) == [("оплатити світло", None, "t1"), ("нотаріус", "до 13 листопада", "t2")]


# ------------------------------------------------------------------ I2


def test_I2_the_redrawn_card_never_has_a_task_in_the_occurrence_this_request_closed() -> None:
    nov1, dec1, oct1 = date(2026, 11, 1), date(2026, 12, 1), date(2026, 10, 1)
    other = task("t-2", DOCTOR)
    cases: list[tuple[list[Any], list[Change], list[tuple[str, str | None, str | None]]]] = [
        # the reread list still holds the closed id with the old due: left out, for both kinds of write
        (
            [task("t-fin", FIN, nov1), other],
            [("delete_task", "t-fin", {"due": "2026-11-01"})],
            [(DOCTOR, None, "t-2")],
        ),
        (
            [task("t-fin", FIN, nov1), other],
            [("complete_task", "t-fin", {"due": "2026-11-01"})],
            [(DOCTOR, None, "t-2")],
        ),
        # the same id with a later due (Google kept it for the next occurrence): in the card with that due
        (
            [task("t-fin", FIN, dec1)],
            [("delete_task", "t-fin", {"due": "2026-11-01"})],
            [(FIN, "до 1 грудня", "t-fin")],
        ),
        (
            [task("t-fin", FIN, dec1)],
            [("complete_task", "t-fin", {"due": "2026-11-01"})],
            [(FIN, "до 1 грудня", "t-fin")],
        ),
        # an earlier due, or none, is not a later occurrence
        (
            [task("t-fin", FIN, oct1), other],
            [("complete_task", "t-fin", {"due": "2026-11-01"})],
            [(DOCTOR, None, "t-2")],
        ),
        (
            [task("t-fin", FIN, None), other],
            [("delete_task", "t-fin", {"due": "2026-11-01"})],
            [(DOCTOR, None, "t-2")],
        ),
        # a task without a due: its id is left out whatever the reread due
        (
            [task("t-x", "Купити мило", dec1), other],
            [("complete_task", "t-x", {"due": ""})],
            [(DOCTOR, None, "t-2")],
        ),
        ([task("t-x", "Купити мило"), other], [("delete_task", "t-x", {"due": ""})], [(DOCTOR, None, "t-2")]),
        # the next occurrence under a new id
        (
            [task("t-fin", FIN, nov1), task("t-fin-2", FIN, dec1)],
            [("complete_task", "t-fin", {"due": "2026-11-01"})],
            [(FIN, "до 1 грудня", "t-fin-2")],
        ),
        # two writes in one request (a plan closing an origin, then a deletion), the list up to date
        (
            [task("t-o", "оплатити світло", dec1), other],
            [("complete_task", "t-o", {"due": "2026-11-01"}), ("delete_task", "t-2", {"due": ""})],
            [("оплатити світло", "до 1 грудня", "t-o")],
        ),
        ([], [("delete_task", "t-2", {"due": ""})], [(NO_OPEN, None, None)]),
    ]
    for reread, changes, expected in cases:
        for shown in (
            [{"card_id": "c1", "source": {"kind": "tasks"}}],
            [{"card_id": "c1", "source": {"kind": "tasks"}}, {"card_id": "c9", "source": {"kind": "tasks"}}],
        ):
            found = redraw(reread, changes, shown=shown)
            assert isinstance(found, list) and len(found) == len(shown), (changes, found)
            for entry in found:
                assert rows(entry["card"]) == expected, (reread, changes, entry)
