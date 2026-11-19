"""Contract tests of the slice recent-turns in `assistant.handle_message` (Seam 2): the exchanges in the
system of the tools loop, the text S14 when the loop is silent on an unclear «його», and I4.

Written by the slice tester from the sealed contract `.engine/slices/recent-turns.md`, without the code.
`run_tools` is a recorded fake; the route of the fake model answers `schedule`. «The system as before the
slice» is the system `handle_message` gives the loop when called without `conversation`.
"""

from datetime import UTC, datetime
from functools import partial
from typing import Any

from mamamemory.integrations.store import InMemoryStore
from mamamemory.replies import Reply
from tests.confirm_core_world import FakeWork, task
from tests.recent_turns_world import (
    ACTION_PATH,
    HEADER,
    RECENT,
    SOAP,
    WHICH,
    LoopAI,
    RecentStore,
    flagged,
    remember,
    say,
)
from tests.test_one_task_planning import make_session
from tests.tools_loop_world import outcome

ACCOUNT = make_session().account_id
YESTERDAY_EVENING = datetime(2026, 11, 8, 18, 15, tzinfo=UTC)  # 19:15 Berlin, Sunday 8 November
THIS_MORNING = datetime(2026, 11, 9, 9, 0, tzinfo=UTC)  # 10:00 Berlin, Monday 9 November
LIST = "Ваші задачі: Купити мило; aSXSA"
TOOL_REPLY = Reply("Видалити задачу «Купити мило»?")


def two_tasks() -> FakeWork:
    return FakeWork(tasks=[task("t-1", SOAP), task("t-2", "aSXSA")])


def plain_system(text: str = "видали його") -> str:
    """The system of the loop as before the slice: no `conversation`, nothing saved."""
    ai = LoopAI(default=Reply("Ваші задачі"))
    say(text, ai=ai, store=flagged(), google=two_tasks())
    assert len(ai.calls) == 1
    return ai.calls[0].system


def with_two_exchanges(store: InMemoryStore) -> InMemoryStore:
    remember(store, "c-1", "Покажи задачі", LIST, YESTERDAY_EVENING)
    remember(store, "c-1", "а чому не витерся Finanzamt?", "Не зрозуміла.", THIS_MORNING)
    return store


def lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.strip()]


# --- the system of the loop -----------------------------------------------------------------------


def test_seam2_the_loop_system_has_both_exchanges_dated_in_the_calendar_zone_oldest_first() -> None:
    plain = plain_system()
    ai = LoopAI(default=Reply("Ваші задачі"))
    say("видали його", ai=ai, store=with_two_exchanges(flagged()), google=two_tasks(), conversation="c-1")
    system = ai.calls[0].system
    assert system.startswith(plain + "\n\n"), system
    assert lines(system[len(plain) + 2 :]) == [
        HEADER,
        "[2026-11-08 19:15] Людина: «Покажи задачі»",
        f"[2026-11-08 19:15] Ти: «{LIST}»",
        "[2026-11-09 10:00] Людина: «а чому не витерся Finanzamt?»",
        "[2026-11-09 10:00] Ти: «Не зрозуміла.»",
    ]


def test_seam2_without_exchanges_the_loop_system_is_the_one_before_the_slice() -> None:
    plain = plain_system()
    for conversation in ("c-1", None):
        ai = LoopAI(default=Reply("Ваші задачі"))
        say("видали його", ai=ai, store=flagged(), google=two_tasks(), conversation=conversation)
        assert ai.calls[0].system == plain, conversation


def test_seam2_another_conversation_or_none_gives_the_system_without_exchanges() -> None:
    plain = plain_system()
    for conversation in ("c-2", None):
        ai = LoopAI(default=Reply("Ваші задачі"))
        store = with_two_exchanges(flagged())
        say("видали його", ai=ai, store=store, google=two_tasks(), conversation=conversation)
        assert ai.calls[0].system == plain, conversation


