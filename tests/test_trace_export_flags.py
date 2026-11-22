"""Contract tests of the slice trace-candidates: the flags of a row (Seam `flags`, Hardest seam 2), each
flag on its own.

Written by the slice tester from the sealed contract `.engine/slices/trace-candidates.md`, without the
code. The real rows are the probe's (`tests.trace_export_world.probe_rows`), rewritten to a made-up
listed person (`OWNER`) where a flag of a person is the point. Rows are given the way `gcloud` gives them —
newest write first — unless the test is about order. The order of the names inside one row's list is not
the contract's: each list is compared sorted.
"""

from mamamemory import trace_export
from tests.trace_export_world import (
    CANNOT,
    CARD,
    FAILED,
    M_0C4E,
    M_0FF3,
    M_5C63,
    M_109E,
    M_BA40,
    OWNER,
    PLAN,
    WHEN_Q,
    WHICH,
    by_id,
    call,
    probe,
    probe_rows,
    turn,
)


def test_walker_rows_have_no_flags_even_when_not_understood_slow_failed_or_with_a_model_error() -> None:
    rows = probe_rows()
    rows.append(
        turn(
            "w-failed",
            "2026-11-20T18:00:00.000000+00:00",
            account="walker",
            reply=("text", FAILED),
            seconds=21.0,
            calls=[call("tools", "ServerError")],
            error="ServerError",
        )
    )
    assert trace_export.flags(rows) == [[] for _ in rows]


def test_not_understood_when_the_reply_text_begins_with_ne_zrozumila() -> None:
    rows = [
        probe(M_5C63, OWNER),
        turn("m-cannot", "2026-11-21T08:00:00.000000+00:00", conversation="c-1", reply=("text", CANNOT)),
        turn(
            "m-inside",
            "2026-11-21T08:01:00.000000+00:00",
            conversation="c-2",
            reply=("text", "Записала. Якщо я не зрозуміла — скажіть ще раз."),
        ),
    ]
    assert by_id(rows, trace_export.flags(rows)) == {
        M_5C63: ["not_understood"],
        "m-cannot": ["not_understood"],
        "m-inside": [],
    }


def test_failed_when_the_reply_text_begins_with_ne_vdalosia() -> None:
    rows = [
        turn("m-failed", "2026-11-21T08:00:00.000000+00:00", conversation="c-1", reply=("text", FAILED)),
        turn(
            "m-calendar",
            "2026-11-21T08:01:00.000000+00:00",
            conversation="c-2",
            reply=("text", "Не вдалося прочитати календар, спробуйте ще раз."),
        ),
        turn(
            "m-inside",
            "2026-11-21T08:02:00.000000+00:00",
            conversation="c-3",
            reply=("text", "Записала, хоч учора й не вдалося."),
        ),
    ]
    assert by_id(rows, trace_export.flags(rows)) == {
        "m-failed": ["failed"],
        "m-calendar": ["failed"],
        "m-inside": [],
    }


def test_model_error_when_the_last_call_of_some_type_did_not_succeed_or_the_row_has_an_error() -> None:
    retried = probe(M_BA40, OWNER)  # [tools ServerError, tools ok]: a retry after a 5xx that worked
    fell = probe(
        M_109E, OWNER
    )  # [tools ServerError, tools ServerError, route ok]: the loop fell, the router answered
    rows = [
        retried,
        fell,
        turn("m-error", "2026-11-21T08:00:00.000000+00:00", conversation="c-1", error="ServerError"),
        turn(
            "m-route",
            "2026-11-21T08:01:00.000000+00:00",
            conversation="c-2",
            calls=[call("tools"), call("route", "TimeoutError")],
        ),
        turn(
            "m-parse",
            "2026-11-21T08:02:00.000000+00:00",
            conversation="c-3",
            calls=[call("tools"), call("parse_task", "ServerError"), call("parse_task")],
        ),
        turn("m-none", "2026-11-21T08:03:00.000000+00:00", conversation="c-4", calls=[]),
    ]
    found = by_id(rows, trace_export.flags(rows))
    assert "model_error" not in found[M_BA40], found
    assert "model_error" in found[M_109E], found
    assert {key: found[key] for key in ("m-error", "m-route", "m-parse", "m-none")} == {
        "m-error": ["model_error"],
        "m-route": ["model_error"],
        "m-parse": [],
        "m-none": [],
    }


def test_slow_when_the_row_took_more_than_15_seconds() -> None:
    rows = [
        probe(M_BA40, OWNER),  # 15.127 s
        turn("m-15", "2026-11-21T08:00:00.000000+00:00", conversation="c-1", seconds=15.0),
        turn("m-15-01", "2026-11-21T08:01:00.000000+00:00", conversation="c-2", seconds=15.01),
        turn("m-3", "2026-11-21T08:02:00.000000+00:00", conversation="c-3", seconds=3.0),
    ]
    assert by_id(rows, trace_export.flags(rows)) == {
        M_BA40: ["slow"],
        "m-15": [],
        "m-15-01": ["slow"],
        "m-3": [],
    }


