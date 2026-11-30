"""Contract tests of the slice plan-edit-exits: `planning.answer_plan` and `assistant.handle_message` with
`reply_to` of kind `plan`; Seams 1, 2, 4; J-5#AC-2, AC-3, AC-6, AC-8, AC-13 and `add` under the proposal.

Written by the slice tester from the sealed contract `.engine/slices/plan-edit-exits.md`, without the code.
`NOW` is Monday 9 November 2026, 10:07 Berlin (CET, UTC+1). The proposal is one meeting on Thursday
12 November, 11:00–12:00 Berlin = 10:00Z–11:00Z; every time is written by hand in UTC.
"""

import pytest

from mamamemory import assistant, planning
from mamamemory.errors import LoginExpired
from mamamemory.planning import plan
from mamamemory.replies import Card, CardItem, CardSection, Question, Reply
from tests.plan_edit_exits_world import (
    ADD,
    BREAD,
    DECLINED,
    GIVE_UP,
    MEETING,
    MEETING_ROW,
    NEW_COMMAND,
    NOT_ACTUAL,
    NOT_UNDERSTOOD_EDIT,
    UNCLEAR,
    WRITING_NOW,
    bread,
    cannot_change,
    end_at,
    exits,
    instant,
    items_of,
    lasting,
    meeting,
    new,
    parsed,
    titles_of,
    utc,
)

TOMORROW = Reply(
    "Завтра",
    card=Card("Вівторок, 10 листопада", [CardSection(None, [CardItem("09:00", "Лікар")])]),
)
"""What the fake tools loop answers to «що в мене завтра?»."""
BREAD_ROW = "четвер, 12 листопада, 15:00–15:30 — Купити хліб"


def plan_of(reply: Reply) -> tuple[str, str]:
    assert reply.plan is not None and reply.question is not None, f"expected a proposal, got {reply!r}"
    assert reply.question == Question("plan", reply.plan.plan_id, reply.plan.fingerprint), reply
    return reply.plan.plan_id, reply.plan.fingerprint


# ------------------------------------------------------------------ Seam 1: one point of parsing


def test_seam1_no_under_the_proposal_calls_neither_route_nor_parse_edit() -> None:
    for tools in (False, True):
        w = exits()
        if tools:
            w.tools_on()
        shown = w.show()
        reply = w.say("ні", shown.question)
        assert reply.text == DECLINED, (tools, reply)
        # superseded by plan-edit-more Seam п. 4: the reply to «ні» carries the proposal's plan question.
        assert reply.question == shown.question and reply.plan is None, reply
        assert reply.state == "ideal", reply
        assert w.ai.count("route") == 0, (tools, w.ai.calls)
        assert w.ai.count("parse_edit") == 0, (tools, w.ai.calls)
        assert w.ai.count("run_tools") == 0, (tools, w.ai.calls)
        assert w.nothing_written()


def test_seam1_new_command_is_one_parse_edit_then_the_tools_loop_and_writes_nothing() -> None:
    w = exits()
    w.tools_on()
    shown = w.show()
    w.ai.tools_reply = TOMORROW
    reply = w.say("що в мене завтра?", shown.question, parse=NEW_COMMAND)
    assert reply == TOMORROW
    assert w.ai.count("parse_edit") == 1, w.ai.calls
    assert w.ai.count("run_tools") == 1, w.ai.calls
    assert "що в мене завтра?" in w.ai.tools_texts[0]
    assert w.ai.count("route") == 0, w.ai.calls
    assert w.nothing_written()


def test_seam1_new_command_with_tools_off_goes_to_route_as_without_the_question() -> None:
    # The route answers «yes» and «edit»: under the plan they would write or edit; with reply_to None they
    # give what the same phrase gets with no question at all.
    for intent in ("yes", "edit", "other"):
        w = exits()
        shown = w.show()
        reply = w.say("що в мене завтра?", shown.question, parse=NEW_COMMAND, intent=intent)
        twin = exits()
        twin.show()
        alone = twin.say("що в мене завтра?", None, intent=intent)
        assert reply == alone, (intent, reply, alone)
        assert w.ai.count("parse_edit") == 1, w.ai.calls
        assert w.ai.count("route") == 1, w.ai.calls
        assert w.nothing_written(), intent


