"""Contract tests of the slice rename-core (f11 S1, the tracer bullet): Seams 1–9 and I1–I4 of
`.engine/slices/rename-core.md`, J-2#AC-54 (the day card), AC-55, AC-65 (the question's wording).

Written by the builder (risk policy: the builder writes the contract tests, test first)."""

from datetime import UTC, datetime
from typing import Any

import pytest

from mamamemory import actions, recent, tools
from mamamemory.integrations.google_work import TaskItem
from mamamemory.integrations.store import InMemoryStore
from mamamemory.planning import schedule
from mamamemory.replies import CANNOT_TEXT, Card, CardItem, CardSection, Reply
from tests.rename_core_world import (
    APPENDED,
    NOW,
    OWNER_PHRASE,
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

QUESTION = "Змінити назву «{}» на «{}»?"
ONCE = "Змінити назву лише цього разу: «{}» на «{}»?"
DONE = "Змінила назву: «{}»."


def sam(**kw: Any) -> RenameGoogle:
    return RenameGoogle(events=[Ev("e16", SAM, at(16), at(17), **kw), Ev("e17", "ping Lutz", at(17), at(18))])


def rename(
    google: RenameGoogle,
    store: InMemoryStore,
    args: dict[str, Any],
    exchanges: list[dict[str, Any]] | None = None,
) -> Reply | None:
    return tool("rename").run(context(google, store, exchanges), args).reply


def answer(google: RenameGoogle, store: InMemoryStore, reply: Reply, said: str) -> Reply | None:
    assert reply.question is not None
    return actions.answer(session(), reply.question.id, said, store=store, calendar=work(google), now=NOW)


CARD = today_card_exchange(("16:00", SAM, "e16"), ("17:00", "ping Lutz", "e17"))


# ------------------------------------------------------------------ Seam 1: the tracer — the owner's phrase


def test_seam1_the_owners_phrase_renames_the_16_00_event_of_the_day_card_and_redraws_it() -> None:
    google = sam()
    app = RenameApp(google)
    status, shown = app.say("що в мене сьогодні?", ("calendar_list", {"period": "today"}))
    assert status == 200 and shown["card"]["source"]["kind"] == "agenda", shown
    cards = [{"card_id": "c1", "source": shown["card"]["source"]}]
    status, asked = app.say(OWNER_PHRASE, ("rename", {"at_time": "16:00", "append": APPENDED}), shown=cards)
    assert status == 200
    assert asked["text"] == QUESTION.format(SAM, f"{SAM}, {APPENDED}")
    assert asked["question"]["kind"] == "action" and asked["choices"] == ["так", "ні"]
    assert google.writes == []
    google.lag = {"e16": SAM}  # Google still lists the old title after the write
    status, done = app.answer(asked["question"], "так", shown=cards)
    assert status == 200, done
    assert done["text"] == DONE.format(f"{SAM}, {APPENDED}")
    assert google.event("e16").title == f"{SAM}, {APPENDED}"
    assert "card" not in done  # J-2#AC-54: no new card
    rows = [i for s in done["redraw"][0]["card"]["sections"] for i in s["items"]]
    assert ("16:00", f"{SAM}, {APPENDED}") in [(r["time"], r["text"]) for r in rows]


# ------------------------------------------------------------------ Seam 2 / I4: the card in the exchange


def _card(title: str, n: int) -> Card:
    rows = [
        CardItem(f"{h % 24:02d}:00", f"Подія номер {h} з довгою назвою для перевірки довжини", row_id=f"e{h}")
        for h in range(n)
    ]
    source = {
        "kind": "agenda",
        "start": "2026-12-02T09:30:00+01:00",
        "end": "2026-12-07T00:00:00+01:00",
        "title": title,
    }
    return Card(
        title,
        [
            CardSection("Середа, 2 грудня", rows),
            CardSection("Задачі без часу", [CardItem(None, "Finanzamt", row_id="t1")]),
        ],
        source=source,
    )


def test_seam2_I4_an_agenda_card_comes_back_from_the_exchange_in_the_contracts_shape_uncut() -> None:
    store = InMemoryStore()
    card = _card("На цей тиждень", 40)
    reply = Reply("x" * 3000, card=card)
    recent.remember(session(), store, "c", "що в мене на тиждень?", reply, NOW)
    kept = recent.exchanges(session(), store, "c")[0]["card"]
    assert kept["source"] == card.source
    assert [s["heading"] for s in kept["sections"]] == ["Середа, 2 грудня", "Задачі без часу"]
    assert kept["sections"][0]["rows"][39] == {
        "time": "15:00",
        "title": card.sections[0].items[39].text,
        "row_id": "e39",
    }
    assert kept["sections"][1]["rows"] == [{"time": None, "title": "Finanzamt", "row_id": "t1"}]


def test_seam2_a_card_of_the_wrong_shape_is_an_exchange_without_a_card() -> None:
    store = InMemoryStore()
    recent.remember(
        session(), store, "c", "що в мене сьогодні?", Reply("т", card=_card("На сьогодні", 1)), NOW
    )
    doc = store.get(session().account_id, recent.RECENT_PATH)
    assert doc is not None
    doc["items"][0]["card"] = {"source": "broken"}
    store.set(session().account_id, recent.RECENT_PATH, doc)
    got = recent.exchanges(session(), store, "c")
    assert len(got) == 1 and "card" not in got[0]


def test_seam2_a_reply_without_an_agenda_card_keeps_no_card() -> None:
    store = InMemoryStore()
    tasks_card, text = schedule.tasks_card([TaskItem("t1", "Купити мило")])
    recent.remember(session(), store, "c", "які в мене задачі?", Reply(text, card=tasks_card), NOW)
    assert "card" not in recent.exchanges(session(), store, "c")[0]


# ------------------------------------------------------------------ Seam 3 / I2: the title from Google, Q5


def test_seam3_the_question_takes_the_title_from_google_not_from_the_card_row() -> None:
    google = sam()
    google.event("e16").title = "Sam read doc"
    store = InMemoryStore()
    asked = rename(google, store, {"at_time": "16:00", "append": "слайди"}, [CARD])
    assert asked is not None and asked.text == QUESTION.format("Sam read doc", "Sam read doc, слайди")


def test_seam3_I2_title_changed_elsewhere_asks_again_and_the_old_yes_is_not_actual() -> None:
    google = sam()
    store = InMemoryStore()
    first = rename(google, store, {"at_time": "16:00", "append": "слайди"}, [CARD])
    assert first is not None
    google.event("e16").title = "Sam call"
    again = answer(google, store, first, "так")
    assert again is not None and again.text == QUESTION.format("Sam call", "Sam call, слайди")
    assert google.writes == []
    stale = answer(google, store, first, "так")
    assert stale is not None and stale.text == actions.NOT_ACTUAL and google.writes == []
    done = answer(google, store, again, "так")
    assert done is not None and done.text == DONE.format("Sam call, слайди")
    assert google.event("e16").title == "Sam call, слайди"


def test_seam3_a_stale_card_and_google_unchanged_the_first_yes_writes() -> None:
    google = sam()
    store = InMemoryStore()
    stale_card = today_card_exchange(("16:00", "Sam old title", "e16"))
    asked = rename(google, store, {"at_time": "16:00", "append": "слайди"}, [stale_card])
    assert asked is not None and asked.text == QUESTION.format(SAM, f"{SAM}, слайди")
    done = answer(google, store, asked, "так")
    assert done is not None and done.text == DONE.format(f"{SAM}, слайди")
    assert google.writes == [("patch_event", "e16", f"{SAM}, слайди")]


# ------------------------------------------------------------------ Seam 4: a recurring event


def test_seam4_a_recurring_occurrence_says_only_this_time_in_the_question_and_the_report() -> None:
    google = sam(recurring=True)
    store = InMemoryStore()
    asked = rename(google, store, {"at_time": "16:00", "append": "слайди"}, [CARD])
    assert asked is not None and asked.text == ONCE.format(SAM, f"{SAM}, слайди")
    done = answer(google, store, asked, "так")
    assert done is not None and done.text == f"Змінила назву (лише цього разу): «{SAM}, слайди»."
    assert google.writes == [("patch_event", "e16", f"{SAM}, слайди")]


# ------------------------------------------------------------------ Seam 5: the choice, the mixed set


def test_seam5_two_events_of_one_name_are_chosen_by_a_button_in_berlin_time_through_the_answer_route() -> (
    None
):
    google = RenameGoogle(
        events=[Ev("a", "Лікар", at(10), at(11)), Ev("b", "Лікар", at(9, day=4), at(10, day=4))]
    )
    app = RenameApp(google)
    status, asked = app.say(
        "перейменуй лікаря на стоматолог", ("rename", {"title": "лікар", "new_title": "стоматолог"})
    )
    assert status == 200 and asked["choices"] and len(asked["choices"]) == 2, asked
    label = next(c for c in asked["choices"] if "10:00" in c)
    status, confirm = app.answer(asked["question"], label)
    assert status == 200 and confirm["text"] == QUESTION.format("Лікар", "Стоматолог"), confirm
    assert google.writes == []


def test_seam5_a_task_and_an_event_of_one_name_answer_cannot_text_and_write_nothing() -> None:
    google = RenameGoogle(events=[Ev("a", "Лутц", at(10), at(11))], tasks=[TaskItem("t", "Лутц")])
    store = InMemoryStore()
    got = rename(google, store, {"title": "лутц", "append": "слайди"})
    assert got is not None and got.text == CANNOT_TEXT and got.question is None
    assert google.writes == [] and store.get(session().account_id, actions.ACTION_PATH) is None


# ------------------------------------------- Seam 6 (name-by-time): a time on any card shown


def _week_card() -> dict[str, Any]:
    """A week card recorded at NOW (Wednesday), one 16:00 row today."""
    exchange = today_card_exchange(("16:00", SAM, "e16"), title=schedule.HEADERS["week"])
    exchange["card"]["source"]["end"] = "2026-12-07T00:00:00+01:00"
    exchange["card"]["sections"][0]["heading"] = "Середа, 2 грудня"
    return exchange


EMPTY_AT = tools.EMPTY_AT.format("16:00")
NO_PLAN = tools.NO_PLAN.format("16:00")


@pytest.mark.parametrize(
    ("exchanges", "expected"),
    [
        ([today_card_exchange(("16:00", SAM, "e16"), day=3, title="На завтра")],
         f"Змінити назву (четвер, 16:00): «{SAM}» на «{SAM}, слайди»?"),
        ([_week_card()], f"Змінити назву (сьогодні, 16:00): «{SAM}» на «{SAM}, слайди»?"),
        ([today_card_exchange(("17:00", "ping Lutz", "e17"))], EMPTY_AT),
        ([today_card_exchange(("16:00", SAM, "e16"), ("16:00", "ping Lutz", "e17"))],
         f"Котру: «{SAM}» чи «ping Lutz»?"),
        ([today_card_exchange(("16:00", SAM, "e16"), day=1)],
         f"Змінити назву (вівторок, 16:00): «{SAM}» на «{SAM}, слайди»?"),
        ([], NO_PLAN),
        ([{"said": "x", "answered": "y", "at": NOW.isoformat()}], NO_PLAN),
    ],
    ids=["tomorrow", "week", "no-row", "two-rows", "yesterday", "no-exchange", "no-card"],
)  # fmt: skip
def test_seam6_a_time_on_a_shown_card_asks_by_the_row_or_says_why_not_and_writes_nothing(
    exchanges: list[dict[str, Any]], expected: str
) -> None:
    google = sam()
    store = InMemoryStore()
    got = rename(google, store, {"at_time": "16:00", "append": "слайди"}, exchanges)
    assert got is not None and got.text == expected
    assert google.writes == []


def test_seam6_the_turn_ends_on_rename_no_other_tool_runs() -> None:
    google = sam()
    app = RenameApp(google)
    status, got = app.say(
        "допиши до таски на 16:00 слайди", ("rename", {"at_time": "16:00", "append": "слайди"})
    )
    assert status == 200
    assert got["text"] == NO_PLAN
    assert got.get("question") is None
    assert [r.reply.text for r in app.ai.results] == [NO_PLAN]  # the rename tool itself ended the turn
    assert len(app.ai.contexts) == 1 and google.writes == []


# ------------------------------------------------------------------ Seam 8: via press, a stale card


def test_seam8_a_press_proposal_reports_renamed_from_to() -> None:
    google = RenameGoogle(tasks=[TaskItem("t", "Купити бульбу")])
    store = InMemoryStore()
    ctx = context(google, store)
    item = {"type": "task", "id": "t", "title": "Купити бульбу", "recurring": False}
    asked = actions.propose_rename(ctx, [item], "Купити картоплю", None, "press")
    assert asked.text == QUESTION.format("Купити бульбу", "Купити картоплю")  # J-2#AC-65
    done = answer(google, store, asked, "так")
    assert done is not None and done.text == "Перейменувала «Купити бульбу» на «Купити картоплю»."


def test_seam8_a_stale_day_card_gets_a_title_patch() -> None:
    source = {
        "kind": "agenda",
        "start": "2026-12-01T09:00:00+01:00",
        "end": "2026-12-02T00:00:00+01:00",
        "title": "На сьогодні",
    }
    found = schedule.stale_record(
        "c1", source, [("patch_event", "e16", {})], [("patch_event", "e16", {"title": "Нова назва"})]
    )
    assert found == {"card_id": "c1", "drop": [], "patch": {"e16": {"title": "Нова назва"}}}


def test_seam1_overlay_puts_the_new_title_on_a_lagging_reread() -> None:
    from zoneinfo import ZoneInfo

    tz = ZoneInfo("Europe/Berlin")
    item = work(sam()).list_agenda(at(1), at(23))[0]
    got = schedule.overlaid_events([item], [("patch_event", "e16", {"title": "Нова"})], at(1), at(23), tz)
    assert got[0].title == "Нова"


# ------------------------------------------------------------------ Seam 9: «ні, допиши Z»


def test_seam9_no_append_z_under_the_question_asks_again_about_the_same_item_without_the_model() -> None:
    google = sam()
    store = InMemoryStore()
    asked = rename(google, store, {"at_time": "16:00", "append": "розказати Сему"}, [CARD])
    assert asked is not None
    again = answer(google, store, asked, "ні, допиши подзвонити Лутцу")
    assert again is not None and again.text == QUESTION.format(SAM, f"{SAM}, подзвонити Лутцу")
    assert answer(google, store, asked, "так") == Reply(actions.NOT_ACTUAL)
    renamed = answer(google, store, again, "ні, перейменуй на обід з Семом")
    assert renamed is not None and renamed.text == QUESTION.format(SAM, "Обід з Семом")
    assert google.writes == []


@pytest.mark.parametrize(
    ("said", "new"),
    [
        ("ні, допиши подзвонити Лутцу", f"{SAM}, подзвонити Лутцу"),
        ("ні, дописати подзвонити Лутцу", f"{SAM}, подзвонити Лутцу"),
        ("Ні, додай до назви подзвонити Лутцу", f"{SAM}, подзвонити Лутцу"),
        ("ні, перейменуй на обід з Семом", "Обід з Семом"),
        ("ні, зміни назву на обід з Семом", "Обід з Семом"),
    ],
)
def test_seam9_every_verb_form_of_the_contract_asks_again_about_the_same_item(said: str, new: str) -> None:
    google = sam()
    store = InMemoryStore()
    asked = rename(google, store, {"at_time": "16:00", "append": "слайди"}, [CARD])
    assert asked is not None
    again = answer(google, store, asked, said)
    assert again is not None and again.text == QUESTION.format(SAM, new)
    assert google.writes == []


@pytest.mark.parametrize(
    "said",
    [
        "ні, на пʼятницю",
        "ні, додай задачу купити хліб",
        "ні, допиши",
        "ні, зміни на обід",
        "ні, додай слайди",
    ],
)
def test_seam9_other_no_phrases_drop_the_proposal_and_go_to_the_loop(said: str) -> None:
    google = sam()
    store = InMemoryStore()
    asked = rename(google, store, {"at_time": "16:00", "append": "слайди"}, [CARD])
    assert asked is not None
    assert answer(google, store, asked, said) is None
    assert store.get(session().account_id, actions.ACTION_PATH) is None and google.writes == []


def test_no_says_nothing_changed_and_a_gone_event_says_it_is_gone() -> None:
    google = sam()
    store = InMemoryStore()
    asked = rename(google, store, {"at_time": "16:00", "append": "слайди"}, [CARD])
    assert asked is not None
    no = answer(google, store, asked, "ні")
    assert no is not None and no.text == actions.NOTHING_CHANGED
    asked = rename(google, store, {"at_time": "16:00", "append": "слайди"}, [CARD])
    assert asked is not None
    google.gone.add("e16")
    gone = answer(google, store, asked, "так")
    assert gone is not None and gone.text == f"Вже немає «{SAM}».", gone


def test_a_google_failure_on_yes_says_failed_and_asks_the_same_question() -> None:
    google = sam()
    google.fail.add("e16")
    store = InMemoryStore()
    asked = rename(google, store, {"at_time": "16:00", "append": "слайди"}, [CARD])
    assert asked is not None
    failed = answer(google, store, asked, "так")
    assert failed is not None and failed.text.startswith(actions.FAILED)
    assert failed.text.endswith(QUESTION.format(SAM, f"{SAM}, слайди"))
    done = answer(google, store, failed, "так")
    assert done is not None and done.text == DONE.format(f"{SAM}, слайди")


# ------------------------------------------------------------------ AC-55, by name, «це»


def test_ac55_rename_a_task_by_name_asks_with_a_capital_first_letter() -> None:
    google = RenameGoogle(tasks=[TaskItem("t", "Купити бульбу")])
    store = InMemoryStore()
    asked = rename(google, store, {"title": "купити бульбу", "new_title": "купити картоплю"})
    assert asked is not None and asked.text == QUESTION.format("Купити бульбу", "Купити картоплю")
    assert google.writes == []
    done = answer(google, store, asked, "так")
    assert done is not None and done.text == DONE.format("Купити картоплю")
    assert google.task("t").title == "Купити картоплю"


def test_not_found_by_name_says_not_found_and_writes_nothing() -> None:
    google = RenameGoogle(tasks=[TaskItem("t", "Купити бульбу")])
    got = rename(google, InMemoryStore(), {"title": "купити слона", "append": "x"})
    assert got is not None and got.text.startswith("Не знайшла задачі чи події «купити слона».")


# ------------------------------------------------------------------ I1, I3


def test_I1_no_title_changes_before_yes_on_the_rename_question() -> None:
    google = sam()
    store = InMemoryStore()
    for said in ["повтори", "ні, допиши Z", "що?", "ні", "щось інше"]:
        asked = rename(google, store, {"at_time": "16:00", "append": "слайди"}, [CARD])
        assert asked is not None
        answer(google, store, asked, said)
    assert google.writes == [] and google.event("e16").title == SAM


def test_I1_yes_under_another_live_question_changes_no_title() -> None:
    google = RenameGoogle(events=[Ev("e16", SAM, at(16), at(17))], tasks=[TaskItem("t", "Купити бульбу")])
    store = InMemoryStore()
    renaming = rename(google, store, {"at_time": "16:00", "append": "слайди"}, [CARD])
    assert renaming is not None
    deleting = actions.propose(
        context(google, store), "delete_task", [{"id": "t", "title": "Купити бульбу", "due": ""}]
    )
    assert answer(google, store, renaming, "так") == Reply(actions.NOT_ACTUAL)
    assert deleting.question is not None
    actions.answer(session(), deleting.question.id, "так", store=store, calendar=work(google), now=NOW)
    assert [w for w in google.writes if w[0] in ("patch_event", "patch_task")] == []
    assert google.event("e16").title == SAM


@pytest.mark.parametrize(
    ("old", "args", "new"),
    [
        ("Зустріч з Lutz", {"append": "слайди"}, "Зустріч з Lutz, слайди"),
        ("Зустріч", {"append": "Розказати Сему про PA"}, "Зустріч, Розказати Сему про PA"),
        ("Зустріч", {"new_title": "обід з Lutz у Mensa"}, "Обід з Lutz у Mensa"),
        ("Зустріч", {"new_title": "«купити» хліб"}, "«Купити» хліб"),
        ("(без назви)", {"append": "розказати Сему"}, "розказати Сему"),
    ],
)
def test_I3_the_new_title_is_old_comma_x_unchanged_or_y_with_only_its_first_letter_capital(
    old: str, args: dict[str, str], new: str
) -> None:
    google = RenameGoogle(events=[Ev("e", "" if old == "(без назви)" else old, at(12), at(13))])
    store = InMemoryStore()
    asked = rename(google, store, {"at_time": "12:00", **args}, [today_card_exchange(("12:00", old, "e"))])
    assert asked is not None and asked.text == QUESTION.format(old, new), asked


def test_tool_context_gets_the_exchanges_the_loop_prompt_gets() -> None:
    google = sam()
    app = RenameApp(google)
    app.say("що в мене сьогодні?", ("calendar_list", {"period": "today"}))
    app.say("допиши до таски на 16:00 слайди", None)
    exchanges = app.ai.contexts[-1].exchanges
    assert exchanges and exchanges[-1]["card"]["sections"][0]["rows"][0]["row_id"] == "e16"


def test_now_is_wednesday_morning_in_berlin() -> None:
    assert NOW.astimezone(__import__("zoneinfo").ZoneInfo("Europe/Berlin")).hour == 9
    assert datetime(2026, 12, 2, tzinfo=UTC).weekday() == 2
