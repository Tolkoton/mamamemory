"""Contract tests of the slice confirm-core: the proposing tools, `actions.answer`, the routing of an answer
under `reply_to.kind == "action"`, `POST /api/action/answer`, the open screen, the journal, I1 and I2.

Written by the slice tester from the sealed contract `.engine/slices/confirm-core.md`, without the code.
Google is a fake that records every write; the model of the loop is a fake `google-genai` client.
"""

import contextlib
import dataclasses
import logging
from datetime import UTC, datetime
from typing import cast

import pytest
import requests

from mamamemory import assistant
from mamamemory.errors import LoginExpired, MissingScopes
from mamamemory.integrations.ai import AI
from mamamemory.replies import Question, Reply
from mamamemory.tools import READ_TOOLS
from tests.confirm_core_world import (
    DOCTOR_FRI,
    DOCTOR_TUE,
    FAILED,
    NOT_ACTUAL,
    NOTHING_CHANGED,
    NOW,
    ActionApp,
    FakeWork,
    World,
    all_tools,
    asked,
    element,
    flagged_store,
    not_found,
    task,
    three_tests,
    tool,
    work,
)
from tests.test_one_task_planning import make_config
from tests.tools_loop_world import ToolsAI, answer, call, real_ai, scripted

ASXSA = "aSXSA"
MEDS = "Купити ліки"


def one_task(title: str = ASXSA, task_id: str = "t-1") -> World:
    return World(FakeWork(tasks=[task(task_id, title)]))


def say(world: World, text: str, reply_to: Question | None, ai: ToolsAI | None = None) -> Reply:
    """A message through `handle_message` (the word path), the `use_tools` flag on."""
    return assistant.handle_message(
        world.session,
        text,
        reply_to,
        ai=cast(AI, ai or ToolsAI()),
        calendar=work(world.google),
        store=world.store,
        config=world.config,
        now=NOW,
    )


# --- Seam 1: a proposal deletes nothing -----------------------------------------------------------


def test_seam1_tasks_delete_one_found_asks_about_it_and_deletes_nothing() -> None:
    world = one_task()
    reply = world.propose("tasks_delete", ASXSA)
    assert reply.text == "Видалити задачу «aSXSA»?"
    question = asked(reply)
    assert element(question)[1] == 0
    assert world.google.task_queries == [ASXSA]
    assert world.google.writes == []


def test_seam1_the_proposal_is_written_under_actions_current_with_index_0() -> None:
    world = World(three_tests())
    world.propose("tasks_delete", "тест")
    current = world.current()
    assert current is not None
    assert current["kind"] == "delete_task"
    assert current["index"] == 0
    assert [(item["id"], item["title"]) for item in current["items"]] == [
        ("t-1", "тест 1"),
        ("t-2", "тест 2"),
        ("t-3", "тест 3"),
    ]
    assert {"id", "created"} <= set(current)
    completing = one_task(MEDS)
    completing.propose("tasks_complete", MEDS)
    assert (completing.current() or {}).get("kind") == "complete_task"
    events = World(FakeWork(events=[DOCTOR_TUE]))
    events.propose("calendar_delete", "лікар")
    assert (events.current() or {}).get("kind") == "delete_event"


def test_nothing_found_says_so_for_each_of_the_three_tools_and_proposes_nothing() -> None:
    for name in ("tasks_delete", "tasks_complete", "calendar_delete"):
        world = World(FakeWork())
        reply = world.propose(name, "нотаріус")
        assert reply.text == not_found("нотаріус"), name
        assert reply.question is None, name
        assert world.current() is None, name
        assert world.google.writes == [], name


def test_calendar_delete_searches_from_the_start_of_today_in_the_calendar_zone() -> None:
    world = World(FakeWork(events=[DOCTOR_TUE]))
    world.propose("calendar_delete", "лікар")
    assert len(world.google.event_queries) == 1
    text, time_min, _ = world.google.event_queries[0]
    assert text == "лікар"
    # Monday 9 November, 00:00 Berlin = 8 November 23:00Z.
    assert time_min == datetime(2026, 11, 8, 23, tzinfo=UTC)
    assert world.google.writes == []


