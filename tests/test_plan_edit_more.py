"""Contract tests of the slice plan-edit-more: the words of consent (Seam 1), the declined proposal (Seam 2,
2a, Seam п. 4), the same matter said again (Seam 5), `move` with only an end (Seam 6), J-5#AC-5, AC-18,
AC-19, AC-20, AC-25, and the schema and prompt of `parse_edit`.

Written by the slice tester from the sealed contract `.engine/slices/plan-edit-more.md`, without the code.
`NOW` is Monday 9 November 2026, 10:07 Berlin (CET, UTC+1). The default proposal is one meeting on Thursday
12 November, 11:00–12:00 Berlin = 10:00Z–11:00Z; every time is written by hand in UTC.
"""

from datetime import timedelta
from typing import Any

from mamamemory import planning
from mamamemory.replies import Reply
from tests.plan_edit_exits_world import (
    BREAD,
    DECLINED,
    GIVE_UP,
    MEETING,
    NOT_ACTUAL,
    NOT_UNDERSTOOD_EDIT,
    bread,
    exits,
    instant,
    items_of,
    meeting,
    next_reply_to,
    titles_of,
    utc,
)
from tests.plan_edit_more_world import (
    ADD,
    IDEAL,
    LUNCH,
    MEETING_TRIP,
    NEW_COMMAND,
    SATURDAY,
    SUNDAY,
    THURSDAY,
    TRIP,
    UNCLEAR,
    declined_world,
    draft_of,
    edit,
    phrases,
    plan_question,
    plan_yes,
    timed,
)
from tests.test_one_task_planning import NOW

FROM_11_TO_14 = edit("move", start_local="2026-11-12T11:00:00", end_local="14:00")
"""«з 11-ї до 14-ї» as the prompt teaches it: `move` with the start and the end."""

OPS_S2 = (
    "Для edit: number — номер рядка (один рядок — 1); op — move (інший день чи початок; "
    "з названим кінцем — і end_local: «з 11-ї до 14-ї»), "
    "end (новий кінець без нового початку: «до 14-ї»), duration (тривалість, «на три години»), "
    "not_before, remove (прибрати рядок, зокрема за його годиною: «прибери ту, що о 12-й»), "
    "untimed, rename (нова назва рядка: «назви …», «перейменуй на …»; title — нова назва без лапок), "
    "merge («це одна зустріч», «це одне»: кілька рядків — одна подія; numbers — номери цих рядків, "
    "null — усі), split («це дві окремі», «це різні»: один рядок — кілька подій; titles — назва кожної). "
)
"""The sentences of the ops of the spike's `OPS_S2` (run 4), before `SAME_AGAIN`, copied by hand."""
SAME_AGAIN = (
    "Та сама справа, сказана знову (та сама людина, місце чи назва, той самий день, наприклад "
    "«В неділю з 11-ї до 14-ї зустріч з Ганною» при рядку «Зустріч з Ганною …»), — edit move "
    "цього рядка з новими start_local і end_local, не add; "
)
DECLINED_RULE = (
    "Мама вже відповіла «ні» на цю пропозицію. Фраза, що називає справу (людину, місце, подію чи "
    "задачу, навіть ту саму, що в пропозиції), — add; edit — лише правка без справи («з 11-ї до "
    "14-ї», «перенеси на суботу», «назви …»); "
)


def timed_items(reply: Reply) -> list[tuple[str, Any, Any]]:
    return [(t, instant(s), instant(e)) for t, s, e in items_of(reply)]


def ids(reply: Reply) -> tuple[str, str]:
    assert reply.plan is not None, f"expected a proposal, got {reply!r}"
    return reply.plan.plan_id, reply.plan.fingerprint


# ------------------------------------------------------------------ Seam 1: the words of consent


def test_seam1_plan_yes_follows_the_shared_phrase_table() -> None:
    table = phrases()
    assert any(row["yes"] for row in table) and any(not row["yes"] for row in table)
    wrong = [(row["text"], row["yes"]) for row in table if plan_yes(row["text"]) is not row["yes"]]
    assert wrong == [], wrong


def test_seam1_yes_words_confirm_a_live_proposal_without_the_model() -> None:
    for word in ("А, так, записуй", "добре, так", "так, записуй"):
        w = exits()
        shown = w.show()
        reply = w.say(word, shown.question)
        assert w.events() == [(MEETING, utc(12, 10), utc(12, 11))], (word, reply)
        assert w.ai.count("parse_edit") == 0 and w.ai.count("route") == 0, (word, w.ai.calls)


