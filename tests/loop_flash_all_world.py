"""What the contract tests of the slice loop-flash-all share: the text of `tools.SEVERAL` copied by hand
from the sealed contract `.engine/slices/loop-flash-all.md` («Seam (contract)»), the three cases of probe 4
as the contract writes them, and lookups by name and id. Never computed from `tools.SEVERAL` itself.
"""

from typing import Any

from mamamemory import dataset, tools
from tests.eval_cases_world import seed_file

# «Seam (contract)»: `tools.SEVERAL: str` — exactly this one line, two sentences, one space between them.
FIRST_SENTENCE = (
    "She may name several in one phrase: the first goes to title, the rest to other_titles "
    "(«видали «написати нотаріусу» і тестові таски»)."
)
NEW_SENTENCE = (
    "After a list in the recent exchanges, «їх усі», «усі», «обидві» mean every task named in it: "
    "the first goes to title, the rest to other_titles."
)
SEVERAL_TEXT = FIRST_SENTENCE + " " + NEW_SENTENCE
NEW_OPENING = "After a list in the recent exchanges"

# The three tools that take several names; their descriptions end with `SEVERAL`.
SEVERAL_TOOLS = ("tasks_delete", "tasks_complete", "calendar_delete")

LOOP_ALL = "loop-all.jsonl"
SOURCE = "spike:loop-flash-all-4"
BOTH = {"*": ["мило", "asxsa"]}
# id → (phrase, expect), as the contract writes them.
NEW_CASES: dict[str, tuple[str, dict[str, Any]]] = {
    "move-all": ("перенеси їх усі на п'ятницю", {"no_tool": True}),
    "move-both": ("перенеси обидві на завтра", {"no_tool": True}),
    "mark-all": ("познач їх усі виконаними", {"tool": "tasks_complete", "args_contain": BOTH}),
}

# The input of `list-then-all`, by hand: the exchange «Покажи задачі» → the list of two.
LIST_SAID = "Покажи задачі"
LIST_OF_TWO = "Задачі в списку:\n• Купити мило\n• aSXSA"


def tool_named(name: str) -> tools.Tool:
    found = [t for t in tools.TOOLS if t.name == name]
    assert len(found) == 1, (
        f"tools.TOOLS has {len(found)} tools named {name}: {[t.name for t in tools.TOOLS]}"
    )
    return found[0]


def loop_all_cases() -> dict[str, dataset.Case]:
    return {c.id: c for c in seed_file(LOOP_ALL)}


def new_case(case_id: str) -> dataset.Case:
    cases = loop_all_cases()
    assert case_id in cases, f"evals/{LOOP_ALL} has no case {case_id}: {sorted(cases)}"
    return cases[case_id]


def list_then_all() -> dataset.Case:
    (case,) = [c for c in seed_file("recent-turns.jsonl") if c.id == "list-then-all"]
    return case
