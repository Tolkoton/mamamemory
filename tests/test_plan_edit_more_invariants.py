"""Invariant tests of the slice plan-edit-more: I1–I5, on inputs chosen by hand from each «Domain».

Written by the slice tester from the sealed contract `.engine/slices/plan-edit-more.md`, without the code.
`NOW` is Monday 9 November 2026, 10:07 Berlin (CET, UTC+1); every row is on Thursday 12 November unless
named. The inputs are the ones an implementation written for the obvious cases gets wrong: both edges of a
range, a repeat, a row without time beside timed ones, two rows of the same name, a lawful edit after a
refusal, an edit after an edit.
"""

from datetime import timedelta
from typing import Any

from mamamemory import planning
from mamamemory.planning import plan
from mamamemory.replies import Reply
from tests.plan_edit_exits_world import (
    BREAD,
    MEETING,
    NOT_UNDERSTOOD_EDIT,
    Exits,
    bread,
    exits,
    meeting,
    next_reply_to,
    titles_of,
)
from tests.plan_edit_more_world import (
    ADD,
    FRIDAY,
    LUNCH,
    MEETING_TRIP,
    NEW_COMMAND,
    THURSDAY,
    TRIP,
    UNCLEAR,
    WALK,
    answer,
    by_id,
    declined_world,
    draft_of,
    edit,
    edited,
    plan_yes,
    rows_of,
    timed,
    untimed,
)
from tests.test_one_task_planning import NOW

CANNOT_CHANGE = "Не виходить змінити"


def at(hhmm: str, day: str = THURSDAY) -> str:
    return f"{day}T{hhmm}:00"


def ids(reply: Reply) -> tuple[str, str]:
    assert reply.plan is not None, f"expected a proposal, got {reply!r}"
    return reply.plan.plan_id, reply.plan.fingerprint


def shown_world(*tasks: dict[str, Any]) -> tuple[Exits, Reply]:
    w = exits()
    return w, w.show(*tasks)


ANY_ANSWERS: list[dict[str, Any]] = [
    UNCLEAR,
    ADD,
    NEW_COMMAND,
    answer("yes"),
    answer("edit"),
    edit("end", end_local="14:00"),
    edit("move", start_local=at("11:00"), end_local="14:00"),
    edit("move", day=FRIDAY, start_local=None, end_local="14:00"),
    edit("remove"),
    edit("rename", title=LUNCH),
    edit("rename", title="«»"),
    edit("merge", number=None, numbers=None),
    edit("merge", number=None, numbers=[1, 1]),
    edit("split", titles=None),
    edit("split", titles=[LUNCH, WALK]),
    edit("duration", duration_min=0),
    edit("end", number=7, end_local="14:00"),
]
"""Answers of `parse_edit` of every kind and op: lawful, unlawful, and outside the schema («yes»)."""


# ------------------------------------------------------------------ I1


def test_I1_under_a_proposal_answer_plan_writes_only_on_the_words_of_consent_with_a_fingerprint() -> None:
    texts = [
        "так, тільки до 14-ї",
        "Так, з 11-ї до 14-ї",
        "добре",
        "ок",
        "окей",
        "давай",
        "а",
        "ну так",
        "да ну",
        "це одна зустріч",
        "це дві окремі",
        "назви «Так»",
        "не записуй",
    ]
    for text in texts:
        assert not plan_yes(text), text
    rows = (timed(MEETING_TRIP, at("11:00")), timed(TRIP, at("12:00")))
    for refused in (False, True):
        for text in texts:
            for parse in ANY_ANSWERS:
                w, shown = shown_world(*rows)
                plan_id, fingerprint = ids(shown)
                if refused:
                    w.say("ні", shown.question)
                w.answer_plan(plan_id, fingerprint, text, parse=parse)
                assert w.nothing_written(), (refused, text, parse)
        for word in ("так", "А, так, записуй", "добре, так"):
            w, shown = shown_world(*rows)
            plan_id, _fingerprint = ids(shown)
            if refused:
                w.say("ні", shown.question)
            w.answer_plan(plan_id, None, word, parse=answer("yes"))
            assert w.nothing_written(), (refused, word)
    # A lawful edit, then a phrase that is not consent under the edited proposal.
    w, shown = shown_world(*rows)
    merged = w.say("це одна зустріч", shown.question, parse=edit("merge", number=None, numbers=None))
    plan_id, fingerprint = ids(merged)
    w.answer_plan(plan_id, fingerprint, "добре", parse=answer("yes"))
    assert w.nothing_written()


# ------------------------------------------------------------------ I2


