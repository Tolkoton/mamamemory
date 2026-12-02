"""Contract tests of rename-core (f11 S1): Seams 1–9, I1–I4, the tool, the proposal path, the Google writes.

Written by the slice tester from the sealed contract `.engine/slices/rename-core.md` and the public
signatures, without the code (catch-up: the code exists). The world is `tests/rename_contract_world.py`;
`NOW` is Wednesday 2 December 2026, 9:30 Berlin (08:30Z). Every expected text and
title is written by hand from the contract.
"""

import copy
from collections.abc import Callable
from typing import Any

import pytest
import requests

from mamamemory import actions, recent
from mamamemory.errors import LoginExpired, MissingScopes
from mamamemory.integrations.ai import AI
from mamamemory.replies import Card, CardItem, CardSection, Reply
from mamamemory.tools import ToolResult
from tests.rename_contract_world import (
    CANNOT,
    NOT_ACTUAL,
    NOTHING_CHANGED,
    NOW,
    OWNER_PHRASE,
    SAM,
    TODAY_SOURCE,
    TOLD,
    TOMORROW_SOURCE,
    WEEK_SOURCE,
    YES_NO,
    YESTERDAY_TODAY_SOURCE,
    App,
    Body,
    Ev,
    Google,
    Task,
    berlin,
    context,
    exchange,
    is_no_subject,
    not_found,
    plain,
    question_of,
    rows_of,
    run_rename,
    session,
    shown_card,
    source,
    tool,
)
from tests.test_google_writes import google as http_google
from tests.test_one_task_google_work import Answer, body_of, path, query
from tests.test_one_task_google_work import work as http_work
from tests.test_one_task_planning import make_config
from tests.tools_loop_world import FakeClient, Recorder, call, scripted
from tests.tools_loop_world import answer as model_answer

EVENTS_PATH = "/calendar/v3/calendars/primary/events"


def answering(status: int) -> Callable[[requests.PreparedRequest], Answer]:
    def route(request: requests.PreparedRequest) -> Answer:
        return status, {"error": {"code": status, "message": "gone"}}

    return route


TASKS_PATH = "/tasks/v1/lists/@default/tasks"
YOGA = "Йога"
PATCHES = ("patch_event", "patch_task")


def yoga_at_16(**extra: Any) -> Google:
    return Google(events=[Ev("e-yoga", YOGA, berlin(16), berlin(17), **extra)])


def by_time(app: App, append: str = "килимок") -> tuple[Body, Body]:
    """«що в мене сьогодні?» → the day card, then «допиши до таски на 16:00 <append>» → the question."""
    day = app.say("що в мене сьогодні?", ("calendar_list", {"period": "today"}))
    asked = app.say(f"допиши до таски на 16:00 {append}", ("rename", {"at_time": "16:00", "append": append}))
    return day, asked


def title_writes(google: Google) -> list[tuple[str, str, str | None]]:
    return [w for w in google.writes if w[0] in PATCHES]


# ------------------------------------------------------------------ Seam 1: the owner's phrase


def test_seam1_owner_phrase_by_time_asks_writes_and_redraws_the_row() -> None:
    google = Google(events=[Ev("e-sam", SAM, berlin(16), berlin(16, 30))])
    app = App(google)
    day = app.say("що в мене сьогодні?", ("calendar_list", {"period": "today"}))
    assert ("16:00", SAM, "e-sam") in rows_of(day["card"])

    asked = app.say(OWNER_PHRASE, ("rename", {"at_time": "16:00", "append": TOLD}))
    new = "Sam read doc, esg marking page, розказати Сему про персональних асистентів"
    assert asked["text"] == (
        "Змінити назву «Sam read doc, esg marking page» на "
        "«Sam read doc, esg marking page, розказати Сему про персональних асистентів»?"
    )
    assert asked["choices"] == YES_NO
    assert google.writes == []

    google.lag["e-sam"] = SAM  # Google still answers the old title to a list after the write
    done = app.answer(question_of(asked), "так", shown_card(day))
    assert (
        done["text"]
        == "Змінила назву: «Sam read doc, esg marking page, розказати Сему про персональних асистентів»."
    )
    assert google.event("e-sam").title == new
    assert google.writes == [("patch_event", "e-sam", new)]
    assert done.get("card") is None
    entries = [e for e in done.get("redraw") or [] if e.get("card_id") == "c1"]
    assert len(entries) == 1, done
    at_16 = [row for row in rows_of(entries[0]["card"]) if row[0] == "16:00"]
    assert at_16 == [("16:00", new, "e-sam")]


# ------------------------------------------------------------------ Seam 2: the card kept in the exchange


def _long_week_reply() -> tuple[Reply, dict[str, Any]]:
    days = [
        "Середа, 2 грудня",
        "Четвер, 3 грудня",
        "Пʼятниця, 4 грудня",
        "Субота, 5 грудня",
        "Неділя, 6 грудня",
    ]
    sections = []
    expected_sections = []
    for d, heading in enumerate(days):
        items = []
        rows = []
        for h in range(8, 20, 2):
            title = f"Зустріч номер {d}-{h} щодо дуже довгої назви проєкту з багатьма словами"
            items.append(CardItem(f"{h:02d}:00", title, row_id=f"w-{d}-{h}"))
            rows.append({"time": f"{h:02d}:00", "title": title, "row_id": f"w-{d}-{h}"})
        sections.append(CardSection(heading, items))
        expected_sections.append({"heading": heading, "rows": rows})
    text = "\n".join(f"{i.time} {i.text}" for s in sections for i in s.items)
    assert len(text) > 1500
    reply = Reply(text, card=Card("На цей тиждень", sections, source=dict(WEEK_SOURCE)))
    return reply, {"source": dict(WEEK_SOURCE), "sections": expected_sections}


def _by_said(found: list[dict[str, Any]], said: str) -> dict[str, Any]:
    matching = [e for e in found if e.get("said") == said]
    assert len(matching) == 1, found
    return matching[0]