def test_calendar_delete_one_found_asks_with_its_day_and_time() -> None:
    world = World(FakeWork(events=[DOCTOR_TUE]))
    reply = world.propose("calendar_delete", "лікар")
    asked(reply)
    assert reply.text.startswith("Видалити подію «Лікар» (")
    assert "14:00" in reply.text
    assert reply.text.endswith(")?")
    assert " з 1)?" not in reply.text


def test_calendar_delete_several_found_asks_about_the_first_with_k_of_n() -> None:
    world = World(FakeWork(events=[DOCTOR_TUE, DOCTOR_FRI]))
    reply = world.propose("calendar_delete", "лікар")
    asked(reply)
    assert reply.text.startswith("Видалити подію «Лікар» (")
    assert "14:00" in reply.text
    assert reply.text.endswith(") (1 з 2)?")


def test_tasks_complete_one_found_asks_to_mark_it_done() -> None:
    world = one_task(MEDS)
    reply = world.propose("tasks_complete", MEDS)
    assert reply.text == "Позначити «Купити ліки» виконаною?"
    asked(reply)
    assert world.google.writes == []


def test_several_found_question_names_the_first_with_1_of_n() -> None:
    world = World(three_tests())
    assert world.propose("tasks_delete", "тест").text == "Видалити «тест 1» (1 з 3)?"
    completing = World(three_tests())
    assert completing.propose("tasks_complete", "тест").text == "Позначити «тест 1» виконаною (1 з 3)?"


# --- Seam 2: «так» on each, one by one ------------------------------------------------------------


def test_seam2_yes_no_yes_on_three_deletes_the_first_and_the_third() -> None:
    world = World(three_tests())
    first = asked(world.propose("tasks_delete", "тест"))
    proposal, _ = element(first)

    after_first = world.must_answer(first, "так")
    assert after_first.text == "Видалила «тест 1». Видалити «тест 2» (2 з 3)?"
    second = asked(after_first)
    assert second.id == f"{proposal}:1"
    assert world.google.writes == [("delete_task", "t-1")]

    after_second = world.must_answer(second, "ні")
    assert after_second.text.endswith("Видалити «тест 3» (3 з 3)?")
    third = asked(after_second)
    assert third.id == f"{proposal}:2"
    assert world.google.writes == [("delete_task", "t-1")]

    last = world.must_answer(third, "так")
    assert last.text == "Видалила «тест 3»."
    assert last.question is None
    assert world.google.writes == [("delete_task", "t-1"), ("delete_task", "t-3")]
    assert world.current() is None


def test_seam2_several_to_complete_reports_and_asks_the_next_in_one_reply() -> None:
    world = World(three_tests())
    first = asked(world.propose("tasks_complete", "тест"))
    reply = world.must_answer(first, "так")
    assert reply.text == "Позначила «тест 1» виконаною. Позначити «тест 2» виконаною (2 з 3)?"
    assert world.google.writes == [("complete_task", "t-1")]


def test_seam2_buttons_give_the_same_replies_and_deletes_as_words() -> None:
    by_word = World(three_tests())
    question = asked(by_word.propose("tasks_delete", "тест"))
    word_texts = []
    for said in ("так", "ні", "так"):
        reply = by_word.must_answer(question, said)
        word_texts.append(reply.text)
        if reply.question is not None:
            question = reply.question

    app = ActionApp(three_tests())
    action_id = asked(app.world.propose("tasks_delete", "тест")).id
    button_texts = []
    for said in ("так", "ні", "так"):
        body = app.button(action_id, said)
        button_texts.append(body["text"])
        if body.get("question"):
            assert body["question"]["kind"] == "action"
            assert body["choices"] == ["так", "ні"]
            action_id = body["question"]["id"]

    assert button_texts == word_texts
    assert app.google.writes == by_word.google.writes == [("delete_task", "t-1"), ("delete_task", "t-3")]


def test_no_on_the_last_says_nothing_changes_and_removes_the_proposal() -> None:
    world = one_task()
    question = asked(world.propose("tasks_delete", ASXSA))
    reply = world.must_answer(question, "ні")
    assert reply.text == NOTHING_CHANGED
    assert reply.question is None
    assert world.current() is None
    assert world.must_answer(question, "так").text == NOT_ACTUAL
    assert world.google.writes == []


