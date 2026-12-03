"""Contract tests of rename-narrow-name (f11 S3a): Seams 1–4 on the server, the hardest seams A–D, F, G,
and I1–I3.

Written by the slice tester from the sealed contract `.engine/slices/rename-narrow-name.md` and the public
signatures, without the code (catch-up: the code exists). The world is
`tests/rename_narrow_contract_world.py`; `NOW` is Wednesday 2 December 2026, 9:30 Berlin (08:30Z). Every
expected text and title is written by hand from the contract.
"""

from datetime import timedelta
from typing import Any

import pytest

from mamamemory import actions, tools
from mamamemory.config import DEFAULT_MODELS, ModelChoice
from mamamemory.integrations.store import InMemoryStore
from mamamemory.replies import Question
from tests.rename_contract_world import (
    NOW,
    SAM,
    context,
    is_no_subject,
    question_of,
    run_rename,
    session,
    shown_card,
    tool,
)
from tests.rename_narrow_contract_world import (
    CANCEL,
    NOT_ACTUAL,
    NOTHING_CHANGED,
    POTATO,
    YES_NO,
    Model,
    NarrowApp,
    ReadGoogle,
    ask_append,
    ask_name,
    confirm,
    logged,
    narrow_append,
    narrow_name,
    potato_google,
    reply_to,
    sam_google,
)

ITEM = {"title": SAM}
SPIKE_SENTENCE = (
    "When she names the item but not the text — «допиши до лікаря», «додай щось до назви лікаря», "
    "«перейменуй задачу купити хліб», «зміни назву лікаря» — still call this tool, with no append and no "
    "new_title, and ask: "
    "append for adding to the title, new_title for a whole new title; the app asks her for the text."
)
TOLD = "розказати Сему"


def _parse(stage: str, text: str, model: Model, item: dict[str, Any] | None = None) -> dict[str, Any]:
    return actions.parse_answer(stage, text, item or ITEM, NOW, ai=model)


# ------------------------------------------------------------------ Seam 2: the tool


def test_seam2_the_rename_schema_gains_ask_with_its_two_values() -> None:
    ask = tool("rename").parameters_json_schema["properties"]["ask"]
    assert ask["type"] == "string"
    assert ask["enum"] == ["append", "new_title"]
    assert ask["description"] == (
        "Only when she did not say the text: «допиши до …» → append; «перейменуй …» → new_title"
    )


def test_seam2_the_spike_sentence_stands_just_before_the_last_cannot_do_sentence() -> None:
    description = next(t for t in tools.TOOLS if t.name == "rename").description
    assert SPIKE_SENTENCE in description
    after = description[description.index(SPIKE_SENTENCE) + len(SPIKE_SENTENCE) :].strip()
    assert after.startswith("Whatever X is — ")
    assert after.endswith("this tool, never cannot_do.")
    assert after.count("Whatever X is") == 1


def test_seam2_no_text_with_ask_proposes_the_narrow_question_and_stores_ask() -> None:
    for ask, stage, text in (
        ("new_title", "rename_name", ask_name(POTATO)),
        ("append", "rename_text", ask_append(POTATO)),
    ):
        google = potato_google()
        store = InMemoryStore()
        result = run_rename(context(google, store=store), title="купити бульбу", ask=ask)
        assert result.reply is not None, ask
        assert result.reply.text == text, ask
        assert result.reply.choices == [CANCEL], ask
        assert result.reply.question is not None, ask
        assert result.reply.question.kind == "action", ask
        assert result.reply.question.expires_in_s == 600, ask
        proposal = store.get(session().account_id, "actions/current")
        assert proposal is not None, ask
        assert proposal["kind"] == "rename", ask
        assert proposal["stage"] == stage, ask
        assert proposal["ask"] == ask, ask
        from datetime import datetime

        assert datetime.fromisoformat(str(proposal["shown_at"])) == NOW, ask
        assert google.writes == [], ask