def test_seam2_today_and_long_week_cards_are_read_back_field_by_field_and_others_keep_no_card() -> None:
    from mamamemory.integrations.store import InMemoryStore

    kept = InMemoryStore()
    today = Reply(
        "На сьогодні:\n• 16:00 Йога",
        card=Card(
            "На сьогодні",
            [
                CardSection(
                    "Події",
                    [CardItem("16:00", YOGA, row_id="e-yoga"), CardItem("18:30", "Лікар", row_id="e-doc")],
                )
            ],
            source=dict(TODAY_SOURCE),
        ),
    )
    week, week_expected = _long_week_reply()
    tasks = Reply(
        "Задачі:\n• Купити ліки",
        card=Card(
            "Задачі в списку",
            [CardSection(None, [CardItem(None, "Купити ліки", task_id="t-1")])],
            source={"kind": "tasks"},
        ),
    )
    recent.remember(session(), kept, "conv", "що сьогодні?", today, NOW, "m-1")
    recent.remember(session(), kept, "conv", "що на тижні?", week, NOW, "m-2")
    recent.remember(session(), kept, "conv", "які задачі?", tasks, NOW, "m-3")
    found = recent.exchanges(session(), kept, "conv")

    assert _by_said(found, "що сьогодні?")["card"] == {
        "source": dict(TODAY_SOURCE),
        "sections": [
            {
                "heading": "Події",
                "rows": [
                    {"time": "16:00", "title": YOGA, "row_id": "e-yoga"},
                    {"time": "18:30", "title": "Лікар", "row_id": "e-doc"},
                ],
            }
        ],
    }
    assert _by_said(found, "що на тижні?")["card"] == week_expected
    assert "card" not in _by_said(found, "які задачі?")

    # A card of the wrong form in the stored document: the exchange is read without the key `card`.
    document = kept.get(session().account_id, recent.RECENT_PATH)
    assert document is not None
    broken = copy.deepcopy(document)
    spoiled = _spoil_cards(broken)
    assert spoiled > 0
    kept.set(session().account_id, recent.RECENT_PATH, broken)
    again = recent.exchanges(session(), kept, "conv")
    assert "card" not in _by_said(again, "що сьогодні?")


def _spoil_cards(node: Any) -> int:
    """Gives every stored `card` a wrong form (`sections` not a list); answers how many."""
    count = 0
    if isinstance(node, dict):
        if isinstance(node.get("card"), dict):
            node["card"] = {"source": dict(TODAY_SOURCE), "sections": "не список"}
            count += 1
        for value in node.values():
            count += _spoil_cards(value)
    elif isinstance(node, list):
        for value in node:
            count += _spoil_cards(value)
    return count


# ---------------------------------------------------- Seam 3: the title from Google, reread on «так»


def test_seam3_question_from_google_title_and_a_change_elsewhere_asks_again() -> None:
    google = Google(events=[Ev("e-yoga", "Йога з Анною", berlin(16), berlin(17))])
    google.lag["e-yoga"] = YOGA  # the card shows the old title
    app = App(google)
    day, asked = by_time(app)
    assert ("16:00", YOGA, "e-yoga") in rows_of(day["card"])
    assert asked["text"] == "Змінити назву «Йога з Анною» на «Йога з Анною, килимок»?"
    first = question_of(asked)

    google.event("e-yoga").title = "Йога з Анною і Олею"  # renamed elsewhere between the question and «так»
    again = app.answer(first, "так", shown_card(day))
    assert again["text"] == "Змінити назву «Йога з Анною і Олею» на «Йога з Анною і Олею, килимок»?"
    assert google.writes == []
    second = question_of(again)

    stale = app.answer(first, "так", shown_card(day))
    assert stale["text"] == NOT_ACTUAL
    assert google.writes == []

    done = app.answer(second, "так", shown_card(day))
    assert done["text"] == "Змінила назву: «Йога з Анною і Олею, килимок»."
    assert google.event("e-yoga").title == "Йога з Анною і Олею, килимок"
    assert google.writes == [("patch_event", "e-yoga", "Йога з Анною і Олею, килимок")]


def test_seam3_stale_card_but_no_change_since_the_question_first_yes_writes() -> None:
    google = Google(events=[Ev("e-yoga", "Йога з Анною", berlin(16), berlin(17))])
    google.lag["e-yoga"] = YOGA
    app = App(google)
    day, asked = by_time(app)
    assert asked["text"] == "Змінити назву «Йога з Анною» на «Йога з Анною, килимок»?"
    done = app.answer(question_of(asked), "так", shown_card(day))
    assert done["text"] == "Змінила назву: «Йога з Анною, килимок»."
    assert done.get("question") is None
    assert google.writes == [("patch_event", "e-yoga", "Йога з Анною, килимок")]


# ------------------------------------------------------------------ Seam 4: a recurring event


def test_seam4_recurring_instance_once_in_question_and_report_patch_by_instance_id() -> None:
    instance = "yoga-series_20261202T150000Z"
    google = Google(
        events=[
            Ev(instance, YOGA, berlin(16), berlin(17), recurring=True),
            Ev("yoga-series_20261209T150000Z", YOGA, berlin(16, day=9), berlin(17, day=9), recurring=True),
        ]
    )
    app = App(google)
    day, asked = by_time(app)
    assert asked["text"] == "Змінити назву лише цього разу: «Йога» на «Йога, килимок»?"
    assert asked["choices"] == YES_NO
    done = app.answer(question_of(asked), "так", shown_card(day))
    assert done["text"] == "Змінила назву (лише цього разу): «Йога, килимок»."
    assert google.writes == [("patch_event", instance, "Йога, килимок")]
    assert google.event("yoga-series_20261209T150000Z").title == YOGA


# ------------------------------------------------------------------ Seam 5: the choice and the mixed set


