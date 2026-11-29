"""Contract tests of the slice new-request-not-answer: a new task said not in answer to the asking draft's own
question drops that draft (Seam 1), a phrase that starts with «додай» is no answer to «Коли …?» nor to
«Скільки часу …?» (Seam 2), `planning.new_request` (Seam 3), I1, I2.

Written by the slice tester from the sealed contract `.engine/slices/new-request-not-answer.md`, without the
code. The add-simply world's `NOW` is Monday 9 November 2026, 10:07 Berlin (09:07Z); the tools-all scene's is
Thursday 12 November 2026, 09:07Z. Every expected text and time is written by hand.
"""

import copy
from datetime import timedelta

from mamamemory import planning
from mamamemory.replies import Question, Reply
from tests.add_simply_world import WEDNESDAY, AddSimply, add_simply, ask_when, utc, when
from tests.new_request_world import (
    ADD_BREAD,
    ADD_CARD,
    ADD_SOAP,
    AT_THURSDAY_TEN,
    AT_TUESDAY_TEN,
    BREAD,
    CARD,
    FITTER,
    SOAP,
    THURSDAY,
    RequestScene,
    asking_duration,
    asking_when,
    asks_when_about,
    placed,
)
from tests.several_tasks_world import MEDICINE, NOTARY, SISTER, task
from tests.stuck_question_world import TEA, asked, cannot
from tests.test_one_task_planning import NOW

MINUTE = timedelta(minutes=1)
ALMOST_STALE = timedelta(hours=23, minutes=59)
STALE = timedelta(hours=25)


def say_bread(w: AddSimply, reply_to: Question | None = None, now: timedelta = timedelta(0)) -> Reply:
    """«Додай задачу купити хліб» by the route: `new_task`; the task parse answers «купити хліб», no time."""
    return w.say(
        ADD_BREAD, reply_to, intent="new_task", spoken=(task(BREAD, duration_min=None),), now=NOW + now
    )


def only_the_new(w: AddSimply, reply: Reply, new: str, *old: str, at: timedelta = timedelta(0)) -> None:
    """The draft holds only `new`; no title of the old draft is in the reply nor in the question standing."""
    assert w.titles() == [new], (w.titles(), reply)
    for title in old:
        assert title not in reply.text, (title, reply)
    opened = w.open(NOW + at + MINUTE)
    assert opened is None or all(title not in opened.reply.text for title in old), opened


def scene_only_the_new(s: RequestScene, reply: Reply, new: str, *old: str) -> None:
    assert s.titles() == [new], (s.titles(), reply)
    for title in old:
        assert title not in reply.text, (title, reply)


# ------------------------------------------------------------------ Seam 1: a new task, not an answer


def test_seam1_a_new_task_with_no_question_on_the_screen_drops_the_asking_draft_by_the_route() -> None:
    w = add_simply(ask_limits=False)
    asking_when(w)
    reply = say_bread(w)
    asks_when_about(reply, BREAD)
    assert FITTER not in reply.text, reply
    assert w.titles() == [BREAD]
    opened = w.open(NOW + MINUTE)
    assert opened is not None, "expected the question about «купити хліб» to stand"
    assert ask_when(BREAD) in opened.reply.text and FITTER not in opened.reply.text, opened


def test_seam1_a_new_task_with_no_question_on_the_screen_drops_the_asking_draft_through_tasks_add() -> None:
    s = RequestScene()
    s.asking_when()
    s.flag_on()
    s.ai.loop_call = "tasks_add"
    s.task_said(BREAD)
    reply = s.send(ADD_BREAD, "msg-new")
    assert len(s.ai.loop_runs) == 1, s.ai.loop_runs
    asks_when_about(reply, BREAD)
    scene_only_the_new(s, reply, BREAD, FITTER)


def test_seam1_a_new_task_under_a_case_question_drops_the_asking_draft() -> None:
    s = RequestScene()
    s.asking_when()
    case = s.case_on_screen()
    reply = s.says(ADD_BREAD, "msg-new", case, intent="new_task", title=BREAD)
    asks_when_about(reply, BREAD)
    scene_only_the_new(s, reply, BREAD, FITTER)


def test_seam1_a_new_task_under_a_clarification_with_no_variant_chosen_drops_the_asking_draft() -> None:
    s = RequestScene()
    s.asking_when()
    clarify = s.clarification()
    s.ai.option = None
    reply = s.says(ADD_BREAD, "msg-new", clarify, intent="new_task", title=BREAD)
    asks_when_about(reply, BREAD)
    scene_only_the_new(s, reply, BREAD, FITTER)


