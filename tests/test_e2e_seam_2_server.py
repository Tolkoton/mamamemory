"""Contract tests of the slice e2e-seam-2 on the server (Seam 3): the kind of state the server knows
better than the page — `no-match`, `empty`, `error` — rides on the reply that carries its words, on every
path that gives those words; the same words inside a question or a report carry none; the JSON of a reply
has `state` only when there is one; `state` stays outside the equality of `Reply`.

Written by the slice tester from the sealed contract `.engine/slices/e2e-seam-2.md` («Seam (contract)»,
«Hardest seams», «Exit criterion») and the public signatures, without the code. The worlds are those of the
slices that built each path (confirm-core, confirm-edit, task-names, tasks-list, agenda-card,
read-failure-words, recent-turns, the f6-tools close); every expected text and state is written by hand.
"""

from datetime import date
from typing import Any

import requests

from mamamemory.integrations.google_work import TaskItem
from mamamemory.replies import Question, Reply, ReplyState
from tests.agenda_card_world import CardCalendar, dated
from tests.agenda_card_world import show as show_agenda
from tests.confirm_core_world import DOCTOR_TUE as DOCTOR_EVENT
from tests.confirm_core_world import ActionApp, FakeWork, World, asked, not_found, task, tool
from tests.confirm_edit_world import EditWork, EditWorld, confirm
from tests.confirm_edit_world import task as dated_task
from tests.f6_close_world import CloseApp, LiveGoogle, event
from tests.f6_close_world import task as google_task
from tests.read_failure_words_world import CALENDAR_FAILED_TEXT, GENERAL_FAILED_TEXT, PERIOD_PHRASES, google
from tests.read_failure_words_world import outcome as show_outcome
from tests.recent_turns_world import WHICH, LoopAI, flagged, say
from tests.task_names_world import POTATO, Names, all_four
from tests.tasks_list_world import ListCalendar, RouteAI, listed, message
from tests.test_confirm_edit import THU_TEN, THURSDAY, one_doctor

FAILED = "Не вдалося змінити, спробуйте ще раз."
NO_OPEN_TASKS_TEXT = "Відкритих задач немає."
TASKS_FAILED_TEXT = "Не вдалося прочитати задачі, спробуйте ще раз."
TASKS_PHRASE = "які в мене задачі?"
WEEK_PHRASE = "що в мене на цей тиждень?"
ELEPHANT = "Купити слона"
NOTHING_ON = {
    "які плани на сьогодні?": "На сьогодні в календарі нічого немає.",
    "що в мене завтра?": "На завтра в календарі нічого немає.",
    "що в мене на тиждень?": "На цей тиждень в календарі нічого немає.",
    "які плани на наступний тиждень?": "На наступний тиждень в календарі нічого немає.",
}
"""One phrase of each period and the words of `schedule.show` with nothing in it, by hand (agenda-card)."""
# Tuesday 11 November 2036, 14:00-15:00 Berlin: inside the week of the f6 close `NOW` (Monday 10 November).
DOCTOR_2036 = event("e-1", "Лікар", "2036-11-11T14:00:00+01:00", "2036-11-11T15:00:00+01:00")
SERVER_STATES: tuple[ReplyState, ...] = ("no-match", "empty", "error")


def lines(reply: Reply) -> list[str]:
    return [line.strip() for line in reply.text.splitlines() if line.strip()]


def two_tasks() -> FakeWork:
    return FakeWork(tasks=[task("t-1", "Купити мило"), task("t-2", "aSXSA")])


def button_json(world: EditWorld, question: Question, answer: str) -> dict[str, Any]:
    resp = world.client.post("/api/action/answer", json={"action_id": question.id, "answer": answer})
    assert resp.status_code == 200, resp.text
    body: dict[str, Any] = resp.json()
    return body


# --- no-match ---------------------------------------------------------------------------------------------


