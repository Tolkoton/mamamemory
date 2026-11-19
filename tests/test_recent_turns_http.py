"""Contract tests of the slice recent-turns over HTTP (Seam 3): `/api/message` and `/api/action/answer` with
`conversation`, the exchange written after the reply, the system the loop gets, and I2.

Written by the slice tester from the sealed contract `.engine/slices/recent-turns.md`, without the code.
The app runs over a fake Google; the loop is a recorded fake that answers by the phrase — a reply, silence,
or a real tool (`tasks_list`, `tasks_delete`) run on the real context it was given.
"""

from datetime import datetime
from typing import Any

from mamamemory import recent
from mamamemory.replies import Reply
from tests.confirm_core_world import FakeWork, task
from tests.recent_turns_world import (
    ABSENT,
    FAILED,
    FINANZAMT,
    HEADER_START,
    NOT_ACTUAL,
    NOW,
    RECENT,
    SOAP,
    WHICH,
    LoopAI,
    RecentApp,
    RecentStore,
)
from tests.test_one_task_http import SUB

CARD = Reply("Ваші задачі: Купити мило; aSXSA")


def finanzamt_app() -> RecentApp:
    """«витри це завдання» — the loop proposes to delete the one task «Finanzamt…» (real `tasks_delete`)."""
    google = FakeWork(tasks=[task("t-1", FINANZAMT)])
    ai = LoopAI({"витри це завдання": ("tasks_delete", {"title": FINANZAMT}), "видали його": None})
    return RecentApp(google, ai)


def soap_app() -> RecentApp:
    """«Покажи задачі» — the real `tasks_list` over one task «Купити мило»; «видали його» — a silent loop."""
    google = FakeWork(tasks=[task("t-1", SOAP)])
    ai = LoopAI({"Покажи задачі": ("tasks_list", {}), "видали його": None})
    return RecentApp(google, ai)


# --- what is written ------------------------------------------------------------------------------


def test_seam3_a_message_with_conversation_writes_its_phrase_and_the_reply_text_at_now() -> None:
    app = finanzamt_app()
    body = app.message("витри це завдання", conversation="c-1")
    assert body["question"]["kind"] == "action", body
    assert app.saved("c-1") == [("витри це завдання", body["text"])]
    [item] = recent.exchanges(app.session, app.store, "c-1")
    assert datetime.fromisoformat(item["at"]) == NOW


def test_seam3_the_yes_button_with_the_same_conversation_writes_yes_and_deleted() -> None:
    app = finanzamt_app()
    asked = app.message("витри це завдання", conversation="c-1")
    yes = app.button(asked["question"]["id"], "так", conversation="c-1")
    assert yes["text"].startswith(f"Видалила «{FINANZAMT}».")
    assert app.google.writes == [("delete_task", "t-1")]
    assert app.saved("c-1") == [("витри це завдання", asked["text"]), ("так", yes["text"])]


def test_seam3_a_failing_handle_message_writes_the_failed_reply() -> None:
    ai = LoopAI(default=RuntimeError("model down"), route_error=RuntimeError("model down"))
    app = RecentApp(ai=ai)
    body = app.message("витри це завдання", conversation="c-1")
    assert body["text"] == FAILED
    assert app.saved("c-1") == [("витри це завдання", FAILED)]


def test_seam3_a_failing_write_gives_the_client_the_same_reply() -> None:
    working = RecentApp(ai=LoopAI(default=CARD))
    expected = working.message("які в мене задачі?", conversation="c-1")
    assert working.saved("c-1") == [("які в мене задачі?", CARD.text)]
    for error in (RuntimeError("store down"), ValueError("bad"), OSError("io")):
        store = RecentStore()
        store.fail_transact = error
        failing = RecentApp(ai=LoopAI(default=CARD), store=store)
        assert failing.message("які в мене задачі?", conversation="c-1") == expected, error
        assert "transact" in store.touched, error


def test_seam3_written_with_the_flag_off_too() -> None:
    app = RecentApp(ai=LoopAI(default=CARD), flag=False)
    body = app.message("що в мене завтра?", conversation="c-1")
    assert app.ai.calls == []
    assert app.saved("c-1") == [("що в мене завтра?", body["text"])]


def test_seam3_the_message_id_of_the_message_is_the_one_remember_gets() -> None:
    app = RecentApp(ai=LoopAI(default=CARD))
    app.message("які в мене задачі?", conversation="c-1", message_id="m-7")
    app.message("які в мене задачі?", conversation="c-1", message_id="m-7")
    assert app.saved("c-1") == [("які в мене задачі?", CARD.text)]
    app.message("які в мене задачі?", conversation="c-1", message_id="m-8")
    assert app.saved("c-1") == [("які в мене задачі?", CARD.text)] * 2


def test_seam3_a_malformed_action_id_is_not_actual_and_not_written() -> None:
    app = RecentApp(ai=LoopAI(default=CARD))
    app.message("які в мене задачі?", conversation="c-1")
    body = app.button("not-an-action-id", "так", conversation="c-1")
    assert body["text"] == NOT_ACTUAL
    assert app.saved("c-1") == [("які в мене задачі?", CARD.text)]


