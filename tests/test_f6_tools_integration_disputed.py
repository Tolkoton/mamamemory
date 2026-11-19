"""Disputed integration test of the feature f6-tools: it depends on the question Q1 to the feature artifact
and is sealed after the planner's answer.

Written by the slice tester (mode block) from `.engine/architecture/feature/f6-tools.md` and the public
signatures, without the code.

Q1: «S1: `Tool.run(context, args)`, `context` = `{…, pending_action}` (`pending_action` — чинна пропозиція
для кроку 2 порядку, інакше `None`)» and step 2 of the routing order («ні, на п'ятницю о десятій» під
`action` — новий хід циклу з чинною пропозицією в контексті) against the sealed decision of S4 confirm-edit
(«ні, на …» розбирає `parse_when`, не цикл інструментів). Reading taken: step 2 never reaches the loop, so the
loop's context never carries a proposal; «ні, на …» under a move question gives a new move question with the
new time and changes nothing in Google.
"""

from typing import Any

from google.oauth2.credentials import Credentials

from mamamemory import tools
from mamamemory.access import Session
from mamamemory.integrations.ai import AI
from mamamemory.replies import Reply
from mamamemory.tools import ToolContext
from tests.confirm_edit_world import WhenAI, when
from tests.f6_tools_world import DOCTOR_TUE, NOW, F6App, StandInGoogle, action
from tests.test_one_task_http import SUB


def test_q1_no_on_with_a_new_time_is_a_new_question_without_a_loop_turn() -> None:
    ai = WhenAI(Reply("з інструментів"))
    google = StandInGoogle([], [DOCTOR_TUE])
    app = F6App(google, ai=ai)
    context = ToolContext(
        session=Session(account_id=SUB, google_credentials=lambda: Credentials("at-test")),
        text="перенеси лікаря на четвер о десятій",
        now=NOW,
        deadline=NOW.replace(year=2037),
        store=app.store,
        calendar=app.work,
        ai=AI(lambda: app.model, app.config),
        config=app.config,
        message_id="m-1",
        pending_action=None,
    )
    proposed = tools.TOOLS[[t.name for t in tools.TOOLS].index("calendar_edit")].run(
        context, {"title": "лікар", "new_start_local": "2036-11-13T10:00"}
    )
    assert proposed.reply is not None and proposed.reply.question is not None
    old: dict[str, Any] = {"kind": "action", "id": proposed.reply.question.id, "fingerprint": None}

    ai.when = when(day="2036-11-14", start_local="2036-11-14T10:00")
    reply = app.message("ні, на п'ятницю о десятій", "m-2", reply_to=old)

    question = action(reply)
    assert question["id"] != old["id"]
    assert "14 листопада" in reply["text"] and "10:00" in reply["text"]
    assert ai.run_tools_calls == []
    assert google.writes() == []
