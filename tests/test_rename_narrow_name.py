"""Contract tests of the slice rename-narrow-name (f11 S3a): Seams 1–5, hardest seams A–G and I1–I3 of
`.engine/slices/rename-narrow-name.md`, J-2#AC-58, AC-60, AC-62 (server side).

Written by the builder (risk policy: the builder writes the contract tests, test first); the behaviours are
`.engine/slices/rename-narrow-name.behaviors.md`."""

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, cast

import pytest

from mamamemory import actions, dataset, eval_run
from mamamemory.config import DEFAULT_MODELS, ModelChoice
from mamamemory.integrations.google_work import TaskItem
from mamamemory.integrations.store import InMemoryStore
from mamamemory.replies import Reply
from tests.rename_core_world import (
    NOW,
    SAM,
    Ev,
    RenameApp,
    RenameGoogle,
    at,
    context,
    session,
    today_card_exchange,
    tool,
    work,
)

ASK_APPEND = "Що дописати до «{}»?"
ASK_NEW_NAME = "Скажіть нову назву для «{}»."
EXAMPLE_APPEND = " Наприклад: «розказати Сему»."
EXAMPLE_NAME = " Наприклад: «Купити картоплю»."
DOCTOR = "Лікар"


class ParseAI:
    """The narrow model: each `generate_json` takes the next scripted answer (a dict, or an exception to
    raise)
    and records the call."""

    def __init__(self, *answers: dict[str, Any] | Exception) -> None:
        self.answers = list(answers)
        self.calls: list[tuple[str, str]] = []

    def generate_json(self, task_type: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((task_type, prompt))
        found = self.answers.pop(0) if self.answers else {"kind": "text"}
        if isinstance(found, Exception):
            raise found
        return found


def doctor() -> RenameGoogle:
    return RenameGoogle(events=[Ev("e-doc", DOCTOR, at(16), at(17))])


def rename(
    google: RenameGoogle,
    store: InMemoryStore,
    args: dict[str, Any],
    exchanges: list[dict[str, Any]] | None = None,
) -> Reply:
    found = tool("rename").run(context(google, store, exchanges), args).reply
    assert found is not None
    return found


def say(
    google: RenameGoogle, store: InMemoryStore, reply: Reply, said: str, ai: Any = None, now: datetime = NOW
) -> Reply | None:
    assert reply.question is not None
    return actions.answer(
        session(), reply.question.id, said, store=store, calendar=work(google), now=now, ai=ai or ParseAI()
    )


def current(store: InMemoryStore) -> dict[str, Any] | None:
    return store.get(session().account_id, actions.ACTION_PATH)


# ------------------------------------------------------------------ Seam 1: the narrow question


def test_b1_append_without_text_asks_what_to_add_with_cancel_and_ten_minutes() -> None:
    google, store = doctor(), InMemoryStore()
    asked = rename(google, store, {"title": "лікар", "ask": "append"})
    assert asked.text == ASK_APPEND.format(DOCTOR)
    assert asked.choices == ["Скасувати"]
    assert asked.question is not None and asked.question.expires_in_s == 600
    proposal = current(store)
    assert proposal is not None and proposal["stage"] == "rename_text"
    assert proposal["shown_at"] == NOW.isoformat()
    assert google.writes == []


def _later(seconds: int) -> datetime:
    return NOW + timedelta(seconds=seconds)


def test_b1_rename_without_text_and_by_this_asks_for_the_new_name() -> None:
    google, store = RenameGoogle(tasks=[TaskItem("t-pot", "Купити бульбу")]), InMemoryStore()
    asked = rename(google, store, {"title": "Купити бульбу", "ask": "new_title"})
    assert asked.text == ASK_NEW_NAME.format("Купити бульбу")
    assert asked.choices == ["Скасувати"]
    proposal = current(store)
    assert proposal is not None and proposal["stage"] == "rename_name"
    assert google.writes == []


def test_b2a_a_gone_or_completed_item_after_the_choice_gets_s1_texts_and_no_narrow_question() -> None:
    events = RenameGoogle(
        events=[Ev("e1", DOCTOR, at(16), at(17)), Ev("e2", DOCTOR, at(16, day=3), at(17, day=3))]
    )
    store = InMemoryStore()
    asked = rename(events, store, {"title": "лікар", "ask": "append"})
    assert asked.choices is not None and len(asked.choices) == 2
    events.gone.add("e1")
    picked = say(events, store, asked, asked.choices[0])
    assert picked is not None and picked.text == f"Вже немає «{DOCTOR}»."
    assert current(store) is None and events.writes == []
    tasks = RenameGoogle(tasks=[TaskItem("t1", "Купити бульбу"), TaskItem("t2", "Купити бульбу")])
    store = InMemoryStore()
    asked = rename(tasks, store, {"title": "купити бульбу", "ask": "new_title"})
    assert asked.choices is not None and len(asked.choices) == 2
    tasks.completed.add("t1")
    picked = say(tasks, store, asked, asked.choices[0])
    assert picked is not None and picked.text == "Вже виконано «Купити бульбу»."
    assert current(store) is None and tasks.writes == []


def test_b3_after_the_choice_comes_the_narrow_question_not_the_confirm() -> None:
    google = RenameGoogle(
        events=[Ev("e1", DOCTOR, at(16), at(17)), Ev("e2", DOCTOR, at(16, day=3), at(17, day=3))]
    )
    store = InMemoryStore()
    asked = rename(google, store, {"title": "лікар", "ask": "append"})
    assert asked.choices is not None and len(asked.choices) == 2
    picked = say(google, store, asked, asked.choices[1])
    assert picked is not None and picked.text == ASK_APPEND.format(DOCTOR)
    assert picked.choices == ["Скасувати"]
    proposal = current(store)
    assert proposal is not None and proposal["stage"] == "rename_text" and proposal["chosen"] == 1


def test_b4_a_text_wins_over_ask_and_no_text_without_a_valid_ask_is_no_subject() -> None:
    google, store = doctor(), InMemoryStore()
    asked = rename(google, store, {"title": "лікар", "ask": "append", "append": "взяти аналізи"})
    assert asked.text == f"Змінити назву «{DOCTOR}» на «{DOCTOR}, взяти аналізи»?"
    for args in ({"title": "лікар"}, {"title": "лікар", "ask": "щось"}, {"title": "лікар", "ask": ""}):
        store = InMemoryStore()
        result = tool("rename").run(context(google, store), args)
        assert result.summary == "no subject" and current(store) is None, args
    assert google.writes == []


SENTENCE = (
    "When she names the item but not the text — «допиши до лікаря», «додай щось до назви лікаря», "
    "«перейменуй задачу купити хліб», «зміни назву лікаря» — still call this tool, with no append and no "
    "new_title, and ask: "
    "append for adding to the title, new_title for a whole new title; the app asks her for the text."
)
ADD_TO = (
    "Whatever X is — «нотатки», a word, a note — «додай до <item> X» and «допиши X» add X to the title: "
    "this tool, never cannot_do."
)


def test_b5_the_declaration_has_ask_and_the_sentence_just_before_the_cannot_do_sentence() -> None:
    declared = tool("rename")
    assert declared.parameters_json_schema["properties"]["ask"] == {
        "type": "string",
        "enum": ["append", "new_title"],
        "description": (
            "Only when she did not say the text: «допиши до …» → append; «перейменуй …» → new_title"
        ),
    }
    assert declared.description.endswith(f"{SENTENCE} {ADD_TO}")


# ------------------------------------------------------------------ Seam 3: the parse function

ITEM = {"type": "event", "id": "e-doc", "title": DOCTOR}


def test_b6_stop_and_repeat_words_make_no_model_call_and_the_rest_asks_parse_rename() -> None:
    ai = ParseAI()
    for said in ("ні", "Ні, не треба", "не треба", "стоп", "нічого", "скасуй", "відміни", "Скасувати"):
        assert actions.parse_answer("rename_text", said, ITEM, NOW, ai=ai) == {"kind": "stop"}, said
    for said in ("повтори", "що?", "так", "добре", "повторіть", "ще раз", "не почула", "що ви сказали?"):
        assert actions.parse_answer("rename_name", said, ITEM, NOW, ai=ai) == {"kind": "repeat"}, said
    assert ai.calls == []
    actions.parse_answer("rename_text", "взяти аналізи", ITEM, NOW, ai=ai)
    assert ai.calls == [
        (
            "parse_rename",
            "Застосунок спитав людину: «Що дописати до «Лікар»?». Вона відповіла: «взяти аналізи».\n"
            "text — відповідь і є текст, який допишуть у кінець назви: будь-які слова, зокрема дія про "
            "людину "
            "(«розказати Сему», «подзвонити Вользі»), предмет чи нотатка — без дня й без часу.\n"
            "other — це не відповідь, а нове: питання («які в мене задачі?», «що в мене сьогодні?»), команда "
            "застосунку («видали …», «перенеси …», «познач …», «зміни …», «додай задачу …», «запиши …») чи "
            "фраза "
            "з днем або часом («Подзвонити Вольфу завтра», «о 15:00 зустріч з Феліксом»).\n"
            "Поверни лише kind.",
        )
    ]
    assert DEFAULT_MODELS["parse_rename"] == ModelChoice("gemini-3.8-flash", "low")


def test_I3_b7_the_text_loses_fillers_at_its_ends_and_keeps_her_case_and_marks() -> None:
    cases = {
        "е-е розказати Сему": "розказати Сему",
        "ну розказати Сему, е-е": "розказати Сему",
        "ну розказати Сему, е-е.": "розказати Сему",
        "Е-е… розказати Сему": "розказати Сему",
        "розказати Сему.": "розказати Сему",
        "розказати Сему!": "розказати Сему!",
        "розказати Сему…": "розказати Сему…",
        "розказати Сему...": "розказати Сему...",
        "розказати Ну Сему": "розказати Ну Сему",
        "  Ну, ЕМ, мм… Подзвонити Вользі, М-м.  ": "Подзвонити Вользі",
        "еее нотатки ее": "нотатки",
    }
    for said, text in cases.items():
        got = actions.parse_answer("rename_text", said, ITEM, NOW, ai=ParseAI({"kind": "text"}))
        assert got == {"kind": "text", "text": text}, said
    assert actions.parse_answer("rename_text", "е-е", ITEM, NOW, ai=ParseAI({"kind": "text"})) == {
        "kind": "repeat"
    }


def test_b8_a_new_command_or_question_is_other() -> None:
    for said in ("Подзвонити Вольфу завтра", "покажи документ", "що в мене сьогодні?"):
        got = actions.parse_answer("rename_name", said, ITEM, NOW, ai=ParseAI({"kind": "other"}))
        assert got == {"kind": "other"}, said


def test_b9_a_failed_or_odd_model_answer_takes_the_phrase_as_text_and_logs_the_type(
    capsys: pytest.CaptureFixture[str],
) -> None:
    for broken in (RuntimeError("down"), {"kind": "maybe"}, {}):
        got = actions.parse_answer("rename_text", "е-е взяти аналізи", ITEM, NOW, ai=ParseAI(broken))
        assert got == {"kind": "text", "text": "взяти аналізи"}, broken
    logged = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith("{")]
    assert {"event": "error", "kind": "ParseRenameFailed", "error": "RuntimeError"} in logged
    assert {"event": "error", "kind": "ParseRenameFailed", "error": "BadAnswer"} in logged
    assert all("аналіз" not in json.dumps(line, ensure_ascii=False) for line in logged)


