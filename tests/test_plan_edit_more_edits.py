"""Contract tests of the slice plan-edit-more on the three new edits — `rename`, `merge`, `split` — (Seam 3,
3a, 3c) through `planning.answer_plan` under a shown proposal and through `planning._edited` on the draft.

Written by the slice tester from the sealed contract `.engine/slices/plan-edit-more.md`, without the code.
`NOW` is Monday 9 November 2026, 10:07 Berlin (CET, UTC+1). Every row is on Thursday 12 November unless
named; 11:00 Berlin = 10:00Z. `ADD_DEFAULT_MIN` is the contract's 60 minutes, written by hand.
"""

from typing import Any

from tests.plan_edit_exits_world import (
    MEETING,
    NOT_UNDERSTOOD_EDIT,
    Exits,
    exits,
    instant,
    items_of,
    utc,
)
from tests.plan_edit_more_world import (
    FRIDAY,
    LUNCH,
    MEETING_TRIP,
    THURSDAY,
    TRIP,
    WALK,
    by_id,
    draft_of,
    edit,
    edited,
    removed,
    timed,
    untimed,
)

BREAD_MILK = "купити хліб, молоко"


def at(hhmm: str, day: str = THURSDAY) -> str:
    return f"{day}T{hhmm}:00"


def timed_items(reply: Any) -> list[tuple[str, Any, Any]]:
    return [(t, instant(s), instant(e)) for t, s, e in items_of(reply)]


def shown_world(*tasks: dict[str, Any]) -> tuple[Exits, Any]:
    w = exits()
    return w, w.show(*tasks)


def ids(reply: Any) -> tuple[str, str]:
    assert reply.plan is not None, f"expected a proposal, got {reply!r}"
    return reply.plan.plan_id, reply.plan.fingerprint


# ------------------------------------------------------------------ rename


def test_seam3_rename_gives_the_row_its_new_title_and_an_empty_title_is_a_miss() -> None:
    w, shown = shown_world(timed(MEETING, at("11:00")))
    reply = w.say("назви Обід з Ганною", shown.question, parse=edit("rename", title=LUNCH))
    assert timed_items(reply) == [(LUNCH, utc(12, 10), utc(12, 11))], reply
    assert w.nothing_written()
    for title in (None, "", "   ", "«»", " «  » ", '""', "''"):
        m, proposal = shown_world(timed(MEETING, at("11:00")))
        missed = m.say("назви …", proposal.question, parse=edit("rename", title=title))
        assert missed.text == NOT_UNDERSTOOD_EDIT, (title, missed)
    out, proposal = shown_world(timed(MEETING, at("11:00")))
    missed = out.say("назви …", proposal.question, parse=edit("rename", number=2, title=LUNCH))
    assert missed.text == NOT_UNDERSTOOD_EDIT, missed


# ------------------------------------------------------------------ merge


def test_seam3_merge_of_two_rows_by_numbers_and_by_null_is_one_row_from_the_first_start_to_the_last_end() -> (
    None
):
    for numbers in ([1, 2], None):
        w, shown = shown_world(timed(MEETING, at("11:00")), timed(TRIP, at("12:00")))
        reply = w.say("це одна зустріч", shown.question, parse=edit("merge", number=None, numbers=numbers))
        assert timed_items(reply) == [(f"{MEETING}, {TRIP}", utc(12, 10), utc(12, 12))], (numbers, reply)
        tasks = by_id(draft_of(w)["tasks"])
        assert not removed(tasks["t1"]) and removed(tasks["t2"]), (numbers, tasks)
        assert w.nothing_written(), numbers


def test_seam3_merge_names_the_rows_in_the_order_of_their_starts() -> None:
    w, shown = shown_world(timed(TRIP, at("12:00")), timed(MEETING, at("11:00")))
    reply = w.say("це одна зустріч", shown.question, parse=edit("merge", number=None, numbers=None))
    assert timed_items(reply) == [(f"{MEETING}, {TRIP}", utc(12, 10), utc(12, 12))], reply


def test_seam3_merge_with_null_leaves_a_task_without_time_as_it_was() -> None:
    w, shown = shown_world(timed(MEETING, at("11:00")), untimed("купити хліб"), timed(TRIP, at("12:00")))
    before = by_id(draft_of(w)["tasks"])
    reply = w.say("це одна зустріч", shown.question, parse=edit("merge", number=None, numbers=None))
    assert timed_items(reply) == [(f"{MEETING}, {TRIP}", utc(12, 10), utc(12, 12))], reply
    assert reply.plan is not None and [str(i["title"]) for i in reply.plan.untimed] == ["купити хліб"], reply
    assert by_id(draft_of(w)["tasks"])["t2"] == before["t2"]


