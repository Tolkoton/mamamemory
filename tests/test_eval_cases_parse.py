"""Contract tests of the slice eval-cases: `dataset.parse` (Seam 1) and the invariant I1.

Written by the slice tester from the sealed contract `.engine/slices/eval-cases.md` («Seam (contract)»,
«Hardest seams» Seam 1, «Invariants» I1), without the code. Every expected value is written by hand. The
readings that stand on a question to the contract are in `tests/test_eval_cases_disputed.py`.
"""

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from mamamemory import dataset
from mamamemory.dataset import Case, DatasetError
from tests.eval_cases_world import (
    NOW_19,
    draft_doc,
    form_errors,
    loop_row,
    route_row,
    when_row,
    with_input,
    without_input,
    write_lines,
)

WHERE = "evals/cases.jsonl:7"


def refused(row: dict[str, Any], where: str = WHERE) -> str:
    """`parse` refuses the row with a `DatasetError` whose message starts with the place."""
    with pytest.raises(DatasetError) as caught:
        dataset.parse(row, where)
    message = str(caught.value)
    assert message.startswith(f"{where}: "), f"the message does not start with «{where}: »: {message!r}"
    return message


def test_a_route_row_parses_into_a_case_of_its_fields() -> None:
    plan = route_row()
    assert dataset.parse(copy.deepcopy(plan), WHERE) == Case(
        "route-yes",
        "route",
        "так, записуй",
        {
            "reply_to": {"kind": "plan", "id": "p-1"},
            "titles": ["подзвонити нотаріусу", "купити ліки"],
            "asked": None,
        },
        {"intent": "yes"},
        "test",
    )
    asked = "Покласти в справу «пані Шмідт»?"
    under_case = route_row(
        id="route-no",
        phrase="ні, не ця",
        input={"reply_to": {"kind": "case", "id": "eval-case"}, "titles": [], "asked": asked},
        expect={"intent": "no"},
    )
    assert dataset.parse(under_case, WHERE) == Case(
        "route-no",
        "route",
        "ні, не ця",
        {"reply_to": {"kind": "case", "id": "eval-case"}, "titles": [], "asked": asked},
        {"intent": "no"},
        "test",
    )
    plain = route_row(
        id="route-schedule",
        phrase="що в мене завтра?",
        input={"reply_to": None, "titles": [], "asked": None},
        expect={"intent": "schedule"},
    )
    case = dataset.parse(plain, WHERE)
    assert (case.kind, case.input, case.expect) == (
        "route",
        {"reply_to": None, "titles": [], "asked": None},
        {"intent": "schedule"},
    )


def test_a_loop_row_with_a_tool_and_one_with_no_tool_parse() -> None:
    delete = loop_row()
    assert dataset.parse(copy.deepcopy(delete), WHERE) == Case(
        "loop-delete",
        "loop",
        "видали його",
        delete["input"],
        {"tool": "tasks_delete", "args_contain": {"*": ["мило"]}},
        "test",
    )
    several = loop_row(
        id="loop-several",
        phrase="видали їх усі",
        expect={"tool": "tasks_delete", "args_contain": {"*": ["мило", "asxsa"], "title": ["мило"]}},
    )
    assert dataset.parse(several, WHERE).expect == {
        "tool": "tasks_delete",
        "args_contain": {"*": ["мило", "asxsa"], "title": ["мило"]},
    }
    bare = loop_row(id="loop-help", phrase="що ти вмієш?", expect={"tool": "help", "args_contain": {}})
    bare = with_input(bare, memory=None, exchanges=[])
    case = dataset.parse(bare, WHERE)
    assert (case.input["memory"], case.input["exchanges"], case.expect) == (
        None,
        [],
        {"tool": "help", "args_contain": {}},
    )
    silent = loop_row(id="loop-silent", phrase="ну не знаю", expect={"no_tool": True})
    assert dataset.parse(silent, WHERE) == Case(
        "loop-silent", "loop", "ну не знаю", silent["input"], {"no_tool": True}, "test"
    )


