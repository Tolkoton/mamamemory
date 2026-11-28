"""Invariant tests of the slice plan-edit-exits: I1, I2, I3, on inputs chosen by hand from each «Domain».

Written by the slice tester from the sealed contract `.engine/slices/plan-edit-exits.md`, without the code.
A sequence of phrases is the page's: each next phrase goes with the `reply_to` the page sends after the
previous reply (`message.js` `nextReplyTo`: the reply's question, or none), so a sequence under the proposal
ends at the first reply without a question. `NOW` is Monday 9 November 2026, 10:07 Berlin.
"""

from typing import Any

from mamamemory.replies import Reply
from tests.plan_edit_exits_world import (
    ADD,
    BREAD,
    CANNOT,
    MILK,
    NEW_COMMAND,
    NOT_UNDERSTOOD_EDIT,
    UNCLEAR,
    Exits,
    bread,
    end_at,
    exits,
    lasting,
    parsed,
    titles_of,
)
from tests.several_tasks_world import task

CANNOT_CHANGE = "Не виходить змінити"

Step = tuple[str, dict[str, Any] | None, str | None]
"""A phrase, what `parse_edit` reads it as, what `route` reads it as."""


def is_miss(reply: Reply) -> bool:
    return reply.text.startswith(NOT_UNDERSTOOD_EDIT) or reply.text.startswith(CANNOT_CHANGE)


def same_without_question(text: str, intent: str | None) -> Reply:
    twin = exits()
    twin.show()
    return twin.say(text, None, intent=intent)


def test_I1_a_reply_under_the_proposal_is_never_cannot_nor_a_third_miss_or_is_the_reply_without_it() -> None:
    u: Step = ("викинь оте", UNCLEAR, None)
    sequences: list[list[Step]] = [
        [("ні", None, None)],
        [u, u, u],
        [u, ("що?", None, None), u, ("повтори", None, None), u],
        [u, ("до 14-ї", end_at("14:00"), None), u, u, u],
        [u, ("на дві з половиною години", lasting(150), None), u, u],
        [("так, тільки до 14-ї", end_at("14:00"), None), u, ("до 11-ї", end_at("11:00"), None), u],
        [u, ("до 12-ї", parsed("edit", number=None, op="end", end_local="12:00"), None), u],
        [u, ("додай задачу купити хліб", ADD, "new_task"), u, u, u],
        [("ще раз", None, None), ("не почула", None, None), u, u, u],
    ]
    for steps in sequences:
        w = exits()
        replies = walk(w, steps)
        texts = [r.text for r in replies]
        for reply in replies:
            assert reply.text != CANNOT, (steps, texts)
        for k in range(2, len(replies)):
            assert not all(is_miss(r) for r in replies[k - 2 : k + 1]), (steps, texts)
    # A new command: what it gets under the proposal is exactly what it gets with no question.
    for text, intent in (
        ("що в мене завтра?", "other"),
        ("які в мене задачі?", "help"),
        ("а що в неділю?", None),
    ):
        w = exits()
        shown = w.show()
        w.say("викинь оте", shown.question)
        got = w.say(text, shown.question, parse=NEW_COMMAND, intent=intent)
        assert got == same_without_question(text, intent), (text, got)


def walk(w: Exits, steps: list[Step]) -> list[Reply]:
    """Show the proposal, then say each phrase under the `reply_to` the page would send; an `add` phrase makes
    the model parse the bread when `planning.start` asks."""
    reply = w.show()
    replies = []
    for text, parse, intent in steps:
        assert reply.question is not None, f"the sequence went on past a reply without a question: {reply!r}"
        if parse is ADD:
            w.ai.says(bread())
        reply = w.say(text, reply.question, parse=parse, intent=intent)
        replies.append(reply)
    return replies


def test_I2_no_reply_under_the_proposal_but_yes_writes_to_calendar_or_tasks() -> None:
    u: Step = ("викинь оте", UNCLEAR, None)
    single: list[Step] = [
        ("так, тільки до 14-ї", end_at("14:00"), None),
        ("Так, з 11-ї до 14-ї", end_at("14:00"), None),
        ("ні", None, None),
        ("не треба", None, None),
        ("ні не треба", None, None),
        ("що?", None, None),
        ("що в мене завтра?", NEW_COMMAND, "other"),
        ("що в мене завтра?", NEW_COMMAND, "yes"),
        ("що в мене завтра?", NEW_COMMAND, "edit"),
        ("додай задачу купити хліб", ADD, "new_task"),
        ("так записати але завтра", parsed("edit", number=1, op="move", day="2026-11-10"), None),
        ("на нуль хвилин", lasting(0), None),
        ("до 10-ї", end_at("10:00"), None),
        u,
    ]
    for step in single:
        for tools in (False, True):
            w = exits()
            if tools:
                w.tools_on()
            walk(w, [step])
            assert w.nothing_written(), (step, tools, w.events())
    sequences: list[list[Step]] = [[u, u, u], [u, ("що", None, None), u, u], [("ні", None, None)]]
    for steps in sequences:
        w = exits()
        walk(w, steps)
        assert w.nothing_written(), steps
    # «так» with no fingerprint is not «так».
    w = exits()
    shown = w.show()
    assert shown.plan is not None
    w.answer_plan(shown.plan.plan_id, None, "так")
    assert w.nothing_written()


def test_I3_after_a_refusal_or_a_pass_a_new_task_is_never_added_to_the_old_proposal() -> None:
    u: Step = ("викинь оте", UNCLEAR, None)
    ends: list[list[Step]] = [
        [("ні", None, None)],
        [("Відміни", None, None)],
        [u, u, u],
        [u, ("що?", None, None), u, u],
        [("що в мене завтра?", NEW_COMMAND, "other")],
        [u, ("які в мене задачі?", NEW_COMMAND, "help")],
    ]
    for steps in ends:
        w = exits()
        shown = w.show()
        assert shown.plan is not None
        reply = shown
        for text, parse, intent in steps:
            assert reply.question is not None, steps
            reply = w.say(text, reply.question, parse=parse, intent=intent)
        w.ai.says(bread())
        fresh = w.say("купити хліб", reply.question, intent="new_task")
        assert fresh.plan is not None, (steps, fresh)
        assert fresh.plan.plan_id != shown.plan.plan_id, steps
        assert titles_of(fresh) == {BREAD}, (steps, fresh)
        assert NOT_UNDERSTOOD_EDIT not in fresh.text, (steps, fresh)
        assert w.nothing_written(), steps
        # A lawful add under the new proposal goes to the new one, still without the old.
        w.ai.says(task(MILK, start_local="2026-11-12T16:00:00", duration_min=30))
        more = w.say("додай задачу купити молоко", fresh.question, parse=ADD, intent="new_task")
        assert more.plan is not None and more.plan.plan_id == fresh.plan.plan_id, (steps, more)
        assert titles_of(more) == {BREAD, MILK}, (steps, more)