def test_seam2_no_text_and_no_valid_ask_is_no_subject_as_today() -> None:
    for args in ({}, {"ask": "rename"}, {"ask": None}, {"ask": ""}):
        google = potato_google()
        result = run_rename(context(google), title="купити бульбу", **args)
        assert is_no_subject(result), args
        assert google.writes == [], args


def test_seam2_a_text_and_ask_together_the_text_wins() -> None:
    google = potato_google()
    result = run_rename(context(google), title="купити бульбу", append="килимок", ask="new_title")
    assert result.reply is not None
    assert result.reply.text == confirm(POTATO, "Купити бульбу, килимок")
    assert result.reply.choices == YES_NO
    google = potato_google()
    result = run_rename(context(google), title="купити бульбу", new_title="купити картоплю", ask="append")
    assert result.reply is not None
    assert result.reply.text == confirm(POTATO, "Купити картоплю")
    assert google.writes == []


# ------------------------------------------------------------------ Seam 1: the title from Google now


def test_seam1_the_title_in_the_narrow_question_is_read_from_google_now() -> None:
    google = potato_google()
    google.task("t-potato").title = "Купити бульбу і моркву"
    google.lag["t-potato"] = POTATO  # the list still answers the old title
    app = NarrowApp(google)
    asked = app.say(
        "перейменуй задачу купити бульбу", ("rename", {"title": "купити бульбу", "ask": "new_title"})
    )
    assert asked["text"] == ask_name("Купити бульбу і моркву")
    assert asked["choices"] == [CANCEL]


def test_seam1_gone_or_completed_at_the_read_answers_s1_texts_not_the_narrow_question() -> None:
    google = potato_google()
    assert isinstance(google, ReadGoogle)
    google.read_as["t-potato"] = "completed"
    app = NarrowApp(google)
    got = app.say(
        "перейменуй задачу купити бульбу", ("rename", {"title": "купити бульбу", "ask": "new_title"})
    )
    assert got["text"] == "Вже виконано «Купити бульбу»."
    assert got.get("choices") != [CANCEL]

    google2 = potato_google()
    assert isinstance(google2, ReadGoogle)
    google2.read_as["t-potato"] = "gone"
    app2 = NarrowApp(google2)
    got2 = app2.say(
        "перейменуй задачу купити бульбу", ("rename", {"title": "купити бульбу", "ask": "new_title"})
    )
    assert got2["text"] == "Вже немає «Купити бульбу»."
    assert got2.get("choices") != [CANCEL]
    assert google.writes == [] and google2.writes == []


# ------------------------------------------------------------------ Seam 3: the parse function


def test_seam3_stop_words_are_stop_without_a_model_call() -> None:
    for stage in ("rename_text", "rename_name"):
        for said in (
            "стоп",
            "ні",
            "не треба",
            "нічого",
            "скасуй",
            "відміни",
            "Скасувати",
            "ні, не треба",
            "Стоп!",
        ):
            model = Model()
            assert _parse(stage, said, model) == {"kind": "stop"}, (stage, said)
            assert model.parses == [], (stage, said)


def test_seam3_repeat_words_are_repeat_without_a_model_call() -> None:
    words = (
        "що?",
        "повтори",
        "так",
        "да",
        "добре",
        "повторіть",
        "ще раз",
        "не почула",
        "що ви сказали",
        "Так.",
    )
    for stage in ("rename_text", "rename_name"):
        for said in words:
            model = Model()
            assert _parse(stage, said, model) == {"kind": "repeat"}, (stage, said)
            assert model.parses == [], (stage, said)