def test_seam5_two_events_of_one_title_labels_in_berlin_and_the_pressed_one_is_asked() -> None:
    google = Google(
        events=[
            Ev("e-thu", "Лікар", berlin(14, day=3), berlin(15, day=3)),
            Ev("e-fri", "Лікар", berlin(16, day=4), berlin(17, day=4)),
        ]
    )
    app = App(google)
    chosen = app.say(
        "перейменуй лікаря на Лікар Іванов", ("rename", {"title": "лікар", "new_title": "Лікар Іванов"})
    )
    question = question_of(chosen)
    labels = chosen.get("choices") or []
    assert len(labels) == 2, chosen
    assert all(label.startswith("Лікар — ") for label in labels), labels
    friday = [label for label in labels if "16:00" in label]
    thursday = [label for label in labels if "14:00" in label]
    assert len(friday) == 1 and len(thursday) == 1, labels
    assert not any("13:00" in label or "15:00" in label for label in labels), labels
    assert google.writes == []

    asked = app.answer(question, friday[0])
    assert asked["text"] == "Змінити назву «Лікар» на «Лікар Іванов»?"
    assert asked["choices"] == YES_NO
    done = app.answer(question_of(asked), "так")
    assert done["text"] == "Змінила назву: «Лікар Іванов»."
    assert google.writes == [("patch_event", "e-fri", "Лікар Іванов")]
    assert google.event("e-thu").title == "Лікар"


def test_seam5_task_and_event_of_one_title_is_exactly_cannot_text_and_nothing_written() -> None:
    google = Google(events=[Ev("e-lutz", "Лутц", berlin(16), berlin(17))], tasks=[Task("t-lutz", "Лутц")])
    app = App(google)
    got = app.say("перейменуй Лутц на Лутц Мюллер", ("rename", {"title": "Лутц", "new_title": "Лутц Мюллер"}))
    assert got["text"] == CANNOT
    assert got.get("question") is None
    assert google.writes == []


# ------------------------------------------------------------------ Seam 6: not today's card, not one row


NO_PLAN_16 = "Не бачу вище плану з 16:00. Спитайте «що в мене сьогодні?» і скажіть ще раз."
"""name-by-time NO_PLAN at 16:00, written by hand from that contract."""
EMPTY_AT_16 = (
    "У плані вище о 16:00 нічого немає. Скажіть усе ще раз із назвою, наприклад: «допиши до Standup нотатки»."
)
"""name-by-time EMPTY_AT at 16:00, written by hand from that contract."""


def test_seam6_the_cards_by_time_answer_as_name_by_time_says() -> None:
    """Superseded by name-by-time (f11 S2): every case but the row without row_id leaves NO_SUBJECT."""
    row = ("16:00", YOGA, "e-yoga")
    late_yesterday = source("На сьогодні", "2026-12-02T00:30:00+02:00", "2026-12-03T00:00:00+02:00")
    yoga_tuesday = "Змінити назву (вівторок, 16:00): «Йога» на «Йога, килимок»?"
    # name → (exchanges, extra arguments, expected text, expected choices; None — no question)
    cases: dict[str, tuple[list[dict[str, Any]], dict[str, Any], str, list[str] | None]] = {
        "tomorrow card": (
            [exchange(TOMORROW_SOURCE, row)],
            {},
            "Змінити назву (четвер, 16:00): «Йога» на «Йога, килимок»?",
            YES_NO,
        ),
        "week card": (
            [exchange(WEEK_SOURCE, row, heading="Середа, 2 грудня")],
            {},
            "Змінити назву (сьогодні, 16:00): «Йога» на «Йога, килимок»?",
            YES_NO,
        ),
        "no row at the time": ([exchange(TODAY_SOURCE, ("15:00", YOGA, "e-yoga"))], {}, EMPTY_AT_16, None),
        "two rows at the time": (
            [exchange(TODAY_SOURCE, row, ("16:00", "Лікар", "e-doc"))],
            {},
            "Котру: «Йога» чи «Лікар»?",
            [YOGA, "Лікар"],
        ),
        "yesterday's today card": ([exchange(YESTERDAY_TODAY_SOURCE, row)], {}, yoga_tuesday, YES_NO),
        "today card whose start is yesterday in Berlin": (
            [exchange(late_yesterday, row)],
            {},
            yoga_tuesday,
            YES_NO,
        ),
        "no card at all": ([plain(), plain()], {}, NO_PLAN_16, None),
        "no card, a title given too": ([plain()], {"title": YOGA}, NO_PLAN_16, None),
        "another day asked": (
            [exchange(TODAY_SOURCE, row)],
            {"day": "2026-12-03"},
            "У четвер о 16:00 нічого немає. Змінити назву (сьогодні, 16:00): «Йога» на «Йога, килимок»?",
            YES_NO,
        ),
    }
    for name, (exchanges, extra, text, choices) in cases.items():
        google = Google(
            events=[Ev("e-yoga", YOGA, berlin(16), berlin(17)), Ev("e-doc", "Лікар", berlin(16), berlin(17))]
        )
        result = run_rename(context(google, exchanges), at_time="16:00", append="килимок", **extra)
        assert result.reply is not None, name
        assert result.reply.text == text, (name, result)
        if choices is None:
            assert result.reply.question is None, (name, result)
        else:
            assert result.reply.question is not None and result.reply.question.kind == "action", name
            assert result.reply.choices == choices, (name, result)
        assert google.writes == [], name

    # «the one row has no row_id» stays CANNOT_TEXT (NO_SUBJECT)
    google = yoga_at_16()
    result = run_rename(
        context(google, [exchange(TODAY_SOURCE, ("16:00", YOGA, None))]), at_time="16:00", append="килимок"
    )
    assert is_no_subject(result), result
    assert google.writes == []


