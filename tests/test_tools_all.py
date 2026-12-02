"""Contract tests of the slice tools-all: the eight new tools of the loop (Seam 1, 2, 2a, 3), I1 and I2.

Written by the slice tester from the sealed contract `.engine/slices/tools-all.md`, without the code.
The reference of every tool is the route of the same intent on the same phrase and the same state:
`handle_message` without the `use_tools` flag. Generated ids are compared up to their renaming.
"""

from collections.abc import Callable
from typing import Any

import pytest

from mamamemory import cases, tools
from mamamemory.cases import worklog
from mamamemory.replies import Question, Reply
from mamamemory.tools import TOOLS, ToolResult
from tests.tools_all_world import (
    MSG,
    NEW_TOOLS,
    NOW,
    PHRASE,
    STATES,
    by_route,
    by_tool,
    counted_ids,
    outcome,
    renamed,
    scene,
)

PREVIOUS = [
    "calendar_list",
    "tasks_list",
    "tasks_delete",
    "tasks_complete",
    "calendar_delete",
    "calendar_edit",
    "tasks_edit",
    "case_show_material",
]
FIND_DOCUMENT = ["document_find", "documents_list"]
RENAME = "rename"  # rename-core: «Інструмент циклу `tools.rename` (у `tools.TOOLS`)»
# Superseded by cannot-do: «Signature: tool `cannot_do`, appended last to `tools.TOOLS`» — held once and last;
# every earlier pin is kept over the register without it.
CANNOT_DO = "cannot_do"
NO_PARAMETERS = {"type": "object", "properties": {}}
MEMORY = "memory/current"


def same_as_route(tool: str, state: str, text: str, message_id: str | None = MSG) -> None:
    """`tool.run` gives `ToolResult(reply, reply.text)` where the reply and the documents are the route's."""
    route_reply, route_documents = by_route(tool, state, text, message_id)
    assert isinstance(route_reply, Reply), (tool, state, route_reply)
    result, documents = by_tool(tool, state, text, message_id)
    assert isinstance(result, ToolResult), (tool, state, message_id, result)
    assert result.reply is not None and result.summary == result.reply.text, (tool, state, result)
    assert renamed([result.reply, documents]) == renamed([route_reply, route_documents]), (
        tool,
        state,
        message_id,
    )


# --- Seam 1: the same reply and the same records as the route ---------------------------------------


def test_seam1_tasks_add_is_the_new_task_route() -> None:
    same_as_route("tasks_add", "empty", PHRASE["tasks_add"])


def test_seam1_plan_week_is_the_plan_week_route() -> None:
    same_as_route("plan_week", "empty", PHRASE["plan_week"])


def test_seam1_case_note_is_the_note_route_and_writes_the_same_note() -> None:
    same_as_route("case_note", "cases", PHRASE["case_note"])


def test_seam1_case_move_is_the_move_route_and_moves_the_same_material() -> None:
    same_as_route("case_move", "cases", PHRASE["case_move"])


def test_seam1_case_recall_is_the_recall_route_and_remembers_the_same_case() -> None:
    same_as_route("case_recall", "cases", PHRASE["case_recall"])


def test_seam1_journal_working_on_is_the_working_on_route_and_writes_the_same_entry() -> None:
    same_as_route("journal_working_on", "journal", PHRASE["journal_working_on"])


def test_seam1_journal_ask_is_the_work_question_route() -> None:
    same_as_route("journal_ask", "journal", PHRASE["journal_ask"])


def test_seam1_help_is_the_help_route() -> None:
    same_as_route("help", "empty", PHRASE["help"])


# --- Seam 2: through the loop ---------------------------------------------------------------------


def test_seam2_through_the_loop_each_new_tool_reply_is_the_answer_without_the_route() -> None:
    for tool in NEW_TOOLS:
        route_reply, route_documents = by_route(tool, "all", PHRASE[tool])
        with counted_ids():
            made = scene("all", tool)
            made.flag_on()
            made.ai.loop_call = tool
            reply = made.send(PHRASE[tool])
        assert len(made.ai.loop_runs) == 1, tool
        assert "route" not in made.ai.calls, (tool, made.ai.calls)
        documents = {
            path: data
            for path, data in made.documents().items()
            if "settings/use_tools" not in path and MEMORY not in path
        }
        assert renamed([reply, documents]) == renamed([route_reply, route_documents]), tool