def test_seam3_one_parse_rename_call_with_the_spike_prompt() -> None:
    model = Model()
    model.kinds = [{"kind": "text"}]
    assert _parse("rename_text", TOLD, model) == {"kind": "text", "text": TOLD}
    assert len(model.parses) == 1
    prompt, schema = model.parses[0]
    assert prompt == (
        "Застосунок спитав людину: «Що дописати до «Sam read doc, esg marking page»?». Вона відповіла: "
        "«розказати Сему».\n"
        "text — відповідь і є текст, який допишуть у кінець назви: будь-які слова, зокрема дія про людину "
        "(«розказати Сему», «подзвонити Вользі»), предмет чи нотатка — без дня й без часу.\n"
        "other — це не відповідь, а нове: питання («які в мене задачі?», «що в мене сьогодні?»), команда "
        "застосунку («видали …», «перенеси …», «познач …», «зміни …», «додай задачу …», «запиши …») чи фраза "
        "з днем або часом («Подзвонити Вольфу завтра», «о 15:00 зустріч з Феліксом»).\n"
        "Поверни лише kind."
    )
    assert schema["properties"]["kind"]["enum"] == ["text", "other"]

    model = Model()
    model.kinds = [{"kind": "text"}]
    assert _parse("rename_name", "купити картоплю", model, {"title": POTATO}) == {
        "kind": "text",
        "text": "купити картоплю",
    }
    assert model.parses[0][0].startswith(
        "Застосунок спитав людину: «Скажіть нову назву для «Купити бульбу».». Вона відповіла: "
        "«купити картоплю».\n"
        "text — відповідь і є нова назва: будь-які слова"
    )


def test_seam3_parse_rename_runs_on_flash_low() -> None:
    assert DEFAULT_MODELS["parse_rename"] == ModelChoice("gemini-3.8-flash", "low")


def test_seam3_other_is_other() -> None:
    for stage in ("rename_text", "rename_name"):
        model = Model()
        model.kinds = [{"kind": "other"}]
        assert _parse(stage, "Подзвонити Вольфу завтра", model) == {"kind": "other"}, stage


def test_seam3_a_failed_call_counts_as_text_without_fillers_and_is_logged(
    caplog: pytest.LogCaptureFixture, capsys: pytest.CaptureFixture[str]
) -> None:
    for answer in (RuntimeError("model down"), {"kind": "maybe"}, {}):
        model = Model()
        model.kinds = [answer]
        assert _parse("rename_text", "ну розказати Сему, е-е.", model) == {"kind": "text", "text": TOLD}, (
            answer
        )
    found = logged(caplog, capsys, "ParseRenameFailed")
    assert {"event": "error", "kind": "ParseRenameFailed", "error": "RuntimeError"} in found
    assert len([line for line in found if line.get("event") == "error"]) >= 3


# ------------------------------------------------------------------ Seam 4: labels and the question's field


def test_seam4_labels_give_cancel_while_the_narrow_question_is_current() -> None:
    app = NarrowApp(sam_google())
    narrow_append(app)
    assert actions.labels(session(), app.store) == [CANCEL]
    app2 = NarrowApp(potato_google())
    narrow_name(app2)
    assert actions.labels(session(), app2.store) == [CANCEL]


def test_seam4_expires_in_s_defaults_to_none_and_other_questions_keep_none() -> None:
    assert Question("action", "q-1", None).expires_in_s is None
    app = NarrowApp(sam_google())
    _, asked = narrow_append(app)
    assert question_of(asked)["expires_in_s"] == 600
    confirmed = app.say(TOLD, None, reply_to=reply_to(asked))
    assert confirmed["text"] == confirm(SAM, f"{SAM}, {TOLD}")
    assert question_of(confirmed).get("expires_in_s") is None


def test_seam4_stop_words_by_voice_end_it_with_nothing_changed() -> None:
    for said in ("ні, не треба", "скасуй", "Скасувати"):
        app = NarrowApp(sam_google())
        _, asked = narrow_append(app)
        got = app.say(said, None, reply_to=reply_to(asked))
        assert got["text"] == NOTHING_CHANGED, said
        assert app.proposal() is None, said
        assert app.model.parses == [], said
        assert app.google.writes == [], said


# ------------------------------------------------------------------ Seam A: the expiry at the boundary