# ------------------------------------------------------------------ Seam 4: the answer and the expiry


def test_b10_a_text_leads_to_s1s_confirm_with_a_new_question_and_writes_nothing() -> None:
    google, store = doctor(), InMemoryStore()
    asked = rename(google, store, {"title": "лікар", "ask": "append"})
    confirm = say(google, store, asked, "е-е взяти аналізи", ParseAI({"kind": "text"}))
    assert confirm is not None and confirm.text == f"Змінити назву «{DOCTOR}» на «{DOCTOR}, взяти аналізи»?"
    assert confirm.choices == ["так", "ні"]
    assert confirm.question is not None and asked.question is not None
    assert confirm.question.id != asked.question.id and confirm.question.expires_in_s is None
    tasks, store = RenameGoogle(tasks=[TaskItem("t-pot", "Купити бульбу")]), InMemoryStore()
    asked = rename(tasks, store, {"title": "купити бульбу", "ask": "new_title"})
    confirm = say(tasks, store, asked, "купити картоплю", ParseAI({"kind": "text"}))
    assert confirm is not None and confirm.text == "Змінити назву «Купити бульбу» на «Купити картоплю»?"
    assert google.writes == [] and tasks.writes == []
    done = say(tasks, store, confirm, "так")
    assert done is not None and done.text == "Змінила назву: «Купити картоплю»."