def test_seam1_plan_the_week_over_an_asking_add_draft_starts_a_new_week_plan() -> None:
    w = add_simply(ask_limits=False)
    asking_when(w)
    reply = w.say("сплануй тиждень", None, intent="plan_week", spoken=(task(TEA),))
    assert w.titles() == [TEA]
    assert w.mode() == "week"
    assert FITTER not in reply.text, reply


def test_seam1_a_new_task_is_still_added_to_a_shown_plan() -> None:
    for on_screen in (False, True):
        w = add_simply(ask_limits=False)
        shown = w.add(task(SISTER, start_local=AT_TUESDAY_TEN, duration_min=None))
        assert shown.plan is not None and shown.question is not None, shown
        assert shown.question.kind == "plan", shown
        if on_screen:
            # plan-edit-exits: under the plan the phrase goes to `answer_plan`; `parse_edit` reads it as `add`
            # (ще одна справа) and the phrase goes on, with `reply_to = None`, to `planning.start`.
            w.ai.wants("add")
        say_bread(w, shown.question if on_screen else None)
        assert w.titles() == [SISTER, BREAD], on_screen
        assert ("parse_edit" in w.ai.calls) == on_screen, (on_screen, w.ai.calls)


def test_seam1_an_answer_to_the_asking_drafts_own_question_is_taken_as_before() -> None:
    w = add_simply(ask_limits=False)
    question = asking_when(w)
    w.ai.when = when(day=THURSDAY, start_local=AT_THURSDAY_TEN)
    reply = w.say("у четвер о десятій", question, intent="other")
    assert placed(reply, FITTER) == (utc(12, 9), utc(12, 10))
    assert w.titles() == [FITTER]

    w = add_simply(ask_limits=False)
    question = asking_duration(w)
    w.ai.raw_durations = [30]
    reply = w.say("пів години", question, intent="other")
    assert reply.plan is not None and reply.plan.title == NOTARY, reply
    assert w.titles() == [NOTARY]
    assert w.find(NOTARY)["duration_min"] == 30


# ------------------------------------------------------------------ Seam 2: under the question on the screen


def test_seam2_a_request_under_the_when_question_is_none_and_parse_when_is_not_called() -> None:
    w = add_simply(ask_limits=False)
    question = asking_when(w)
    before = copy.deepcopy(w.draft())
    w.ai.when = when(day=WEDNESDAY)
    w.ai.when_types.clear()
    assert w.try_when(question.id, ADD_CARD) is None
    assert w.ai.when_types == []
    assert w.draft() == before


def test_seam2_a_request_under_the_when_question_replaces_the_old_draft_with_its_task() -> None:
    w = add_simply(ask_limits=False)
    question = asking_when(w)
    w.ai.when = when(day=WEDNESDAY)
    w.ai.when_types.clear()
    reply = w.say(ADD_CARD, question, intent="new_task", spoken=(task(CARD, duration_min=None),))
    assert w.ai.when_types == []
    assert w.titles() == [CARD]
    assert FITTER not in reply.text, reply


def test_seam2_a_request_under_the_duration_question_is_none_and_parse_duration_is_not_called() -> None:
    w = add_simply(ask_limits=False)
    question = asking_duration(w)
    before = copy.deepcopy(w.draft())
    w.ai.raw_durations = [45]
    w.ai.calls.clear()
    assert w.try_duration(question.id, ADD_SOAP) is None
    assert "parse_duration" not in w.ai.calls, w.ai.calls
    assert w.ai.raw_durations == [45]
    assert w.draft() == before


def test_seam2_a_request_under_the_duration_question_replaces_the_old_draft_with_its_task() -> None:
    w = add_simply(ask_limits=False)
    question = asking_duration(w)
    w.ai.raw_durations = [45]
    w.ai.calls.clear()
    reply = w.say(ADD_SOAP, question, intent="new_task", spoken=(task(SOAP, duration_min=None),))
    assert "parse_duration" not in w.ai.calls, w.ai.calls
    assert w.titles() == [SOAP]
    assert NOTARY not in reply.text, reply


def test_seam2_a_phrase_with_another_first_word_is_parsed_and_answered_as_before() -> None:
    w = add_simply(ask_limits=False)
    question = asking_when(w)
    w.ai.when = when(day=THURSDAY, start_local=AT_THURSDAY_TEN)
    w.ai.when_types.clear()
    reply = w.try_when(question.id, "у четвер о десятій")
    assert w.ai.when_types == ["parse_when"]
    assert placed(reply, FITTER) == (utc(12, 9), utc(12, 10))

    w = add_simply(ask_limits=False)
    question = asking_duration(w)
    w.ai.raw_durations = [60]
    w.ai.calls.clear()
    answered = w.try_duration(question.id, "годину")
    assert "parse_duration" in w.ai.calls, w.ai.calls
    assert answered is not None and answered.plan is not None, answered
    assert w.find(NOTARY)["duration_min"] == 60