def test_seamA_at_599_s_the_answer_counts_at_600_s_the_phrase_is_new() -> None:
    app = NarrowApp(sam_google())
    _, asked = narrow_append(app)
    app.at(599)
    got = app.say(TOLD, None, reply_to=reply_to(asked))
    assert got["text"] == confirm(SAM, f"{SAM}, {TOLD}")
    assert not app.told(TOLD)

    app = NarrowApp(sam_google())
    _, asked = narrow_append(app)
    app.at(600)
    got = app.say(TOLD, None, reply_to=reply_to(asked))
    assert app.told(TOLD)
    assert not str(got.get("text", "")).startswith("Змінити назву")
    assert app.proposal() is None
    assert app.google.writes == []


def test_seamA_a_reask_at_500_s_moves_the_count() -> None:
    app = NarrowApp(sam_google())
    _, asked = narrow_append(app)
    app.at(500)
    again = app.say("повтори", None, reply_to=reply_to(asked))
    assert again["text"] == ask_append(SAM, again=True)
    app.at(1000)
    got = app.say(TOLD, None, reply_to=reply_to(again))
    assert got["text"] == confirm(SAM, f"{SAM}, {TOLD}")
    assert not app.told(TOLD)


def test_seamA_speak_with_the_question_id_moves_the_count_another_id_does_not() -> None:
    app = NarrowApp(sam_google())
    _, asked = narrow_append(app)
    app.at(500)
    spoken = app.speak(asked["text"], question_of(asked)["id"])
    assert spoken.status_code == 200
    assert spoken.content == b"OggS:" + asked["text"].encode()
    assert app.shown_at() == NOW + timedelta(seconds=500)
    app.at(1000)
    got = app.say(TOLD, None, reply_to=reply_to(asked))
    assert got["text"] == confirm(SAM, f"{SAM}, {TOLD}")

    app = NarrowApp(sam_google())
    _, asked = narrow_append(app)
    app.at(500)
    for other in ("q-another", 123):
        spoken = app.speak(asked["text"], other)
        assert spoken.status_code == 200, other
        assert spoken.content == b"OggS:" + asked["text"].encode(), other
    assert app.speak(asked["text"], with_id=False).status_code == 200
    assert app.shown_at() == NOW
    app.at(1000)
    app.say(TOLD, None, reply_to=reply_to(asked))
    assert app.told(TOLD)
    assert app.proposal() is None
    assert app.google.writes == []


def test_seamA_speak_after_the_ten_minutes_does_not_revive_the_question() -> None:
    app = NarrowApp(sam_google())
    _, asked = narrow_append(app)
    app.at(650)
    assert app.speak(asked["text"], question_of(asked)["id"]).status_code == 200
    app.at(660)
    got = app.say(TOLD, None, reply_to=reply_to(asked))
    assert app.told(TOLD)
    assert not str(got.get("text", "")).startswith("Змінити назву")
    assert app.proposal() is None


def test_seamA_cancel_button_at_exactly_600_s_is_not_actual_and_at_599_s_ends_it() -> None:
    app = NarrowApp(sam_google())
    day, asked = narrow_append(app)
    app.at(600)
    assert app.answer(question_of(asked), CANCEL, shown_card(day))["text"] == NOT_ACTUAL

    app = NarrowApp(sam_google())
    day, asked = narrow_append(app)
    app.at(599)
    assert app.answer(question_of(asked), CANCEL, shown_card(day))["text"] == NOTHING_CHANGED
    assert app.proposal() is None


# ------------------------------------------------------------------ Seam B: AC-58 through the HTTP app


def test_seamB_ac58_the_narrow_question_with_cancel_and_ten_minutes() -> None:
    app = NarrowApp(sam_google())
    _, asked = narrow_append(app)
    assert asked["text"] == "Що дописати до «Sam read doc, esg marking page»?"
    assert asked["choices"] == [CANCEL]
    question = question_of(asked)
    assert question["expires_in_s"] == 600
    assert app.google.writes == []


def test_seamB_ac58_a_text_answer_leads_to_s1_question_and_writes_nothing() -> None:
    app = NarrowApp(sam_google())
    _, asked = narrow_append(app)
    app.model.kinds = [{"kind": "text"}]
    got = app.say(TOLD, None, reply_to=reply_to(asked))
    assert got["text"] == (
        "Змінити назву «Sam read doc, esg marking page» на «Sam read doc, esg marking page, розказати Сему»?"
    )
    assert got["choices"] == YES_NO
    assert question_of(got)["id"] != question_of(asked)["id"]
    assert len(app.model.parses) == 1
    assert app.google.writes == []