def test_ac25_yes_words_after_no_confirm_the_declined_proposal() -> None:
    for word in ("А, так, записуй", "добре, так", "так, записуй", "так"):
        w, _shown, no = declined_world()
        reply = w.say(word, next_reply_to(no))
        assert reply.text.startswith("Записала в календар:"), (word, reply)
        assert w.events() == [(MEETING, utc(12, 10), utc(12, 11))], (word, reply)
        assert w.ai.count("parse_edit") == 0 and w.ai.count("route") == 0, (word, w.ai.calls)


def test_seam1_phrases_that_are_not_consent_go_to_the_model_and_write_nothing() -> None:
    for word in ("так, тільки до 14-ї", "добре", "а", "ну так", "да ну"):
        for refused in (False, True):
            w = exits()
            shown = w.show()
            plan_id, fingerprint = ids(shown)
            if refused:
                w.say("ні", shown.question)
            w.answer_plan(plan_id, fingerprint, word, parse=UNCLEAR)
            assert w.ai.count("parse_edit") == 1, (word, refused, w.ai.calls)
            assert w.nothing_written(), (word, refused)


def test_seam1_yes_words_without_a_fingerprint_are_not_actual() -> None:
    for refused in (False, True):
        w = exits()
        shown = w.show()
        plan_id, _fingerprint = ids(shown)
        if refused:
            w.say("ні", shown.question)
        assert w.answer_plan(plan_id, None, "А, так, записуй") == Reply(NOT_ACTUAL), refused
        assert w.nothing_written(), refused


# ------------------------------------------------------------------ Seam 2: the reply to «ні»


def test_seam2_no_answers_with_the_question_of_the_shown_proposal_state_ideal_and_no_plan() -> None:
    w = exits()
    shown = w.show()
    reply = w.say("ні", shown.question)
    assert reply.text == DECLINED, reply
    assert reply.question == plan_question(shown), reply
    assert reply.plan is None, reply
    assert reply.state == IDEAL, reply
    assert w.nothing_written()


def test_seam4_third_miss_carries_the_proposal_question_and_state_ideal() -> None:
    w = exits()
    shown = w.show()
    w.say("викинь оте", shown.question)
    w.say("ну те саме", shown.question)
    reply = w.say("а оте ж", shown.question)
    assert reply.text == GIVE_UP, reply
    assert reply.question == plan_question(shown), reply
    assert reply.plan is None, reply
    assert reply.state == IDEAL, reply
    assert w.nothing_written()


def test_ac20_after_no_an_edit_shows_a_new_proposal_without_declined_at_and_yes_writes_it() -> None:
    w, _shown, no = declined_world()
    reply = w.say("з 11-ї до 14-ї", next_reply_to(no), parse=FROM_11_TO_14)
    assert reply.text.startswith("Пропоную"), reply
    assert "11:00–14:00 — Зустріч з Ганною" in reply.text and reply.text.endswith("Записати?"), reply
    assert timed_items(reply) == [(MEETING, utc(12, 10), utc(12, 13))]
    assert reply.question == plan_question(reply), reply
    assert "declined_at" not in draft_of(w), draft_of(w)
    assert w.nothing_written()
    written = w.say("так", reply.question)
    assert written.text.startswith("Записала в календар:"), written
    assert w.events() == [(MEETING, utc(12, 10), utc(12, 13))]


def test_seam2_after_no_a_new_matter_starts_a_new_proposal_without_the_declined_rows() -> None:
    w, shown, no = declined_world()
    old_id, fingerprint = ids(shown)
    assert w.answer_plan(old_id, fingerprint, "купити хліб", parse=ADD) is None
    w.ai.says(bread())
    fresh = w.say("купити хліб", next_reply_to(no), parse=ADD, intent="new_task")
    assert fresh.plan is not None, fresh
    assert fresh.plan.plan_id != old_id, fresh
    assert titles_of(fresh) == {BREAD}, fresh
    assert w.nothing_written()


def test_seam2_what_is_passed_on_after_no_returns_none_and_writes_no_draft() -> None:
    for parse in (
        UNCLEAR,
        ADD,
        NEW_COMMAND,
        edit("end", number=None, end_local="14:00"),
        edit("end", end_local="10:00"),
    ):
        w, shown, _no = declined_world()
        plan_id, fingerprint = ids(shown)
        before = draft_of(w)
        assert w.answer_plan(plan_id, fingerprint, "щось", parse=parse) is None, parse
        assert draft_of(w) == before, parse
        assert w.nothing_written(), parse


def test_seam2_unclear_after_no_does_not_grow_the_misses() -> None:
    w, shown, _no = declined_world()
    plan_id, fingerprint = ids(shown)
    before = draft_of(w).get("misses", 0)
    for _ in range(3):
        reply = w.answer_plan(plan_id, fingerprint, "викинь оте", parse=UNCLEAR)
        assert reply is None, reply
    assert draft_of(w).get("misses", 0) == before