def test_seam2_the_message_id_reaches_the_note_and_the_journal_entry() -> None:
    for tool, collection in (("case_note", cases.MATERIALS), ("journal_working_on", "work")):
        made = scene("cases", tool)
        made.flag_on()
        made.ai.loop_call = tool
        made.send(PHRASE[tool], "msg-42")
        assert "route" not in made.ai.calls, tool
        keys = [key for key, _ in made.store.list(made.session.account_id, collection)]
        assert "msg-42" in keys, (tool, keys)


Spy = Callable[..., Reply]


def spy_on(monkeypatch: pytest.MonkeyPatch, name: str, seen: list[Any]) -> None:
    """`cases.<name>` records the `clock` it is given, then does what it did."""
    original: Spy = getattr(cases, name)

    def spy(*args: Any, **kwargs: Any) -> Reply:
        seen.append(kwargs.get("clock"))
        return original(*args, **kwargs)

    monkeypatch.setattr(cases, name, spy)


def test_seam2_the_clock_of_handle_message_reaches_add_note_and_move_material(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for tool, name in (("case_note", "add_note"), ("case_move", "move_material")):
        seen: list[Any] = []
        spy_on(monkeypatch, name, seen)
        made = scene("cases", tool)
        made.flag_on()
        made.ai.loop_call = tool
        made.send(PHRASE[tool])
        assert "route" not in made.ai.calls, tool
        assert seen and seen[0] is made.clock, (tool, seen)


def test_a_tool_given_no_clock_takes_the_context_now(monkeypatch: pytest.MonkeyPatch) -> None:
    for tool, name in (("case_note", "add_note"), ("case_move", "move_material")):
        seen: list[Any] = []
        spy_on(monkeypatch, name, seen)
        made = scene("cases", tool)
        tools_tool = getattr(tools, tool)
        tools_tool.run(made.context(PHRASE[tool], MSG, clock=None), {})
        assert len(seen) == 1 and callable(seen[0]), (tool, seen)
        assert seen[0]() == NOW, tool


# --- Seam 2a: a failure after the write -----------------------------------------------------------


def fail_once_after(monkeypatch: pytest.MonkeyPatch, module: Any, name: str) -> list[int]:
    """`module.<name>` does what it did and, on its first call only, raises after it."""
    original: Spy = getattr(module, name)
    calls: list[int] = []

    def flaky(*args: Any, **kwargs: Any) -> Reply:
        calls.append(1)
        reply = original(*args, **kwargs)
        if len(calls) == 1:
            raise RuntimeError("failed after the write")
        return reply

    monkeypatch.setattr(module, name, flaky)
    return calls


def test_seam2a_a_note_that_failed_after_saving_goes_by_the_route_and_is_one_material(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = fail_once_after(monkeypatch, cases, "add_note")
    made = scene("cases", "case_note")
    made.flag_on()
    made.ai.loop_call = "case_note"
    reply = outcome(lambda: made.send(PHRASE["case_note"], MSG))
    assert isinstance(reply, Reply), reply
    assert len(made.ai.loop_runs) == 1 and "route" in made.ai.calls
    assert len(calls) == 2, calls
    new = [key for key, _ in made.store.list(made.session.account_id, cases.MATERIALS)]
    assert sorted(new) == ["mat-1", "mat-2", MSG], new


def test_a_journal_entry_that_failed_after_saving_goes_by_the_route_and_is_one_entry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = fail_once_after(monkeypatch, worklog, "add")
    made = scene("journal", "journal_working_on")
    made.flag_on()
    made.ai.loop_call = "journal_working_on"
    reply = outcome(lambda: made.send(PHRASE["journal_working_on"], MSG))
    assert isinstance(reply, Reply), reply
    assert reply.text == "Записала: зараз працюю над звітом для каси."
    assert len(made.ai.loop_runs) == 1 and "route" in made.ai.calls
    assert len(calls) == 2, calls
    keys = [key for key, _ in made.store.list(made.session.account_id, "work")]
    assert sorted(keys) == [MSG, "w-1", "w-2"], keys


def test_a_move_that_moved_and_failed_answers_it_is_already_there_by_the_route(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = fail_once_after(monkeypatch, cases, "move_material")
    made = scene("cases", "case_move")
    made.flag_on()
    made.ai.loop_call = "case_move"
    reply = outcome(lambda: made.send(PHRASE["case_move"], MSG))
    assert isinstance(reply, Reply), reply
    assert len(made.ai.loop_runs) == 1 and "route" in made.ai.calls
    assert len(calls) == 2, calls
    assert reply.text == "Це вже в «пан Мюллер».", reply


# --- Seam 3: the register -------------------------------------------------------------------------


# Superseded by rename-core: «Інструмент циклу `tools.rename` (у `tools.TOOLS`)». The register holds `rename`
# once more; every earlier tool keeps its name and order. The new contract does not name rename's place.
def test_seam3_tools_are_the_previous_then_the_eight_in_order_each_without_parameters() -> None:
    names = [tool.name for tool in TOOLS]
    assert names.count(RENAME) == 1
    assert names.count(CANNOT_DO) == 1
    assert names[-1] == CANNOT_DO
    assert [name for name in names if name not in (RENAME, CANNOT_DO)] == PREVIOUS + NEW_TOOLS + FIND_DOCUMENT
    by_name = {tool.name: tool for tool in TOOLS}
    for name in NEW_TOOLS:
        assert by_name[name].parameters_json_schema == NO_PARAMETERS, name
        assert "required" not in by_name[name].parameters_json_schema, name


def test_seam3_the_loop_is_given_every_tool_of_the_register() -> None:
    made = scene("empty", "help")
    made.flag_on()
    made.ai.loop_call = "help"
    made.send(PHRASE["help"])
    assert len(made.ai.loop_runs) == 1
    given = made.ai.loop_runs[0]["names"]
    assert given.count(RENAME) == 1
    assert given.count(CANNOT_DO) == 1
    assert given[-1] == CANNOT_DO
    assert [name for name in given if name not in (RENAME, CANNOT_DO)] == PREVIOUS + NEW_TOOLS + FIND_DOCUMENT


# --- the invariants -------------------------------------------------------------------------------

ODD_PHRASE = "Пані Шмідт просила передзвонити"


def test_I1_each_new_tool_gives_the_reply_and_the_records_of_the_route_of_its_intent() -> None:
    for tool in NEW_TOOLS:
        for state in STATES:
            for message_id in (MSG, None):
                same_as_route(tool, state, PHRASE[tool], message_id)
        same_as_route(tool, "all", ODD_PHRASE, "msg-odd")
        same_as_route(tool, "cases", PHRASE[tool].upper(), "msg-upper")


# Superseded by new-request-not-answer: «кожен `new_task` / `plan_week`, який маршрутизує `handle_message`,
# — нова задача не у відповідь на питання чернетки: кидає чернетку «питаю»». The scene «all» holds the week
# draft asking «Скільки часу займе «подзвонити нотаріусу»?»; «додай задачу купити хліб» drops it and starts
# an `add` draft whose task has no day: its «коли?» question (add-simply), not the old duration question.
I2_EXPECTED = {
    "tasks_add": "Коли «купити хліб»? Скажіть день і годину.",
    "case_note": "Поклала в «пані Шмідт».",
    "case_move": "Переклала «ТТГ 4,9, повторити через шість тижнів» у «пан Мюллер».",
    "case_recall": "Пані Шмідт: ТТГ 4,9, повторити через шість тижнів.",
    "journal_working_on": "Записала: зараз працюю над звітом для каси.",
    "journal_ask": "Учора о 12:00 ви працювали над договором.",
}
NOT_ACTUAL = "Це питання вже не актуальне."


def test_I2_without_the_flag_no_tool_runs_and_the_reply_is_as_before() -> None:
    for flag in (None, {"on": False}):
        for tool in NEW_TOOLS:
            made = scene("all", tool)
            if flag is not None:
                made.store.set(made.session.account_id, "settings/use_tools", flag)
            made.ai.loop_call = tool
            reply = made.send(PHRASE[tool])
            assert made.ai.loop_runs == [], (flag, tool)
            assert "route" in made.ai.calls, (flag, tool)
            if tool in I2_EXPECTED:
                assert reply.text == I2_EXPECTED[tool], (flag, tool, reply)
            elif tool == "plan_week":
                assert reply.question is not None and reply.question.kind in ("duration", "plan"), reply
            else:
                assert reply.text.startswith("Я допомагаю планувати й пам'ятати справи."), reply
        stale = scene("all", "journal_working_on")
        if flag is not None:
            stale.store.set(stale.session.account_id, "settings/use_tools", flag)
        stale.ai.loop_call = "journal_working_on"
        stale.ai.plain_intent("yes")
        reply = stale.send("так", "msg-stale", Question("plan", "plan-gone", "fp-gone"))
        assert stale.ai.loop_runs == [] and reply.text == NOT_ACTUAL, (flag, reply)
