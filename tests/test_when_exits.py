"""Contract tests of the slice when-exits: the exits of «Коли «…»?» and «Яку задачу додати?» — the question
with an example, «Записати без часу, у список задач?», the words of refusal, a time today already past —
J-5#AC-10, AC-15, AC-17, AC-24, Seam 1–3, 2a, 5, 6.

Written by the slice tester from the sealed contract `.engine/slices/when-exits.md`, without the code.
`NOW` is Friday 20 November 2026, 15:00 Berlin (14:00Z). Today 14:30 Berlin = 13:30Z, 17:00 Berlin = 16:00Z;
Saturday 21 November 10:00 Berlin = 09:00Z. Every time below is written by hand in UTC.
"""

import inspect
from datetime import date
from typing import Any

from mamamemory.replies import Question
from tests.add_simply_world import ask_hour, ask_when, utc, when
from tests.several_tasks_world import items, task
from tests.test_google_tasks_work import LIST_PATH, item, tasks_work
from tests.test_one_task_google_work import body_of, path
from tests.test_one_task_planning import instant, shown
from tests.when_exits_world import (
    ASK_WHICH_TASK,
    BREAD,
    CANCEL,
    DOCTOR,
    NOT_ACTUAL,
    NOTARY,
    NOW,
    OFFER_DAY_PREFIX,
    OFFER_DAY_SUFFIX,
    OFFER_UNTIMED,
    PHARMACY,
    SATURDAY,
    TODAY,
    YES_NO,
    Exits,
    asked,
    declined,
    doctor_tomorrow,
    exits,
    is_example,
    is_offer,
    is_when,
    notary,
    past_today,
    which_task_kind,
)

SAT_TEN = when(day=SATURDAY, start_local="2026-11-21T10:00")


def offered(w: Exits) -> Question:
    """«Подзвонити нотаріусу» asked, two answers without a time: the offer is shown."""
    question = asked(w.first(notary()), w)
    w.reply("не знаю", question)
    reply = w.reply("колись", question)
    assert is_offer(reply), reply
    return question


# ------------------------------------------------------------------ J-5#AC-10: «Скасувати» under «Коли…?»


def test_ac10_the_when_question_and_the_hour_question_carry_the_cancel_button() -> None:
    w = exits()
    reply = w.first(notary(), text="подзвонити нотаріусу")
    asked(reply, w)
    assert reply.text == ask_when(NOTARY), reply
    assert reply.choices == CANCEL, reply
    w = exits()
    reply = w.first(task(NOTARY, day=SATURDAY, duration_min=None))
    asked(reply, w)
    assert ask_hour(NOTARY) in reply.text, reply
    assert reply.choices == CANCEL, reply


def test_reopening_shows_the_when_question_with_the_cancel_button() -> None:
    w = exits()
    asked(w.first(notary()), w)
    again = w.reopen()
    assert ask_when(NOTARY) in again.text, again
    assert again.question == Question("when", w.plan_id(), None), again
    assert again.choices == CANCEL, again


# ------------------------------------------------------------------ J-5#AC-15, Seam 1: the counter


def test_ac15_first_answer_without_time_gives_the_example_second_gives_the_offer() -> None:
    w = exits()
    question = asked(w.first(notary()), w)
    first = w.reply("не знаю", question)
    assert is_example(first), first
    assert first.question == question, first
    assert first.plan is None, first
    second = w.reply("колись", question)
    assert OFFER_UNTIMED in second.text, second
    assert second.choices == YES_NO, second
    assert second.question == question, second
    assert not is_when(second, NOTARY) and not is_example(second), second
    assert w.nothing_written()


def test_seam1_the_counter_lives_in_the_draft_between_requests_and_survives_reopening() -> None:
    w = exits()
    question = asked(w.first(notary()), w)
    assert is_example(w.reply("не знаю", question))
    other = exits()
    w.copy_into(other)
    reply = other.reply("колись", question)
    assert is_offer(reply), reply
    again = other.reopen()
    assert OFFER_UNTIMED in again.text, again
    assert again.choices == YES_NO, again
    assert not is_when(again, NOTARY), again


