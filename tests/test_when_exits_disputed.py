"""Disputed tests of the slice when-exits: each depends on a question to the contract (Q1–Q4) and is sealed
after the slice planner answers it.

Written by the slice tester from the sealed contract `.engine/slices/when-exits.md`, without the code.
`NOW` is Friday 20 November 2026, 15:00 Berlin (14:00Z).
"""

from datetime import UTC, datetime

from tests.several_tasks_world import task
from tests.when_answer_all_world import answer
from tests.when_exits_world import (
    CANCEL,
    NOTARY,
    OFFER_DAY_PREFIX,
    OFFER_DAY_SUFFIX,
    PHARMACY,
    SATURDAY,
    asked,
    exits,
    is_example,
    notary,
    past_today,
)


def test_Q1_nine_oclock_today_already_past_is_said_as_9_00_without_a_leading_zero() -> None:
    """Q1: step 5 writes «<HH:MM> сьогодні вже минула…», Seam 3 and J-5#AC-17 write «9:00 сьогодні вже
    минула. На коли «Аптека»?». Reading taken: an hour below ten has no leading zero — «9:00»."""
    w = exits()
    reply = w.first(
        task(PHARMACY, start_local="2026-11-20T09:00", duration_min=None), text="сьогодні о 9-й аптека"
    )
    assert reply.text == past_today("9:00", PHARMACY), reply
    assert w.nothing_written()


def test_Q2_the_offer_with_a_known_day_names_that_day() -> None:
    """Q2: «Записати в список задач до <день>, без години?» — the form of <день> is not fixed. Reading taken:
    the weekday (any case form of «субота») or the date «21 листопада» of the known day."""
    w = exits()
    question = asked(w.first(task(NOTARY, day=SATURDAY, duration_min=None)), w)
    w.reply("не знаю", question)
    offer = w.reply("колись", question)
    assert offer.text.startswith(OFFER_DAY_PREFIX) and offer.text.endswith(OFFER_DAY_SUFFIX), offer
    day = offer.text[len(OFFER_DAY_PREFIX) : -len(OFFER_DAY_SUFFIX)]
    assert "субот" in day.lower() or "21 листопада" in day, day


def test_Q3_the_question_with_the_example_carries_the_cancel_button() -> None:
    """Q3: «`when_misses == 1` — питання з прикладом; інакше «Коли…?» / «О котрій годині…?» з
    `["Скасувати"]`» — whether the question with the example has the button too. Reading taken: yes (J-5 S5
    shows «Скасувати» under the question, the example is the same S5)."""
    w = exits()
    question = asked(w.first(notary()), w)
    reply = w.reply("не знаю", question)
    assert is_example(reply), reply
    assert reply.choices == CANCEL, reply


def test_Q4_from_now_within_the_current_minute_is_not_a_time_already_past() -> None:
    """Q4: step 5 — «`start_local` раніше за `now`». The model gives `start_local` to the minute; «від зараз»
    at 15:00:41 is read `2026-11-20T15:00`, `from_now: true` (when-answer-all, the owner's case), which is
    41 seconds before `now`. Reading taken: a `from_now` start in the current minute is not past — the plan
    is shown, not «15:00 сьогодні вже минула…»."""
    now = datetime(2026, 11, 20, 14, 0, 41, tzinfo=UTC)
    w = exits()
    question = asked(w.first(notary(), now=now), w)
    reads = answer(
        day="2026-11-20", start_local="2026-11-20T15:00", end_local="2026-11-20T15:30", from_now=True
    )
    reply = w.reply("від зараз пів години", question, reads=reads, now=now)
    assert "вже минула" not in reply.text, reply
    assert reply.plan is not None and reply.question is not None and reply.question.kind == "plan", reply