def test_seamB_ac58_cancel_button_changes_nothing() -> None:
    app = NarrowApp(sam_google())
    day, asked = narrow_append(app)
    got = app.answer(question_of(asked), CANCEL, shown_card(day))
    assert got["text"] == NOTHING_CHANGED
    assert app.proposal() is None
    assert app.google.writes == []


def test_seamB_ac58_a_new_command_is_answered_as_without_the_question() -> None:
    phrase = "Подзвонити Вольфу завтра"
    plain = NarrowApp(sam_google())
    plain.say("що в мене сьогодні?", ("calendar_list", {"period": "today"}))
    expected = plain.say(phrase, None)

    app = NarrowApp(sam_google())
    _, asked = narrow_append(app)
    app.model.kinds = [{"kind": "other"}]
    got = app.say(phrase, None, reply_to=reply_to(asked))
    assert app.told(phrase)
    for key in ("text", "choices", "question", "card"):
        assert got.get(key) == expected.get(key), key
    proposal = app.proposal()
    assert proposal is None or proposal.get("kind") != "rename"
    assert app.google.event("e-sam").title == SAM
    assert app.google.writes == []


# ------------------------------------------------------------------ Seam C: AC-60


def test_seamC_ac60_a_new_name_through_the_http_app() -> None:
    app = NarrowApp(potato_google())
    asked = narrow_name(app)
    assert asked["text"] == "Скажіть нову назву для «Купити бульбу»."
    assert asked["choices"] == [CANCEL]
    assert question_of(asked)["expires_in_s"] == 600
    assert app.google.writes == []
    app.model.kinds = [{"kind": "text"}]
    got = app.say("купити картоплю", None, reply_to=reply_to(asked))
    assert got["text"] == "Змінити назву «Купити бульбу» на «Купити картоплю»?"
    assert got["choices"] == YES_NO
    assert app.google.writes == []
    cancel = NarrowApp(potato_google())
    asked = narrow_name(cancel)
    assert cancel.answer(question_of(asked), CANCEL)["text"] == NOTHING_CHANGED
    assert cancel.google.writes == []


def test_seamC_a_press_in_a_card_ends_the_narrow_question() -> None:
    app = NarrowApp(potato_google())
    asked = narrow_name(app)
    pressed = app.press("t-potato", POTATO, "delete")
    proposal = app.proposal()
    assert proposal is None or proposal.get("stage") not in ("rename_text", "rename_name")
    # The page's reply_to is now the press's question (the newer reply).
    got = app.say("купити картоплю", None, reply_to=pressed.get("question"))
    assert not str(got.get("text", "")).startswith("Змінити назву")
    assert got.get("choices") != [CANCEL]
    # Nor under the old narrow reply_to.
    stale = app.say("купити картоплю", None, reply_to=reply_to(asked))
    assert not str(stale.get("text", "")).startswith("Змінити назву")
    assert app.model.parses == []
    assert app.google.writes == []


# ------------------------------------------------------------- Seam D: the classify call only when needed


def test_seamD_a_raising_classify_gives_s1_question_with_the_phrase_as_text() -> None:
    app = NarrowApp(sam_google())
    _, asked = narrow_append(app)
    app.model.kinds = [RuntimeError("model down")]
    got = app.say(TOLD, None, reply_to=reply_to(asked))
    assert got["text"] == confirm(SAM, f"{SAM}, {TOLD}")
    assert got["choices"] == YES_NO
    assert app.google.writes == []


# ------------------------------------------------------------------ Seam F: fillers