def test_seam1_a_repeat_is_answered_without_the_model_and_is_not_a_miss() -> None:
    w = exits()
    question = asked(w.first(notary()), w)
    assert is_example(w.reply("не знаю", question))
    calls = w.when_calls()
    repeat = w.reply("що?", question)
    assert w.when_calls() == calls, w.ai.when_types
    assert is_example(repeat), repeat
    assert repeat.question == question, repeat
    third = w.reply("колись", question)
    assert is_offer(third), third


def test_seam1_each_task_has_its_own_counter() -> None:
    w = exits()
    question = asked(w.first(notary(), task(BREAD, duration_min=None)), w)
    assert is_example(w.reply("не знаю", question))
    next_one = w.reply("у суботу о десятій", question, reads=SAT_TEN)
    assert is_when(next_one, BREAD), next_one
    miss = w.reply("не знаю", asked(next_one, w))
    assert is_example(miss), miss
    assert not is_offer(miss), miss


def test_seam1_an_answer_with_a_day_resets_the_counter() -> None:
    w = exits()
    question = asked(w.first(notary()), w)
    assert is_example(w.reply("не знаю", question))
    hour = w.reply("у суботу", question, reads=when(day=SATURDAY))
    assert ask_hour(NOTARY) in hour.text, hour
    miss = w.reply("колись", asked(hour, w))
    assert is_example(miss), miss
    assert not is_offer(miss), miss


# ------------------------------------------------------------------ Seam 2: «так» on the offer writes at once


def test_seam2_yes_on_the_offer_of_a_single_task_writes_it_to_tasks_at_once() -> None:
    w = exits()
    question = offered(w)
    calls = w.when_calls()
    reply = w.reply("так", question)
    assert w.when_calls() == calls, w.ai.when_types
    assert w.calendar.tasks_due == [(NOTARY, None)], w.calendar.tasks_due
    assert w.calendar.created == []
    assert reply.plan is None, reply
    assert "Пропоную" not in reply.text, reply


def test_seam2_yes_on_the_offer_with_a_named_day_writes_the_task_due_that_day() -> None:
    w = exits()
    question = asked(w.first(task(NOTARY, day=SATURDAY, duration_min=None)), w)
    w.reply("не знаю", question)
    offer = w.reply("колись", question)
    assert offer.text.startswith(OFFER_DAY_PREFIX) and offer.text.endswith(OFFER_DAY_SUFFIX), offer
    assert offer.choices == YES_NO, offer
    reply = w.reply("так", question)
    assert w.calendar.tasks_due == [(NOTARY, date(2026, 11, 21))], w.calendar.tasks_due
    assert reply.plan is None and "Пропоную" not in reply.text, reply


def test_seam2_google_work_insert_task_sends_the_due_date_at_midnight_utc() -> None:
    work, transport = tasks_work(lambda r: (200, item("tk-new", NOTARY)))
    assert "due" in inspect.signature(work.insert_task).parameters, "insert_task takes no `due`"
    insert: Any = work.insert_task  # the `due` keyword is the slice's
    assert insert(NOTARY, due=date(2026, 11, 21)) == "tk-new"
    request = transport.sent[0]
    assert request.method == "POST"
    assert path(request) == LIST_PATH
    assert body_of(request) == {"title": NOTARY, "due": "2026-11-21T00:00:00.000Z"}


def test_seam2a_a_named_task_that_did_not_fit_goes_to_tasks_without_due() -> None:
    # Superseded by proposal-content (I2): a «додай» task at any future date is now placed at its hour, so the
    # named task that does not fit is one on a day already past (Thursday 19 November, «минулий день»).
    w = exits()
    late = task(BREAD, start_local="2026-11-19T10:00", day="2026-11-19", duration_min=30)
    reply = w.first(doctor_tomorrow(), late)
    assert reply.plan is not None and [u["title"] for u in reply.plan.unplaced] == [BREAD], reply
    plan_id, fingerprint = shown(reply)
    w.confirm(plan_id, fingerprint, now=NOW)
    assert w.calendar.tasks_due == [(BREAD, None)], w.calendar.tasks_due