def test_b11_a_stop_word_or_the_cancel_button_ends_it_with_nothing_changed() -> None:
    google, store = doctor(), InMemoryStore()
    asked = rename(google, store, {"title": "лікар", "ask": "append"})
    ai = ParseAI()
    stopped = say(google, store, asked, "Ні, не треба", ai)
    assert stopped is not None and stopped.text == actions.NOTHING_CHANGED
    assert current(store) is None and ai.calls == []
    app = RenameApp(doctor())
    status, shown = app.say("допиши до лікаря", ("rename", {"title": "лікар", "ask": "append"}))
    assert status == 200 and shown["choices"] == ["Скасувати"] and shown["question"]["expires_in_s"] == 600
    status, done = app.answer(shown["question"], "Скасувати")
    assert status == 200 and done["text"] == actions.NOTHING_CHANGED
    assert app.google.writes == [] and google.writes == []


def test_b12_re_asks_never_end_it_each_carries_the_example_and_moves_shown_at() -> None:
    google, store = doctor(), InMemoryStore()
    asked = rename(google, store, {"title": "лікар", "ask": "append"})
    for n, said in enumerate(("що?", "так", "добре", "повтори", "ще раз"), start=1):
        again = say(google, store, asked, said, ParseAI(), now=_later(60 * n))
        assert again is not None and again.text == ASK_APPEND.format(DOCTOR) + EXAMPLE_APPEND, said
        assert again.question is not None and asked.question is not None
        assert again.question.id == asked.question.id and again.choices == ["Скасувати"]
        proposal = current(store)
        assert proposal is not None and proposal["shown_at"] == _later(60 * n).isoformat()
    confirm = say(google, store, asked, "взяти аналізи", ParseAI({"kind": "text"}), now=_later(400))
    assert confirm is not None and confirm.text == f"Змінити назву «{DOCTOR}» на «{DOCTOR}, взяти аналізи»?"
    assert google.writes == []