def test_seam3a_merge_applies_only_to_two_or_more_timed_rows_of_one_day_in_range() -> None:
    lawful, proposal = shown_world(timed(MEETING, at("11:00")), timed(TRIP, at("12:00")))
    in_any_order = edit("merge", number=None, numbers=[2, 1])
    merged = lawful.say("це одна зустріч", proposal.question, parse=in_any_order)
    assert timed_items(merged) == [(f"{MEETING}, {TRIP}", utc(12, 10), utc(12, 12))], merged
    cases: list[tuple[str, tuple[dict[str, Any], ...], list[int] | None]] = [
        ("one row", (timed(MEETING, at("11:00")),), None),
        ("one row named twice", (timed(MEETING, at("11:00")), timed(TRIP, at("12:00"))), [1, 1]),
        ("a number out of range", (timed(MEETING, at("11:00")), timed(TRIP, at("12:00"))), [1, 3]),
        ("a number below one", (timed(MEETING, at("11:00")), timed(TRIP, at("12:00"))), [0, 1]),
        ("a row without time named", (timed(MEETING, at("11:00")), untimed("купити хліб")), [1, 2]),
        (
            "one timed row and one without time, null",
            (timed(MEETING, at("11:00")), untimed("купити хліб")),
            None,
        ),
        ("rows of two days", (timed(MEETING, at("11:00")), timed(TRIP, at("12:00", FRIDAY))), None),
        ("rows of two days named", (timed(MEETING, at("11:00")), timed(TRIP, at("12:00", FRIDAY))), [1, 2]),
    ]
    for name, tasks, numbers in cases:
        w, shown = shown_world(*tasks)
        reply = w.say("це одна зустріч", shown.question, parse=edit("merge", number=None, numbers=numbers))
        assert reply.text == NOT_UNDERSTOOD_EDIT, (name, reply)
        assert reply.plan == shown.plan, (name, reply)
        assert w.nothing_written(), name


def test_seam3c_merge_of_overlapping_rows_and_of_rows_with_a_gap_ends_at_the_latest_end() -> None:
    w, shown = shown_world(timed(MEETING, at("11:00"), 180), timed(TRIP, at("12:00"), 60))
    reply = w.say("це одна зустріч", shown.question, parse=edit("merge", number=None, numbers=None))
    assert timed_items(reply) == [(f"{MEETING}, {TRIP}", utc(12, 10), utc(12, 13))], reply

    g, gap = shown_world(timed(MEETING, at("11:00"), 30), timed(TRIP, at("15:00"), 60))
    joined = g.say("це одна зустріч", gap.question, parse=edit("merge", number=None, numbers=None))
    assert timed_items(joined) == [(f"{MEETING}, {TRIP}", utc(12, 10), utc(12, 15))], joined


def test_seam3c_merge_ends_a_row_without_duration_after_add_default_min() -> None:
    w, _shown = shown_world(timed(MEETING, at("11:00"), 30), timed(TRIP, at("11:30"), 15))
    draft = draft_of(w)
    draft["tasks"][0]["duration_min"] = None
    tasks = edited(draft, edit("merge", number=None, numbers=[1, 2]))
    assert tasks is not None
    merged = by_id(tasks)["t1"]
    assert merged["start_local"] == at("11:00"), merged
    assert merged["title"] == f"{MEETING}, {TRIP}", merged
    assert merged["duration_min"] == 60, merged
    assert removed(by_id(tasks)["t2"]), tasks


# ------------------------------------------------------------------ split


def test_seam3_split_without_the_models_titles_parts_the_title_at_comma_one_after_another() -> None:
    w, shown = shown_world(timed(MEETING_TRIP, at("11:00")))
    reply = w.say("це дві окремі", shown.question, parse=edit("split", titles=None))
    assert sorted(timed_items(reply), key=lambda i: i[1]) == [
        (MEETING, utc(12, 10), utc(12, 11)),
        ("Фрайбург", utc(12, 11), utc(12, 12)),
    ], reply
    tasks = draft_of(w)["tasks"]
    assert [(t["task_id"], t["order"], t["title"]) for t in tasks] == [
        ("t1", 0, MEETING),
        ("t2", 1, "Фрайбург"),
    ], tasks
    assert w.nothing_written()


def test_seam3_split_takes_the_models_titles_when_there_are_two_or_more() -> None:
    w, shown = shown_world(timed(MEETING_TRIP, at("11:00")))
    reply = w.say("це дві окремі", shown.question, parse=edit("split", titles=[LUNCH, WALK]))
    assert sorted(timed_items(reply), key=lambda i: i[1]) == [
        (LUNCH, utc(12, 10), utc(12, 11)),
        (WALK, utc(12, 11), utc(12, 12)),
    ], reply
    one, proposal = shown_world(timed(MEETING_TRIP, at("11:00")))
    fallback = one.say("це дві окремі", proposal.question, parse=edit("split", titles=[LUNCH]))
    assert sorted(timed_items(fallback), key=lambda i: i[1]) == [
        (MEETING, utc(12, 10), utc(12, 11)),
        ("Фрайбург", utc(12, 11), utc(12, 12)),
    ], fallback