# ------------------------------------------------------------------ J-5#AC-24: the words of refusal


def test_ac24_no_need_under_the_when_question_declines_and_drops_the_draft() -> None:
    w = exits()
    question = asked(w.first(notary()), w)
    calls = w.when_calls()
    reply = w.reply("не треба", question)
    declined(reply)
    assert OFFER_UNTIMED not in reply.text
    assert w.when_calls() == calls, w.ai.when_types
    assert w.draft() is None, w.draft()
    assert w.opened() is None
    assert w.nothing_written()


# ------------------------------------------------------------------ J-5#AC-17, Seam 3: a past time today


def test_ac17_a_time_today_already_past_in_the_first_phrase_asks_when_again_and_writes_nothing() -> None:
    w = exits()
    reply = w.first(
        task(PHARMACY, start_local="2026-11-20T14:30", duration_min=None), text="сьогодні о 14:30 аптека"
    )
    assert reply.text == past_today("14:30", PHARMACY), reply
    assert reply.question == Question("when", w.plan_id(), None), reply
    assert reply.plan is None, reply
    assert reply.choices == CANCEL, reply
    assert w.nothing_written()


def test_seam3_the_same_time_tomorrow_is_an_ordinary_proposal() -> None:
    w = exits()
    reply = w.first(task(PHARMACY, start_local="2026-11-21T14:30", duration_min=None))
    assert reply.plan is not None and reply.question is not None and reply.question.kind == "plan", reply
    start, _ = items(reply)[PHARMACY]
    assert instant(start) == utc(21, 13, 30), start


def test_seam3_a_past_time_in_the_answer_from_the_model_or_the_clock_asks_when_again() -> None:
    w = exits()
    question = asked(w.first(notary()), w)
    reply = w.reply(
        "сьогодні о пів на третю", question, reads=when(day=TODAY, start_local="2026-11-20T14:30")
    )
    assert reply.text == past_today("14:30", NOTARY), reply
    assert reply.question == question and reply.plan is None, reply
    w = exits()
    question = asked(w.first(task(NOTARY, day=TODAY, duration_min=None)), w)
    calls = w.when_calls()
    reply = w.reply("о 14:30", question)
    assert w.when_calls() == calls, w.ai.when_types
    assert reply.text == past_today("14:30", NOTARY), reply
    assert reply.question == question and reply.plan is None, reply
    assert w.nothing_written()


def test_seam3_a_mixed_draft_asks_about_the_past_task_and_writes_nothing() -> None:
    w = exits()
    doctor = task(DOCTOR, start_local="2026-11-20T17:00", duration_min=60)
    reply = w.first(task(PHARMACY, start_local="2026-11-20T14:30", duration_min=None), doctor)
    assert reply.text == past_today("14:30", PHARMACY), reply
    assert reply.plan is None, reply
    assert w.nothing_written()
    shown_plan = w.reply("у суботу о десятій", reply.question, reads=SAT_TEN)
    found = items(shown_plan)
    assert (instant(found[PHARMACY][0]), instant(found[PHARMACY][1])) == (utc(21, 9), utc(21, 10)), found
    assert (instant(found[DOCTOR][0]), instant(found[DOCTOR][1])) == (utc(20, 16), utc(20, 17)), found
    assert w.nothing_written()


def test_seam3_the_past_task_is_asked_first_and_takes_the_next_answer() -> None:
    w = exits()
    reply = w.first(notary(), task(PHARMACY, start_local="2026-11-20T14:30", duration_min=None))
    assert reply.text == past_today("14:30", PHARMACY), reply
    after = w.reply("у суботу о десятій", reply.question, reads=SAT_TEN)
    assert is_when(after, NOTARY), after
    assert str(w.find(PHARMACY)["start_local"]).startswith("2026-11-21T10:00"), w.find(PHARMACY)


