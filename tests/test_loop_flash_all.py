"""Contract tests of the slice loop-flash-all: the «їх усі» sentence at the end of the descriptions of the
three tools that take several names (Seam 1), and the seed file `evals/loop-all.jsonl` with the three cases
of probe 4 (Seam 4).

Written by the slice tester from the sealed contract `.engine/slices/loop-flash-all.md` («Seam (contract)»,
«Hardest seams» Seam 1 and Seam 4), without the code. The sentence is a literal copied from the contract
(`tests/loop_flash_all_world.py`), never `tools.SEVERAL` compared with itself. The readings that stand on a
question to the contract are in `tests/test_loop_flash_all_disputed.py`.
"""

from datetime import UTC, datetime

from mamamemory import tools
from tests.loop_flash_all_world import (
    NEW_OPENING,
    NEW_SENTENCE,
    SEVERAL_TEXT,
    SEVERAL_TOOLS,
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