def _parsing(app: RenameApp, *kinds: str) -> ParseAI:
    """The app's model answers `parse_rename` from `kinds`, everything else as `ScriptAI` (the route)."""
    parse, route = ParseAI(*({"kind": k} for k in kinds)), app.ai.generate_json

    def generate_json(task_type: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        if task_type == "parse_rename":
            return parse.generate_json(task_type, prompt, schema)
        return route(task_type, prompt, schema)

    vars(app.ai)["generate_json"] = generate_json
    return parse


WOLF = "Подзвонити Вольфу завтра"


def test_b13_a_new_command_drops_the_question_and_the_loop_answers_it_as_without_one() -> None:
    app = RenameApp(doctor())
    parse = _parsing(app, "other")
    status, shown = app.say("допиши до лікаря", ("rename", {"title": "лікар", "ask": "append"}))
    assert status == 200
    status, got = app.say(WOLF, None, reply_to=shown["question"])
    plain = RenameApp(doctor())
    _, alone = plain.say(WOLF, None)
    assert status == 200 and got["text"] == alone["text"] and got.get("question") is None
    assert [c[0] for c in parse.calls] == ["parse_rename"]
    assert current(app.store) is None and app.google.writes == []
    assert app.google.event("e-doc").title == DOCTOR


def _at(app: RenameApp, seconds: int) -> None:
    cast(Any, app.client.app).state.now.at = _later(seconds)


def test_b14_I2_ten_minutes_after_the_last_showing_a_phrase_is_new_and_the_button_not_actual() -> None:
    app = RenameApp(doctor())
    _parsing(app, "text", "text")
    _, shown = app.say("допиши до лікаря", ("rename", {"title": "лікар", "ask": "append"}))
    _at(app, 599)
    status, got = app.say("взяти аналізи", None, reply_to=shown["question"])
    assert status == 200 and got["text"] == f"Змінити назву «{DOCTOR}» на «{DOCTOR}, взяти аналізи»?"
    late = RenameApp(doctor())
    parse = _parsing(late, "text")
    _, shown = late.say("допиши до лікаря", ("rename", {"title": "лікар", "ask": "append"}))
    _at(late, 600)
    status, got = late.say("взяти аналізи", None, reply_to=shown["question"])
    assert status == 200 and got.get("question") is None and parse.calls == []
    assert current(late.store) is None
    button = RenameApp(doctor())
    _, shown = button.say("допиши до лікаря", ("rename", {"title": "лікар", "ask": "append"}))
    _at(button, 600)
    status, got = button.answer(shown["question"], "Скасувати")
    assert status == 200 and got["text"] == actions.NOT_ACTUAL
    again = RenameApp(doctor())
    _parsing(again, "text")
    _, shown = again.say("допиши до лікаря", ("rename", {"title": "лікар", "ask": "append"}))
    _at(again, 500)
    again.say("що?", None, reply_to=shown["question"])
    _at(again, 1000)
    status, got = again.say("взяти аналізи", None, reply_to=shown["question"])
    assert got["text"] == f"Змінити назву «{DOCTOR}» на «{DOCTOR}, взяти аналізи»?"
    for each in (app, late, button, again):
        assert each.google.writes == []


def _speak(app: RenameApp, text: str, question_id: str) -> int:
    body = {"text": text, "part": 0, "question_id": question_id}
    status: int = app.client.post("/api/speak", json=body).status_code
    return status


def test_b15_a_live_speak_with_the_question_id_restarts_the_ten_minutes_and_nothing_else_does() -> None:
    app = RenameApp(doctor())
    _parsing(app, "text")
    _, shown = app.say("допиши до лікаря", ("rename", {"title": "лікар", "ask": "append"}))
    _at(app, 500)
    _speak(app, shown["text"], shown["question"]["id"])
    _at(app, 1000)
    status, got = app.say("взяти аналізи", None, reply_to=shown["question"])
    assert got["text"] == f"Змінити назву «{DOCTOR}» на «{DOCTOR}, взяти аналізи»?"
    other = RenameApp(doctor())
    parse = _parsing(other, "text")
    _, shown = other.say("допиши до лікаря", ("rename", {"title": "лікар", "ask": "append"}))
    _at(other, 500)
    _speak(other, shown["text"], "0" * 32 + ":9")
    _at(other, 650)
    _speak(other, shown["text"], shown["question"]["id"])
    _at(other, 660)
    status, got = other.say("взяти аналізи", None, reply_to=shown["question"])
    assert got.get("question") is None and parse.calls == [] and current(other.store) is None
    assert app.google.writes == [] and other.google.writes == []


def test_b16_only_the_narrow_question_carries_expires_in_s_and_a_reply_to_with_it_is_accepted() -> None:
    app = RenameApp(doctor())
    _parsing(app, "text")
    _, confirm = app.say(
        "допиши до лікаря взяти аналізи", ("rename", {"title": "лікар", "append": "аналізи"})
    )
    assert set(confirm["question"]) == {"kind", "id", "fingerprint"}
    _, shown = app.say("допиши до лікаря", ("rename", {"title": "лікар", "ask": "append"}))
    assert shown["question"]["expires_in_s"] == 600
    status, got = app.say("взяти аналізи", None, reply_to=shown["question"])
    assert status == 200 and got["text"] == f"Змінити назву «{DOCTOR}» на «{DOCTOR}, взяти аналізи»?"
    assert set(got["question"]) == {"kind", "id", "fingerprint"}


def test_b17_a_press_in_a_card_while_it_is_live_replaces_the_narrow_question() -> None:
    google = RenameGoogle(
        events=[Ev("e-doc", DOCTOR, at(16), at(17))], tasks=[TaskItem("t-pot", "Купити бульбу")]
    )
    app = RenameApp(google)
    parse = _parsing(app, "text")
    _, shown = app.say("допиши до лікаря", ("rename", {"title": "лікар", "ask": "append"}))
    body = {
        "task_id": "t-pot",
        "title": "Купити бульбу",
        "press": "complete",
        "conversation": app.conversation,
    }
    pressed = app.client.post("/api/task/press", json=body).json()
    assert pressed["text"].startswith("Позначити «Купити бульбу»")
    proposal = current(app.store)
    assert proposal is not None and proposal["kind"] == "complete_task"
    status, got = app.say("взяти аналізи", None, reply_to=shown["question"])
    assert got.get("question") is None and parse.calls == []
    assert google.writes == []


# ------------------------------------------------------------------ invariants


def test_I1_no_answer_under_a_narrow_question_writes_to_google() -> None:
    answers: list[tuple[str, dict[str, Any] | Exception, int]] = [
        ("взяти аналізи", {"kind": "text"}, 10),
        ("ні", {"kind": "text"}, 10),
        ("що?", {"kind": "text"}, 10),
        ("Подзвонити Вольфу завтра", {"kind": "other"}, 10),
        ("взяти аналізи", RuntimeError("down"), 10),
        ("взяти аналізи", {"kind": "text"}, 700),
    ]
    for said, model, seconds in answers:
        for ask in ("append", "new_title"):
            google, store = doctor(), InMemoryStore()
            asked = rename(google, store, {"title": "лікар", "ask": ask})
            say(google, store, asked, said, ParseAI(model), now=_later(seconds))
            assert google.writes == [], (said, ask)
    app = RenameApp(doctor())
    _, shown = app.say("допиши до лікаря", ("rename", {"title": "лікар", "ask": "append"}))
    app.answer(shown["question"], "Скасувати")
    assert app.google.writes == []


def test_I2_nothing_sent_at_or_after_ten_minutes_from_the_last_live_showing_is_the_answer() -> None:
    for seconds in (600, 601, 3600):
        google, store = doctor(), InMemoryStore()
        asked = rename(google, store, {"title": "лікар", "ask": "append"})
        ai = ParseAI({"kind": "text"})
        assert say(google, store, asked, "взяти аналізи", ai, now=_later(seconds)) is None
        assert ai.calls == [] and current(store) is None
    google, store = doctor(), InMemoryStore()
    asked = rename(google, store, {"title": "лікар", "ask": "append"})
    say(google, store, asked, "що?", ParseAI(), now=_later(590))
    assert say(google, store, asked, "Скасувати", ParseAI(), now=_later(1189)) is not None
    google, store = doctor(), InMemoryStore()
    asked = rename(google, store, {"title": "лікар", "ask": "append"})
    assert asked.question is not None
    actions.touch(session(), store, asked.question.id, _later(650))
    assert say(google, store, asked, "Скасувати", ParseAI(), now=_later(660)) is None


def test_b2_ac58_by_time_on_the_day_card_through_the_app_then_text_cancel_or_a_new_command() -> None:
    def started() -> tuple[RenameApp, dict[str, Any], list[dict[str, Any]], ParseAI]:
        app = RenameApp(
            RenameGoogle(events=[Ev("e16", SAM, at(16), at(17)), Ev("e17", "ping Lutz", at(17), at(18))])
        )
        parse = _parsing(app, "text", "other")
        _, card = app.say("що в мене сьогодні?", ("calendar_list", {"period": "today"}))
        cards = [{"card_id": "c1", "source": card["card"]["source"]}]
        status, shown = app.say(
            "допиши до таски на 16:00", ("rename", {"at_time": "16:00", "ask": "append"}), shown=cards
        )
        assert status == 200 and shown["text"] == ASK_APPEND.format(SAM)
        assert shown["choices"] == ["Скасувати"] and shown["question"]["expires_in_s"] == 600
        return app, shown, cards, parse

    app, shown, cards, _ = started()
    _, got = app.say("розказати Сему", None, reply_to=shown["question"], shown=cards)
    assert got["text"] == f"Змінити назву «{SAM}» на «{SAM}, розказати Сему»?"
    app, shown, cards, _ = started()
    _, got = app.answer(shown["question"], "Скасувати", shown=cards)
    assert got["text"] == actions.NOTHING_CHANGED
    app, shown, cards, parse = started()
    parse.answers = [{"kind": "other"}]
    _, got = app.say(WOLF, None, reply_to=shown["question"], shown=cards)
    assert got.get("question") is None and current(app.store) is None
    assert app.google.event("e16").title == SAM and app.google.writes == []


def test_b2_a_named_day_without_a_row_keeps_s1s_prefix_before_the_narrow_question() -> None:
    google, store = RenameGoogle(events=[Ev("e16", SAM, at(16), at(17))]), InMemoryStore()
    card = today_card_exchange(("16:00", SAM, "e16"))
    asked = rename(google, store, {"at_time": "16:00", "day": "2026-12-03", "ask": "append"}, [card])
    assert asked.text == f"У четвер о 16:00 нічого немає. {ASK_APPEND.format(SAM)}"
    assert asked.choices == ["Скасувати"]


# ------------------------------------------------------------------ eval: empty text, the answer kind


def test_b18_the_eval_judges_an_empty_text_and_the_narrow_answer_kind() -> None:
    loop = dataset.parse(
        {
            "id": "x-loop", "kind": "loop", "phrase": "допиши до лікаря", "source": "spike",
            "input": {"memory": None, "exchanges": [], "zone": "Europe/Berlin", "now": NOW.isoformat()},
            "expect": {
                "tool": "rename", "args_contain": {"ask": ["append"]}, "args_empty": ["append", "new_title"],
            },
        },
        "x",
    )  # fmt: skip
    empty = {"tool": "rename", "args": {"title": "лікар", "ask": "append"}}
    invented = {"tool": "rename", "args": {"title": "лікар", "ask": "append", "append": "щось"}}
    blank = {"tool": "rename", "args": {"title": "лікар", "ask": "append", "append": "  "}}
    assert eval_run.right(loop, eval_run.Outcome(empty, 1, None))
    assert not eval_run.right(loop, eval_run.Outcome(invented, 1, None))
    assert eval_run.right(loop, eval_run.Outcome(blank, 1, None))
    answer = dataset.parse(
        {
            "id": "x-answer", "kind": "rename_answer", "phrase": "е-е розказати Сему", "source": "spike",
            "input": {
                "stage": "rename_text", "item": {"title": SAM}, "zone": "Europe/Berlin",
                "now": NOW.isoformat(),
            },
            "expect": {"kind": "text", "text": "розказати Сему"},
        },
        "x",
    )  # fmt: skip
    assert eval_run.right(answer, eval_run.Outcome({"kind": "text", "text": "розказати Сему"}, 1, None))
    assert not eval_run.right(
        answer, eval_run.Outcome({"kind": "text", "text": "е-е розказати Сему"}, 1, None)
    )
    assert not eval_run.right(answer, eval_run.Outcome({"kind": "other"}, 1, None))
    ai = ParseAI({"kind": "text"})
    got = eval_run._STEPS["rename_answer"](answer, cast(Any, ai), cast(Any, None), NOW)
    assert got[0] == {"kind": "text", "text": "розказати Сему"} and ai.calls[0][0] == "parse_rename"
    assert "rename_answer" in eval_run.KINDS


def test_p_the_page_module_is_served_and_imported_by_the_app() -> None:
    app = RenameApp(doctor())
    served = app.client.get("/narrow.js")
    assert served.status_code == 200 and "javascript" in served.headers["content-type"]
    web = Path(__file__).resolve().parents[1] / "src" / "mamamemory" / "web"
    assert served.content == (web / "narrow.js").read_bytes()
    assert 'from "/narrow.js"' in (web / "app.js").read_text(encoding="utf-8")


def test_I3_fillers_set_apart_by_a_free_standing_ellipsis_go_with_it() -> None:
    for said in (
        "е-е … розказати Сему",
        "розказати Сему … е-е",
        "ну ... розказати Сему ... мм",
        "е-е, … розказати Сему",
    ):
        got = actions.parse_answer("rename_text", said, ITEM, NOW, ai=ParseAI({"kind": "text"}))
        assert got == {"kind": "text", "text": "розказати Сему"}, said


def test_ac60_through_the_app_the_new_name_question_then_the_confirm_and_no_write() -> None:
    google = RenameGoogle(tasks=[TaskItem("t-pot", "Купити бульбу")])
    app = RenameApp(google)
    _parsing(app, "text")
    status, shown = app.say(
        "перейменуй задачу купити бульбу", ("rename", {"title": "купити бульбу", "ask": "new_title"})
    )
    assert status == 200 and shown["text"] == ASK_NEW_NAME.format("Купити бульбу")
    assert shown["choices"] == ["Скасувати"] and shown["question"]["expires_in_s"] == 600
    status, got = app.say("купити картоплю", None, reply_to=shown["question"])
    assert status == 200 and got["text"] == "Змінити назву «Купити бульбу» на «Купити картоплю»?"
    assert google.writes == []