def test_seam6_a_card_of_the_wrong_form_in_the_exchanges_is_no_plan() -> None:
    row = {"time": "16:00", "title": YOGA, "row_id": "e-yoga"}
    wrong: dict[str, Any] = {
        "sections not a list": {"source": dict(TODAY_SOURCE), "sections": "x"},
        "no source": {"sections": [{"heading": None, "rows": [row]}]},
        "rows not a list": {"source": dict(TODAY_SOURCE), "sections": [{"heading": None, "rows": "x"}]},
        "a row not a dict": {
            "source": dict(TODAY_SOURCE),
            "sections": [{"heading": None, "rows": ["16:00 Йога"]}],
        },
        "card not a dict": "На сьогодні: 16:00 Йога",
    }
    for name, card in wrong.items():
        google = yoga_at_16()
        exchanges = [{"said": "що?", "answered": "картка", "at": NOW.isoformat(), "card": card}]
        result = run_rename(context(google, exchanges), at_time="16:00", append="килимок")
        assert result.reply is not None, name
        assert result.reply.text == NO_PLAN_16, (name, result)
        assert result.reply.question is None, (name, result)
        assert google.writes == [], name


def test_seam6_http_tomorrow_card_asks_with_the_day_and_writes_only_after_yes() -> None:
    google = Google(events=[Ev("e-swim", "Басейн", berlin(16, day=3), berlin(17, day=3))])
    app = App(google)
    day = app.say("що в мене завтра?", ("calendar_list", {"period": "tomorrow"}))
    assert ("16:00", "Басейн", "e-swim") in rows_of(day["card"])
    got = app.say("допиши до таски на 16:00 рушник", ("rename", {"at_time": "16:00", "append": "рушник"}))
    assert got["text"] == "Змінити назву (четвер, 16:00): «Басейн» на «Басейн, рушник»?"
    assert got["choices"] == YES_NO
    assert google.writes == []
    done = app.answer(question_of(got), "так", shown_card(day))
    assert done["text"] == "Змінила назву (четвер): «Басейн, рушник»."
    assert google.writes == [("patch_event", "e-swim", "Басейн, рушник")]


def test_seam6_the_loop_ends_on_no_plan_and_runs_no_tool_after_rename() -> None:
    google = Google(events=[Ev("e-yoga", YOGA, berlin(16, day=3), berlin(17, day=3))])
    recorder = Recorder()
    other = recorder.tool("tasks_add", ToolResult(Reply("Додати задачу «килимок»?"), "proposed"))
    client = FakeClient(
        scripted(
            model_answer(
                call("rename", {"at_time": "16:00", "append": "килимок"}, "call-1"),
                call("tasks_add", {}, "call-2"),
            ),
            model_answer(call("tasks_add", {}, "call-3")),
        )
    )
    ai = AI(lambda: client, make_config())
    ctx = context(google, [plain()], ai=ai)
    reply = ai.run_tools("tools", "system", "допиши до таски на 16:00 килимок", [tool("rename"), other], ctx)
    assert reply is not None
    assert reply.text == NO_PLAN_16
    assert reply.question is None
    assert recorder.runs == []
    assert len(client.models.sent) == 1
    assert google.writes == []


def test_by_time_today_card_one_row_is_the_subject_day_today_and_start_in_the_calendar_zone() -> None:
    row = ("16:00", YOGA, "e-yoga")
    early_today = source("На сьогодні", "2026-12-01T23:30:00+00:00", "2026-12-02T23:00:00+00:00")
    cases: dict[str, tuple[list[dict[str, Any]], dict[str, Any]]] = {
        "today card": ([exchange(TODAY_SOURCE, row)], {}),
        "today card, day today": ([exchange(TODAY_SOURCE, row)], {"day": "2026-12-02"}),
        "start written in UTC, today in Berlin": ([exchange(early_today, row)], {}),
        "other rows at other times": ([exchange(TODAY_SOURCE, ("10:00", "Пошта", "e-post"), row)], {}),
    }
    for name, (exchanges, extra) in cases.items():
        google = Google(
            events=[Ev("e-yoga", YOGA, berlin(16), berlin(17)), Ev("e-post", "Пошта", berlin(10), berlin(11))]
        )
        result = run_rename(context(google, exchanges), at_time="16:00", append="килимок", **extra)
        assert result.reply is not None, name
        assert result.reply.text == "Змінити назву «Йога» на «Йога, килимок»?", (name, result)
        assert result.reply.question is not None and result.reply.question.kind == "action", name
        assert result.reply.choices == YES_NO, name
        assert google.writes == [], name


def test_by_time_the_newest_card_of_the_last_three_exchanges_is_read() -> None:
    def world() -> tuple[Google, App]:
        google = Google(
            events=[
                Ev("e-yoga", YOGA, berlin(16), berlin(17)),
                Ev("e-swim", "Басейн", berlin(16, day=3), berlin(17, day=3)),
            ]
        )
        return google, App(google)

    rename_step = ("rename", {"at_time": "16:00", "append": "килимок"})

    google, app = world()  # today, then tomorrow: the newest is tomorrow's
    app.say("що в мене сьогодні?", ("calendar_list", {"period": "today"}))
    app.say("а завтра?", ("calendar_list", {"period": "tomorrow"}))
    got = app.say("допиши до таски на 16:00 килимок", rename_step)
    assert got["text"] == "Змінити назву (четвер, 16:00): «Басейн» на «Басейн, килимок»?"
    assert google.writes == []

    google, app = world()  # tomorrow, then today: the newest is today's
    app.say("що в мене завтра?", ("calendar_list", {"period": "tomorrow"}))
    app.say("а сьогодні?", ("calendar_list", {"period": "today"}))
    got = app.say("допиши до таски на 16:00 килимок", rename_step)
    assert got["text"] == "Змінити назву «Йога» на «Йога, килимок»?"

    google, app = world()  # today's card, then two exchanges: still among the last three
    app.say("що в мене сьогодні?", ("calendar_list", {"period": "today"}))
    app.say("що ти вмієш?", ("help", {}))
    app.say("що ти вмієш?", ("help", {}))
    got = app.say("допиши до таски на 16:00 килимок", rename_step)
    assert got["text"] == "Змінити назву «Йога» на «Йога, килимок»?"

    google, app = world()  # today's card, then three exchanges: out of the last three
    app.say("що в мене сьогодні?", ("calendar_list", {"period": "today"}))
    for _ in range(3):
        app.say("що ти вмієш?", ("help", {}))
    got = app.say("допиши до таски на 16:00 килимок", rename_step)
    assert got["text"] == NO_PLAN_16 and got.get("question") is None
    assert google.writes == []