def test_seam3_not_found_of_every_proposing_tool_is_no_match() -> None:
    cases: list[tuple[str, dict[str, Any]]] = [
        ("tasks_delete", {"title": ELEPHANT}),
        ("tasks_complete", {"title": ELEPHANT}),
        ("calendar_delete", {"title": "Зустріч з бегемотом"}),
        ("calendar_edit", {"title": "Зустріч з бегемотом", "new_start_local": THU_TEN, "new_day": None}),
        ("tasks_edit", {"title": ELEPHANT, "new_day": THURSDAY}),
    ]
    for name, args in cases:
        world = World(FakeWork())
        result = tool(name).run(world.context(), args)
        assert result.reply is not None, name
        assert result.reply.text == not_found(str(args["title"])), (name, result.reply.text)
        assert result.reply.question is None, (name, result.reply)
        assert result.reply.state == "no-match", (name, result.reply.state)

    # Through the whole app: the tools loop calls `tasks_delete`, and the page gets the state in the JSON.
    app = CloseApp(LiveGoogle([google_task("t-1", "Купити ліки")], []))
    app.model.plan("tasks_delete", {"title": ELEPHANT})
    body = app.message(f"Видали задачу {ELEPHANT}", "m-1")
    assert body["text"] == not_found(ELEPHANT), body
    assert body.get("state") == "no-match", body


def test_seam3_which_text_is_no_match() -> None:
    for text in ("видали його", "Витри це завдання"):
        reply = say(text, ai=LoopAI(default=None), store=flagged(), google=two_tasks())
        assert reply.text == WHICH, (text, reply)
        assert reply.state == "no-match", (text, reply.state)

    app = CloseApp(LiveGoogle([google_task("t-1", "Купити мило"), google_task("t-2", "aSXSA")], []))
    body = app.message("видали його", "m-1")
    assert body["text"] == WHICH, body
    assert body.get("state") == "no-match", body


def test_seam3_not_found_words_in_the_first_question_or_in_the_last_report_carry_no_state() -> None:
    # The bare not-found reply is no-match …
    bare = Names(all_four()).ask("tasks_delete", ELEPHANT)
    assert bare.text == not_found(ELEPHANT), bare.text
    assert bare.state == "no-match", bare.state

    # … the first question that opens with the missing name, and the last reply that ends with it, are not.
    yes = Names(all_four())
    first = yes.ask("tasks_delete", POTATO, ELEPHANT)
    assert first.text == f"Не знайшла «{ELEPHANT}». Видалити задачу «{POTATO}»?", first.text
    assert first.state is None, first.state
    done = yes.say(asked(first), "так")
    assert done.text == f"Видалила «{POTATO}». Не знайшла «{ELEPHANT}».", done.text
    assert done.state is None, done.state

    no = Names(all_four())
    kept = no.say(asked(no.ask("tasks_delete", POTATO, ELEPHANT)), "ні")
    assert kept.text == f"Добре, нічого не змінюю. Не знайшла «{ELEPHANT}».", kept.text
    assert kept.state is None, kept.state


# --- empty ------------------------------------------------------------------------------------------------


def test_seam3_no_open_tasks_is_empty() -> None:
    reply = listed(ListCalendar())
    assert lines(reply) == [NO_OPEN_TASKS_TEXT], reply.text
    assert reply.state == "empty", reply.state

    routed = message("Які в мене задачі?", ListCalendar(), RouteAI("tasks"))
    assert lines(routed) == [NO_OPEN_TASKS_TEXT], routed.text
    assert routed.state == "empty", routed.state

    # A list that holds only a task already done has no open task either.
    done_only = [google_task("t-3", "Старий звіт", status="completed")]
    loop = CloseApp(LiveGoogle(done_only, []))
    loop.model.plan("tasks_list", {})
    body = loop.message(TASKS_PHRASE, "m-1")
    assert body["text"] == NO_OPEN_TASKS_TEXT, body
    assert body.get("state") == "empty", body

    router = CloseApp(LiveGoogle([], []), flags=())
    router.model.answers["route"] = {"intent": "tasks"}
    body = router.message(TASKS_PHRASE, "m-1")
    assert body["text"] == NO_OPEN_TASKS_TEXT, body
    assert body.get("state") == "empty", body