# ------------------------------------------------------------------ Seam 3: `new_request`


def test_seam3_new_request_is_true_when_the_first_word_is_one_of_request_verbs() -> None:
    assert planning.REQUEST_VERBS == ("додай", "додати", "додайте", "додавай")
    for text in (ADD_CARD, " ДОДАЙ задачу", "Додай.", "додати хліб", "додайте чай", "додавай"):
        assert planning.new_request(text) is True, text


def test_seam3_new_request_is_false_for_any_other_first_word_and_for_no_word() -> None:
    for text in (
        "у четвер о десятій",
        "завтра",
        "годину",
        "не знаю",
        "додатково ще годину",
        "а ще додай чай",
        "видали задачу",
        "",
        "   ",
    ):
        assert planning.new_request(text) is False, repr(text)


# ------------------------------------------------------------------ invariants


def test_I1_a_new_task_never_gets_the_question_about_a_task_of_another_asking_draft() -> None:
    # Every kind of asking draft, younger than 24 h; a new task with no question on the screen, by the route.
    w = add_simply(ask_limits=False)
    asking_when(w)
    only_the_new(w, say_bread(w), BREAD, FITTER)

    w = add_simply(ask_limits=False)
    asking_duration(w)
    only_the_new(w, say_bread(w), BREAD, NOTARY)

    w = add_simply(ask_limits=False)
    asked(w.plan_week(task(NOTARY), task(MEDICINE)), "priorities")
    only_the_new(w, say_bread(w), BREAD, NOTARY, MEDICINE)

    w = add_simply(ask_limits=True)
    asked(w.plan_week(task(NOTARY)), "limits")
    only_the_new(w, say_bread(w), BREAD, NOTARY)

    # «Сплануй тиждень» over an asking week draft: a new week plan.
    w = add_simply(ask_limits=False)
    asking_duration(w)
    week = w.say("сплануй тиждень", None, intent="plan_week", spoken=(task(TEA),))
    only_the_new(w, week, TEA, NOTARY)

    # The edge of the domain: the asking draft is 23 h 59 min old.
    w = add_simply(ask_limits=False)
    asking_when(w)
    only_the_new(w, say_bread(w, now=ALMOST_STALE), BREAD, FITTER, at=ALMOST_STALE)

    # A repeat: two new tasks in a row, neither answered — the second never gets the first one's question.
    w = add_simply(ask_limits=False)
    asking_when(w)
    say_bread(w, now=MINUTE)
    second = w.say(
        ADD_SOAP, None, intent="new_task", spoken=(task(SOAP, duration_min=None),), now=NOW + 2 * MINUTE
    )
    only_the_new(w, second, SOAP, BREAD, FITTER, at=2 * MINUTE)

    # A lawful new task after a phrase the draft's question refused and nothing took.
    w = add_simply(ask_limits=False)
    question = asking_when(w)
    cannot(w.say("не знаю", question, intent="other"))
    assert w.titles() == [FITTER]
    only_the_new(w, say_bread(w), BREAD, FITTER)

    # Under the draft's own «коли?»: a phrase its parse refused, and a «додай»-phrase its parse would take.
    w = add_simply(ask_limits=False)
    question = asking_when(w)
    w.ai.when = when(is_answer=False)
    refused = w.say(
        "а мені треба купити хліб", question, intent="new_task", spoken=(task(BREAD, duration_min=None),)
    )
    only_the_new(w, refused, BREAD, FITTER)

    w = add_simply(ask_limits=False)
    question = asking_when(w)
    w.ai.when = when(day=WEDNESDAY, start_local="2026-11-11T15:00")
    only_the_new(w, say_bread(w, question), BREAD, FITTER)

    # A shown plan is no asking draft: the new task is added to it, the plan is not dropped.
    w = add_simply(ask_limits=False)
    shown = w.add(task(SISTER, start_local=AT_TUESDAY_TEN, duration_min=None))
    assert shown.question is not None and shown.question.kind == "plan", shown
    say_bread(w)
    assert w.titles() == [SISTER, BREAD]

    # With the tools flag: `tasks_add` and `plan_week` through the loop, no question on the screen.
    s = RequestScene()
    s.asking_when()
    s.flag_on()
    s.ai.loop_call = "tasks_add"
    s.task_said(BREAD)
    scene_only_the_new(s, s.send(ADD_BREAD, "msg-new"), BREAD, FITTER)

    s = RequestScene()
    s.asking_when()
    s.flag_on()
    s.ai.loop_call = "plan_week"
    s.task_said(TEA, duration_min=30)
    week = s.send("сплануй тиждень", "msg-week")
    scene_only_the_new(s, week, TEA, FITTER)
    assert s.mode() == "week"

    # With the tools flag, under the draft's own «коли?» that its parse refused.
    s = RequestScene()
    question = s.asking_when()
    s.flag_on()
    s.ai.loop_call = "tasks_add"
    s.ai.when = when(is_answer=False)
    scene_only_the_new(
        s,
        s.says("а мені треба купити хліб", "msg-new", question, intent="new_task", title=BREAD),
        BREAD,
        FITTER,
    )

    # Under a case question and under a clarification with no variant chosen.
    s = RequestScene()
    s.asking_when()
    case = s.case_on_screen()
    scene_only_the_new(s, s.says(ADD_BREAD, "msg-new", case, intent="new_task", title=BREAD), BREAD, FITTER)

    s = RequestScene()
    s.asking_when()
    clarify = s.clarification()
    s.ai.option = None
    week = s.says("сплануй тиждень", "msg-new", clarify, intent="plan_week", title=TEA)
    scene_only_the_new(s, week, TEA, FITTER)