def test_allowed_has_no_plan_branch() -> None:
    assert assistant.allowed(Question("plan", "p-1", "f-1")) == assistant.allowed(None)


# ------------------------------------------------------------------ words without the model


def test_yes_words_confirm_the_proposal_without_the_model() -> None:
    for word in ("так", "да", "записуй", "так записуй", "Так.", "Записуй!"):
        w = exits()
        shown = w.show()
        reply = w.say(word, shown.question)
        assert w.events() == [(MEETING, utc(12, 10), utc(12, 11))], (word, reply)
        assert w.ai.count("parse_edit") == 0 and w.ai.count("route") == 0, (word, w.ai.calls)


def test_yes_with_more_words_is_not_yes() -> None:
    w = exits()
    shown = w.show()
    reply = w.say("так, тільки до 14-ї", shown.question, parse=end_at("14:00"))
    assert w.nothing_written(), reply
    assert w.ai.count("parse_edit") == 1, w.ai.calls
    assert [(t, instant(s), instant(e)) for t, s, e in items_of(reply)] == [
        (MEETING, utc(12, 10), utc(12, 13))
    ]


def test_no_words_decline_without_the_model() -> None:
    for word in ("ні", "не треба", "не", "стоп", "ні не треба", "нічого", "скасуй", "відміни", "Ні."):
        w = exits()
        shown = w.show()
        reply = w.say(word, shown.question)
        assert reply.text == DECLINED, (word, reply)
        # superseded by plan-edit-more Seam п. 4: the reply to «ні» carries the proposal's plan question.
        assert reply.question == shown.question and reply.plan is None, (word, reply)
        assert reply.state == "ideal", (word, reply)
        assert w.ai.count("parse_edit") == 0 and w.ai.count("route") == 0, (word, w.ai.calls)
        assert w.nothing_written(), word


def test_ac13_repeat_words_show_the_same_proposal_and_are_not_a_miss() -> None:
    for word in ("що", "повтори", "ще раз", "не почула", "що?"):
        w = exits()
        shown = w.show()
        reply = w.say(word, shown.question)
        assert reply.text == shown.text, (word, reply)
        assert reply.question == shown.question, (word, reply)
        assert reply.plan == shown.plan, (word, reply)
        assert NOT_UNDERSTOOD_EDIT not in reply.text and planning.PLAN_SHOWN not in reply.text, word
        assert w.ai.count("parse_edit") == 0 and w.ai.count("route") == 0, (word, w.ai.calls)
        assert w.nothing_written(), word


# ------------------------------------------------------------------ not actual, writing


def test_not_actual_without_a_draft_for_another_plan_and_for_yes_without_fingerprint() -> None:
    empty = exits()
    assert empty.answer_plan("p-none", "f", "ні") == Reply(NOT_ACTUAL)
    w = exits()
    shown = w.show()
    plan_id, fingerprint = plan_of(shown)
    assert w.answer_plan("another-plan", fingerprint, "ні") == Reply(NOT_ACTUAL)
    assert w.answer_plan("another-plan", fingerprint, "абракадабра") == Reply(NOT_ACTUAL)
    assert w.answer_plan(plan_id, None, "так") == Reply(NOT_ACTUAL)
    assert w.nothing_written()
    # Nothing changed: the proposal is still there, and the first miss is still the first.
    again = w.answer_plan(plan_id, fingerprint, "що")
    assert again is not None and again.plan == shown.plan, again
    first = w.answer_plan(plan_id, fingerprint, "абракадабра", parse=UNCLEAR)
    assert first is not None and first.text == NOT_UNDERSTOOD_EDIT, first