def test_I2_an_edit_changes_the_number_of_rows_only_by_its_own_count() -> None:
    three = (timed(MEETING, at("11:00")), timed(TRIP, at("12:00")), timed(BREAD, at("15:00"), 30))
    cases: list[tuple[str, tuple[dict[str, Any], ...], dict[str, Any], int]] = [
        ("remove the last row", three, edit("remove", number=3), -1),
        ("remove the first row", three, edit("remove", number=1), -1),
        ("merge all three", three, edit("merge", number=None, numbers=None), -2),
        ("merge two of three", three, edit("merge", number=None, numbers=[1, 3]), -1),
        (
            "merge null beside a task without time",
            (timed(MEETING, at("11:00")), untimed("купити хліб"), timed(TRIP, at("12:00"))),
            edit("merge", number=None, numbers=None),
            -1,
        ),
        ("split at comma into two", (timed(MEETING_TRIP, at("11:00")),), edit("split", titles=None), 1),
        (
            "split into three by the model",
            (timed(MEETING_TRIP, at("11:00")),),
            edit("split", titles=[MEETING, LUNCH, WALK]),
            2,
        ),
        (
            "split a row without time",
            (untimed("купити хліб, молоко, сир"),),
            edit("split", titles=None),
            2,
        ),
        (
            "split one of three",
            (timed(MEETING, at("11:00")), timed(MEETING_TRIP, at("13:00")), timed(BREAD, at("15:00"), 30)),
            edit("split", number=2, titles=None),
            1,
        ),
        ("move", three, edit("move", number=2, start_local=at("10:00", FRIDAY)), 0),
        ("end", three, edit("end", number=1, end_local="11:45"), 0),
        ("duration", three, edit("duration", number=3, duration_min=90), 0),
        ("rename", three, edit("rename", number=2, title=LUNCH), 0),
        ("untimed", three, edit("untimed", number=1), 0),
        ("move with only an end", three, edit("move", number=1, end_local="11:30"), 0),
    ]
    for name, tasks, parse, change in cases:
        w, shown = shown_world(*tasks)
        reply = w.say("правка", shown.question, parse=parse)
        assert reply.plan is not None and reply.text.startswith("Пропоную"), (name, reply)
        assert rows_of(reply) == rows_of(shown) + change, (name, rows_of(shown), reply)
    # An edit after an edit: split, then merge the parts back.
    w, shown = shown_world(timed(MEETING_TRIP, at("11:00")))
    parted = w.say("це дві окремі", shown.question, parse=edit("split", titles=None))
    assert rows_of(parted) == 2, parted
    joined = w.say("це одна зустріч", parted.question, parse=edit("merge", number=None, numbers=None))
    assert rows_of(joined) == 1, joined


# ------------------------------------------------------------------ I3


def test_I3_split_of_a_merged_row_gives_back_the_titles_in_the_same_order() -> None:
    # The row that starts first is the first one said (`order` 0): the merged row keeps it, and is row 1.
    cases: list[tuple[tuple[dict[str, Any], ...], list[str]]] = [
        ((timed(MEETING, at("11:00")), timed(TRIP, at("12:00"))), [MEETING, TRIP]),
        (
            (timed(MEETING, at("11:00")), timed(BREAD, at("15:00"), 30), timed(TRIP, at("11:30"), 30)),
            [MEETING, TRIP, BREAD],
        ),
        ((timed(MEETING, at("11:00"), 180), timed(TRIP, at("12:00"))), [MEETING, TRIP]),
        ((timed(MEETING, at("11:00"), 30), timed(TRIP, at("15:00"), 30)), [MEETING, TRIP]),
        ((timed(MEETING, at("00:00"), 30), timed(TRIP, at("23:00"), 30)), [MEETING, TRIP]),
    ]
    for tasks, expected in cases:
        w, shown = shown_world(*tasks)
        merged = w.say("це одна зустріч", shown.question, parse=edit("merge", number=None, numbers=None))
        assert merged.plan is not None and len(merged.plan.items) == 1, (expected, merged)
        assert str(merged.plan.items[0]["title"]) == ", ".join(expected), (expected, merged)
        w.say("це дві окремі", merged.question, parse=edit("split", number=1, titles=None))
        alive = [t for t in draft_of(w)["tasks"] if not (t.get("constraints") or {}).get("removed")]
        titles = [t["title"] for t in sorted(alive, key=lambda t: str(t["start_local"]))]
        assert titles == expected, (expected, alive)


# ------------------------------------------------------------------ I4