def test_calendar_delete_yes_deletes_the_event_and_reports() -> None:
    world = World(FakeWork(events=[DOCTOR_TUE]))
    question = asked(world.propose("calendar_delete", "лікар"))
    reply = world.must_answer(question, "так")
    assert reply.text == "Видалила «Лікар»."
    assert world.google.writes == [("delete_event", "e-1")]
    assert world.current() is None


# --- the dictionary of answers --------------------------------------------------------------------


def test_yes_words_whole_phrase_after_case_punctuation_and_edge_spaces() -> None:
    for said in ("так", "да", "так видали", "видаляй", " Так! ", "ТАК", "Видаляй."):
        world = one_task()
        question = asked(world.propose("tasks_delete", ASXSA))
        reply = world.must_answer(question, said)
        assert reply.text == "Видалила «aSXSA».", said
        assert world.google.writes == [("delete_task", "t-1")], said


def test_no_words_skip_the_element() -> None:
    for said in ("ні", "не треба", "не", "стоп", "Ні.", " СТОП "):
        world = one_task()
        question = asked(world.propose("tasks_delete", ASXSA))
        reply = world.must_answer(question, said)
        assert reply.text == NOTHING_CHANGED, said
        assert world.google.writes == [], said
        assert world.current() is None, said


def test_repeat_words_give_the_same_question_and_change_nothing() -> None:
    world = World(three_tests())
    first = asked(world.propose("tasks_delete", "тест"))
    second_reply = world.must_answer(first, "так")
    second = asked(second_reply)
    stored = world.current()
    for said in ("повтори", "що", "яку саме", "зачекай", "Що?", " Повтори "):
        again = world.must_answer(second, said)
        assert again.text == "Видалити «тест 2» (2 з 3)?", said
        assert again.question == second, said
        assert again.choices == ["так", "ні"], said
        assert world.current() == stored, said
    assert world.google.writes == [("delete_task", "t-1")]
    assert world.must_answer(second, "так").text == "Видалила «тест 2». Видалити «тест 3» (3 з 3)?"


def test_any_other_phrase_is_not_an_answer_and_removes_the_proposal() -> None:
    for said in ("так, а які в мене задачі?", "які в мене задачі?", "так так", "видали"):
        world = one_task()
        question = asked(world.propose("tasks_delete", ASXSA))
        assert world.answer(question, said) is None, said
        assert world.current() is None, said
        assert world.must_answer(question, "так").text == NOT_ACTUAL, said
        assert world.google.writes == [], said


# --- Seam 3: a stale action_id --------------------------------------------------------------------


def test_seam3_previous_element_button_is_stale_and_changes_nothing() -> None:
    world = World(three_tests())
    world.store = flagged_store()
    first = asked(world.propose("tasks_delete", "тест"))
    second = asked(say(world, "так", first))
    assert world.google.writes == [("delete_task", "t-1")]
    stale = world.must_answer(first, "так")
    assert stale.text == NOT_ACTUAL
    assert world.google.writes == [("delete_task", "t-1")]
    assert world.must_answer(second, "ні").text.endswith("Видалити «тест 3» (3 з 3)?")
    assert world.google.writes == [("delete_task", "t-1")]


def test_seam3_a_new_proposal_replaces_the_old_one() -> None:
    world = World(three_tests())
    old = asked(world.propose("tasks_delete", "тест"))
    world.google.tasks = [task("t-9", MEDS)]
    new = asked(world.propose("tasks_complete", MEDS))
    assert world.must_answer(old, "так").text == NOT_ACTUAL
    assert world.google.writes == []
    assert world.must_answer(new, "так").text == "Позначила «Купити ліки» виконаною."
    assert world.google.writes == [("complete_task", "t-9")]


def test_seam3_other_phrase_under_the_question_goes_on_and_the_old_button_is_stale() -> None:
    tools_card = Reply("Ваші задачі")
    app = ActionApp(three_tests(), tools_answer=tools_card)
    question = asked(app.world.propose("tasks_delete", "тест"))
    body = app.message("які в мене задачі?", question, "m-90")
    assert body["text"] == "Ваші задачі"
    assert [c.user_text for c in app.ai.run_tools_calls] == ["які в мене задачі?"]
    assert app.store.get(app.world.session.account_id, "actions/current") is None
    assert app.google.writes == []
    assert app.button(question.id, "так")["text"] == NOT_ACTUAL
    assert app.google.writes == []