def test_a_phrase_while_writing_answers_writing_now() -> None:
    w = exits()
    shown = w.show()
    plan_id, fingerprint = plan_of(shown)
    during: list[Reply | None] = []
    w.tc.on_insert = lambda _event_id: during.append(w.answer_plan(plan_id, fingerprint, "ні"))
    w.confirm(plan_id, fingerprint)
    assert len(during) == 1 and during[0] is not None, during
    assert during[0].text == WRITING_NOW, during
    assert w.events() == [(MEETING, utc(12, 10), utc(12, 11))]
    current = w.draft()
    assert current is not None and current["state"] == plan.WRITTEN, current


def test_yes_pressed_during_a_phrase_is_not_undone_by_the_phrase() -> None:
    w = exits()
    shown = w.show()
    plan_id, fingerprint = plan_of(shown)

    def press_yes() -> None:
        w.confirm(plan_id, fingerprint)

    w.ai.during_parse = press_yes
    w.answer_plan(plan_id, fingerprint, "абракадабра", parse=UNCLEAR)
    assert w.events() == [(MEETING, utc(12, 10), utc(12, 11))]
    current = w.draft()
    assert current is not None and current["state"] == plan.WRITTEN, current


# ------------------------------------------------------------------ misses (AC-6, Seam 2)


def test_ac6_first_unclear_asks_again_with_the_proposal_and_its_buttons() -> None:
    w = exits()
    shown = w.show()
    reply = w.say("викинь оте", shown.question)
    assert reply.text == NOT_UNDERSTOOD_EDIT, reply
    assert reply.question == shown.question, reply
    assert reply.plan == shown.plan, reply
    assert w.nothing_written()


def test_ac6_second_unclear_cannot_change_with_the_proposal_row_and_its_buttons() -> None:
    w = exits()
    shown = w.show()
    w.say("викинь оте", shown.question)
    reply = w.say("ну те саме", shown.question)
    assert reply.text == cannot_change(MEETING_ROW), reply
    assert reply.question == shown.question, reply
    assert reply.plan == shown.plan, reply
    assert w.nothing_written()


def test_ac6_second_unclear_with_several_rows_joins_them_with_semicolons() -> None:
    w = exits()
    shown = w.show(meeting(), bread())
    w.say("викинь оте", shown.question)
    reply = w.say("ну те саме", shown.question)
    assert reply.text == cannot_change(f"{MEETING_ROW}; {BREAD_ROW}"), reply
    assert reply.question == shown.question, reply


def test_ac6_third_unclear_gives_up_without_a_question() -> None:
    w = exits()
    shown = w.show()
    w.say("викинь оте", shown.question)
    w.say("ну те саме", shown.question)
    reply = w.say("а оте ж", shown.question)
    assert reply.text == GIVE_UP, reply
    # superseded by plan-edit-more Seam п. 4: the third miss carries the proposal's plan question, no `plan`.
    assert reply.question == shown.question and reply.plan is None, reply
    assert reply.state == "ideal", reply
    assert w.nothing_written()


def test_seam2_repeat_between_misses_neither_grows_nor_resets_them() -> None:
    w = exits()
    shown = w.show()
    assert w.say("викинь оте", shown.question).text == NOT_UNDERSTOOD_EDIT
    assert w.say("що?", shown.question).plan == shown.plan
    assert w.say("ну те саме", shown.question).text == cannot_change(MEETING_ROW)


def test_seam2_understood_edit_resets_the_misses() -> None:
    w = exits()
    shown = w.show()
    assert w.say("викинь оте", shown.question).text == NOT_UNDERSTOOD_EDIT
    edited = w.say("до 14-ї", shown.question, parse=end_at("14:00"))
    plan_id, fingerprint = plan_of(edited)
    assert shown.plan is not None and plan_id == shown.plan.plan_id
    assert fingerprint != shown.plan.fingerprint
    first = w.say("ну те саме", edited.question)
    assert first.text == NOT_UNDERSTOOD_EDIT, first
    assert first.plan == edited.plan, first
    second = w.say("а оте ж", edited.question)
    assert second.text == cannot_change("четвер, 12 листопада, 11:00–14:00 — Зустріч з Ганною"), second