# ------------------------------------------------------------------ by title


def test_by_title_nothing_found_says_so_with_the_title() -> None:
    google = yoga_at_16()
    result = run_rename(context(google), title="Басейн", append="рушник")
    assert result.reply is not None
    assert result.reply.text == not_found("Басейн")
    assert google.writes == []


def test_by_title_a_task_is_asked_and_renamed_through_patch_task() -> None:
    google = Google(tasks=[Task("t-meds", "Купити ліки")])
    app = App(google)
    asked = app.say(
        "допиши до купити ліки аптека на розі",
        ("rename", {"title": "купити ліки", "append": "аптека на розі"}),
    )
    assert asked["text"] == "Змінити назву «Купити ліки» на «Купити ліки, аптека на розі»?"
    assert asked["choices"] == YES_NO
    done = app.answer(question_of(asked), "так")
    assert done["text"] == "Змінила назву: «Купити ліки, аптека на розі»."
    assert google.writes == [("patch_task", "t-meds", "Купити ліки, аптека на розі")]
    assert google.task("t-meds").title == "Купити ліки, аптека на розі"


def test_by_title_two_tasks_of_one_title_are_a_choice_not_a_write() -> None:
    google = Google(tasks=[Task("t-1", "Подзвонити Лутцу"), Task("t-2", "Подзвонити Лутцу")])
    app = App(google)
    got = app.say("перейменуй подзвонити Лутцу", ("rename", {"title": "Подзвонити Лутцу", "append": "о 18"}))
    question_of(got)
    assert len(got.get("choices") or []) == 2, got
    assert not got["text"].startswith("Змінити назву"), got
    assert google.writes == []


def test_both_append_and_new_title_empty_is_no_subject() -> None:
    for args in ({"title": YOGA}, {"title": YOGA, "append": "", "new_title": ""}):
        google = yoga_at_16()
        result = run_rename(context(google), **args)
        assert is_no_subject(result), (args, result)
        assert google.writes == []


def test_rename_is_in_the_register_with_its_five_arguments() -> None:
    # Superseded by rename-narrow-name Seam 2: the schema gains `ask` (six arguments now).
    found = tool("rename")
    properties = found.parameters_json_schema.get("properties", {})
    assert set(properties) == {"title", "at_time", "day", "append", "new_title", "ask"}


def test_the_tool_context_gets_the_same_exchanges_as_the_loop() -> None:
    google = yoga_at_16()
    app = App(google)
    app.say("що в мене сьогодні?", ("calendar_list", {"period": "today"}))
    before = recent.exchanges(session(), app.store, app.conversation)
    assert any("card" in e for e in before)
    app.say("допиши до таски на 16:00 килимок", ("rename", {"at_time": "16:00", "append": "килимок"}))
    assert list(app.loop.contexts[-1].exchanges) == before


# ------------------------------------------------------------------ the answer path


def test_no_under_the_question_changes_nothing() -> None:
    google = yoga_at_16()
    app = App(google)
    day, asked = by_time(app)
    got = app.answer(question_of(asked), "ні", shown_card(day))
    assert got["text"] == NOTHING_CHANGED
    assert google.writes == []


def test_gone_or_completed_at_the_question_has_no_proposal() -> None:
    google = Google(
        events=[Ev("e-yoga", YOGA, berlin(16), berlin(17))],
        tasks=[Task("t-meds", "Купити ліки"), Task("t-milk", "Купити молоко")],
        gone={"e-yoga", "t-milk"},
        completed={"t-meds"},
    )
    app = App(google)
    ctx = context(google, store=app.store)
    event_item = {
        "type": "event",
        "id": "e-yoga",
        "title": YOGA,
        "start": berlin(16).isoformat(),
        "end": berlin(17).isoformat(),
        "recurring": False,
    }
    meds = {"type": "task", "id": "t-meds", "title": "Купити ліки", "recurring": False}
    milk = {"type": "task", "id": "t-milk", "title": "Купити молоко", "recurring": False}
    for item, expected in (
        (event_item, "Вже немає «Йога»."),
        (meds, "Вже виконано «Купити ліки»."),
        (milk, "Вже немає «Купити молоко»."),
    ):
        reply = actions.propose_rename(ctx, [item], "Нова назва", None, "voice")
        assert reply.text == expected, item
        assert reply.question is None, item
    assert google.writes == []


def test_yes_when_google_answers_gone_on_the_write_is_already_gone() -> None:
    google = Google(
        events=[Ev("e-yoga", YOGA, berlin(16), berlin(17))], tasks=[Task("t-meds", "Купити ліки")]
    )
    app = App(google)
    day, asked = by_time(app)
    google.vanish.add("e-yoga")
    got = app.answer(question_of(asked), "так", shown_card(day))
    assert got["text"] == "Вже немає «Йога»."

    task_asked = app.say("допиши до ліки аптека", ("rename", {"title": "купити ліки", "append": "аптека"}))
    google.vanish.add("t-meds")
    got = app.answer(question_of(task_asked), "так")
    assert got["text"] == "Вже немає «Купити ліки»."


def test_google_failure_on_yes_is_failed_and_the_question_again() -> None:
    google = yoga_at_16()
    app = App(google)
    day, asked = by_time(app)
    google.fail.add("e-yoga")
    got = app.answer(question_of(asked), "так", shown_card(day))
    assert got["text"].startswith("Не вдалося змінити, спробуйте ще раз."), got
    again = question_of(got)
    assert google.event("e-yoga").title == YOGA
    done = app.answer(again, "так", shown_card(day))
    assert done["text"] == "Змінила назву: «Йога, килимок»."
    assert google.event("e-yoga").title == "Йога, килимок"