def test_seam2_confirm_with_another_fingerprint_after_no_shows_again_and_an_add_joins_that_proposal() -> None:
    w, shown, _no = declined_world()
    plan_id, _fingerprint = ids(shown)
    again = w.confirm(plan_id, "a-fingerprint-that-is-not-shown")
    assert again.plan is not None and again.plan.plan_id == plan_id, again
    assert "declined_at" not in draft_of(w), draft_of(w)
    assert w.nothing_written()
    w.ai.says(bread())
    added = w.say("додай задачу купити хліб", again.question, parse=ADD, intent="new_task")
    assert added.plan is not None and added.plan.plan_id == plan_id, added
    assert titles_of(added) == {MEETING, BREAD}, added
    assert w.nothing_written()


def test_seam2_no_said_twice_gives_the_same_reply_and_a_new_declined_at() -> None:
    w = exits()
    shown = w.show()
    first = w.say("ні", shown.question)
    first_at = draft_of(w)["declined_at"]
    later = NOW + timedelta(minutes=2)
    second = w.say("ні", next_reply_to(first), now=later)
    assert second == first, (first, second)
    assert second.state == first.state == IDEAL, (first, second)
    assert draft_of(w)["declined_at"] != first_at, draft_of(w)
    assert w.nothing_written()


def test_seam2_repeat_after_no_is_the_reply_to_no_and_writes_no_draft() -> None:
    w, _shown, no = declined_world()
    before = draft_of(w)
    reply = w.say("що?", next_reply_to(no))
    assert reply == no, reply
    assert reply.state == IDEAL, reply
    assert draft_of(w) == before
    assert w.ai.count("parse_edit") == 0, w.ai.calls
    assert w.nothing_written()


def test_seam2_model_failure_after_no_keeps_declined_at() -> None:
    w, shown, _no = declined_world()
    plan_id, fingerprint = ids(shown)
    before = draft_of(w)
    w.ai.fail_parse = True
    try:
        reply = w.answer_plan(plan_id, fingerprint, "викинь оте")
    except RuntimeError:
        reply = None
    else:
        assert reply is not None and "Не вдалося" in reply.text, reply
    assert draft_of(w) == before
    assert "declined_at" in draft_of(w)
    assert w.nothing_written()


def test_seam2a_remove_the_only_row_after_no_is_plan_empty() -> None:
    w, shown, _no = declined_world()
    plan_id, fingerprint = ids(shown)
    misses = draft_of(w).get("misses", 0)
    reply = w.answer_plan(plan_id, fingerprint, "прибери зустріч", parse=edit("remove"))
    assert reply is not None and reply.text == planning.PLAN_EMPTY, reply
    assert draft_of(w).get("misses", 0) == misses
    assert w.nothing_written()


def test_seam2_live_no_with_an_edit_goes_to_the_model_as_an_edit() -> None:
    w = exits()
    shown = w.show()
    reply = w.say("ні, з 11-ї до 14-ї", shown.question, parse=FROM_11_TO_14)
    assert w.ai.count("parse_edit") == 1, w.ai.calls
    assert reply.text != DECLINED, reply
    assert timed_items(reply) == [(MEETING, utc(12, 10), utc(12, 13))]
    assert w.nothing_written()


# ------------------------------------------------------------------ the prompt and the schema


def test_seam2_prompt_live_has_same_again_and_declined_has_the_declined_rule_instead() -> None:
    w = exits()
    shown = w.show()
    w.say("до 14-ї", shown.question, parse=UNCLEAR)
    live = w.ai.edit_prompts[-1]
    assert OPS_S2 + SAME_AGAIN in live, live
    assert DECLINED_RULE not in live, live

    r, _shown, no = declined_world()
    r.say("з 11-ї до 14-ї", next_reply_to(no), parse=UNCLEAR)
    refused = r.ai.edit_prompts[-1]
    assert OPS_S2 + DECLINED_RULE in refused, refused
    assert "Та сама справа, сказана знову" not in refused, refused


def test_answer_schema_has_rename_merge_split_and_their_fields() -> None:
    schema = planning.ANSWER_SCHEMA
    properties = schema["properties"]
    assert {"rename", "merge", "split"} <= set(properties["op"]["enum"]), properties["op"]
    for name, item in (("title", None), ("numbers", "integer"), ("titles", "string")):
        assert name in properties, name
        assert name in schema["required"], name
        kinds = properties[name]["type"]
        kinds = kinds if isinstance(kinds, list) else [kinds]
        assert "null" in kinds or properties[name].get("nullable") is True, (name, properties[name])
        if item is None:
            assert "string" in kinds, (name, properties[name])
        else:
            assert "array" in kinds, (name, properties[name])
            assert properties[name]["items"]["type"] == item, (name, properties[name])
    assert {"rename", "merge", "split"} <= set(planning.EDIT_KINDS), planning.EDIT_KINDS