def test_repeat_when_a_question_has_the_reply_text_of_the_previous_row_of_its_conversation_by_at() -> None:
    rows = [  # newest first, as gcloud gives them
        turn("m-p2", "2026-11-21T08:02:00.000000+00:00", conversation="c-plan", reply=("plan", PLAN)),
        turn("m-q2", "2026-11-21T08:01:00.000000+00:00", conversation="c-when", reply=("when", WHEN_Q)),
        turn("m-q1", "2026-11-21T08:00:30.000000+00:00", conversation="c-when", reply=("when", WHEN_Q)),
        turn("m-p1", "2026-11-21T08:00:00.000000+00:00", conversation="c-plan", reply=("plan", PLAN)),
    ]
    assert by_id(rows, trace_export.flags(rows)) == {
        "m-p2": ["repeat"],
        "m-q2": ["repeat"],
        "m-q1": [],
        "m-p1": [],
    }


def test_no_repeat_for_a_card_documents_choices_or_text_reply() -> None:
    rows = [*probe_rows(OWNER)[6:]]  # 0ff3 and 109e: the same card twice in one conversation
    for number, kind in enumerate(("documents", "choices", "text")):
        for minute in (0, 1):
            rows.append(
                turn(
                    f"m-{kind}-{minute}",
                    f"2026-11-21T08:0{minute}:0{number}.000000+00:00",
                    conversation=f"c-{kind}",
                    reply=(kind, "Ось що є:\n• Договір оренди"),
                )
            )
    found = by_id(rows, trace_export.flags(rows))
    assert found[M_0FF3] == [], found
    assert {key: value for key, value in found.items() if key != M_109E} == {
        M_0FF3: [],
        "m-documents-0": [],
        "m-documents-1": [],
        "m-choices-0": [],
        "m-choices-1": [],
        "m-text-0": [],
        "m-text-1": [],
    }


def test_repeat_only_within_one_conversation_and_never_when_the_conversation_is_null() -> None:
    rows = [
        turn("m-a1", "2026-11-21T08:00:00.000000+00:00", conversation="c-a", reply=("when", WHEN_Q)),
        turn("m-b1", "2026-11-21T08:01:00.000000+00:00", conversation="c-b", reply=("when", WHEN_Q)),
        turn("m-n1", "2026-11-21T08:02:00.000000+00:00", conversation=None, reply=("when", WHEN_Q)),
        turn("m-n2", "2026-11-21T08:03:00.000000+00:00", conversation=None, reply=("when", WHEN_Q)),
    ]
    assert by_id(rows, trace_export.flags(rows)) == {"m-a1": [], "m-b1": [], "m-n1": [], "m-n2": []}


def test_repeat_is_judged_against_the_previous_row_of_the_conversation_only() -> None:
    rows = [
        turn("m-3", "2026-11-21T08:02:00.000000+00:00", conversation="c-1", reply=("when", WHEN_Q)),
        turn("m-2", "2026-11-21T08:01:00.000000+00:00", conversation="c-1", reply=("card", CARD)),
        turn("m-1", "2026-11-21T08:00:00.000000+00:00", conversation="c-1", reply=("when", WHEN_Q)),
    ]
    assert by_id(rows, trace_export.flags(rows)) == {"m-3": [], "m-2": [], "m-1": []}


def test_a_client_retry_with_the_same_message_id_is_not_a_repeated_question() -> None:
    first = turn(
        "m-1", "2026-11-21T08:00:00.000000+00:00", conversation="c-1", reply=("when", WHEN_Q), seconds=3.0
    )
    retry = turn(
        "m-1", "2026-11-21T08:00:02.500000+00:00", conversation="c-1", reply=("when", WHEN_Q), seconds=1.0
    )
    assert trace_export.flags([first, retry]) == [[], []]
    assert trace_export.flags([retry, first]) == [[], []]


def test_rows_are_ordered_by_at_and_equal_at_by_message_id_never_by_the_order_given() -> None:
    same_at = "2026-11-21T08:00:00.000000+00:00"
    b = turn("m-b", same_at, conversation="c-1", reply=("when", WHEN_Q))
    a = turn("m-a", same_at, conversation="c-1", reply=("when", WHEN_Q))
    assert [sorted(f) for f in trace_export.flags([b, a])] == [["repeat"], []]
    assert [sorted(f) for f in trace_export.flags([a, b])] == [[], ["repeat"]]
    real = [
        probe(M_0C4E, OWNER),
        probe(M_0C4E, OWNER) | {"message_id": "m-later", "at": "2026-11-20T17:55:52+00:00"},
    ]
    assert [sorted(f) for f in trace_export.flags(real)] == [[], ["repeat"]]
    assert [sorted(f) for f in trace_export.flags(real[::-1])] == [["repeat"], []]


def test_every_row_has_its_flags_at_its_own_place_in_the_input() -> None:
    rows = [
        turn("m-slow", "2026-11-21T08:00:00.000000+00:00", conversation="c-1", seconds=30.0),
        turn("m-w", "2026-11-21T08:01:00.000000+00:00", account="walker", conversation="c-w", seconds=30.0),
        turn("m-ok", "2026-11-21T08:02:00.000000+00:00", conversation="c-2"),
        turn("m-which", "2026-11-21T08:03:00.000000+00:00", conversation="c-3", reply=("text", WHICH)),
    ]
    assert [sorted(f) for f in trace_export.flags(rows)] == [["slow"], [], [], ["not_understood"]]