def test_login_expired_and_missing_scopes_rise_from_the_tool_and_the_answer() -> None:
    errors: list[Callable[[], BaseException]] = [LoginExpired, lambda: MissingScopes(frozenset({"tasks"}))]
    for make in errors:
        google = yoga_at_16()
        google.raises = make()
        with pytest.raises(type(google.raises)):
            run_rename(context(google), title=YOGA, append="килимок")

        google = yoga_at_16()
        app = App(google)
        ctx = context(google, store=app.store)
        item = {
            "type": "event",
            "id": "e-yoga",
            "title": YOGA,
            "start": berlin(16).isoformat(),
            "end": berlin(17).isoformat(),
            "recurring": False,
        }
        reply = actions.propose_rename(ctx, [item], None, "килимок", "voice")
        assert reply.question is not None
        google.raises = make()
        with pytest.raises(type(google.raises)):
            actions.answer(
                session(), reply.question.id, "так", store=app.store, calendar=ctx.calendar, now=NOW
            )
        assert google.writes == []


# ------------------------------------------------------------------ Seam 8: press and the stale card


def test_seam8_via_press_reports_renamed_from_to() -> None:
    google = yoga_at_16()
    app = App(google)
    ctx = context(google, store=app.store)
    item = {
        "type": "event",
        "id": "e-yoga",
        "title": YOGA,
        "start": berlin(16).isoformat(),
        "end": berlin(17).isoformat(),
        "recurring": False,
    }
    reply = actions.propose_rename(ctx, [item], "Пілатес", None, "press")
    assert reply.text == "Змінити назву «Йога» на «Пілатес»?"
    assert reply.question is not None
    done = app.answer({"id": reply.question.id, "kind": "action"}, "так")
    assert done["text"] == "Перейменувала «Йога» на «Пілатес»."
    assert google.writes == [("patch_event", "e-yoga", "Пілатес")]


def test_seam8_a_stale_day_card_gets_a_title_patch_of_the_renamed_event() -> None:
    google = yoga_at_16()
    app = App(google)
    asked = app.say("перейменуй йогу на Пілатес", ("rename", {"title": YOGA, "new_title": "Пілатес"}))
    stale = [{"card_id": "c7", "source": dict(YESTERDAY_TODAY_SOURCE)}]
    done = app.answer(question_of(asked), "так", stale)
    assert done["text"] == "Змінила назву: «Пілатес»."
    entries = [e for e in done.get("redraw") or [] if e.get("card_id") == "c7"]
    assert len(entries) == 1, done
    assert entries[0].get("patch") == {"e-yoga": {"title": "Пілатес"}}
    assert "e-yoga" not in (entries[0].get("drop") or [])


# ------------------------------------------------------------------ Seam 9: «ні, допиши Z» in code


def test_seam9_no_and_an_append_verb_asks_again_with_z_appended_to_the_google_title_without_the_model() -> (
    None
):
    for verb in ("ні, допиши", "ні, дописати", "ні, додай до назви"):
        google = yoga_at_16()
        app = App(google)
        day, asked = by_time(app)
        first = question_of(asked)
        google.event("e-yoga").title = "Йога з Анною"
        calls = list(app.loop.calls)
        got = app.say(f"{verb} рушник", reply_to=first, shown=shown_card(day))
        assert got["text"] == "Змінити назву «Йога з Анною» на «Йога з Анною, рушник»?", verb
        assert got["choices"] == YES_NO, verb
        assert app.loop.calls == calls, verb
        second = question_of(got)
        assert app.answer(first, "так", shown_card(day))["text"] == NOT_ACTUAL, verb
        assert google.writes == [], verb
        assert (
            app.answer(second, "так", shown_card(day))["text"] == "Змінила назву: «Йога з Анною, рушник»."
        ), verb
        assert google.writes == [("patch_event", "e-yoga", "Йога з Анною, рушник")], verb


def test_seam9_no_and_a_rename_verb_asks_again_with_y_without_the_model() -> None:
    for verb in ("ні, перейменуй на", "ні, зміни назву на"):
        google = yoga_at_16()
        app = App(google)
        day, asked = by_time(app)
        first = question_of(asked)
        google.event("e-yoga").title = "Йога з Анною"
        calls = list(app.loop.calls)
        got = app.say(f"{verb} Пілатес", reply_to=first, shown=shown_card(day))
        assert got["text"] == "Змінити назву «Йога з Анною» на «Пілатес»?", verb
        assert app.loop.calls == calls, verb
        assert app.answer(first, "так", shown_card(day))["text"] == NOT_ACTUAL, verb
        assert app.answer(question_of(got), "так", shown_card(day))["text"] == "Змінила назву: «Пілатес».", (
            verb
        )
        assert google.writes == [("patch_event", "e-yoga", "Пілатес")], verb


def test_seam9_other_no_phrases_drop_the_proposal_and_go_to_the_loop() -> None:
    for phrase in (
        "ні, на п'ятницю",
        "ні, додай задачу купити хліб",
        "ні, додай рушник",
        "ні, зміни на Пілатес",
        "ні, допиши",
    ):
        google = yoga_at_16()
        app = App(google)
        day, asked = by_time(app)
        first = question_of(asked)
        calls = len(app.loop.calls)
        got = app.say(phrase, reply_to=first, shown=shown_card(day))
        assert any(c.startswith("run_tools:") and phrase in c for c in app.loop.calls[calls:]), (
            phrase,
            app.loop.calls,
        )
        assert not str(got.get("text", "")).startswith("Змінити назву"), phrase
        assert app.answer(first, "так", shown_card(day))["text"] == NOT_ACTUAL, phrase
        assert google.writes == [], phrase


# ------------------------------------------------------------------ GoogleWork


