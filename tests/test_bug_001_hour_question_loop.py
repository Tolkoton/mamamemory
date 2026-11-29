"""Bug 001 (`.engine/bugs/001-hour-question-loop.md`): under «О котрій годині «X»?» (the day is known),
«не знаю» asked the same question again without end. `parse_when` reads «не знаю» with a known day as that
same day (`is_answer: true`, `day` = the known day, no time — the real model, 3/3, record section 2), and
that was taken for an answer. The contract (`.engine/slices/when-exits.md`): an answer without a time is a
miss — the question with the example, then «Записати в список задач до <день>, без години?»."""

from tests.add_simply_world import when
from tests.confirm_edit_world import ACTION_PATH, DOCTOR_TUE, EditWork, EditWorld, action
from tests.confirm_edit_world import when as edit_world_when
from tests.test_one_task_http import SUB
from tests.when_exits_world import (
    NOTARY,
    OFFER_DAY_PREFIX,
    OFFER_DAY_SUFFIX,
    SATURDAY,
    TODAY,
    YES_NO,
    asked,
    exits,
    is_example,
    notary,
)

THURSDAY = "2026-11-12"
SAME_DAY = when(day=TODAY)
"""`parse_when` on «не знаю» once the day is known: the known day again, no time."""


def test_i_dont_know_under_the_hour_question_gives_the_example_then_the_offer_with_the_day() -> None:
    w = exits()
    question = asked(w.first(notary()), w)
    hour = w.reply("сьогодні", question, reads=when(day=TODAY))
    assert f"О котрій годині «{NOTARY}»?" in hour.text, hour
    first = w.reply("не знаю", question, reads=SAME_DAY)
    assert is_example(first), first
    second = w.reply("не знаю", question, reads=SAME_DAY)
    assert second.text.startswith(OFFER_DAY_PREFIX) and second.text.endswith(OFFER_DAY_SUFFIX), second
    assert second.choices == YES_NO, second
    assert w.nothing_written()


def test_neighbour_i_dont_know_under_what_hour_to_move_an_event_does_not_ask_it_again() -> None:
    """The same cause in `actions` (J-2, «перенеси лікаря»): «О котрій годині перенести «Лікар»?» and
    `parse_when` gives back the known day only — that is not an answer: the edit's own way out (the phrase
    goes on), not the same question again."""
    world = EditWorld(EditWork(events=[DOCTOR_TUE]))
    question = action(world.edit_event("лікар"))
    world.ai.when = edit_world_when(day=THURSDAY)
    hour = world.say(question, "у четвер")
    assert hour.text == "О котрій годині перенести «Лікар»?", hour
    world.ai.when = edit_world_when(day=THURSDAY)
    again = world.say(action(hour), "не знаю")
    assert again.text == "далі цикл", again  # the edit's way out: the phrase reached the tool loop
    assert [c.user_text for c in world.ai.run_tools_calls] == ["не знаю"]
    assert world.store.get(SUB, ACTION_PATH) is None
    assert world.google.writes == []


def test_another_day_under_the_hour_question_is_an_answer_not_a_miss() -> None:
    """The filter drops only an update that changes nothing: a new day without an hour is still an answer —
    the hour question for that day, its miss counter back at nought (the next «не знаю» gives the example)."""
    w = exits()
    question = asked(w.first(notary()), w)
    w.reply("сьогодні", question, reads=when(day=TODAY))
    assert is_example(w.reply("не знаю", question, reads=SAME_DAY))
    moved = w.reply("ні, в суботу", question, reads=when(day=SATURDAY))
    assert f"О котрій годині «{NOTARY}»?" in moved.text and not is_example(moved), moved
    assert is_example(w.reply("не знаю", question, reads=when(day=SATURDAY)))