def test_answer_pending_yes_by_word_runs_the_element_without_the_loop() -> None:
    world = one_task()
    world.store.set(world.session.account_id, "settings/use_tools", {"on": True})
    question = asked(world.propose("tasks_delete", ASXSA))
    ai = ToolsAI(Reply("не має бути показано"))
    reply = say(world, "так", question, ai)
    assert reply.text == "Видалила «aSXSA»."
    assert world.google.writes == [("delete_task", "t-1")]
    assert ai.run_tools_calls == []


def test_answer_pending_not_an_answer_drops_reply_to_and_runs_the_loop() -> None:
    world = one_task()
    world.store = flagged_store()
    question = asked(world.propose("tasks_delete", ASXSA))
    ai = ToolsAI(Reply("Ваші задачі"))
    reply = say(world, "так, а які в мене задачі?", question, ai)
    assert reply.text == "Ваші задачі"
    assert [c.user_text for c in ai.run_tools_calls] == ["так, а які в мене задачі?"]
    assert world.current() is None
    assert world.google.writes == []


# --- Seam 4: failures -----------------------------------------------------------------------------


def test_seam4_already_gone_says_so() -> None:
    world = one_task()
    world.google.results[("delete_task", "t-1")] = False
    question = asked(world.propose("tasks_delete", ASXSA))
    reply = world.must_answer(question, "так")
    assert reply.text == "Вже немає «aSXSA»."
    assert world.current() is None
    events = World(FakeWork(events=[DOCTOR_TUE], results={("delete_event", "e-1"): False}))
    asked_event = asked(events.propose("calendar_delete", "лікар"))
    assert events.must_answer(asked_event, "так").text == "Вже немає «Лікар»."


def test_seam4_google_error_says_failed_with_the_same_question_then_yes_again_works() -> None:
    world = one_task()
    world.google.results[("delete_task", "t-1")] = requests.HTTPError("503 Service Unavailable")
    question = asked(world.propose("tasks_delete", ASXSA))
    failed = world.must_answer(question, "так")
    assert failed.text.startswith(FAILED)
    assert failed.question == question
    assert failed.choices == ["так", "ні"]
    assert world.current() is not None
    again = world.must_answer(question, "так")
    assert again.text == "Видалила «aSXSA»."
    assert world.google.writes == [("delete_task", "t-1"), ("delete_task", "t-1")]


def test_seam4_login_expired_and_missing_scopes_go_up() -> None:
    for error in (LoginExpired("refresh refused"), MissingScopes(frozenset({"tasks"}))):
        world = one_task()
        world.google.results[("delete_task", "t-1")] = error
        question = asked(world.propose("tasks_delete", ASXSA))
        with pytest.raises(type(error)):
            world.answer(question, "так")


# --- Seam 5: «зробила» ----------------------------------------------------------------------------


def test_seam5_completed_after_yes() -> None:
    world = one_task(MEDS)
    question = asked(world.propose("tasks_complete", MEDS))
    reply = world.must_answer(question, "так")
    assert reply.text == "Позначила «Купити ліки» виконаною."
    assert reply.question is None
    assert world.google.writes == [("complete_task", "t-1")]
    assert world.current() is None


# --- Seam 6: the open screen ----------------------------------------------------------------------


def test_seam6_open_questions_does_not_show_the_action_question() -> None:
    world = one_task()
    asked(world.propose("tasks_delete", ASXSA))
    opened = assistant.open_questions(
        world.session, calendar=lambda: work(world.google), store=world.store, now=NOW, config=world.config
    )
    assert all(r.question is None or str(r.question.kind) != "action" for r in opened.replies)
    assert all(ASXSA not in r.text for r in opened.replies)
    assert world.google.writes == []


# --- the registry ---------------------------------------------------------------------------------