def test_patch_event_sends_the_summary_only_without_updates_and_records_the_change() -> None:
    def route(request: requests.PreparedRequest) -> Answer:
        return 200, {"id": "e-yoga", "summary": "Пілатес", "status": "confirmed"}

    calendar, transport = http_work(route)
    assert calendar.patch_event("e-yoga", "Пілатес") is True
    assert len(transport.sent) == 1
    sent = transport.sent[0]
    assert sent.method == "PATCH"
    assert path(sent) == f"{EVENTS_PATH}/e-yoga"
    assert query(sent).get("sendUpdates") == ["none"]
    assert body_of(sent) == {"summary": "Пілатес"}
    assert calendar.changes == [("patch_event", "e-yoga", {})]
    assert calendar.event_changes == [("patch_event", "e-yoga", {"title": "Пілатес"})]

    for status in (404, 410):
        gone, _ = http_work(answering(status))
        assert gone.patch_event("e-yoga", "Пілатес") is False, status
        assert gone.changes == [] and gone.event_changes == [], status


def test_get_event_tells_a_recurring_instance_and_410_is_none() -> None:
    def route(request: requests.PreparedRequest) -> Answer:
        return 200, {
            "id": "yoga_20261202T150000Z",
            "status": "confirmed",
            "summary": YOGA,
            "recurringEventId": "yoga",
            "start": {"dateTime": "2026-12-02T16:00:00+01:00"},
            "end": {"dateTime": "2026-12-02T17:00:00+01:00"},
        }

    calendar, _ = http_work(route)
    found = calendar.get_event("yoga_20261202T150000Z")
    assert found is not None and found.recurring is True and found.title == YOGA

    def single(request: requests.PreparedRequest) -> Answer:
        return 200, {
            "id": "e-yoga",
            "status": "confirmed",
            "summary": YOGA,
            "start": {"dateTime": "2026-12-02T16:00:00+01:00"},
            "end": {"dateTime": "2026-12-02T17:00:00+01:00"},
        }

    calendar, _ = http_work(single)
    one = calendar.get_event("e-yoga")
    assert one is not None and one.recurring is False

    for status in (404, 410):
        gone, _ = http_work(answering(status))
        assert gone.get_event("e-yoga") is None, status


def test_patch_task_410_is_false() -> None:
    calendar, transport = http_google(
        lambda r: (410, {"error": {"code": 410, "message": "Resource has been deleted"}})
    )
    assert calendar.patch_task("t-meds", title="Купити ліки, аптека") is False
    assert path(transport.sent[0]) == f"{TASKS_PATH}/t-meds"


# ------------------------------------------------------------------ invariants


def test_I1_no_title_changes_before_yes_on_the_rename_question() -> None:
    # a) the question by time and by title, «ні», «повтори», a phrase to the loop, «ні, допиши Z»
    google = Google(
        events=[Ev("e-yoga", YOGA, berlin(16), berlin(17))], tasks=[Task("t-meds", "Купити ліки")]
    )
    app = App(google)
    day, asked = by_time(app)
    app.answer(question_of(asked), "повтори", shown_card(day))
    corrected = app.say("ні, допиши рушник", reply_to=question_of(asked), shown=shown_card(day))
    app.answer(question_of(corrected), "ні", shown_card(day))
    task_asked = app.say(
        "перейменуй ліки на Ліки для мами", ("rename", {"title": "купити ліки", "new_title": "ліки для мами"})
    )
    app.say("ні, на п'ятницю", reply_to=question_of(task_asked))
    assert title_writes(google) == []
    assert google.event("e-yoga").title == YOGA and google.task("t-meds").title == "Купити ліки"

    # b) «так» on the choice of two events is not «так» on «Змінити назву …?»
    google = Google(
        events=[
            Ev("e-thu", "Лікар", berlin(14, day=3), berlin(15, day=3)),
            Ev("e-fri", "Лікар", berlin(16, day=4), berlin(17, day=4)),
        ]
    )
    app = App(google)
    chosen = app.say(
        "перейменуй лікаря на Лікар Іванов", ("rename", {"title": "лікар", "new_title": "Лікар Іванов"})
    )
    app.answer(question_of(chosen), "так")
    assert title_writes(google) == []

    # c) «так» under another live question, after a rename question was shown
    google = Google(
        events=[Ev("e-yoga", YOGA, berlin(16), berlin(17))], tasks=[Task("t-bread", "Купити хліб")]
    )
    app = App(google)
    day, asked = by_time(app)
    deleting = app.say("видали задачу купити хліб", ("tasks_delete", {"title": "купити хліб"}))
    app.answer(question_of(deleting), "так")
    app.answer(question_of(asked), "так", shown_card(day))
    assert title_writes(google) == []
    assert google.event("e-yoga").title == YOGA

    # d) a subject the code cannot name: NO_SUBJECT
    google = Google(events=[Ev("e-yoga", YOGA, berlin(16), berlin(17))])
    run_rename(
        context(google, [exchange(TOMORROW_SOURCE, ("16:00", YOGA, "e-yoga"))]), at_time="16:00", append="x"
    )
    assert google.writes == []


def test_I2_after_yes_the_title_is_exactly_that_questions_new_title() -> None:
    # an event by time, an append; a second «так» on the same question appends nothing more
    google = yoga_at_16()
    app = App(google)
    day, asked = by_time(app, "килимок")
    app.answer(question_of(asked), "так", shown_card(day))
    app.answer(question_of(asked), "так", shown_card(day))
    assert google.event("e-yoga").title == "Йога, килимок"
    assert title_writes(google) == [("patch_event", "e-yoga", "Йога, килимок")]

    # a task by title, a new title
    google = Google(tasks=[Task("t-meds", "Купити ліки")])
    app = App(google)
    asked = app.say("перейменуй ліки", ("rename", {"title": "купити ліки", "new_title": "ліки для мами"}))
    assert asked["text"] == "Змінити назву «Купити ліки» на «Ліки для мами»?"
    app.answer(question_of(asked), "так")
    assert google.task("t-meds").title == "Ліки для мами"

    # a failed write, then «так» again: still exactly «<стане>», appended once
    google = yoga_at_16()
    google.fail.add("e-yoga")
    app = App(google)
    day, asked = by_time(app, "рушник")
    again = app.answer(question_of(asked), "так", shown_card(day))
    app.answer(question_of(again), "так", shown_card(day))
    assert google.event("e-yoga").title == "Йога, рушник"

    # renamed elsewhere between the question and «так»: no write, asked again;
    # «так» → the second question's title
    google = yoga_at_16()
    app = App(google)
    day, asked = by_time(app, "рушник")
    google.event("e-yoga").title = "Йога в залі"
    again = app.answer(question_of(asked), "так", shown_card(day))
    assert title_writes(google) == []
    assert again["text"] == "Змінити назву «Йога в залі» на «Йога в залі, рушник»?"
    app.answer(question_of(again), "так", shown_card(day))
    assert google.event("e-yoga").title == "Йога в залі, рушник"
    assert title_writes(google) == [("patch_event", "e-yoga", "Йога в залі, рушник")]


