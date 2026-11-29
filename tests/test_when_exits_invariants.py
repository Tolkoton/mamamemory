"""Invariant tests of the slice when-exits: I1–I4 of the sealed contract, each over inputs chosen by hand from
its «Domain» — both edges, a repeat, a reopening, a stale question, a lawful step after a refused one.

Written by the slice tester from the sealed contract `.engine/slices/when-exits.md`, without the code.
`NOW` is Friday 20 November 2026, 15:00 Berlin (14:00Z). Every time below is written by hand.
"""

from mamamemory.replies import Question, Reply
from tests.add_simply_world import when
from tests.several_tasks_world import task
from tests.test_one_task_planning import shown
from tests.when_exits_world import (
    BREAD,
    DOCTOR,
    NOTARY,
    NOW,
    PHARMACY,
    REFUSALS,
    SATURDAY,
    TODAY,
    Exits,
    asked,
    declined,
    doctor_tomorrow,
    exits,
    is_example,
    is_offer,
    is_when,
    notary,
    which_task_kind,
)

MISS = "miss"
REOPEN = "reopen"


def _run(w: Exits, title: str, question: Question, steps: tuple[str, ...]) -> None:
    """Every step under the when question about `title`: `MISS` — an answer without a day and a time,
    `REOPEN` — the screen opened again, any other — a repeat said as it stands. After two misses no reply
    is a «Коли…?» about `title`; before them no reply is the offer yet."""
    misses = 0
    for n, step in enumerate(steps):
        if step == MISS:
            misses += 1
            reply = w.reply("не знаю" if misses % 2 else "колись", question)
        elif step == REOPEN:
            reply = w.reopen()
        else:
            reply = w.reply(step, question)
        where = (steps, n, reply)
        if misses >= 2:
            assert not is_when(reply, title) and not is_example(reply), where
            assert reply.question == question, where
        else:
            assert is_when(reply, title) or is_example(reply), where
            assert not is_offer(reply), where


def test_I1_no_sequence_of_answers_without_a_time_gives_a_third_when_question() -> None:
    sequences: tuple[tuple[str, ...], ...] = (
        (MISS, MISS, MISS, MISS),
        (MISS, REOPEN, MISS, REOPEN, MISS, REOPEN),
        ("що?", MISS, "Повтори", "ще раз", MISS, "зачекай", REOPEN, MISS),
        (REOPEN, "яку саме", "що", MISS, REOPEN, "повтори", MISS),
    )
    for steps in sequences:
        w = exits()
        _run(w, NOTARY, asked(w.first(notary()), w), steps)
    # A known day: «О котрій годині …?», the same rule.
    w = exits()
    _run(
        w,
        NOTARY,
        asked(w.first(task(NOTARY, day=SATURDAY, duration_min=None)), w),
        (MISS, REOPEN, "що", MISS, MISS),
    )
    # The second task of the draft: the first one's answer does not count for it.
    w = exits()
    first = asked(w.first(notary(), task(BREAD, duration_min=None)), w)
    after = w.reply("у суботу о десятій", first, reads=when(day=SATURDAY, start_local="2026-11-21T10:00"))
    _run(w, BREAD, asked(after, w), (MISS, REOPEN, MISS, "що", MISS))


def _variants(word: str) -> tuple[str, ...]:
    return (
        word,
        word.upper(),
        word.capitalize() + "!",
        word + ".",
        "..." + word + "?",
        word + "…",
        word + ",",
    )


def _nothing(w: Exits, reply: Reply) -> None:
    declined(reply)
    assert w.nothing_written(), (w.calendar.created, w.calendar.tasks_due)


def test_I2_a_word_of_refusal_never_writes_and_never_asks() -> None:
    for word in REFUSALS:
        for said in _variants(word):
            # Under the current «Коли…?».
            w = exits()
            question = asked(w.first(notary()), w)
            _nothing(w, w.reply(said, question))
            # Said again after the first refusal, under the same question.
            _nothing(w, w.reply(said, question))
            # Under the offer of a mixed draft.
            w = exits()
            question = asked(w.first(doctor_tomorrow(), notary()), w)
            w.reply("не знаю", question)
            w.reply("колись", question)
            _nothing(w, w.reply(said, question))
            # Under a stale question: another plan is asked since.
            w = exits()
            old = asked(w.first(notary()), w)
            w.ai.says(task(BREAD, duration_min=None))
            w.start_replacing("купити хліб", week=False)
            before = w.draft()
            _nothing(w, w.reply(said, old))
            assert w.draft() == before, said
            # Under «Яку задачу додати?».
            w = exits()
            which = w.first(task("додай задачу", duration_min=None), text="додай задачу")
            assert which.question is not None and which.question.kind == which_task_kind(), which
            _nothing(w, w.reply(said, which.question))