# ------------------------------------------------------------------ Seam 5, Seam 6


def test_ac19_the_same_matter_said_again_moves_the_one_row() -> None:
    w = exits()
    shown = w.show(timed(MEETING_TRIP, f"{SUNDAY}T11:00:00"))
    reply = w.say(
        "В неділю з 11-ї до 14-ї зустріч з Ганною",
        shown.question,
        parse=edit("move", day=SUNDAY, start_local=f"{SUNDAY}T11:00:00", end_local="14:00"),
    )
    assert timed_items(reply) == [(MEETING_TRIP, utc(15, 10), utc(15, 13))], reply
    assert "неділя, 15 листопада, 11:00–14:00 — Зустріч з Ганною, Фрайбург" in reply.text, reply
    assert w.nothing_written()


def test_seam6_move_with_only_an_end_resizes_from_the_same_start_live_and_declined() -> None:
    for day in (None, THURSDAY):
        only_end = edit("move", day=day, start_local=None, end_local="14:00")
        w = exits()
        shown = w.show()
        live = w.say("з 11-ї до 14-ї", shown.question, parse=only_end)
        assert timed_items(live) == [(MEETING, utc(12, 10), utc(12, 13))], (day, live)

        r, _shown, no = declined_world()
        again = r.say("з 11-ї до 14-ї", next_reply_to(no), parse=only_end)
        assert timed_items(again) == [(MEETING, utc(12, 10), utc(12, 13))], (day, again)
        assert w.nothing_written() and r.nothing_written(), day


def test_seam6_move_with_an_end_and_another_day_without_a_start_is_a_miss() -> None:
    other_day = edit("move", day="2026-11-13", start_local=None, end_local="14:00")
    w = exits()
    shown = w.show()
    live = w.say("в п'ятницю до 14-ї", shown.question, parse=other_day)
    assert live.text == NOT_UNDERSTOOD_EDIT, live

    r, refused, _no = declined_world()
    plan_id, fingerprint = ids(refused)
    assert r.answer_plan(plan_id, fingerprint, "в п'ятницю до 14-ї", parse=other_day) is None
    assert w.nothing_written() and r.nothing_written()


# ------------------------------------------------------------------ AC-5, AC-18


def test_ac5_each_edit_shows_a_new_proposal_with_exactly_that_change() -> None:
    noon_trip = timed(TRIP, f"{THURSDAY}T12:00:00")
    cases: list[tuple[str, tuple[dict[str, Any], ...], dict[str, Any], list[tuple[str, Any, Any]]]] = [
        (
            "перенеси на суботу о десятій",
            (meeting(),),
            edit("move", day=SATURDAY, start_local=f"{SATURDAY}T10:00:00"),
            [(MEETING, utc(14, 9), utc(14, 10))],
        ),
        (
            "назви «Обід з Ганною»",
            (meeting(),),
            edit("rename", title=LUNCH),
            [(LUNCH, utc(12, 10), utc(12, 11))],
        ),
        (
            "прибери поїздку",
            (meeting(), noon_trip),
            edit("remove", number=2),
            [(MEETING, utc(12, 10), utc(12, 11))],
        ),
        (
            "це одна зустріч",
            (meeting(), noon_trip),
            edit("merge", number=None, numbers=None),
            [(f"{MEETING}, {TRIP}", utc(12, 10), utc(12, 12))],
        ),
    ]
    for said, tasks, parse, expected in cases:
        w = exits()
        shown = w.show(*tasks)
        reply = w.say(said, shown.question, parse=parse)
        assert reply.text.startswith("Пропоную") and reply.text.endswith("Записати?"), (said, reply)
        assert timed_items(reply) == expected, (said, reply)
        assert reply.question == plan_question(reply), (said, reply)
        assert w.nothing_written(), said


def test_ac18_add_bread_joins_the_proposal_and_the_meeting_keeps_its_name() -> None:
    w = exits()
    shown = w.show()
    w.ai.says(bread())
    added = w.say("додай задачу купити хліб", shown.question, parse=ADD, intent="new_task")
    assert shown.plan is not None and added.plan is not None, added
    assert added.plan.plan_id == shown.plan.plan_id, added
    assert titles_of(added) == {MEETING, BREAD}, added
    assert (MEETING, utc(12, 10), utc(12, 11)) in timed_items(added), added
    assert w.nothing_written()