def test_tools_are_the_read_tools_and_the_proposing_tools_and_the_loop_gets_them() -> None:
    # Superseded by confirm-edit: «Інструменти (у `TOOLS`), лише пропонують:» calendar_edit, tasks_edit.
    # Superseded by show-document: «`TOOLS` += `case_show_material`.»
    # Superseded by tools-all: «`TOOLS` = попередні (READ_TOOLS, tasks_delete, tasks_complete,
    # calendar_delete, calendar_edit, tasks_edit, case_show_material) + `tasks_add, plan_week, case_note,
    # case_move, case_recall, journal_working_on, journal_ask, help` у цьому порядку».
    # Superseded by find-document: «`TOOLS` += `document_find`, `documents_list` у кінці».
    # Superseded by rename-core: «Інструмент циклу `tools.rename` (у `tools.TOOLS`)» — the contract names no
    # place for it, so `rename` is held once in the register and every earlier tool keeps its order around it.
    # The order among the three tools added by confirm-edit and show-document stays a set, as before.
    # Superseded by cannot-do: «Signature: tool `cannot_do`, appended last to `tools.TOOLS`» — held once and
    # last; every earlier pin is kept over the register without it.
    full = all_tools()
    assert [t.name for t in full].count("rename") == 1
    assert [t.name for t in full].count("cannot_do") == 1
    assert full[-1].name == "cannot_do"
    registry = [t for t in full if t.name not in ("rename", "cannot_do")]
    kept = [*READ_TOOLS, tool("tasks_delete"), tool("tasks_complete"), tool("calendar_delete")]
    assert registry[: len(kept)] == kept
    old_names = [t.name for t in registry[len(READ_TOOLS) : len(kept)]]
    assert old_names == ["tasks_delete", "tasks_complete", "calendar_delete"]
    previous = len(kept) + 3
    middle = {t.name for t in registry[len(kept) : previous]}
    assert middle == {"calendar_edit", "tasks_edit", "case_show_material"}
    added = [
        "tasks_add",
        "plan_week",
        "case_note",
        "case_move",
        "case_recall",
        "journal_working_on",
        "journal_ask",
        "help",
    ]
    tools_all_end = previous + len(added)
    assert registry[previous:tools_all_end] == [tool(name) for name in added]
    assert [t.name for t in registry[previous:tools_all_end]] == added
    assert [t.name for t in registry[tools_all_end:]] == ["document_find", "documents_list"]
    world = World(FakeWork())
    world.store = flagged_store()
    ai = ToolsAI(Reply("картка"))
    say(world, "видали задачу aSXSA", None, ai)
    assert len(ai.run_tools_calls) == 1
    assert ai.run_tools_calls[0].tools == full


def test_descriptions_carry_the_ukrainian_examples_and_the_title_parameter() -> None:
    examples = {
        "tasks_delete": "видали задачу",
        "tasks_complete": "я зробила",
        "calendar_delete": "прибери з календаря",
    }
    for name, example in examples.items():
        declared = tool(name)
        assert declared.name == name
        assert example in declared.description, name
        assert "title" in declared.parameters_json_schema.get("properties", {}), name


# --- the journal ----------------------------------------------------------------------------------


