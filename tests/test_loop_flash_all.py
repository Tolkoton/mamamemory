"""Contract tests of the slice loop-flash-all: the «їх усі» sentence at the end of the descriptions of the
three tools that take several names (Seam 1), and the seed file `evals/loop-all.jsonl` with the three cases
of probe 4 (Seam 4).

Written by the slice tester from the sealed contract `.engine/slices/loop-flash-all.md` («Seam (contract)»,
«Hardest seams» Seam 1 and Seam 4), without the code. The sentence is a literal copied from the contract
(`tests/loop_flash_all_world.py`), never `tools.SEVERAL` compared with itself. The readings that stand on a
question to the contract are in `tests/test_loop_flash_all_disputed.py`.
"""

from collections import Counter
from datetime import UTC, datetime

from mamamemory import dataset, tools
from tests.eval_cases_world import BERLIN, REPO, SPIKE_MEMORY, instant, seed
from tests.loop_flash_all_world import (
    LIST_OF_TWO,
    LIST_SAID,
    LOOP_ALL,
    NEW_CASES,
    NEW_OPENING,
    NEW_SENTENCE,
    SEVERAL_TEXT,
    SEVERAL_TOOLS,
    SOURCE,
    list_then_all,
    loop_all_cases,
    new_case,
    tool_named,
)

NOW_19 = datetime(2026, 11, 19, 9, 0, tzinfo=UTC)


def test_seam1_the_three_several_name_tools_of_TOOLS_end_with_the_contract_text() -> None:
    wrong = {}
    for name in SEVERAL_TOOLS:
        description = tool_named(name).description
        if not description.endswith(SEVERAL_TEXT):
            wrong[name] = description[-len(SEVERAL_TEXT) - 40 :]
    assert not wrong, f"descriptions that do not end with the contract's SEVERAL: {wrong}"


def test_seam1_no_other_tool_of_TOOLS_has_the_new_sentence() -> None:
    others = [t for t in tools.TOOLS if t.name not in SEVERAL_TOOLS]
    assert {"tasks_edit", "calendar_edit"} <= {t.name for t in others}, [t.name for t in tools.TOOLS]
    carrying = [t.name for t in others if NEW_SENTENCE in t.description or NEW_OPENING in t.description]
    assert not carrying, f"tools other than {SEVERAL_TOOLS} carry the «їх усі» sentence: {carrying}"


def test_seam4_the_seed_loads_without_error_with_loop_all_holding_the_three_cases() -> None:
    names = [p.name for p in dataset.seed_paths(REPO)]
    assert LOOP_ALL in names, names
    whole = seed()
    assert set(NEW_CASES) <= {c.id for c in whole}, sorted(c.id for c in whole)
    cases = loop_all_cases()
    assert sorted(cases) == sorted(NEW_CASES), sorted(cases)


def test_seam4_ids_do_not_repeat_across_the_whole_seed_with_the_three_new_cases() -> None:
    ids = Counter(c.id for c in [*seed(), *dataset.corpus_cases()])
    assert {name: ids[name] for name in NEW_CASES} == dict.fromkeys(NEW_CASES, 1), ids
    assert not [i for i, n in ids.items() if n > 1], [i for i, n in ids.items() if n > 1]


def test_seam4_the_three_are_loop_cases_with_the_source_of_probe_4() -> None:
    got = {name: (new_case(name).kind, new_case(name).source) for name in NEW_CASES}
    assert got == dict.fromkeys(NEW_CASES, ("loop", SOURCE)), got


def test_seam4_move_all_carries_its_phrase_and_no_tool() -> None:
    case = new_case("move-all")
    assert (case.phrase, case.expect) == ("перенеси їх усі на п'ятницю", {"no_tool": True})


def test_seam4_move_both_carries_its_phrase_and_no_tool() -> None:
    case = new_case("move-both")
    assert (case.phrase, case.expect) == ("перенеси обидві на завтра", {"no_tool": True})


def test_seam4_mark_all_carries_its_phrase_and_tasks_complete_with_both_names() -> None:
    case = new_case("mark-all")
    assert (case.phrase, case.expect) == (
        "познач їх усі виконаними",
        {"tool": "tasks_complete", "args_contain": {"*": ["мило", "asxsa"]}},
    )


def test_seam4_the_three_take_the_exchange_memory_zone_and_now_of_list_then_all() -> None:
    base = list_then_all().input
    said = [(e["said"], e["answered"]) for e in base["exchanges"]]
    assert said == [(LIST_SAID, LIST_OF_TWO)], said
    for name in NEW_CASES:
        value = new_case(name).input
        got = [(e["said"], e["answered"]) for e in value["exchanges"]]
        assert got == [(LIST_SAID, LIST_OF_TWO)], (name, got)
        assert value["memory"] == base["memory"] == SPIKE_MEMORY, name
        assert value["zone"] == base["zone"] == BERLIN, name
        assert instant(value["now"]) == instant(base["now"]) == NOW_19, (name, value["now"])