def test_seamF_fillers_go_capitals_and_inner_punctuation_stay() -> None:
    cases: list[tuple[str, str, dict[str, Any] | BaseException]] = [
        ("е-е розказати Сему", TOLD, {"kind": "text"}),
        ("ну розказати Сему, е-е", TOLD, {"kind": "text"}),
        ("ну розказати Сему, е-е.", TOLD, {"kind": "text"}),
        ("Е-е… розказати Сему", TOLD, {"kind": "text"}),
        ("розказати Сему.", TOLD, {"kind": "text"}),
        ("розказати Сему!", "розказати Сему!", {"kind": "text"}),
        ("розказати Сему…", "розказати Сему…", {"kind": "text"}),
        ("розказати Сему...", "розказати Сему...", {"kind": "text"}),
        ("розказати Ну Сему", "розказати Ну Сему", {"kind": "text"}),
        ("ну Розказати Сему, Вользі", "Розказати Сему, Вользі", {"kind": "text"}),
        ("ну розказати Сему, е-е.", TOLD, RuntimeError("model down")),
    ]
    for said, text, kind in cases:
        app = NarrowApp(sam_google())
        _, asked = narrow_append(app)
        app.model.kinds = [kind]
        got = app.say(said, None, reply_to=reply_to(asked))
        assert got["text"] == confirm(SAM, f"{SAM}, {text}"), said
        assert app.google.writes == [], said


def test_seamF_a_filler_alone_asks_again_with_the_example_and_proposes_nothing() -> None:
    for kind in ({"kind": "text"}, RuntimeError("model down")):
        app = NarrowApp(sam_google())
        _, asked = narrow_append(app)
        app.model.kinds = [kind]
        got = app.say("е-е", None, reply_to=reply_to(asked))
        assert got["text"] == ask_append(SAM, again=True), kind
        assert got["choices"] == [CANCEL], kind
        proposal = app.proposal()
        assert proposal is not None and proposal["stage"] == "rename_text", kind
        assert app.google.writes == [], kind


# ------------------------------------------------------------------ Seam G: re-asks never end it


def test_seamG_five_reasks_in_a_row_keep_the_question_and_move_shown_at() -> None:
    app = NarrowApp(potato_google())
    last = narrow_name(app)
    for n, said in enumerate(("що?", "так", "добре", "повтори", "що?"), start=1):
        app.at(140 * n)
        got = app.say(said, None, reply_to=reply_to(last))
        assert got["text"] == ask_name(POTATO, again=True), said
        assert got["choices"] == [CANCEL], said
        assert question_of(got)["expires_in_s"] == 600, said
        proposal = app.proposal()
        assert proposal is not None and proposal["stage"] == "rename_name", said
        assert app.shown_at() == NOW + timedelta(seconds=140 * n), said
        last = got
    assert app.model.parses == []
    app.at(700 + 140)
    got = app.say("купити картоплю", None, reply_to=reply_to(last))
    assert got["text"] == confirm(POTATO, "Купити картоплю")
    assert app.google.writes == []


# ------------------------------------------------------------------ the invariants


def test_I1_no_answer_under_a_narrow_question_writes_to_google() -> None:
    voice: list[tuple[str, Any, float]] = [
        (TOLD, {"kind": "text"}, 0),
        ("ні", None, 0),
        ("так", None, 0),
        ("Подзвонити Вольфу завтра", {"kind": "other"}, 0),
        (TOLD, RuntimeError("model down"), 0),
        (TOLD, {"kind": "text"}, 600),
        ("так", None, 600),
    ]
    for said, kind, at in voice:
        for start in ("append", "name"):
            google = sam_google() if start == "append" else potato_google()
            app = NarrowApp(google)
            asked = narrow_append(app)[1] if start == "append" else narrow_name(app)
            if kind is not None:
                app.model.kinds = [kind]
            app.at(at)
            app.say(said, None, reply_to=reply_to(asked))
            assert google.writes == [], (said, at, start)
    for at in (0, 599, 600):
        for start in ("append", "name"):
            google = sam_google() if start == "append" else potato_google()
            app = NarrowApp(google)
            asked = narrow_append(app)[1] if start == "append" else narrow_name(app)
            app.at(at)
            app.answer(question_of(asked), CANCEL)
            assert google.writes == [], (at, start)
    google = potato_google()
    app = NarrowApp(google)
    asked = narrow_name(app)
    app.press("t-potato", POTATO, "delete")
    app.say("так", None, reply_to=reply_to(asked))
    app.answer(question_of(asked), "так")
    assert google.writes == []
    assert google.task("t-potato").title == POTATO