def test_seam3_without_conversation_or_with_one_not_passing_client_id_nothing_is_written_or_read() -> None:
    bad: list[Any] = [ABSENT, None, "", " c-1", "з пробілом", 42, ["c-1"], {"id": "c-1"}]
    for value in bad:
        laid = value if isinstance(value, str) else "c-1"
        app = RecentApp(FakeWork(tasks=[task("t-1", SOAP)]), LoopAI(default=CARD))
        recent.remember(app.session, app.store, laid, "Покажи задачі", Reply("Ваші задачі: Купити мило"), NOW)
        app.message("видали його", conversation=value)
        app.button(app.propose_delete(SOAP), "так", conversation=value)
        assert app.saved(laid) == [("Покажи задачі", "Ваші задачі: Купити мило")], repr(value)
        assert HEADER_START not in app.ai.calls[0].system, repr(value)
        assert "Ваші задачі: Купити мило" not in app.ai.calls[0].system, repr(value)


def test_seam3_the_other_buttons_write_nothing_even_with_a_conversation_in_the_body() -> None:
    app = RecentApp(ai=LoopAI(default=CARD))
    app.message("які в мене задачі?", conversation="c-1")
    for url, body in (
        ("/api/plan/confirm", {"plan_id": "p-1", "fingerprint": "f-1"}),
        ("/api/case/confirm", {"material_id": "m-1"}),
        ("/api/clarify", {"clarify_id": "cl-1", "option": 1}),
        ("/api/document/answer", {"question_id": "q-1", "material_id": "f-1"}),
    ):
        app.client.post(url, json={**body, "conversation": "c-1"})
        assert app.saved("c-1") == [("які в мене задачі?", CARD.text)], url


# --- what the loop sees ---------------------------------------------------------------------------


def test_seam3_ac21_a_list_under_one_conversation_then_vydaly_yoho_under_another_has_no_exchanges() -> None:
    app = soap_app()
    shown = app.message("Покажи задачі", conversation="conv-A")
    assert SOAP in shown["text"], shown
    reply = app.message("видали його", conversation="conv-B")
    system = app.ai.calls[1].system
    assert app.ai.calls[1].user_text == "видали його"
    assert HEADER_START not in system and SOAP not in system and "Покажи задачі" not in system, system
    assert reply["text"] == WHICH and reply["question"] is None, reply
    assert app.google.writes == []


def test_seam3_two_messages_of_one_conversation_the_second_system_has_the_first_phrase_and_reply() -> None:
    app = soap_app()
    shown = app.message("Покажи задачі", conversation="conv-A")
    app.message("видали його", conversation="conv-A")
    system = app.ai.calls[1].system
    assert "[2026-11-09 10:07] Людина: «Покажи задачі»" in system, system
    assert f"[2026-11-09 10:07] Ти: «{shown['text']}»" in system, system


def test_seam3_message_then_yes_then_message_the_third_system_has_yes_and_deleted() -> None:
    app = finanzamt_app()
    asked = app.message("витри це завдання", conversation="conv-A")
    yes = app.button(asked["question"]["id"], "так", conversation="conv-A")
    app.message("видали його", conversation="conv-A")
    assert [c.user_text for c in app.ai.calls] == ["витри це завдання", "видали його"]
    system = app.ai.calls[1].system
    assert "Людина: «так»" in system, system
    assert f"Ти: «{yes['text']}»" in system and "Видалила «" in yes["text"], system


# --- I2 -------------------------------------------------------------------------------------------


class StoreBroke(Exception):
    pass


ERRORS: list[Exception] = [
    RuntimeError("store down"),
    ValueError("bad"),
    OSError("io"),
    KeyError("items"),
    TimeoutError(),
    StoreBroke("x"),
]
PHRASES = ["які в мене задачі?", "видали його", "ну не знаю"]
NOT_OF_THE_FORM: list[dict[str, Any]] = [
    {"conversation": "c-1", "items": "не список"},
    {"conversation": 7, "items": []},
    {"items": [1, 2]},
]


def run_all(app: RecentApp, conversation: Any) -> list[dict[str, Any]]:
    """Three phrases, then the «так» button on a proposal to delete «Купити мило»."""
    bodies = [app.message(text, conversation=conversation) for text in PHRASES]
    bodies.append(app.button(app.propose_delete(SOAP), "так", conversation=conversation))
    return bodies


def loop_app(store: RecentStore | None = None) -> RecentApp:
    ai = LoopAI({"які в мене задачі?": CARD, "видали його": None, "ну не знаю": None})
    return RecentApp(FakeWork(tasks=[task("t-1", SOAP)]), ai, store)


def test_I2_a_failing_read_or_write_of_the_exchanges_never_changes_the_reply() -> None:
    reference = loop_app()
    expected = run_all(reference, ABSENT)
    assert expected[1]["text"] == WHICH and expected[3]["text"].startswith(f"Видалила «{SOAP}»."), expected

    modes: list[tuple[str, Any]] = [(where, e) for where in ("get", "transact", "both") for e in ERRORS]
    modes += [("not of the form", document) for document in NOT_OF_THE_FORM]
    for where, what in modes:
        store = RecentStore()
        app = loop_app(store)
        if where == "not of the form":
            store.set(SUB, RECENT, what)
        else:
            recent.remember(app.session, store, "c-1", "Покажи задачі", CARD, NOW)
            store.fail_get = what if where in ("get", "both") else None
            store.fail_transact = what if where in ("transact", "both") else None
        got = run_all(app, "c-1")
        assert got == expected, (where, what)
        assert len(app.ai.calls) == len(reference.ai.calls), (where, what)
