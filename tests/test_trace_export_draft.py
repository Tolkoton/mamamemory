"""Contract tests of the slice trace-candidates: the draft of a case from the step that decided, or the reason
there is none (Seam `draft`, Hardest seam 3).

Written by the slice tester from the sealed contract `.engine/slices/trace-candidates.md`, without the code.
Every expected `Case` is written out by hand from the trace row it comes from; the real rows are the probe's.
"""

import copy
import dataclasses
import json
from pathlib import Path

from mamamemory import dataset, trace_export
from mamamemory.dataset import Case
from tests.trace_export_world import (
    M_4ACC,
    M_5C63,
    M_109E,
    TITLES,
    WHEN_Q,
    loop_input,
    probe,
    route_input,
    step,
    turn,
    when_input,
)

AT = "2026-11-21T08:00:00.000000+00:00"


def test_the_last_step_with_an_input_decides_and_a_route_step_gives_a_route_draft() -> None:
    refused_when = turn(
        "m-when-route",
        AT,
        text="а що в мене на завтра?",
        path=[
            step("short", when_input(AT), "not_answer"),
            step("route", route_input({"id": "p-7", "kind": "plan"}, TITLES, WHEN_Q), "schedule"),
        ],
    )
    assert trace_export.draft(refused_when) == Case(
        id="trace-m-when-route",
        kind="route",
        phrase="а що в мене на завтра?",
        input={"reply_to": {"kind": "plan", "id": "p-7"}, "titles": TITLES, "asked": WHEN_Q},
        expect=None,
        source="trace:m-when-route",
    )
    assert trace_export.draft(probe(M_109E)) == Case(  # [loop, route]: the loop fell, the router answered
        id=f"trace-{M_109E}",
        kind="route",
        phrase="які в мене задачі?",
        input={"reply_to": None, "titles": [], "asked": None},
        expect=None,
        source=f"trace:{M_109E}",
    )
    loop_then_plain_short = turn(
        "m-loop-short", AT, path=[step("loop", loop_input(AT), "tasks_add"), step("short", None, "yes")]
    )
    drafted = trace_export.draft(loop_then_plain_short)
    assert isinstance(drafted, Case), drafted
    assert (drafted.kind, drafted.input) == ("loop", loop_input(AT))


def test_loop_then_which_gives_a_loop_draft_with_the_input_as_it_is() -> None:
    row = probe(M_5C63)
    the_input = copy.deepcopy(row["path"][0]["input"])  # exchanges carry `message_id` too: kept as they are
    assert trace_export.draft(row) == Case(
        id=f"trace-{M_5C63}",
        kind="loop",
        phrase="видали його",
        input=the_input,
        expect=None,
        source=f"trace:{M_5C63}",
    )


def test_a_short_when_step_gives_a_when_draft_with_the_input_as_it_is() -> None:
    row = probe(M_4ACC)
    the_input = copy.deepcopy(row["path"][0]["input"])
    assert trace_export.draft(row) == Case(
        id=f"trace-{M_4ACC}",
        kind="when",
        phrase="завтра о дев'ятій",
        input=the_input,
        expect=None,
        source=f"trace:{M_4ACC}",
    )


def test_a_route_draft_keeps_only_kind_and_id_of_reply_to() -> None:
    row = turn(
        "m-fingerprint",
        AT,
        text="так, записуй",
        path=[
            step(
                "route",
                route_input({"id": "p-1", "kind": "plan", "fingerprint": "f-9c2"}, ["Купити хліб"]),
                "yes",
            )
        ],
    )
    drafted = trace_export.draft(row)
    assert isinstance(drafted, Case), drafted
    assert drafted.input == {
        "reply_to": {"kind": "plan", "id": "p-1"},
        "titles": ["Купити хліб"],
        "asked": None,
    }


def test_a_path_with_no_step_with_an_input_gives_the_reason_no_step_with_input() -> None:
    pending = turn("m-pending", AT, path=[step("pending", None, "yes")])
    clarify = turn("m-clarify", AT, path=[step("pending", None, "no"), step("clarify", None, "asked")])
    assert trace_export.draft(pending) == "немає кроку з входом"
    assert trace_export.draft(clarify) == "немає кроку з входом"


def test_a_cut_context_gives_the_reason_context_cut() -> None:
    cut = turn("m-cut", AT, context_cut=True, path=[step("loop", None, "none"), step("route", None, "tasks")])
    assert trace_export.draft(cut) == "context_cut"


def test_a_form_dataset_parse_refuses_gives_the_reason_forma_with_the_text_of_the_error() -> None:
    zone = turn("m-zone", AT, path=[step("loop", loop_input(AT) | {"zone": "Nowhere/Town"}, "none")])
    titles = turn(
        "m-titles", AT, path=[step("route", {"reply_to": None, "titles": None, "asked": None}, "other")]
    )
    zone_reason = trace_export.draft(zone)
    titles_reason = trace_export.draft(titles)
    assert isinstance(zone_reason, str) and zone_reason.startswith("форма: "), zone_reason
    assert "input.zone — назва поясу IANA" in zone_reason, zone_reason
    assert isinstance(titles_reason, str) and titles_reason.startswith("форма: "), titles_reason
    assert "input.titles — список рядків" in titles_reason, titles_reason


def test_every_draft_parses_and_load_reads_a_file_of_drafts(tmp_path: Path) -> None:
    rows = [
        probe(M_4ACC),
        probe(M_5C63),
        probe(M_109E),
        turn(
            "m-fp",
            AT,
            path=[step("route", route_input({"id": "p-1", "kind": "plan", "fingerprint": "f"}), "yes")],
        ),
    ]
    drafts = [trace_export.draft(row) for row in rows]
    cases = [d for d in drafts if isinstance(d, Case)]
    assert len(cases) == 4, drafts
    for case in cases:
        assert dataset.parse(dataclasses.asdict(case), "draft") == case
    path = tmp_path / "drafts.jsonl"
    path.write_text(
        "".join(json.dumps(dataclasses.asdict(c), ensure_ascii=False) + "\n" for c in cases), "utf-8"
    )
    loaded = dataset.load([path])
    assert [(c.id, c.kind, c.expect) for c in loaded] == [
        (f"trace-{M_4ACC}", "when", None),
        (f"trace-{M_5C63}", "loop", None),
        (f"trace-{M_109E}", "route", None),
        ("trace-m-fp", "route", None),
    ]