def test_edit_that_does_not_apply_counts_as_unclear() -> None:
    w = exits()
    shown = w.show()
    no_number = parsed("edit", number=None, op="end", end_local="14:00")
    assert w.say("до 14-ї ту", shown.question, parse=no_number).text == NOT_UNDERSTOOD_EDIT
    assert w.say("до 14-ї ту", shown.question, parse=no_number).text == cannot_change(MEETING_ROW)
    assert w.nothing_written()


def test_misses_live_in_the_draft_between_requests() -> None:
    w = exits()
    shown = w.show()
    plan_id, fingerprint = plan_of(shown)
    first = w.answer_plan(plan_id, fingerprint, "викинь оте")
    second = w.answer_plan(plan_id, fingerprint, "ну те саме")
    third = w.answer_plan(plan_id, fingerprint, "а оте ж")
    assert [r.text if r is not None else None for r in (first, second, third)] == [
        NOT_UNDERSTOOD_EDIT,
        cannot_change(MEETING_ROW),
        GIVE_UP,
    ]


# ------------------------------------------------------------------ Seam 4: end and duration (AC-2)


def test_seam4_end_moves_the_end_the_same_day() -> None:
    w = exits()
    shown = w.show()
    reply = w.say("до 14-ї", shown.question, parse=end_at("14:00"))
    assert [(t, instant(s), instant(e)) for t, s, e in items_of(reply)] == [
        (MEETING, utc(12, 10), utc(12, 13))
    ]
    plan_id, fingerprint = plan_of(reply)
    assert shown.plan is not None and plan_id == shown.plan.plan_id
    assert fingerprint != shown.plan.fingerprint
    assert w.nothing_written()


def test_seam4_end_not_after_the_start_is_a_miss() -> None:
    w = exits()
    shown = w.show()
    assert w.say("до 11-ї", shown.question, parse=end_at("11:00")).text == NOT_UNDERSTOOD_EDIT
    assert w.say("до 10-ї", shown.question, parse=end_at("10:00")).text == cannot_change(MEETING_ROW)
    assert w.nothing_written()


def test_duration_sets_the_length_from_the_start() -> None:
    w = exits()
    shown = w.show()
    reply = w.say("на три години", shown.question, parse=lasting(180))
    assert [(t, instant(s), instant(e)) for t, s, e in items_of(reply)] == [
        (MEETING, utc(12, 10), utc(12, 13))
    ]
    plan_of(reply)
    assert w.nothing_written()


def test_ac2_no_from_11_to_14_shows_the_new_proposal_and_writes_nothing() -> None:
    w = exits()
    shown = w.show()
    reply = w.say("Ні, з 11-ї до 14-ї", shown.question, parse=end_at("14:00"))
    assert reply.text.startswith("Пропоную"), reply
    assert "11:00–14:00 — Зустріч з Ганною" in reply.text and reply.text.endswith("Записати?"), reply
    assert [(t, instant(s), instant(e)) for t, s, e in items_of(reply)] == [
        (MEETING, utc(12, 10), utc(12, 13))
    ]
    plan_of(reply)
    assert w.nothing_written()


# ------------------------------------------------------------------ after «так» (AC-3)


def test_ac3_after_yes_the_report_names_the_day_date_time_and_title() -> None:
    w = exits()
    shown = w.show()
    edited = w.say("Ні, з 11-ї до 14-ї", shown.question, parse=end_at("14:00"))
    reply = w.say("так", edited.question)
    assert reply.text == "Записала в календар: четвер, 12 листопада, 11:00–14:00 — Зустріч з Ганною.", reply
    assert w.events() == [(MEETING, utc(12, 10), utc(12, 13))]
    # The button «так» (`/api/plan/confirm`) reports the same way.
    button = exits()
    plan_id, fingerprint = plan_of(button.show())
    pressed = button.confirm(plan_id, fingerprint)
    assert pressed.text == f"Записала в календар: {MEETING_ROW}.", pressed