def test_seam3_schedule_with_no_events_and_no_tasks_is_empty_and_a_card_with_tasks_is_not() -> None:
    outside = (TaskItem("t4", "без дати"), dated("t5", "стара", date(2026, 11, 1)))
    for text, answer in NOTHING_ON.items():
        for calendar_tasks in ((), outside):
            for use_tasks in (True, False):
                reply = show_agenda(text, CardCalendar(tasks=calendar_tasks), use_tasks=use_tasks)
                assert reply.card is None, (text, use_tasks, reply.card)
                assert lines(reply) == [answer], (text, use_tasks, reply.text)
                assert reply.state == "empty", (text, calendar_tasks, use_tasks, reply.state)

    # Through the whole app, by the router and by the tools loop alike.
    for flags in ((), None):
        app = CloseApp(LiveGoogle([], [])) if flags is None else CloseApp(LiveGoogle([], []), flags=flags)
        app.model.answers["route"] = {"intent": "schedule"}
        if flags is None:
            app.model.plan("calendar_list", {"period": "week"})
        body = app.message(WEEK_PHRASE, "m-1")
        assert body["text"] == "На цей тиждень в календарі нічого немає.", (flags, body)
        assert body.get("state") == "empty", (flags, body)

    # No events, but tasks of the day: the card «В календарі нічого немає.» with the tasks — no state.
    today_task = dated("t1", "оплатити світло", date(2026, 11, 9))
    with_tasks = show_agenda("які плани на сьогодні?", CardCalendar(tasks=(today_task,)))
    assert with_tasks.card is not None, with_tasks
    assert with_tasks.state is None, with_tasks.state


# --- error ------------------------------------------------------------------------------------------------


def test_seam3_tasks_that_cannot_be_read_are_error() -> None:
    reply = listed(ListCalendar(TaskItem("t1", "оплатити світло"), error=RuntimeError("tasks down")))
    assert lines(reply) == [TASKS_FAILED_TEXT], reply.text
    assert reply.state == "error", reply.state

    routed = message(
        "Які в мене задачі?",
        ListCalendar(TaskItem("t1", "оплатити світло"), error=RuntimeError("down")),
        RouteAI("tasks"),
    )
    assert lines(routed) == [TASKS_FAILED_TEXT], routed.text
    assert routed.state == "error", routed.state

    for flags in ((), None):
        app = CloseApp(google("tasks")) if flags is None else CloseApp(google("tasks"), flags=flags)
        if flags is None:
            app.model.plan("tasks_list", {})
        else:
            app.model.answers["route"] = {"intent": "tasks"}
        body = app.message(TASKS_PHRASE, "m-1")
        assert body["text"] == TASKS_FAILED_TEXT, (flags, body)
        assert body.get("state") == "error", (flags, body)


def test_seam3_a_calendar_that_cannot_be_read_is_error() -> None:
    for down in (("timezone",), ("events",)):
        for text in PERIOD_PHRASES:
            for use_tasks in (False, True):
                found = show_outcome(text, google(*down).work(), use_tasks=use_tasks)
                assert isinstance(found, Reply), (down, text, found)
                assert found.text == CALENDAR_FAILED_TEXT, (down, text, found)
                assert found.state == "error", (down, text, use_tasks, found.state)

    without_flag = CloseApp(google("events"), flags=())
    without_flag.model.answers["route"] = {"intent": "schedule"}
    body = without_flag.message(WEEK_PHRASE, "m-1")
    assert body["text"] == CALENDAR_FAILED_TEXT, body
    assert body.get("state") == "error", body

    with_flag = CloseApp(google("events"))
    with_flag.model.answers["route"] = {"intent": "schedule"}
    with_flag.model.plan("calendar_list", {"period": "week"})
    body = with_flag.message(WEEK_PHRASE, "m-1")
    assert body["text"] == CALENDAR_FAILED_TEXT, body
    assert body.get("state") == "error", body


def test_seam3_a_failure_of_the_answer_is_error() -> None:
    def broken(prompt: str) -> dict[str, Any]:
        raise RuntimeError("the model does not answer")

    app = CloseApp(google(), flags=())
    app.model.answers["route"] = broken
    body = app.message(WEEK_PHRASE, "m-1")
    assert body["text"] == GENERAL_FAILED_TEXT, body
    assert body.get("question") is None, body
    assert body.get("state") == "error", body