def same_times(expect: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    """The `times` of an expectation, each row with `from_now` false when it is absent (its default)."""
    assert expect is not None and isinstance(expect.get("times"), dict), f"no times in {expect!r}"
    return {task: {"from_now": False} | dict(row) for task, row in expect["times"].items()}


def test_a_when_row_with_times_and_one_not_an_answer_parse() -> None:
    times = {
        "t1": {"day": "2026-11-20", "start": "2026-11-20T12:35", "end": "2026-11-20T13:15", "from_now": True},
        "t2": {"day": "2026-11-20", "start": "2026-11-20T13:00", "end": "2026-11-20T15:00"},
        "t3": {"day": None, "start": None, "end": None, "from_now": False},
    }
    draft = draft_doc()
    draft["tasks"] = [
        {"task_id": task_id, "title": title, "constraints": {"day": "2026-11-20"}}
        for task_id, title in (("t1", "зустріч"), ("t2", "листи"), ("t3", "скіли"))
    ]
    answered = when_row(id="when-three", phrase="від зараз до 13:15", expect={"times": copy.deepcopy(times)})
    answered = with_input(answered, draft=draft)
    case = dataset.parse(copy.deepcopy(answered), WHERE)
    assert (case.id, case.kind, case.phrase, case.input, case.source) == (
        "when-three",
        "when",
        "від зараз до 13:15",
        answered["input"],
        "test",
    )
    today = "2026-11-20"
    assert same_times(case.expect) == {
        "t1": {"day": today, "start": "2026-11-20T12:35", "end": "2026-11-20T13:15", "from_now": True},
        "t2": {"day": today, "start": "2026-11-20T13:00", "end": "2026-11-20T15:00", "from_now": False},
        "t3": {"day": None, "start": None, "end": None, "from_now": False},
    }
    question = when_row(id="when-question", phrase="які в мене задачі?", expect={"not_answer": True})
    assert dataset.parse(question, WHERE) == Case(
        "when-question", "when", "які в мене задачі?", question["input"], {"not_answer": True}, "test"
    )


def test_expect_null_is_a_draft_case_with_no_expectation() -> None:
    for row in (route_row(expect=None), loop_row(expect=None), when_row(expect=None)):
        case = dataset.parse(copy.deepcopy(row), WHERE)
        assert (case.kind, case.input, case.expect) == (row["kind"], row["input"], None)


def test_unknown_keys_inside_input_are_kept() -> None:
    exchange = {"said": "Покажи задачі", "answered": "Задачі в списку:\n• Купити мило"}
    exchange |= {"at": "2026-11-19T08:58:00+00:00", "message_id": "m-41"}
    loop = with_input(loop_row(), exchanges=[exchange], conversation="c-7")
    case = dataset.parse(copy.deepcopy(loop), WHERE)
    assert case.input["exchanges"] == [exchange]
    assert case.input["conversation"] == "c-7"
    draft = draft_doc() | {"asked_at": "2026-11-20T11:35:41+00:00", "horizon_end": None, "order": [3, 1]}
    when = with_input(when_row(), draft=draft)
    assert dataset.parse(copy.deepcopy(when), WHERE).input["draft"] == draft


def test_an_unknown_top_level_key_is_a_dataset_error() -> None:
    refused(route_row(note="з траси 19 листопада"))
    refused(loop_row(model="gemini-4-hydrogen"))
    refused(when_row(expected={"not_answer": True}))


def test_an_unknown_kind_is_a_dataset_error_with_the_place() -> None:
    refused(loop_row(kind="chat"))
    refused(route_row(kind="pending"), "evals/local/2026-11-20.jsonl:12")
    refused({k: v for k, v in loop_row().items() if k != "kind"})


def test_a_missing_input_field_is_a_dataset_error_with_the_place() -> None:
    refused(without_input(loop_row(), "exchanges"))
    refused(without_input(loop_row(), "now"))
    refused(without_input(loop_row(), "zone"), "evals/recent-turns.jsonl:3")
    refused(without_input(when_row(), "draft"))
    refused(without_input(when_row(), "zone"))
    refused(without_input(route_row(), "titles"))
    refused({k: v for k, v in when_row().items() if k != "input"})


def test_an_expectation_not_of_the_form_of_its_kind_is_a_dataset_error() -> None:
    refused(route_row(expect={"tool": "help", "args_contain": {}}))
    refused(route_row(expect="yes"))
    refused(loop_row(expect={"intent": "yes"}))
    refused(loop_row(expect={"not_answer": True}))
    refused(when_row(expect={"no_tool": True}))
    refused(when_row(expect={"tool": "tasks_add", "args_contain": {}}))
    refused(when_row(expect={"times": {"day": "2026-11-21", "start": "2026-11-21T09:00", "end": None}}))


def test_args_contain_not_an_object_is_a_dataset_error() -> None:
    refused(loop_row(expect={"tool": "tasks_delete", "args_contain": ["мило"]}))
    refused(loop_row(expect={"tool": "tasks_delete", "args_contain": "мило"}))
    refused(loop_row(expect={"tool": "tasks_delete", "args_contain": None}))


def test_a_times_row_with_a_day_or_hour_not_of_its_form_is_a_dataset_error() -> None:
    def times(**row: Any) -> dict[str, Any]:
        return {"times": {"t1": {"day": "2026-11-21", "start": "2026-11-21T09:00", "end": None} | row}}

    refused(when_row(expect=times(start="2026-11-21T09.30")))
    refused(when_row(expect=times(start="2026-11-21T9:30")))
    refused(when_row(expect=times(start="09:30")))
    refused(when_row(expect=times(end="2026-11-21T10.15")))
    refused(when_row(expect=times(day="21.11.2026")))
    refused(when_row(expect=times(from_now="так")))


def test_now_without_a_zone_is_a_dataset_error() -> None:
    refused(with_input(loop_row(), now="2026-11-19T09:00:00"))
    refused(with_input(when_row(), now="2026-11-20T11:35:41"))
    refused(with_input(loop_row(), now="вчора о дев'ятій"))


LAWFUL: list[dict[str, Any]] = [
    route_row(),
    route_row(
        id="i1-route-plain", input={"reply_to": None, "titles": [], "asked": None}, expect={"intent": "other"}
    ),
    loop_row(),
    with_input(loop_row(id="i1-loop-empty", expect={"no_tool": True}), memory=None, exchanges=[]),
    loop_row(id="i1-loop-help", expect={"tool": "help", "args_contain": {}}),
    with_input(loop_row(id="i1-loop-keys"), conversation="c-1"),
    when_row(),
    when_row(id="i1-when-not", expect={"not_answer": True}),
    when_row(
        id="i1-when-nulls",
        expect={"times": {"t1": {"day": None, "start": None, "end": None, "from_now": False}}},
    ),
    route_row(id="i1-route-draft", expect=None),
    loop_row(id="i1-loop-draft", expect=None),
    when_row(id="i1-when-draft", expect=None),
]

WRONG: list[dict[str, Any]] = [
    without_input(loop_row(id="i1-no-exchanges"), "exchanges"),
    when_row(
        id="i1-times-no-task",
        expect={"times": {"day": "2026-11-21", "start": "2026-11-21T09:00", "end": None}},
    ),
    with_input(loop_row(id="i1-exchanges-text"), exchanges="Покажи задачі"),
    with_input(loop_row(id="i1-exchange-half"), exchanges=[{"said": "Покажи задачі", "at": NOW_19}]),
    with_input(route_row(id="i1-reply-to-text"), reply_to="plan"),
    with_input(route_row(id="i1-reply-to-no-id"), reply_to={"kind": "plan"}),
    with_input(route_row(id="i1-titles-text"), titles="купити ліки"),
    with_input(route_row(id="i1-titles-number"), titles=["купити ліки", 2]),
    with_input(route_row(id="i1-asked-number"), asked=5),
    with_input(loop_row(id="i1-memory-list"), memory=["# MEMORY.md"]),
    with_input(loop_row(id="i1-now-naive"), now="2026-11-19T09:00:00"),
    with_input(loop_row(id="i1-now-words"), now="вчора"),
    with_input(when_row(id="i1-draft-text"), draft="plans/current"),
    without_input(when_row(id="i1-when-no-zone"), "zone"),
    with_input(when_row(id="i1-zone-number"), zone=1),
    loop_row(id="i1-kind-chat", kind="chat"),
    {k: v for k, v in route_row(id="i1-no-kind").items() if k != "kind"},
    route_row(id="i1-route-loop-expect", expect={"tool": "help", "args_contain": {}}),
    route_row(id="i1-intent-number", expect={"intent": 5}),
    loop_row(id="i1-loop-route-expect", expect={"intent": "yes"}),
    loop_row(id="i1-tool-number", expect={"tool": 5, "args_contain": {}}),
    when_row(id="i1-when-loop-expect", expect={"no_tool": True}),
    loop_row(id="i1-args-list", expect={"tool": "tasks_delete", "args_contain": ["мило"]}),
    loop_row(id="i1-args-text", expect={"tool": "tasks_delete", "args_contain": {"*": "мило"}}),
    when_row(
        id="i1-start-dot", expect={"times": {"t1": {"day": None, "start": "2026-11-21T09.00", "end": None}}}
    ),
    when_row(id="i1-day-dots", expect={"times": {"t1": {"day": "21.11.2026", "start": None, "end": None}}}),
    when_row(
        id="i1-from-now-text",
        expect={"times": {"t1": {"day": None, "start": None, "end": None, "from_now": "так"}}},
    ),
    route_row(id="i1-extra-key", note="зайве"),
    route_row(id="i1-input-list", input=[None, [], None]),
    route_row(id="i1-expect-text", expect="yes"),
    route_row(id=7),
    {k: v for k, v in loop_row(id="i1-no-phrase").items() if k != "phrase"},
]


def test_I1_every_case_parse_load_and_corpus_cases_return_has_the_form_of_its_kind(tmp_path: Path) -> None:
    accepted: list[str] = []
    for row in [*WRONG[:3], *LAWFUL, *WRONG[3:], LAWFUL[0]]:  # a lawful row after refused ones, and a repeat
        try:
            case = dataset.parse(copy.deepcopy(row), "evals/i1.jsonl:1")
        except DatasetError:
            continue
        errors = form_errors(case)
        assert not errors, f"parse returned a case not of the form of its kind from {row!r}: {errors}"
        accepted.append(case.id)
    lawful_ids = [str(row["id"]) for row in LAWFUL]
    assert set(lawful_ids) <= set(accepted), f"lawful rows refused: {sorted(set(lawful_ids) - set(accepted))}"

    path = write_lines(
        tmp_path / "evals" / "i1.jsonl", *(json.dumps(row, ensure_ascii=False) for row in LAWFUL)
    )
    loaded = dataset.load([path])
    assert sorted(c.id for c in loaded) == sorted(lawful_ids)
    assert not [(c.id, form_errors(c)) for c in loaded if form_errors(c)]

    corpus = dataset.corpus_cases()
    assert corpus, "corpus_cases() is empty"
    assert not [(c.id, form_errors(c)) for c in corpus if form_errors(c)]