def test_seam2_a_failing_read_or_a_document_not_of_the_form_gives_no_exchanges_and_the_same_reply() -> None:
    plain_ai = LoopAI(default=Reply("Ваші задачі"))
    plain_reply = say(
        "що в мене завтра?", ai=plain_ai, store=flagged(), google=two_tasks(), conversation="c-1"
    )
    plain = plain_ai.calls[0].system

    failing = RecentStore()
    with_two_exchanges(flagged(failing))
    failing.fail_get = RuntimeError("store down")
    failing.fail_transact = RuntimeError("store down")
    broken = flagged()
    broken.set(ACCOUNT, RECENT, {"conversation": "c-1", "items": "не список"})
    for label, store in (("read fails", failing), ("not of the form", broken)):
        ai = LoopAI(default=Reply("Ваші задачі"))
        reply = say("що в мене завтра?", ai=ai, store=store, google=two_tasks(), conversation="c-1")
        assert len(ai.calls) == 1, label
        assert ai.calls[0].system == plain, label
        assert reply == plain_reply, label


# --- S14 ------------------------------------------------------------------------------------------


def test_seam2_s14_a_silent_loop_on_an_unclear_pointer_is_which_text_without_route_question_or_action() -> (
    None
):
    for text in ("видали його", "Витри це завдання", "я зробила це", "перенеси його на четвер"):
        for conversation in (None, "c-1"):
            google = two_tasks()
            store = flagged()
            if conversation is not None:
                remember(store, conversation, "Покажи задачі", LIST, THIS_MORNING)
            ai = LoopAI(default=None)
            reply = say(text, ai=ai, store=store, google=google, conversation=conversation)
            assert reply == Reply(WHICH), (text, conversation)
            assert len(ai.calls) == 1, (text, conversation)
            assert "route" not in ai.prompts, (text, conversation)
            assert store.get(ACCOUNT, ACTION_PATH) is None, (text, conversation)
            assert google.writes == [], (text, conversation)


def test_seam2_other_phrases_with_a_silent_loop_go_to_the_route_as_before() -> None:
    for text in ("ну не знаю", "видали задачу купити ліки", "що це?"):
        silent = LoopAI(default=None)
        got = outcome(partial(say, text, ai=silent, store=flagged(), google=two_tasks()))
        assert len(silent.calls) == 1, text
        assert silent.prompts.get("route"), text
        was = outcome(partial(say, text, ai=LoopAI(default=None), store=InMemoryStore(), google=two_tasks()))
        assert got == was, text
        assert got[:2] != ("reply", WHICH), text


def test_seam2_a_loop_reply_on_an_unclear_pointer_is_that_reply() -> None:
    for text in ("видали його", "Витри це завдання"):
        ai = LoopAI(default=TOOL_REPLY)
        reply = say(text, ai=ai, store=flagged(), google=two_tasks())
        assert reply == TOOL_REPLY, text
        assert "route" not in ai.prompts, text


def test_seam2_without_the_flag_an_unclear_pointer_goes_to_the_route() -> None:
    for text in ("видали його", "Витри це завдання"):
        ai = LoopAI(default=None)
        reply = say(text, ai=ai, store=InMemoryStore(), google=two_tasks())
        assert ai.calls == [], text
        assert ai.prompts.get("route"), text
        assert reply.text != WHICH, text


# --- I4 -------------------------------------------------------------------------------------------

NO_POINTER = [
    "видали задачу купити ліки",
    "витри Finanzamt",
    "перенеси лікаря на четвер",
    "ну не знаю",
    "",
    "видали задачу про цемент",
    "видали цього",
    "відміть їхню задачу",
    "скасуй туристичну поїздку",
]
WITH_POINTER = ["видали його", "Витри це завдання", "перенеси його на четвер", "що це?", "зітри їх"]


def test_I4_a_phrase_without_a_pointer_or_one_the_loop_answered_never_gets_which_text() -> None:
    cases: list[tuple[str, Any]] = [(text, None) for text in NO_POINTER]
    cases += [(text, TOOL_REPLY) for text in NO_POINTER + WITH_POINTER]
    for text, loop_answer in cases:
        for conversation in (None, "c-1"):
            store = flagged()
            if conversation is not None:
                remember(store, conversation, "Покажи задачі", LIST, YESTERDAY_EVENING)
                remember(store, conversation, "видали його", WHICH, THIS_MORNING)
            ai = LoopAI(default=loop_answer)
            got = outcome(
                partial(say, text, ai=ai, store=store, google=two_tasks(), conversation=conversation)
            )
            assert got[:2] != ("reply", WHICH), (text, loop_answer, conversation)
            if text:
                assert got[0] == "reply" and len(ai.calls) == 1, (text, loop_answer, conversation, got)