REQUESTS = (
    ADD_CARD,
    " ДОДАЙ задачу",
    "Додай.",
    "додати хліб о десятій",
    "Додайте чай на годину",
    "додавай!",
    "Додай, будь ласка, на пів години",
    "...додай хліб завтра",
)


def test_I2_a_phrase_whose_first_word_is_a_request_verb_never_answers_when_or_duration() -> None:
    for text in REQUESTS:
        # A fresh question, an almost stale one, one no longer actual by age: the parse would take any.
        for age in (timedelta(0), ALMOST_STALE, STALE):
            w = add_simply(ask_limits=False)
            question = asking_when(w)
            before = copy.deepcopy(w.draft())
            w.ai.when = when(day=WEDNESDAY, start_local="2026-11-11T15:00")
            w.ai.when_types.clear()
            assert w.try_when(question.id, text, now=NOW + age) is None, (text, age)
            assert w.ai.when_types == [], (text, age)
            assert w.draft() == before, (text, age)

            w = add_simply(ask_limits=False)
            question = asking_duration(w)
            before = copy.deepcopy(w.draft())
            w.ai.raw_durations = [60]
            w.ai.calls.clear()
            assert w.try_duration(question.id, text, now=NOW + age) is None, (text, age)
            assert "parse_duration" not in w.ai.calls, (text, age, w.ai.calls)
            assert w.draft() == before, (text, age)

        # No longer actual: the question of another plan; the question of a plan since shown.
        w = add_simply(ask_limits=False)
        asking_when(w)
        before = copy.deepcopy(w.draft())
        w.ai.when_types.clear()
        assert w.try_when("another-plan", text) is None, text
        assert w.try_duration("another-plan", text) is None, text
        assert w.ai.when_types == [] and "parse_duration" not in w.ai.calls, text
        assert w.draft() == before, text

        w = add_simply(ask_limits=False)
        shown = w.add(task(SISTER, start_local=AT_TUESDAY_TEN, duration_min=None))
        assert shown.plan is not None, shown
        before = copy.deepcopy(w.draft())
        w.ai.when = when(day=WEDNESDAY, start_local="2026-11-11T15:00")
        w.ai.when_types.clear()
        w.ai.calls.clear()
        assert w.try_when(shown.plan.plan_id, text) is None, text
        assert w.try_duration(shown.plan.plan_id, text) is None, text
        assert w.ai.when_types == [] and "parse_duration" not in w.ai.calls, text
        assert w.draft() == before, text

    # Another first word goes to the parse as before — a fresh question and an almost stale one.
    for age in (timedelta(0), ALMOST_STALE):
        for text in ("у четвер о десятій", "а ще додай чай", "додавайте чай", "додатково в четвер о десятій"):
            w = add_simply(ask_limits=False)
            question = asking_when(w)
            w.ai.when = when(day=THURSDAY, start_local=AT_THURSDAY_TEN)
            w.ai.when_types.clear()
            reply = w.try_when(question.id, text, now=NOW + age)
            assert w.ai.when_types == ["parse_when"], (text, age)
            assert placed(reply, FITTER) == (utc(12, 9), utc(12, 10)), (text, age)

        for text in ("додатково ще годину", "годину", "а ще додай годину"):
            w = add_simply(ask_limits=False)
            question = asking_duration(w)
            w.ai.raw_durations = [60]
            w.ai.calls.clear()
            answered = w.try_duration(question.id, text, now=NOW + age)
            assert "parse_duration" in w.ai.calls, (text, age, w.ai.calls)
            assert answered is not None, (text, age)
            assert w.find(NOTARY)["duration_min"] == 60, (text, age)