def _never_proposed(w: Exits, reply: Reply, title: str) -> None:
    """`title` is in no row of the reply's proposal (on time or «Не вмістилось», which goes on to Tasks —
    the contract's «Минулий час» line); a proposal shown is confirmed, and `title` is written nowhere, no
    event before `NOW`."""
    if reply.plan is not None:
        assert title not in {str(i["title"]) for i in [*reply.plan.items, *reply.plan.unplaced]}, reply
        plan_id, fingerprint = shown(reply)
        w.confirm(plan_id, fingerprint, now=NOW)
    assert all(e.start >= NOW for e in w.calendar.created), w.calendar.created
    assert title not in {e.title for e in w.calendar.created}, w.calendar.created
    assert title not in {t for t, _ in w.calendar.tasks_due}, w.calendar.tasks_due


def test_I3_an_event_is_never_proposed_or_written_at_a_time_already_past_today() -> None:
    # The first phrase: 14:30 Berlin (13:30Z, ahead of 14:00 read as UTC), a minute before now, midnight.
    for start in ("2026-11-20T14:30", "2026-11-20T14:59", "2026-11-20T00:00"):
        w = exits()
        reply = w.first(task(PHARMACY, start_local=start, duration_min=None))
        _never_proposed(w, reply, PHARMACY)
        # A second past time in the answer after it.
        again = w.reply("о 14:45", reply.question, reads=when(day=TODAY, start_local="2026-11-20T14:45"))
        _never_proposed(w, again, PHARMACY)
    # The first phrase with a task in the future beside it.
    w = exits()
    doctor = task(DOCTOR, start_local="2026-11-20T17:00", duration_min=60)
    _never_proposed(
        w, w.first(doctor, task(PHARMACY, start_local="2026-11-20T14:30", duration_min=None)), PHARMACY
    )
    # The answer to «Коли…?» read by the model.
    w = exits()
    question = asked(w.first(notary()), w)
    _never_proposed(
        w, w.reply("о пів на третю", question, reads=when(day=TODAY, start_local="2026-11-20T14:30")), NOTARY
    )
    # A bare clock time with today known (no model).
    w = exits()
    question = asked(w.first(task(NOTARY, day=TODAY, duration_min=None)), w)
    _never_proposed(w, w.reply("о 14:30", question), NOTARY)
    _never_proposed(w, w.reply("о 00:15", question), NOTARY)


def test_I4_yes_on_the_offer_never_writes_an_event_that_was_not_in_a_shown_proposal() -> None:
    # One task.
    w = exits()
    question = asked(w.first(notary()), w)
    w.reply("не знаю", question)
    w.reply("колись", question)
    w.reply("так", question)
    assert w.calendar.created == []
    # A timed task beside it; «так» said once more under the same question.
    w = exits()
    question = asked(w.first(doctor_tomorrow(), notary()), w)
    w.reply("не знаю", question)
    w.reply("колись", question)
    w.reply("так", question)
    assert w.calendar.created == []
    w.reply("так", question)
    assert w.calendar.created == []
    # Two tasks without a time: the second is still to be asked, nothing is written.
    w = exits()
    question = asked(w.first(notary(), task(BREAD, duration_min=None)), w)
    w.reply("не знаю", question)
    w.reply("колись", question)
    reply = w.reply("так", question)
    assert is_when(reply, BREAD), reply
    assert w.nothing_written()
    # Under a stale offer: another plan (with a timed task) is asked since.
    w = exits()
    old = asked(w.first(notary()), w)
    w.reply("не знаю", old)
    w.reply("колись", old)
    w.ai.says(doctor_tomorrow(), task(BREAD, duration_min=None))
    w.start_replacing("завтра о 10-й лікар і купити хліб", week=False)
    before = w.draft()
    w.reply("так", old)
    assert w.calendar.created == []
    assert w.draft() == before