def test_seam3_split_applies_only_to_a_row_in_range_with_two_or_more_parts() -> None:
    lawful, proposal = shown_world(timed(MEETING_TRIP, at("11:00")))
    parted = lawful.say("це дві окремі", proposal.question, parse=edit("split", titles=None))
    assert len(timed_items(parted)) == 2, parted
    cases: list[tuple[str, int | None, list[str] | None]] = [
        ("a title without comma and no titles", 1, None),
        ("one title of the model and none to part", 1, ["Обід"]),
        ("a number out of range", 2, None),
        ("no number", None, None),
    ]
    for name, number, titles in cases:
        w, shown = shown_world(timed(MEETING, at("11:00")))
        reply = w.say("це дві окремі", shown.question, parse=edit("split", number=number, titles=titles))
        assert reply.text == NOT_UNDERSTOOD_EDIT, (name, reply)
        assert w.nothing_written(), name


def test_seam3_split_of_a_row_without_time_gives_tasks_without_time() -> None:
    w, shown = shown_world(untimed(BREAD_MILK))
    reply = w.say("це дві окремі", shown.question, parse=edit("split", titles=None))
    assert reply.plan is not None, reply
    assert reply.plan.items == [], reply
    assert sorted(str(i["title"]) for i in reply.plan.untimed) == ["купити хліб", "молоко"], reply
    tasks = draft_of(w)["tasks"]
    assert [(t["title"], t["needs_time"]) for t in tasks] == [("купити хліб", False), ("молоко", False)], (
        tasks
    )
    assert w.nothing_written()


def test_seam3c_split_of_a_ninety_minute_row_gives_parts_of_ninety_minutes() -> None:
    w, shown = shown_world(timed(MEETING_TRIP, at("11:00"), 90))
    reply = w.say("це дві окремі", shown.question, parse=edit("split", titles=None))
    assert sorted(timed_items(reply), key=lambda i: i[1]) == [
        (MEETING, utc(12, 10), utc(12, 11, 30)),
        ("Фрайбург", utc(12, 11, 30), utc(12, 13)),
    ], reply


def test_seam3c_split_of_a_row_without_duration_gives_parts_of_add_default_min() -> None:
    w, _shown = shown_world(timed(MEETING_TRIP, at("11:00"), 90))
    draft = draft_of(w)
    draft["tasks"][0]["duration_min"] = None
    tasks = edited(draft, edit("split", titles=None))
    assert tasks is not None
    assert [(t["title"], t["start_local"], t["duration_min"]) for t in tasks] == [
        (MEETING, at("11:00"), 60),
        ("Фрайбург", at("12:00"), 60),
    ], tasks


def test_seam3_split_new_part_is_a_new_task_at_the_end_with_a_copy_of_the_rows_fields() -> None:
    w, _shown = shown_world(timed(TRIP, at("15:00")), timed(MEETING_TRIP, at("11:00"), 45))
    draft = draft_of(w)
    row = draft["tasks"][1]
    row["origin_tasks_id"] = "tasks-1"
    row["origin_due"] = THURSDAY
    tasks = edited(draft, edit("split", number=2, titles=None))
    assert tasks is not None
    assert [t["task_id"] for t in tasks] == ["t1", "t2", "t3"], tasks
    first, part = tasks[1], tasks[2]
    assert (first["title"], first["start_local"], first["duration_min"]) == (MEETING, at("11:00"), 45), first
    assert part["title"] == "Фрайбург", part
    assert part["order"] == 2, part
    assert part["start_local"] == at("11:45") and part["duration_min"] == 45, part
    assert part["needs_time"] is True and part["source"] == row["source"], part
    assert part["written"] == {"event_id": None, "tasks_id": None, "closed": False}, part
    assert "origin_tasks_id" not in part and "origin_due" not in part, part
    assert not removed(part), part


def test_seam3_split_of_a_row_with_only_a_day_keeps_the_day_and_no_start() -> None:
    w, _shown = shown_world(timed(MEETING_TRIP, at("11:00")))
    draft = draft_of(w)
    row = draft["tasks"][0]
    row["start_local"] = None
    row["constraints"] = dict(row.get("constraints") or {}, day=FRIDAY)
    tasks = edited(draft, edit("split", titles=None))
    assert tasks is not None
    assert [(t["title"], t.get("start_local"), (t.get("constraints") or {}).get("day")) for t in tasks] == [
        (MEETING, None, FRIDAY),
        ("Фрайбург", None, FRIDAY),
    ], tasks
