"""Seams 3–5 of the slice model-leads through the app (`create_app`): `/api/message` goes to `lead.turn` under
`Config.lead`, `/api/plan/confirm` with a `lead-` plan goes to `lead.confirm`; answers to the old path's own
questions (a case after ＋) still go the old way."""

import dataclasses
from datetime import timedelta
from typing import Any, cast

from fastapi.testclient import TestClient

from mamamemory import assistant, cases, lead, walker
from mamamemory.http.app import create_app
from mamamemory.integrations.google_auth import GoogleAuth
from mamamemory.integrations.google_work import GoogleWork
from mamamemory.replies import Question
from tests.model_leads_world import (
    ADD_MEETING,
    World,
    call,
    calls,
    names_answered,
    names_called,
    says,
    texts_of,
    well_formed,
)

TOKEN = "walker-test-token"


class App:
    def __init__(self) -> None:
        self.world = World(config=dataclasses.replace(World().config, walker_token=TOKEN))
        world = self.world

        def calendar(session: Any, started: Any) -> GoogleWork:
            deadline = started + timedelta(seconds=20)
            return GoogleWork(world.memory, call_timeout_s=10, deadline=deadline, now=world.clock)

        app = create_app(
            world.config, world.store, GoogleAuth(world.config), world.clock, ai=world.ai, calendar=calendar
        )
        self.client = TestClient(app, base_url="https://testserver", follow_redirects=False)
        login = self.client.post("/walker/login", data={"token": TOKEN})
        assert login.status_code == 302, login.text
        self.n = 0

    def say(self, text: str, reply_to: dict[str, Any] | None = None) -> dict[str, Any]:
        self.n += 1
        body = {"text": text, "reply_to": reply_to, "message_id": f"m{self.n}", "conversation": "conv1"}
        answer = self.client.post("/api/message", json=body)
        assert answer.status_code == 200, answer.text
        return cast(dict[str, Any], answer.json())

    def press(self, reply: dict[str, Any]) -> dict[str, Any]:
        plan = reply["plan"]
        body = {"plan_id": plan["plan_id"], "fingerprint": plan["fingerprint"], "conversation": "conv1"}
        answer = self.client.post("/api/plan/confirm", json=body)
        assert answer.status_code == 200, answer.text
        return cast(dict[str, Any], answer.json())


def reply_to(reply: dict[str, Any]) -> dict[str, Any]:
    question = reply["question"]
    return {"kind": question["kind"], "id": question["id"], "fingerprint": question["fingerprint"]}


def test_seam3_two_phrases_through_the_app_share_the_history_from_the_store() -> None:
    app = App()
    app.world.task("Купити ліки")
    app.world.model.then(calls(call("help"), call("tasks_list")), says("Добре."))
    app.say("Що ти вмієш?")
    app.say("Дякую")
    sent = app.world.last_sent()
    assert "Що ти вмієш?" in "\n".join(texts_of(sent))
    assert sorted(names_called(sent)) == sorted(names_answered(sent)) == ["help", "tasks_list"]
    assert well_formed(sent)


def test_seam4_no_then_yes_through_the_app_writes_the_plan() -> None:
    app = App()
    app.world.model.then(calls(call("propose_changes", ADD_MEETING)), says("Записати?"))
    shown = app.say("Додай зустріч з Шарлоттою в неділю об 11-й")
    assert shown["plan"]["plan_id"].startswith("lead-") and "Записати?" in shown["text"]
    declined = app.say("ні", reply_to(shown))
    assert declined["text"] == "Добре, нічого не записую." and declined.get("state") == "ideal"
    assert "plan" not in declined or declined["plan"] is None
    done = app.say("так", reply_to(declined))
    assert "Шарлоттою" in done["text"]
    assert any("Шарлоттою" in row for row in app.world.google()["calendar"])


def test_seam5_press_through_the_app_writes_once() -> None:
    app = App()
    app.world.model.then(calls(call("propose_changes", ADD_MEETING)), says("Записати?"))
    shown = app.say("Додай зустріч з Шарлоттою в неділю об 11-й")
    first, second = app.press(shown), app.press(shown)
    assert len(app.world.google()["calendar"]) == 1
    assert first["text"] == second["text"] and "Шарлоттою" in first["text"]


def test_a_failed_phrase_through_the_app_is_the_failed_answer() -> None:
    app = App()
    app.world.model.then(says(""))
    reply = app.say("Привіт")
    assert reply.get("state") == "error"


def test_answers_to_the_old_paths_case_question_go_the_old_way(monkeypatch: Any) -> None:
    world = World()
    seen: list[str] = []
    monkeypatch.setattr(lead, "turn", lambda *a, **k: seen.append("lead"))
    monkeypatch.setattr(cases, "asked_text", lambda *a, **k: "Створити справу «Ремонт»?")
    world.model.then(says('{"intent": "other"}'))
    assistant.handle_message(
        world.session, "так", Question("case", "mat-1", None), ai=world.ai, calendar=world.work(),
        store=world.store, config=world.config, now=world.clock.at,
    )  # fmt: skip
    assert seen == []


def test_without_config_lead_the_old_path_answers(monkeypatch: Any) -> None:
    world = World(config=dataclasses.replace(World().config, lead=False))
    seen: list[str] = []
    monkeypatch.setattr(lead, "turn", lambda *a, **k: seen.append("lead"))
    world.model.then(says('{"intent": "help"}'))
    assistant.handle_message(
        world.session, "що ти вмієш?", None, ai=world.ai, calendar=world.work(), store=world.store,
        config=world.config, now=world.clock.at,
    )  # fmt: skip
    assert seen == []


def test_load_config_turns_the_lead_on() -> None:
    from mamamemory import real_eval

    config = real_eval.replay_config({})
    assert config.lead is True
    assert config.models["lead"].model == "gemini-4-hydrogen"
    assert walker.WALKER_ACCOUNT


def test_real_eval_counts_the_tokens_a_turn_spent_by_model() -> None:
    from mamamemory import real_eval

    before = {"gemini-4-hydrogen": [100, 10]}
    after = {"gemini-4-hydrogen": [350, 40], "gemini-3.5-flash-lite": [5, 1]}
    assert real_eval._spent(before, after) == {
        "gemini-4-hydrogen": [250, 30],
        "gemini-3.5-flash-lite": [5, 1],
    }
    assert real_eval._spent(None, after) is None