def test_I2_after_ten_minutes_from_the_last_showing_nothing_is_the_answer() -> None:
    # The first showing, a phrase and the button at exactly 600 s, and long after.
    for at in (600, 900):
        app = NarrowApp(sam_google())
        _, asked = narrow_append(app)
        app.at(at)
        app.say(TOLD, None, reply_to=reply_to(asked))
        assert app.told(TOLD), at
        assert app.proposal() is None, at
        app = NarrowApp(sam_google())
        day, asked = narrow_append(app)
        app.at(at)
        assert app.answer(question_of(asked), CANCEL, shown_card(day))["text"] == NOT_ACTUAL, at
    # A stop word and a repeat word at 600 s are not taken either (rename_name).
    for said in ("ні", "так"):
        app = NarrowApp(potato_google())
        asked = narrow_name(app)
        app.at(600)
        got = app.say(said, None, reply_to=reply_to(asked))
        assert app.told(said), said
        assert got["text"] != ask_name(POTATO, again=True), said
        assert app.proposal() is None, said
    # After a re-ask at 300 s: 600 s later the phrase is new.
    app = NarrowApp(sam_google())
    _, asked = narrow_append(app)
    app.at(300)
    again = app.say("повтори", None, reply_to=reply_to(asked))
    app.at(900)
    app.say(TOLD, None, reply_to=reply_to(again))
    assert app.told(TOLD)
    assert app.proposal() is None
    # After a 🔊 with the id at 300 s: the button at 900 s is not actual.
    app = NarrowApp(sam_google())
    day, asked = narrow_append(app)
    app.at(300)
    assert app.speak(asked["text"], question_of(asked)["id"]).status_code == 200
    app.at(900)
    assert app.answer(question_of(asked), CANCEL, shown_card(day))["text"] == NOT_ACTUAL
    # A 🔊 at 600 s (no longer live) moves nothing: the phrase at 601 s is new.
    app = NarrowApp(sam_google())
    _, asked = narrow_append(app)
    app.at(600)
    app.speak(asked["text"], question_of(asked)["id"])
    app.at(601)
    got = app.say(TOLD, None, reply_to=reply_to(asked))
    assert app.told(TOLD)
    assert not str(got.get("text", "")).startswith("Змінити назву")
    assert app.google.writes == []


def test_I3_the_taken_text_never_begins_or_ends_with_a_filler() -> None:
    cases = [
        ("rename_text", "е-е розказати Сему", TOLD),
        ("rename_text", "розказати Сему е-е", TOLD),
        ("rename_text", "е-е … розказати Сему", TOLD),
        ("rename_text", "розказати Сему … е-е", TOLD),
        ("rename_text", "мм ... розказати Сему ... мм", TOLD),
        ("rename_text", "розказати Сему… ну", TOLD),
        ("rename_text", "НУ, ЕМ, розказати Сему, ЕЕ!", TOLD),
        ("rename_text", "Ну? розказати Сему", TOLD),
        ("rename_text", "еее... м-м, розказати Сему, ну, ну.", TOLD),
        ("rename_text", "Е-е, Розказати Сему, М-М?", "Розказати Сему"),
        ("rename_text", "ее е ем розказати Сему мм е-е ну", TOLD),
        ("rename_name", "е-е Купити картоплю, ну", "Купити картоплю"),
        ("rename_name", "Ем… купити картоплю…  е", "купити картоплю"),
    ]
    for stage, said, text in cases:
        for answer in ({"kind": "text"}, RuntimeError("model down")):
            model = Model()
            model.kinds = [answer]
            assert _parse(stage, said, model) == {"kind": "text", "text": text}, (stage, said, answer)