def test_I4_under_a_declined_proposal_no_miss_no_write_no_add_and_a_show_clears_the_refusal() -> None:
    rows = (meeting(), timed(TRIP, at("12:00")))
    texts = ["викинь оте", "добре", "з 11-ї до 14-ї", "що в мене завтра?", "В неділю зустріч з Ганною"]
    for text in texts:
        for parse in ANY_ANSWERS:
            w, shown, _no = declined_world(*rows)
            plan_id, fingerprint = ids(shown)
            misses = draft_of(w).get("misses", 0)
            reply = w.answer_plan(plan_id, fingerprint, text, parse=parse)
            if reply is not None:
                assert not reply.text.startswith(NOT_UNDERSTOOD_EDIT), (text, parse, reply)
                assert not reply.text.startswith(CANNOT_CHANGE), (text, parse, reply)
            assert draft_of(w).get("misses", 0) == misses, (text, parse)
            assert w.nothing_written(), (text, parse)
    # The model fails: nothing counted, nothing written; three phrases in a row are still not misses.
    w, shown, _no = declined_world(*rows)
    plan_id, fingerprint = ids(shown)
    w.ai.fail_parse = True
    try:
        w.answer_plan(plan_id, fingerprint, "викинь оте")
    except RuntimeError:
        pass
    for _ in range(3):
        reply = w.answer_plan(plan_id, fingerprint, "викинь оте", parse=UNCLEAR)
        assert reply is None or not reply.text.startswith((NOT_UNDERSTOOD_EDIT, CANNOT_CHANGE)), reply
    assert w.nothing_written()
    # A new matter is not added to the declined proposal: the new one has none of its rows.
    w, shown, no = declined_world(*rows)
    plan_id, fingerprint = ids(shown)
    assert w.answer_plan(plan_id, fingerprint, "купити хліб", parse=ADD) is None
    w.ai.says(bread())
    fresh = w.say("купити хліб", next_reply_to(no), parse=ADD, intent="new_task")
    assert fresh.plan is not None and fresh.plan.plan_id != plan_id, fresh
    assert titles_of(fresh) == {BREAD}, fresh
    # «ні» said again, then a lawful edit: the new show has no refusal.
    w, shown, no = declined_world(*rows)
    again = w.say("ні", next_reply_to(no), now=NOW + timedelta(minutes=1))
    edited_reply = w.say("до 14-ї", next_reply_to(again), parse=edit("end", number=2, end_local="14:00"))
    assert edited_reply.plan is not None, edited_reply
    assert "declined_at" not in draft_of(w) and "passed_at" not in draft_of(w), draft_of(w)
    # Every path of a show: an edit, `confirm` with another fingerprint.
    for path in ("edit", "confirm"):
        w, shown, no = declined_world(*rows)
        plan_id, _fingerprint = ids(shown)
        if path == "edit":
            w.say("назви …", next_reply_to(no), parse=edit("rename", title=LUNCH))
        else:
            w.confirm(plan_id, "not-the-shown-fingerprint")
        current = draft_of(w)
        assert current["state"] == plan.SHOWN, (path, current)
        assert "declined_at" not in current and "passed_at" not in current, (path, current)
    # The postcondition on the functions of a show, for any draft.
    w, _shown = shown_world(*rows)
    base = draft_of(w)
    marks = {"declined_at": NOW.isoformat(), "passed_at": NOW.isoformat()}
    drafts = [
        base | marks,
        base | {"declined_at": NOW.isoformat()},
        base | {"passed_at": NOW.isoformat()},
        base,
        base | marks | {"state": plan.ASKING},
    ]
    for draft in drafts:
        shown_fields = {"fingerprint": "f-new", "start": base["start"], "end": base["end"]}
        decision = plan._show(dict(draft), draft["state"], NOW, 30, shown_fields)
        assert decision.write is not None, draft
        assert "declined_at" not in decision.write and "passed_at" not in decision.write, decision
        back = plan._back_to_shown(dict(draft))
        assert "declined_at" not in back and "passed_at" not in back, back
        without = planning._without_shown(dict(draft))
        assert "declined_at" not in without and "passed_at" not in without, without


# ------------------------------------------------------------------ I5


def test_I5_an_edit_changes_only_the_rows_it_names() -> None:
    w, _shown = shown_world(
        timed(MEETING, at("11:00")),
        timed(MEETING, at("13:00")),
        untimed("купити хліб"),
        timed(MEETING_TRIP, at("15:00"), 90),
        timed(TRIP, at("10:00", FRIDAY)),
    )
    draft = draft_of(w)
    before = by_id(draft["tasks"])
    cases: list[tuple[str, dict[str, Any], set[str]]] = [
        ("rename row 1 beside a row of the same name", edit("rename", number=1, title=LUNCH), {"t1"}),
        ("rename row 2 of the same name", edit("rename", number=2, title=LUNCH), {"t2"}),
        (
            "merge rows 1 and 2 beside the untimed and the other day",
            edit("merge", number=None, numbers=[1, 2]),
            {"t1", "t2"},
        ),
        ("merge named rows 1 and 4", edit("merge", number=None, numbers=[1, 4]), {"t1", "t4"}),
        ("split row 4 of five", edit("split", number=4, titles=None), {"t4"}),
        ("split row 4 by the model", edit("split", number=4, titles=[LUNCH, WALK, BREAD]), {"t4"}),
        ("remove row 2", edit("remove", number=2), {"t2"}),
        ("move row 5", edit("move", number=5, start_local=at("12:00", FRIDAY)), {"t5"}),
        ("end of row 1", edit("end", number=1, end_local="12:30"), {"t1"}),
        ("untimed row 2", edit("untimed", number=2), {"t2"}),
    ]
    for name, parse, named in cases:
        tasks = edited(draft, parse)
        assert tasks is not None, name
        after = by_id(tasks)
        for task_id, old in before.items():
            if task_id in named:
                continue
            assert after.get(task_id) == old, (name, task_id, after.get(task_id), old)
        new_ids = set(after) - set(before)
        assert all(after[i]["order"] >= len(before) for i in new_ids), (name, new_ids)