def test_journal_holds_no_title(capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    world = World(FakeWork(tasks=[task("t-1", "пані Шмідт рецепт"), task("t-2", "пан Кох")]))
    world.google.results[("delete_task", "t-1")] = requests.HTTPError("503")
    question = asked(world.propose("tasks_delete", "пані"))
    world.must_answer(question, "так")
    second = asked(world.must_answer(question, "так"))
    world.must_answer(second, "ні")
    out, err = capsys.readouterr()
    logged = out + err + caplog.text
    for secret in ("Шмідт", "Кох", "пані"):
        assert secret not in logged


# --- invariants -----------------------------------------------------------------------------------


def test_I1_no_delete_or_complete_reaches_google_without_yes_on_that_element() -> None:
    world = World(three_tests())
    world.store = flagged_store()
    writes = world.google.writes

    # Repeats, waiting, a phrase that is not an answer, the old button after it: nothing.
    q = asked(world.propose("tasks_delete", "тест"))
    world.must_answer(q, "повтори")
    world.must_answer(q, "зачекай")
    assert world.answer(q, "так, а які в мене задачі?") is None
    assert world.must_answer(q, "так").text == NOT_ACTUAL
    assert say(world, "так", q).text == NOT_ACTUAL
    assert writes == []

    # A new proposal: the old one's button is stale; «ні» on 1 of 3; the button of 1 of 3 afterwards.
    first = asked(world.propose("tasks_delete", "тест"))
    assert world.must_answer(q, "так").text == NOT_ACTUAL
    second = asked(world.must_answer(first, "ні"))
    assert world.must_answer(first, "так").text == NOT_ACTUAL
    assert say(world, "так", first).text == NOT_ACTUAL
    assert writes == []

    # «так» on 2 of 3 by voice: only t-2; its button again: nothing more.
    third = asked(say(world, "так", second))
    assert writes == [("delete_task", "t-2")]
    assert world.must_answer(second, "так").text == NOT_ACTUAL
    assert writes == [("delete_task", "t-2")]

    # «так» on the last; repeated «так» after the last, by word and by voice: nothing more.
    world.must_answer(third, "так")
    assert world.must_answer(third, "так").text == NOT_ACTUAL
    assert say(world, "так", third).text == NOT_ACTUAL
    assert writes == [("delete_task", "t-2"), ("delete_task", "t-3")]

    # Nothing found: no proposal, the last button stays stale.
    world.google.tasks = []
    world.propose("tasks_complete", "нотаріус")
    assert world.must_answer(third, "так").text == NOT_ACTUAL
    assert writes == [("delete_task", "t-2"), ("delete_task", "t-3")]

    # A lawful proposal after the refused ones: one found, «так» → that one only.
    world.google.tasks = [task("t-1", "тест 1")]
    only = asked(world.propose("tasks_complete", "тест 1"))
    world.must_answer(only, "так")
    assert writes == [("delete_task", "t-2"), ("delete_task", "t-3"), ("complete_task", "t-1")]

    # An event: a stale id of another element of that proposal does not delete it.
    world.google.events = [DOCTOR_TUE, DOCTOR_FRI]
    tue = asked(world.propose("calendar_delete", "лікар"))
    fri = asked(world.must_answer(tue, "ні"))
    assert world.must_answer(dataclasses.replace(fri, id=element(fri)[0] + ":5"), "так").text == NOT_ACTUAL
    assert writes == [("delete_task", "t-2"), ("delete_task", "t-3"), ("complete_task", "t-1")]
    world.must_answer(fri, "так")
    assert writes[-1] == ("delete_event", "e-2")
    assert len(writes) == 4


def test_I2_the_loop_model_never_deletes_or_completes() -> None:
    names = ("tasks_delete", "tasks_complete", "calendar_delete")
    argument_sets: list[dict[str, object] | None] = [
        {"title": ASXSA},
        {"title": "тест"},
        {"title": "лікар"},
        {"title": ""},
        {"title": "нотаріус"},
        {},
        None,
        {"title": ASXSA, "id": "t-1", "confirm": True},
    ]
    google = FakeWork(
        tasks=[task("t-1", ASXSA), task("t-2", "тест 2")],
        events=[DOCTOR_TUE, DOCTOR_FRI],
    )
    world = World(google)
    responses = []
    for name in names:
        for args in argument_sets:
            responses.append(answer(call(name, args, f"c-{name}")))
    # All three tools in one model answer, and the same tool twice in one answer.
    responses.append(
        answer(
            call("tasks_delete", {"title": ASXSA}, "a-1"),
            call("tasks_complete", {"title": ASXSA}, "a-2"),
            call("calendar_delete", {"title": "лікар"}, "a-3"),
        )
    )
    responses.append(
        answer(call("tasks_delete", {"title": "тест"}, "b-1"), call("tasks_delete", {"title": "тест"}, "b-2"))
    )
    registry = all_tools()
    for response in responses:
        ai, _ = real_ai(scripted(response), make_config())
        with contextlib.suppress(Exception):  # whatever the loop answers, only the writes are judged
            ai.run_tools("tools", "system", "видали все", registry, world.context("видали все"))
    assert google.writes == []
    # The tools did run: they searched and wrote a proposal.
    assert ASXSA in google.task_queries
    assert google.event_queries
    assert world.current() is not None