def test_seam3_after_reopening_the_past_task_is_asked_the_plain_when_question() -> None:
    w = exits()
    w.first(task(PHARMACY, start_local="2026-11-20T14:30", duration_min=None))
    again = w.reopen()
    assert ask_when(PHARMACY) in again.text, again
    assert again.question == Question("when", w.plan_id(), None), again
    assert again.choices == CANCEL, again


# ------------------------------------------------------------------ Seam 5: a mixed draft


def test_seam5_yes_on_the_offer_in_a_mixed_draft_shows_the_proposal_and_writes_only_after_its_yes() -> None:
    w = exits()
    question = asked(
        w.first(doctor_tomorrow(), notary(), text="завтра о 10-й лікар і подзвонити нотаріусу"), w
    )
    w.reply("не знаю", question)
    assert is_offer(w.reply("колись", question))
    proposal = w.reply("так", question)
    assert proposal.plan is not None and proposal.question is not None, proposal
    assert proposal.question.kind == "plan", proposal
    assert "Пропоную" in proposal.text and "Без часу" in proposal.text, proposal
    assert [i["title"] for i in proposal.plan.items] == [DOCTOR], proposal.plan
    assert [u["title"] for u in proposal.plan.untimed] == [NOTARY], proposal.plan
    assert w.nothing_written()
    plan_id, fingerprint = shown(proposal)
    w.confirm(plan_id, fingerprint, now=NOW)
    assert [(e.title, e.start, e.end) for e in w.calendar.created] == [(DOCTOR, utc(21, 9), utc(21, 10))]
    assert w.calendar.tasks_due == [(NOTARY, None)], w.calendar.tasks_due


def test_seam5_no_on_the_offer_in_a_mixed_draft_drops_every_task_with_the_doctor() -> None:
    w = exits()
    question = asked(w.first(doctor_tomorrow(), notary()), w)
    w.reply("не знаю", question)
    assert is_offer(w.reply("колись", question))
    declined(w.reply("ні", question))
    assert w.draft() is None, w.draft()
    assert w.nothing_written()


# ------------------------------------------------------------------ Seam 6: a stale question


def _stale() -> tuple[Exits, Question]:
    """«Коли «Подзвонити нотаріусу»?» stays on the screen; plan B (bread) is asked since."""
    w = exits()
    old = asked(w.first(notary()), w)
    w.ai.says(task(BREAD, duration_min=None))
    w.start_replacing("купити хліб", week=False, now=NOW)
    assert w.plan_id() != old.id, "plan B did not replace the old draft"
    return w, old


def test_seam6_cancel_under_a_stale_question_declines_and_leaves_the_other_plan_alone() -> None:
    w, old = _stale()
    before = w.draft()
    declined(w.reply("скасувати", old))
    assert w.draft() == before
    assert w.nothing_written()


def test_seam6_yes_under_a_stale_question_is_not_actual_and_writes_nothing() -> None:
    w, old = _stale()
    before = w.draft()
    reply = w.reply("так", old)
    assert reply.text == NOT_ACTUAL, reply
    assert w.draft() == before
    assert w.nothing_written()


# ------------------------------------------------------------------ «Яку задачу додати?»


def test_which_task_question_carries_its_own_kind_and_the_cancel_button() -> None:
    w = exits()
    reply = w.first(task("додай задачу", duration_min=None), text="додай задачу")
    assert reply.text == ASK_WHICH_TASK, reply
    assert reply.question is not None and reply.question.kind == which_task_kind(), reply
    assert reply.question.id and reply.question.fingerprint is None, reply
    assert reply.choices == CANCEL, reply
    declined(w.reply("не треба", reply.question))
    assert w.nothing_written()


def test_which_task_another_phrase_goes_on_as_a_new_task() -> None:
    w = exits()
    reply = w.first(task("додай задачу", duration_min=None), text="додай задачу")
    assert reply.question is not None and reply.question.kind == which_task_kind(), reply
    after = w.say("купити хліб", reply.question, intent="new_task", spoken=(task(BREAD, duration_min=None),))
    assert is_when(after, BREAD), after
