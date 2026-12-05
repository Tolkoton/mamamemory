"""Feedback 005 (.engine/feedback/005-plan-edit-trap.md, class «вихід»).

Under «Пропоную … Записати?» every phrase went to the old edit parser and came back «Не зрозуміла правку»
without end (trace 2026-11-27 15:37–15:42).

Since task 504 the conversation is led by the model (`lead.py`): a phrase under a live plan that is not
«так» drops the plan and goes to the model with the whole conversation, so an edit the code has no schema
for («з 11:00 до 14:00») becomes a new proposal, and no phrase is caught by the question. One test over
every state the record answers «так»: J-5 S3 (the first proposal), J-5 S10 (a proposal after a change),
J-5 S5 (the model asked «Коли?» in words). The owner's own phrases of the trace are the input, five in a row.
"""

from typing import Any

import pytest

from mamamemory import planning
from mamamemory.replies import Reply
from tests.model_leads_world import ADD_MEETING, World, call, calls, says, texts_of

TRACE = [  # the phrases of 2026-11-27 15:39–15:42 that each came back «Не зрозуміла правку»
    "відійдіть в 12-у годину, я не знаю, чи ми будемо годину, ми будемо більше, напевно, разом.",
    "Якщо ти не викинеш 12-ту годину в тексту. Там є 12-та година. Викинь!",
    "з 11:00 до 2:00 Шарлотта",
    "З 11:00 до 14:00 години запиши в неділю. Шарлотта.",
    "Так, неділя з 11-ї до 14-ї години. Подія — зустріч з Шарлоттою.",
]
LONGER = {
    "changes": [
        {
            "op": "calendar_add",
            "title": "Зустріч з Шарлоттою",
            "start": "2026-12-06T11:00",
            "end": "2026-12-06T14:00",
        }
    ]
}


def _propose(world: World, changes: dict[str, Any], text: str) -> Reply:
    world.model.then(calls(call("propose_changes", changes)), says("Записати?"))
    return world.say(text, None)


def j5_s3(world: World) -> Reply:
    return _propose(world, ADD_MEETING, "Додай зустріч з Шарлоттою в неділю об 11-й")


def j5_s10(world: World) -> Reply:
    first = j5_s3(world)
    world.model.then(calls(call("propose_changes", ADD_MEETING)), says("Записати?"))
    return world.say("назви це зустріччю з Шарлоттою", first.question)


def j5_s5(world: World) -> Reply:
    world.model.then(says("Коли зустріч з Шарлоттою?"))
    return world.say("Додай зустріч з Шарлоттою")


@pytest.mark.parametrize("state", [j5_s3, j5_s10, j5_s5], ids=["J-5 S3", "J-5 S10", "J-5 S5"])
def test_no_phrase_is_caught_by_the_plan_question(state: Any) -> None:
    world = World()
    shown = state(world)
    for phrase in TRACE:
        before = len(world.model.sent)
        shown = _propose(world, LONGER, phrase) if shown.question is None else _answer(world, shown, phrase)
        assert len(world.model.sent) > before, f"«{phrase}» did not reach the model"
        assert phrase in "\n".join(texts_of(world.last_sent())), "the model did not see the phrase"
        assert shown.text != planning.NOT_UNDERSTOOD_EDIT
        assert shown.plan is not None and "11:00–14:00" in shown.text, shown.text
    assert world.google()["calendar"] == [], "nothing is written without «так»"


def _answer(world: World, shown: Reply, phrase: str) -> Reply:
    world.model.then(calls(call("propose_changes", LONGER)), says("Записати?"))
    return world.say(phrase, shown.question)
