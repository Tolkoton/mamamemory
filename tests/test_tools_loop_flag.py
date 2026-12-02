"""Contract tests of the slice tools-loop in `assistant.handle_message`: the `use_tools` flag (Seam 2) and I1.

Written by the slice tester from the sealed contract `.engine/slices/tools-loop.md`, without the code.
`run_tools` is a recorded fake; the route of the fake model answers `schedule`.
"""

from functools import partial
from typing import Any, cast

from mamamemory.integrations.store import InMemoryStore
from mamamemory.planning import schedule
from mamamemory.replies import Question, Reply
from mamamemory.tools import READ_TOOLS, ToolContext
from tests.several_tasks_world import MEDICINE, NOTARY, task
from tests.stuck_question_world import asked, stuck
from tests.test_one_task_planning import make_config, make_session
from tests.tools_loop_world import (
    FLAG,
    NOW,
    FailingFlagStore,
    ToolsAI,
    empty_agenda,
    message,
    outcome,
    record_run_tools,
    store_with,
    week_calendar,
    work,
)

TOOL_CARD = Reply("Картка з інструмента")
REPLY_TOS: list[Question | None] = [
    None,
    Question("priorities", "plan-x", None),
    Question("duration", "plan-x", None),
    Question("plan", "plan-x", "fp-x"),
    Question("clarify", "cl-x", None),
    Question("case", "mat-x", None),
]
NOT_ON: list[tuple[str, Any]] = [("absent", None), ("off", {"on": False}), ("read fails", "fails")]


def store_for(state: Any) -> InMemoryStore:
    return FailingFlagStore() if state == "fails" else store_with(state)


def tomorrow() -> Reply:
    return schedule.show(
        make_session(), "що в мене завтра?", calendar=work(week_calendar()), now=NOW, config=make_config()
    )


def test_seam2_without_the_flag_or_when_its_read_fails_the_reply_is_as_now() -> None:
    for label, state in (("absent", None), ("read fails", "fails")):
        ai = ToolsAI(TOOL_CARD)
        reply = message("що в мене завтра?", ai=ai, store=store_for(state))
        assert ai.run_tools_calls == [], label
        assert (reply.text, reply.card) == (tomorrow().text, tomorrow().card), label


def test_seam2_with_the_flag_and_a_reply_to_the_path_is_as_now_without_the_loop() -> None:
    for reply_to in REPLY_TOS[1:]:
        flagged = ToolsAI(TOOL_CARD)
        got = outcome(
            partial(
                message, "що в мене завтра?", ai=flagged, store=store_with({"on": True}), reply_to=reply_to
            )
        )
        plain = ToolsAI(TOOL_CARD)
        was = outcome(
            partial(message, "що в мене завтра?", ai=plain, store=store_with(None), reply_to=reply_to)
        )
        assert flagged.run_tools_calls == [], reply_to
        assert got == was, reply_to


def test_seam2_with_the_flag_and_no_reply_to_the_tool_reply_is_the_answer() -> None:
    ai = ToolsAI(TOOL_CARD)
    calendar = week_calendar()
    store = store_with({"on": True})
    reply = message("що в мене на цей тиждень?", ai=ai, store=store, calendar=calendar)
    assert reply == TOOL_CARD
    assert len(ai.run_tools_calls) == 1
    sent = ai.run_tools_calls[0]
    assert sent.task_type == "tools"
    assert sent.user_text == "що в мене на цей тиждень?"
    # superseded by confirm-core: «`handle_message` під прапорцем кличе цикл з `TOOLS`.»
    # superseded by confirm-edit: «Інструменти (у `TOOLS`), лише пропонують:» — `calendar_edit`, `tasks_edit`
    # are added after confirm-core's list; the contract names no order between the two.
    # superseded by show-document: «`TOOLS` += `case_show_material`.» — added after confirm-core's list too;
    # no order is named between it and confirm-edit's two.
    # superseded by tools-all: «`TOOLS` = попередні (READ_TOOLS, tasks_delete, tasks_complete,
    # calendar_delete, calendar_edit, tasks_edit, case_show_material) + `tasks_add, plan_week, case_note,
    # case_move, case_recall, journal_working_on, journal_ask, help` у цьому порядку.»
    # superseded by find-document: «`TOOLS` += `document_find`, `documents_list` у кінці.»
    # superseded by rename-core: «Інструмент циклу `tools.rename` (у `tools.TOOLS`)» — one more tool; the
    # contract names no place for it, so it is checked present once and the rest keep their order.
    # superseded by cannot-do: «Signature: tool `cannot_do`, appended last to `tools.TOOLS`» — held once and
    # last; every earlier pin is kept over the register without it.
    all_names = [t.name for t in sent.tools]
    assert all_names.count("rename") == 1, all_names
    assert all_names.count("cannot_do") == 1, all_names
    assert all_names[-1] == "cannot_do", all_names
    names = [n for n in all_names if n not in ("rename", "cannot_do")]
    assert names[:5] == [t.name for t in READ_TOOLS] + ["tasks_delete", "tasks_complete", "calendar_delete"]
    assert sorted(names[5:8]) == ["calendar_edit", "case_show_material", "tasks_edit"], names
    assert names[8:] == [
        "tasks_add",
        "plan_week",
        "case_note",
        "case_move",
        "case_recall",
        "journal_working_on",
        "journal_ask",
        "help",
        "document_find",
        "documents_list",
    ], names
    assert isinstance(sent.context, ToolContext)
    ctx = sent.context
    assert ctx.text == "що в мене на цей тиждень?" and ctx.now == NOW
    assert ctx.session.account_id == make_session().account_id
    assert ctx.store is store and ctx.calendar is work(calendar) and cast(object, ctx.ai) is ai
    assert ctx.pending_action is None
    assert sent.system.strip(), "system is empty"
    assert "route" not in ai.prompts, ai.prompts


def test_seam2_with_the_flag_and_no_tool_called_the_route_answers_as_now() -> None:
    ai = ToolsAI(None)
    reply = message("що в мене завтра?", ai=ai, store=store_with({"on": True}))
    assert len(ai.run_tools_calls) == 1
    assert (reply.text, reply.card) == (tomorrow().text, tomorrow().card)
    assert ai.prompts.get("route"), ai.prompts


def test_I1_without_the_use_tools_flag_the_tools_model_is_never_called() -> None:
    phrases = ["що в мене завтра?", "які в мене задачі?", "додай задачу купити хліб", "так", ""]
    for text in phrases:
        for reply_to in REPLY_TOS:
            seen: list[tuple[Any, ...]] = []
            for label, state in NOT_ON:
                ai = ToolsAI(TOOL_CARD)
                seen.append(outcome(partial(message, text, ai=ai, store=store_for(state), reply_to=reply_to)))
                assert ai.run_tools_calls == [], (text, reply_to, label)
            assert all(o == seen[0] for o in seen), (text, reply_to, seen)


def test_seam2_dismissed_short_answer_under_the_flag_is_dismissal_and_routing_as_now() -> None:
    seen: list[tuple[Any, ...]] = []
    for flag in (None, {"on": True}):
        w = stuck()
        question = asked(w.plan_week(task(NOTARY), task(MEDICINE)), "priorities")
        calls = record_run_tools(w.ai)
        empty_agenda(w.calendar)
        if flag is not None:
            w.store.set(w.session.account_id, FLAG, flag)
        w.ai.choose()
        reply = w.say("що в мене завтра?", question, intent="schedule")
        assert calls == [], flag
        seen.append((reply.text, reply.card, reply.question, w.draft() is None))
    assert seen[0] == seen[1], seen