def test_I3_new_title_rules_for_append_and_new_title() -> None:
    def question_text(title_in_google: str, **args: str) -> str:
        google = Google(events=[Ev("e-1", title_in_google, berlin(16), berlin(17))])
        result = run_rename(
            context(google, [exchange(TODAY_SOURCE, ("16:00", title_in_google or "(без назви)", "e-1"))]),
            at_time="16:00",
            **args,
        )
        assert result.reply is not None, args
        return result.reply.text

    # append: «<стара>, X», X unchanged (case, punctuation, quotes, Latin)
    assert question_text("Йога", append="килимок") == "Змінити назву «Йога» на «Йога, килимок»?"
    assert question_text("Sam read doc", append="PDF «Звіт», v2.") == (
        "Змінити назву «Sam read doc» на «Sam read doc, PDF «Звіт», v2.»?"
    )
    assert question_text("Лутц, дзвінок", append="взяти ДОКУМЕНТИ") == (
        "Змінити назву «Лутц, дзвінок» на «Лутц, дзвінок, взяти ДОКУМЕНТИ»?"
    )
    # append to an event without a title: X as said
    assert question_text("", append="купити хліб") == "Змінити назву «(без назви)» на «купити хліб»?"
    # new_title: only the first letter (the first character that is a letter) made capital
    assert question_text("Йога", new_title="зустріч з Lutz") == "Змінити назву «Йога» на «Зустріч з Lutz»?"
    assert question_text("Йога", new_title="«лутц» і Ко") == "Змінити назву «Йога» на ««Лутц» і Ко»?"
    assert question_text("Йога", new_title="eBay iPhone") == "Змінити назву «Йога» на «EBay iPhone»?"
    assert question_text("Йога", new_title="...привіт, СЕМ") == "Змінити назву «Йога» на «...Привіт, СЕМ»?"
    assert question_text("Йога", new_title="Пілатес") == "Змінити назву «Йога» на «Пілатес»?"


def _agenda_reply(card: Card) -> Reply:
    return Reply("картка", card=card)


def test_I4_an_agenda_card_is_read_back_in_the_form_it_was_written() -> None:
    from mamamemory.integrations.store import InMemoryStore

    long_title = "Дуже довга назва " * 120  # one row longer than 1500 characters
    cards: dict[str, tuple[Card, dict[str, Any]]] = {
        "empty day": (
            Card("На сьогодні", [], source=dict(TODAY_SOURCE)),
            {"source": dict(TODAY_SOURCE), "sections": []},
        ),
        "heading None, a task row without time, a row without row_id": (
            Card(
                "На сьогодні",
                [
                    CardSection(None, [CardItem("16:00", YOGA, row_id="e-yoga")]),
                    CardSection("Задачі без часу", [CardItem(None, "Купити ліки", row_id="t-meds")]),
                    CardSection(None, [CardItem(None, "В календарі нічого немає.")]),
                ],
                source=dict(TODAY_SOURCE),
            ),
            {
                "source": dict(TODAY_SOURCE),
                "sections": [
                    {"heading": None, "rows": [{"time": "16:00", "title": YOGA, "row_id": "e-yoga"}]},
                    {
                        "heading": "Задачі без часу",
                        "rows": [{"time": None, "title": "Купити ліки", "row_id": "t-meds"}],
                    },
                    {
                        "heading": None,
                        "rows": [{"time": None, "title": "В календарі нічого немає.", "row_id": None}],
                    },
                ],
            },
        ),
        "one row longer than the cut, two rows at one time": (
            Card(
                "На завтра",
                [
                    CardSection(
                        None,
                        [
                            CardItem("16:00", long_title, row_id="e-1"),
                            CardItem("16:00", "Лікар", row_id="e-2"),
                        ],
                    )
                ],
                source=dict(TOMORROW_SOURCE),
            ),
            {
                "source": dict(TOMORROW_SOURCE),
                "sections": [
                    {
                        "heading": None,
                        "rows": [
                            {"time": "16:00", "title": long_title, "row_id": "e-1"},
                            {"time": "16:00", "title": "Лікар", "row_id": "e-2"},
                        ],
                    }
                ],
            },
        ),
        "a row with a note and a task_id: only time, title, row_id": (
            Card(
                "На цей тиждень",
                [
                    CardSection(
                        "Середа, 2 грудня", [CardItem("09:00", "Пошта", note="примітка", row_id="e-post")]
                    )
                ],
                source=dict(WEEK_SOURCE),
            ),
            {
                "source": dict(WEEK_SOURCE),
                "sections": [
                    {
                        "heading": "Середа, 2 грудня",
                        "rows": [{"time": "09:00", "title": "Пошта", "row_id": "e-post"}],
                    }
                ],
            },
        ),
    }
    for name, (card, expected) in cards.items():
        kept = InMemoryStore()
        recent.remember(session(), kept, "conv", "що?", _agenda_reply(card), NOW, "m-1")
        recent.remember(session(), kept, "conv", "ще раз?", _agenda_reply(card), NOW, "m-2")
        found = recent.exchanges(session(), kept, "conv")
        assert len(found) == 2, name
        for one in found:
            assert one.get("card") == expected, name
