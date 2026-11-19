"""Disputed contract tests of the slice tools-all: each depends on a question to the contract (Q1, Q2) and is
sealed only after the slice planner answers it.

Written by the slice tester from the sealed contract `.engine/slices/tools-all.md`, without the code.
"""

from mamamemory import assistant
from mamamemory.tools import case_note, case_recall, journal_ask, tasks_add
from tests.tools_all_world import PHRASE, scene

RULE = (
    "викликай інструмент, коли фраза просить одне з того, що вміють інструменти; "
    "коли фраза двозначна чи ні про що з цього — нічого не відповідай"
)


def test_q1_tools_rule_is_the_contract_text_word_for_word_and_reaches_the_loop() -> None:
    assert assistant.TOOLS_RULE == RULE
    made = scene("empty", "help")
    made.flag_on()
    made.ai.loop_call = "help"
    made.send(PHRASE["help"])
    assert len(made.ai.loop_runs) == 1 and RULE in made.ai.loop_runs[0]["system"]


def test_q2_descriptions_carry_the_example_phrases_and_the_person_and_action_boundary() -> None:
    examples = [
        (tasks_add, ["додай задачу", "просила"]),
        (case_note, ["запиши до справи", "просила"]),
        (case_recall, ["що ми знаємо про"]),
        (journal_ask, ["що я робила"]),
    ]
    for tool, phrases in examples:
        description = tool.description.casefold()
        for phrase in phrases:
            assert phrase in description, (tool.name, phrase, tool.description)