def test_seam3_failed_before_the_same_delete_or_complete_question_is_error() -> None:
    for name, method in (("tasks_delete", "delete_task"), ("tasks_complete", "complete_task")):
        names = Names(all_four())
        names.google.results[(method, "t-potato")] = requests.HTTPError("503 Service Unavailable")
        first = names.ask(name, POTATO)
        failed = names.say(asked(first), "так")
        assert failed.text.startswith(FAILED + " "), (name, failed.text)
        assert failed.question == first.question, (name, failed)
        assert failed.state == "error", (name, failed.state)

    event_world = World(FakeWork(events=[DOCTOR_EVENT]))
    event_world.google.results[("delete_event", "e-1")] = requests.HTTPError("503 Service Unavailable")
    first = event_world.propose("calendar_delete", "Лікар")
    failed = event_world.must_answer(asked(first), "так")
    assert failed.text.startswith(FAILED + " "), failed.text
    assert failed.question == first.question, failed
    assert failed.state == "error", failed.state

    # By the button, as the page presses it: the JSON carries the state and the question lives.
    app = ActionApp(FakeWork(tasks=[task("t-1", "Купити ліки")]))
    proposed = app.world.propose("tasks_delete", "Купити ліки")
    app.google.results[("delete_task", "t-1")] = requests.HTTPError("503 Service Unavailable")
    body = app.button(asked(proposed).id, "так")
    assert body["text"].startswith(FAILED + " "), body
    assert body["question"]["id"] == asked(proposed).id, body
    assert body.get("state") == "error", body


def test_seam3_failed_before_the_same_edit_question_is_error() -> None:
    world = one_doctor()
    world.google.results[("move_event", "e-1")] = requests.HTTPError("503 Service Unavailable")
    question = confirm(world.edit_event("лікар", THU_TEN))
    failed = world.say(question, "так")
    assert failed.text.startswith(FAILED), failed.text
    assert failed.question == question, failed
    assert failed.state == "error", failed.state

    tasks = EditWorld(EditWork(tasks=[dated_task("t-1", "Купити ліки")]))
    tasks.google.results[("patch_task", "t-1")] = requests.HTTPError("503 Service Unavailable")
    asked_task = confirm(tasks.edit_task("Купити ліки", THURSDAY))
    failed = tasks.say(asked_task, "так")
    assert failed.text.startswith(FAILED), failed.text
    assert failed.question == asked_task, failed
    assert failed.state == "error", failed.state

    pressed = one_doctor()
    pressed.google.results[("move_event", "e-1")] = requests.HTTPError("503 Service Unavailable")
    question = confirm(pressed.edit_event("лікар", THU_TEN))
    body = button_json(pressed, question, "так")
    assert body["text"].startswith(FAILED), body
    assert body["question"]["id"] == question.id, body
    assert body.get("state") == "error", body


# --- the JSON and the equality ----------------------------------------------------------------------------


def test_seam3_reply_json_carries_state_only_when_there_is_one() -> None:
    failed = CloseApp(google("events"), flags=())
    failed.model.answers["route"] = {"intent": "schedule"}
    body = failed.message(WEEK_PHRASE, "m-1")
    assert body.get("state") == "error", body

    card = CloseApp(LiveGoogle([], [DOCTOR_2036]), flags=())
    card.model.answers["route"] = {"intent": "schedule"}
    body = card.message(WEEK_PHRASE, "m-1")
    assert body.get("card") is not None, body
    assert "state" not in body, body

    question = CloseApp(LiveGoogle([google_task("t-1", "Купити ліки")], []))
    question.model.plan("tasks_delete", {"title": "Купити ліки"})
    body = question.message("Видали задачу Купити ліки", "m-1")
    assert body.get("question") is not None, body
    assert "state" not in body, body


def test_reply_state_stays_outside_the_equality_of_reply() -> None:
    for state in SERVER_STATES:
        assert Reply("Готово.", state=state) == Reply("Готово."), state
        assert Reply("Готово.", state=state).state == state
    assert Reply("Готово.", state="no-match") == Reply("Готово.", state="error")
    assert Reply("Готово.", state="empty") != Reply("Інше.", state="empty")