def test_ac3_report_of_several_events_joins_their_rows_with_semicolons() -> None:
    w = exits()
    shown = w.show(meeting(), bread())
    reply = w.say("так", shown.question)
    assert reply.text == f"Записала в календар: {MEETING_ROW}; {BREAD_ROW}.", reply
    assert sorted(w.events()) == sorted(
        [(MEETING, utc(12, 10), utc(12, 11)), (BREAD, utc(12, 14), utc(12, 14, 30))]
    )


# ------------------------------------------------------------------ add and new command


def test_add_returns_none_and_start_adds_to_the_same_proposal() -> None:
    direct = exits()
    plan_id, fingerprint = plan_of(direct.show())
    assert direct.answer_plan(plan_id, fingerprint, "додай задачу купити хліб", parse=ADD) is None
    assert direct.nothing_written()

    w = exits()
    shown = w.show()
    assert w.say("викинь оте", shown.question).text == NOT_UNDERSTOOD_EDIT
    w.ai.says(bread())
    added = w.say("додай задачу купити хліб", shown.question, parse=ADD, intent="new_task")
    assert shown.plan is not None and added.plan is not None, added
    assert added.plan.plan_id == shown.plan.plan_id, "the task is added to the same proposal, not a new one"
    assert titles_of(added) == {MEETING, BREAD}, added
    assert w.nothing_written()
    # `misses = 0` after `add`: the next miss is the first again.
    assert w.say("ну те саме", added.question).text == NOT_UNDERSTOOD_EDIT


def test_new_command_returns_none_and_writes_nothing() -> None:
    w = exits()
    plan_id, fingerprint = plan_of(w.show())
    assert w.answer_plan(plan_id, fingerprint, "що в мене завтра?", parse=NEW_COMMAND) is None
    assert w.nothing_written()


# ------------------------------------------------------------------ the model call, errors


def test_parse_edit_prompt_carries_the_kinds_and_the_phrase() -> None:
    w = exits()
    shown = w.show()
    w.say("викинь 12-ту годину", shown.question)
    assert w.ai.count("parse_edit") == 1, w.ai.calls
    prompt = w.ai.edit_prompts[0]
    for kind in ("edit", "add", "new_command", "unclear"):
        assert kind in prompt, kind
    assert "викинь 12-ту годину" in prompt


def test_answer_schema_replaces_the_edit_schema() -> None:
    w = exits()
    shown = w.show()
    w.say("викинь 12-ту годину", shown.question)
    schema = new(planning, "ANSWER_SCHEMA")
    assert w.ai.edit_schemas == [schema]
    properties = schema["properties"]
    for name in (
        "kind",
        "number",
        "op",
        "day",
        "start_local",
        "end_local",
        "duration_min",
        "not_before_local",
        "title",
        "numbers",
        "titles",
    ):
        assert name in properties, name
    # superseded by plan-edit-more: `title`, `numbers`, `titles` are new, all in `required`.
    assert {"title", "numbers", "titles"} <= set(schema["required"]), schema["required"]
    assert set(properties["kind"]["enum"]) - {None} == {"edit", "add", "new_command", "unclear"}
    assert set(properties["op"]["enum"]) - {None} == {
        "move",
        "end",
        "duration",
        "not_before",
        "remove",
        "untimed",
        "rename",
        "merge",
        "split",
    }
    assert not hasattr(planning, "edit_plan")
    assert not hasattr(planning, "EDIT_SCHEMA")


def test_model_failure_goes_up_and_is_not_a_miss() -> None:
    w = exits()
    plan_id, fingerprint = plan_of(w.show())
    w.ai.fail_parse = True
    with pytest.raises(RuntimeError):
        w.answer_plan(plan_id, fingerprint, "викинь оте")
    first = w.answer_plan(plan_id, fingerprint, "викинь оте")
    assert first is not None and first.text == NOT_UNDERSTOOD_EDIT, first
    assert w.nothing_written()


def test_login_expired_goes_up() -> None:
    w = exits()
    plan_id, fingerprint = plan_of(w.show())

    def expired(_event_id: str) -> None:
        raise LoginExpired("fake: the refresh token is gone")

    w.tc.on_insert = expired
    with pytest.raises(LoginExpired):
        w.answer_plan(plan_id, fingerprint, "так")
