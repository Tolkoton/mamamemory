"""Contract tests of the slice name-by-time (f11 S2): Seams 1–17 (13b, 15b–15f), I1–I5 of
`.engine/slices/name-by-time.md`, J-2#AC-54 (the day card), AC-56, AC-59, AC-63. Behaviours:
`.engine/slices/name-by-time.behaviors.md`.

Written by the builder (risk policy: the builder writes the contract tests, test first). NOW is Wednesday
2 December 2026, 9:30 Berlin. Cards are built by the real `schedule.agenda_card` at the moment they were
shown and recorded by `recent._agenda_card`, as the exchange stores them.
"""

from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from mamamemory import actions, recent, tools
from mamamemory.integrations.google_work import AgendaItem, TaskItem
from mamamemory.integrations.store import InMemoryStore
from mamamemory.planning import schedule
from mamamemory.replies import CANNOT_TEXT, Reply
from tests.rename_core_world import NOW, Ev, RenameApp, RenameGoogle, context, session, tool, work
from tests.test_one_task_planning import make_config

BERLIN = ZoneInfo("Europe/Berlin")
NO_PLAN = "Не бачу вище плану з {}. Спитайте «що в мене сьогодні?» і скажіть ще раз."
EMPTY_AT = (
    "У плані вище о {} нічого немає. Скажіть усе ще раз із назвою, наприклад: «допиши до Standup нотатки»."
)
Q4 = (
    "Only when she names the item by a time that is on several days of a week plan: "
    "still call it with at_time "
    "(and day only if she said one), the app picks the row or asks which. For «це» / «його» still put the "
    "item's title from the exchanges into title."
)


def local(month: int, day: int, hour: int, minute: int = 0, year: int = 2026) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=BERLIN)


MON, TUE, WED = local(11, 30, 9), local(12, 1, 10), NOW.astimezone(BERLIN)


def ev(event_id: str, title: str, start: datetime, **kw: Any) -> Ev:
    return Ev(event_id, title, start.astimezone(UTC), (start + timedelta(hours=1)).astimezone(UTC), **kw)


def standup(*days: int, hour: int = 16, recurring: bool = True) -> list[Ev]:
    """«Standup» at `hour` on these days of Nov 30 – Dec 6 (30 = Monday 30 Nov; 1–6 — December)."""
    return [ev(f"s{d}", "Standup", local(11 if d == 30 else 12, d, hour), recurring=recurring) for d in days]


def item(e: Ev, *, keep_id: bool = True) -> AgendaItem:
    day = e.start.astimezone(BERLIN).date()
    return AgendaItem(e.title, e.start, day, False, e.id if keep_id else "", e.end)


def shown(
    kind: str,
    when: datetime,
    events: list[Ev],
    *,
    no_id: tuple[str, ...] = (),
    tasks: list[TaskItem] | None = None,
) -> dict[str, Any]:
    """The exchange recorded when the `kind` card was shown at `when` (Berlin)."""
    start, end = schedule._window(kind, when.astimezone(BERLIN))
    source = schedule.agenda_source(schedule.HEADERS[kind], start, end)
    items = [
        item(e, keep_id=e.id not in no_id)
        for e in sorted(events, key=lambda e: e.start)
        if e.end > start and e.start < end
    ]
    card, _ = schedule.agenda_card(
        source, now=when, tz=BERLIN, config=make_config(), events=items, tasks=tasks or []
    )
    recorded = recent._agenda_card(Reply("картка", card=card))
    assert recorded is not None
    return {"said": "що в мене?", "answered": "картка", "at": when.isoformat(), "card": recorded}


def plain() -> dict[str, Any]:
    return {"said": "дякую", "answered": "Будь ласка.", "at": NOW.isoformat()}


class Run:
    """The `rename` tool on a context at `now`, and answers to its question through `actions.answer`."""

    def __init__(self, events: list[Ev], exchanges: list[dict[str, Any]], now: datetime = WED) -> None:
        self.google = RenameGoogle(events=events)
        self.store = InMemoryStore()
        self.exchanges, self.now = exchanges, now.astimezone(UTC)
        self.result: Any = None

    def say(self, **args: Any) -> Reply:
        args.setdefault("append", "нотатки")
        self.result = tool("rename").run(context(self.google, self.store, self.exchanges, now=self.now), args)
        assert self.result.reply is not None
        reply: Reply = self.result.reply
        return reply

    def answer(self, reply: Reply, said: str) -> Reply | None:
        assert reply.question is not None
        return actions.answer(
            session(), reply.question.id, said, store=self.store, calendar=work(self.google), now=self.now
        )

    def labels(self) -> list[str]:
        return actions.labels(session(), self.store)


def no_question(reply: Reply) -> bool:
    return reply.question is None


# ------------------------------------------------------------------ AC-54: today's card, S1's path


def test_ac54_todays_card_one_row_asks_without_a_day_and_yes_writes_and_redraws() -> None:
    google = RenameGoogle(events=[ev("e16", "Sam read doc", local(12, 2, 16))])
    app = RenameApp(google)
    status, card = app.say("що в мене сьогодні?", ("calendar_list", {"period": "today"}))
    assert status == 200
    cards = [{"card_id": "c1", "source": card["card"]["source"]}]
    status, asked = app.say(
        "допиши до таски на 16:00 Сему", ("rename", {"at_time": "16:00", "append": "Сему"}), shown=cards
    )
    assert asked["text"] == "Змінити назву «Sam read doc» на «Sam read doc, Сему»?"
    assert asked["choices"] == ["так", "ні"]
    status, done = app.answer(asked["question"], "так", shown=cards)
    assert done["text"] == "Змінила назву: «Sam read doc, Сему»."
    assert google.writes == [("patch_event", "e16", "Sam read doc, Сему")]
    assert "card" not in done and done["redraw"]


# ------------------------------------------------------------------ Seam 1: today among the days (AC-63)


def test_seam1_week_with_today_among_the_days_asks_about_todays_row_without_a_choice() -> None:
    run = Run(standup(30, 2, 4), [shown("week", MON, standup(30, 2, 4))])
    asked = run.say(at_time="16:00")
    assert asked.text == "Змінити назву лише цього разу (сьогодні, 16:00): «Standup» на «Standup, нотатки»?"
    assert asked.choices == ["так", "ні"]
    assert run.google.writes == []


# ------------------------------------------------------------------ Seam 2: two days (AC-59)


def test_seam2_two_days_ask_which_with_day_labels_and_the_press_asks_with_that_day() -> None:
    run = Run(standup(30, 2), [shown("week", MON, standup(30, 2))], now=TUE)
    asked = run.say(at_time="16:00")
    assert asked.text == "Котру: «Standup», понеділок, чи «Standup», середа?"
    assert asked.choices == ["Standup, понеділок", "Standup, середа"]
    assert run.labels() == ["Standup, понеділок", "Standup, середа"]
    again = run.answer(asked, "що")
    assert again is not None and again.choices == ["Standup, понеділок", "Standup, середа"]
    picked = run.answer(asked, "Standup, середа")
    assert picked is not None
    assert picked.text == "Змінити назву лише цього разу (середа, 16:00): «Standup» на «Standup, нотатки»?"
    assert run.google.writes == []


# ------------------------------------------------------------------ Seam 3 / I2: the date from the heading


def test_seam3_I2_a_row_under_friday_1_january_is_dated_2027_01_01() -> None:
    shown_at = local(12, 28, 9)
    events = [ev("ny", "Салют", local(1, 1, 16, year=2027))]
    card = shown("week", shown_at, events)["card"]
    found = tools.resolve_by_time(card, "16:00", "", local(12, 28, 10), BERLIN)
    assert isinstance(found, tools.Row)
    assert found.date == date(2027, 1, 1) and found.row_id == "ny"


def test_I2_an_event_that_started_before_the_window_is_dated_by_its_section() -> None:
    shown_at = local(12, 28, 9)
    long = Ev("long", "Конференція", local(12, 27, 16).astimezone(UTC), local(12, 29, 12).astimezone(UTC))
    card = shown("week", shown_at, [long])["card"]
    found = tools.resolve_by_time(card, "16:00", "", local(12, 28, 10), BERLIN)
    assert isinstance(found, tools.Row)
    assert found.date == date(2026, 12, 28)


# ------------------------------------------------------------------ Seam 4: a named day


@pytest.mark.parametrize("day", ["2026-12-04", "2026-12-11"], ids=["this-week", "another-week-same-weekday"])
def test_seam4_a_named_day_takes_that_weekdays_row_even_with_today_among_the_days(day: str) -> None:
    run = Run(standup(30, 2, 4), [shown("week", MON, standup(30, 2, 4))])
    asked = run.say(at_time="16:00", day=day)
    assert asked.text == "Змінити назву лише цього разу (пʼятниця, 16:00): «Standup» на «Standup, нотатки»?"


# ------------------------------------------------------------------ Seam 5: S5 texts (AC-56)


@pytest.mark.parametrize(
    "exchanges",
    [
        [],
        [plain(), plain()],
        [
            {
                "said": "що?",
                "answered": "картка",
                "at": NOW.isoformat(),
                "card": {"source": {}, "sections": "x"},
            }
        ],
        [shown("week", local(11, 25, 9), standup(30, 2))],
    ],
    ids=["no-exchange", "no-card", "wrong-form", "last-week"],
)
def test_seam5_no_card_shown_says_no_plan_without_a_question_or_write(
    exchanges: list[dict[str, Any]],
) -> None:
    run = Run(standup(30, 2), exchanges)
    reply = run.say(at_time="16:00")
    assert reply.text == NO_PLAN.format("16:00")
    assert no_question(reply) and run.google.writes == []


def test_seam5_ac56_nothing_at_the_time_says_so_without_a_question_or_write() -> None:
    events = [ev("y", "Йога", local(12, 2, 16))]
    run = Run(events, [shown("today", WED, events)])
    reply = run.say(at_time="15:00")
    assert reply.text == EMPTY_AT.format("15:00")
    assert no_question(reply) and run.google.writes == []


# ------------------------------------------------------------------ Seam 6 / Seam 11: one day, two rows


def test_seam6_two_rows_of_one_day_ask_which_by_name() -> None:
    events = [ev("y", "Йога", local(12, 2, 16)), ev("d", "Лікар", local(12, 2, 16))]
    run = Run(events, [shown("today", WED, events)])
    asked = run.say(at_time="16:00")
    assert asked.text == "Котру: «Йога» чи «Лікар»?"
    assert run.labels() == ["Йога", "Лікар"]


def test_seam6_seam11_equal_names_ask_first_or_second_and_second_by_voice_renames_the_second() -> None:
    events = [ev("y1", "Йога", local(12, 2, 16)), ev("y2", "Йога", local(12, 2, 16))]
    run = Run(events, [shown("today", WED, events)])
    asked = run.say(at_time="16:00")
    assert asked.text == "Котру: першу чи другу?"
    assert run.labels() == ["першу", "другу"]
    picked = run.answer(asked, "другу")
    assert picked is not None and picked.text == "Змінити назву «Йога» на «Йога, нотатки»?"
    done = run.answer(picked, "так")
    assert done is not None
    assert run.google.writes == [("patch_event", "y2", "Йога, нотатки")]


# ------------------------------------------------------------------ Seam 7 / Seam 10: not today's card


def test_seam7_tomorrows_card_asks_with_the_weekday_not_tomorrow() -> None:
    events = [ev("b", "Басейн", local(12, 3, 16))]
    run = Run(events, [shown("tomorrow", WED, events)])
    asked = run.say(at_time="16:00", append="рушник")
    assert asked.text == "Змінити назву (четвер, 16:00): «Басейн» на «Басейн, рушник»?"
    assert "завтра" not in asked.text


def test_seam10_yesterdays_today_card_asks_with_yesterdays_weekday() -> None:
    events = [ev("y", "Йога", local(12, 1, 16))]
    run = Run(events, [shown("today", local(12, 1, 9), events)])
    asked = run.say(at_time="16:00", append="килимок")
    assert asked.text == "Змінити назву (вівторок, 16:00): «Йога» на «Йога, килимок»?"


# ------------------------------------------------------------------ Seam 8: three and more


@pytest.mark.parametrize("today_card", [False, True], ids=["three-days", "three-rows-one-day"])
def test_seam8_three_rows_at_the_time_answer_cannot_text_and_write_nothing(today_card: bool) -> None:
    if today_card:
        events = [ev(f"y{n}", f"Йога {n}", local(12, 2, 16)) for n in range(3)]
        exchanges = [shown("today", WED, events)]
    else:
        events = standup(30, 2, 4)
        exchanges = [shown("week", MON, events)]
    run = Run(events, exchanges, now=TUE)
    reply = run.say(at_time="16:00")
    assert reply.text == CANNOT_TEXT
    assert no_question(reply) and run.google.writes == []


# ------------------------------------------------------------------ Seam 9: delete / move with a time


def test_seam9_delete_or_move_named_by_a_time_writes_nothing() -> None:
    google = RenameGoogle(events=[ev("y", "Йога", local(12, 2, 16))])
    app = RenameApp(google)
    app.say("що в мене сьогодні?", ("calendar_list", {"period": "today"}))
    for said in ("видали таску на 16:00", "перенеси таску на 16:00 на завтра"):
        status, _ = app.say(said, None)
        assert status == 200
    assert google.writes == []


# ------------------------------------------------------------------ Seam 12: the recorded card after a redraw


def test_seam12_after_a_redraw_the_recorded_week_card_still_offers_monday() -> None:
    """Replaced by the Deferred item «зв'язати запис з перемальовуванням» (tasks/proposed/1731)."""
    events = [*standup(30, 2, recurring=False), ev("d", "Лікар", local(12, 3, 11))]
    google = RenameGoogle(events=events)
    app = RenameApp(google, now=TUE.astimezone(UTC))
    week = shown("week", MON, events)
    from mamamemory.replies import Card, CardItem, CardSection

    raw = Card(
        "На цей тиждень",
        [CardSection(s["heading"], [CardItem(r["time"], r["title"], row_id=r["row_id"]) for r in s["rows"]])
         for s in week["card"]["sections"]],
        source=week["card"]["source"],
    )  # fmt: skip
    recent.remember(
        session(), app.store, app.conversation, "що в мене на тиждень?", Reply("т", card=raw), MON
    )
    cards = [{"card_id": "c1", "source": week["card"]["source"]}]
    status, asked = app.say(
        "перейменуй Лікар на Лікар Кох", ("rename", {"title": "Лікар", "new_title": "Лікар Кох"}), shown=cards
    )
    status, done = app.answer(asked["question"], "так", shown=cards)
    assert done["redraw"], done
    status, choice = app.say(
        "допиши до таски на 16:00 нотатки", ("rename", {"at_time": "16:00", "append": "нотатки"}), shown=cards
    )
    assert choice["choices"] == ["Standup, понеділок", "Standup, середа"]


# ------------------------------------------------------------------ Seam 13: last week's card


@pytest.mark.parametrize(
    "case", ["week-last-wednesday", "sunday-today-card-on-monday", "last-week-tasks-only"]
)
def test_seam13_a_card_of_last_week_says_no_plan(case: str) -> None:
    if case == "week-last-wednesday":
        exchanges, now = [shown("week", local(11, 25, 9), standup(30, 2))], WED
    elif case == "sunday-today-card-on-monday":
        events = [ev("y", "Йога", local(11, 29, 16))]
        exchanges, now = [shown("today", local(11, 29, 9), events)], local(11, 30, 10)
    else:
        task = TaskItem("t1", "Оплатити світло", date(2026, 11, 26))
        exchanges, now = [shown("week", local(11, 25, 9), [], tasks=[task])], WED
    run = Run(standup(30, 2), exchanges, now=now)
    reply = run.say(at_time="16:00")
    assert reply.text == NO_PLAN.format("16:00")
    assert run.google.writes == []


# ------------------------------------------------------------------ Seam 14: a morning hour


@pytest.mark.parametrize("at_time", ["9:00", "09:00"])
def test_seam14_nine_and_zero_nine_name_the_same_row_and_texts_say_9_00(at_time: str) -> None:
    events = [ev("m", "Ліки", local(12, 2, 9))]
    run = Run(events, [shown("today", local(12, 2, 8), events)], now=local(12, 2, 8, 30))
    asked = run.say(at_time=at_time)
    assert asked.text == "Змінити назву «Ліки» на «Ліки, нотатки»?"
    assert Run(events, []).say(at_time=at_time).text == NO_PLAN.format("9:00")
    other = [ev("x", "Обід", local(12, 2, 13))]
    assert Run(other, [shown("today", WED, other)]).say(at_time=at_time).text == EMPTY_AT.format("9:00")


# ------------------------------------------------------------------ Seam 15: a named day without a row


def test_seam15_a_named_day_without_a_row_says_so_before_the_choice() -> None:
    run = Run(standup(30, 2), [shown("week", MON, standup(30, 2))], now=TUE)
    asked = run.say(at_time="16:00", day="2026-12-03")
    assert asked.text == "У четвер о 16:00 нічого немає. Котру: «Standup», понеділок, чи «Standup», середа?"


def test_seam15_a_named_day_that_already_passed_takes_its_row() -> None:
    run = Run(standup(30, 2), [shown("week", MON, standup(30, 2))])
    asked = run.say(at_time="16:00", day="2026-11-30")
    assert asked.text == "Змінити назву лише цього разу (понеділок, 16:00): «Standup» на «Standup, нотатки»?"


def test_seam15b_a_row_without_row_id_is_cannot_text_never_empty_at() -> None:
    events = [ev("y", "Йога", local(12, 2, 16))]
    run = Run(events, [shown("today", WED, events, no_id=("y",))])
    assert run.say(at_time="16:00").text == CANNOT_TEXT


def test_seam15b_I1_a_named_day_whose_row_has_no_row_id_is_cannot_text_not_another_day() -> None:
    events = standup(30, 2)
    run = Run(events, [shown("week", MON, events, no_id=("s2",))], now=TUE)
    assert run.say(at_time="16:00", day="2026-12-02").text == CANNOT_TEXT
    assert run.google.writes == []


def test_seam15b_without_a_day_todays_row_without_row_id_gives_way_to_the_other_day() -> None:
    events = standup(1, 2, recurring=False)
    run = Run(events, [shown("week", MON, events, no_id=("s1",))], now=TUE)
    asked = run.say(at_time="16:00")
    assert asked.text == "Змінити назву (середа, 16:00): «Standup» на «Standup, нотатки»?"


def test_seam15c_15e_todays_card_and_another_named_day_name_today_and_the_repeat_drops_the_prefix() -> None:
    events = [ev("y", "Йога", local(12, 1, 16))]
    run = Run(events, [shown("today", local(12, 1, 9), events)], now=TUE)
    asked = run.say(at_time="16:00", day="2026-12-02", append="килимок")
    assert (
        asked.text
        == "У середу о 16:00 нічого немає. Змінити назву (сьогодні, 16:00): «Йога» на «Йога, килимок»?"
    )
    again = run.answer(asked, "повтори")
    assert again is not None
    assert again.text == "Змінити назву (сьогодні, 16:00): «Йога» на «Йога, килимок»?"


def test_seam15d_two_rows_of_today_and_another_named_day_ask_which_then_name_today() -> None:
    events = [ev("y", "Йога", local(12, 1, 16)), ev("d", "Лікар", local(12, 1, 16))]
    run = Run(events, [shown("today", local(12, 1, 9), events)], now=TUE)
    asked = run.say(at_time="16:00", day="2026-12-02", append="килимок")
    assert asked.text == "У середу о 16:00 нічого немає. Котру: «Йога» чи «Лікар»?"
    picked = run.answer(asked, "Лікар")
    assert picked is not None
    assert picked.text == "Змінити назву (сьогодні, 16:00): «Лікар» на «Лікар, килимок»?"


def test_seam15f_three_rows_and_a_named_day_without_a_row_is_cannot_text_without_the_prefix() -> None:
    run = Run(standup(30, 2, 4), [shown("week", MON, standup(30, 2, 4))], now=TUE)
    assert run.say(at_time="16:00", day="2026-12-06").text == CANNOT_TEXT


# ------------------------------------------------------------------ Seam 16 / I4: the newest card of three


def test_seam16_I4_rows_come_from_the_newest_agenda_card_of_the_last_three_exchanges() -> None:
    today = [ev("y", "Йога", local(12, 2, 16))]
    week = standup(30, 2, 4)
    run = Run([*week, *today], [shown("week", MON, week), shown("today", WED, today), plain()])
    asked = run.say(at_time="16:00", append="килимок")
    assert asked.text == "Змінити назву «Йога» на «Йога, килимок»?"
    far = Run(today, [shown("today", WED, today), plain(), plain(), plain()])
    assert far.say(at_time="16:00").text == NO_PLAN.format("16:00")


# ------------------------------------------------------------------ Seam 17: a cancelled event


def test_seam17_a_cancelled_row_event_is_cannot_text_and_writes_nothing() -> None:
    events = [ev("y", "Йога", local(12, 2, 16), cancelled=True)]
    run = Run(events, [shown("today", WED, events)])
    assert run.say(at_time="16:00").text == CANNOT_TEXT
    assert run.google.writes == []


def test_seam17_a_two_row_choice_with_a_cancelled_event_is_cannot_text() -> None:
    events = [ev("y", "Йога", local(12, 2, 16)), ev("d", "Лікар", local(12, 2, 16), cancelled=True)]
    run = Run(events, [shown("today", WED, events)])
    assert run.say(at_time="16:00").text == CANNOT_TEXT


def test_seam17_cancelled_between_the_question_and_yes_says_it_is_gone_and_writes_nothing() -> None:
    events = [ev("y", "Йога", local(12, 2, 16))]
    run = Run(events, [shown("today", WED, events)])
    asked = run.say(at_time="16:00")
    run.google.event("y").cancelled = True
    done = run.answer(asked, "так")
    assert done is not None and done.text == "Вже немає «Йога»."
    assert run.google.writes == []


# ------------------------------------------------------------------ the report names the day; Q4


def test_the_report_after_yes_names_the_day_and_this_time_for_a_recurring_one() -> None:
    events = [ev("y", "Йога", local(12, 1, 16))]
    run = Run(events, [shown("today", local(12, 1, 9), events)])
    done = run.answer(run.say(at_time="16:00", append="килимок"), "так")
    assert done is not None and done.text == "Змінила назву (вівторок): «Йога, килимок»."
    week = Run(standup(30, 2, 4), [shown("week", MON, standup(30, 2, 4))])
    done = week.answer(week.say(at_time="16:00"), "так")
    assert done is not None and done.text == "Змінила назву (сьогодні, лише цього разу): «Standup, нотатки»."
    assert week.google.writes == [("patch_event", "s2", "Standup, нотатки")]


def test_q4_the_rename_description_carries_the_week_plan_sentence() -> None:
    assert Q4 in tool("rename").description


# ------------------------------------------------------------------ invariants


@pytest.mark.parametrize(
    ("events", "shown_at", "now", "args", "written"),
    [
        (standup(30, 2, 4), MON, WED, {"day": "2026-12-04"}, "s4"),
        (standup(30, 2, 4), MON, WED, {}, "s2"),
        (standup(30, 2), MON, TUE, {"day": "2026-11-30"}, "s30"),
    ],
    ids=["named-friday-today-among", "no-day-today-among", "named-monday-passed"],
)
def test_I1_only_the_named_or_confirmed_row_changes_and_only_after_yes(
    events: list[Ev], shown_at: datetime, now: datetime, args: dict[str, str], written: str
) -> None:
    run = Run(events, [shown("week", shown_at, events)], now=now)
    asked = run.say(at_time="16:00", **args)
    assert run.google.writes == []
    run.answer(asked, "так")
    assert [w[1] for w in run.google.writes] == [written]


@pytest.mark.parametrize(
    ("events", "exchanges", "args", "empty"),
    [
        (standup(30, 2), [shown("week", MON, standup(30, 2))], {"day": "2026-12-03"}, False),
        (
            [ev("y", "Йога", local(12, 2, 16))],
            [shown("today", WED, [ev("y", "Йога", local(12, 2, 16))], no_id=("y",))],
            {},
            False,
        ),
        (
            [ev("m", "Ліки", local(12, 2, 9))],
            [shown("today", local(12, 2, 8), [ev("m", "Ліки", local(12, 2, 9))])],
            {"at_time": "9:00"},
            False,
        ),
        (
            [ev("y", "Йога", local(12, 2, 16))],
            [shown("today", WED, [ev("y", "Йога", local(12, 2, 16))])],
            {"at_time": "15:00"},
            True,
        ),
    ],
    ids=["day-filter-zero", "row-id-filter-zero", "nine-vs-zero-nine", "really-nothing"],
)
def test_I3_empty_at_only_when_the_card_has_no_row_at_that_time(
    events: list[Ev], exchanges: list[dict[str, Any]], args: dict[str, str], empty: bool
) -> None:
    run = Run(events, exchanges, now=TUE if "day" in args else local(12, 2, 8, 30))
    args = {"at_time": "16:00", **args}
    text = run.say(**args).text
    assert text.startswith("У плані вище о ") is empty


def test_I4_a_newer_week_card_wins_over_an_older_today_card() -> None:
    today = [ev("y", "Йога", local(12, 2, 16))]
    week = standup(30, 2, 4)
    run = Run([*week, *today], [shown("today", WED, today), shown("week", WED, week)])
    asked = run.say(at_time="16:00")
    assert "Standup" in asked.text


@pytest.mark.parametrize(
    ("events", "exchanges", "day", "answer", "opening", "question"),
    [
        (
            standup(30, 2),
            [shown("week", MON, standup(30, 2))],
            "2026-12-03",
            "Standup, середа",
            "У четвер о 16:00 нічого немає. Котру: «Standup», понеділок, чи «Standup», середа?",
            "Змінити назву лише цього разу (середа, 16:00): «Standup» на «Standup, нотатки»?",
        ),
        (
            [ev("y", "Йога", local(12, 1, 16))],
            [shown("today", local(12, 1, 9), [ev("y", "Йога", local(12, 1, 16))])],
            "2026-12-02",
            None,
            "У середу о 16:00 нічого немає. Змінити назву (сьогодні, 16:00): «Йога» на «Йога, нотатки»?",
            "У середу о 16:00 нічого немає. Змінити назву (сьогодні, 16:00): «Йога» на «Йога, нотатки»?",
        ),
        (
            [ev("y", "Йога", local(12, 1, 16)), ev("d", "Лікар", local(12, 1, 16))],
            [
                shown(
                    "today",
                    local(12, 1, 9),
                    [ev("y", "Йога", local(12, 1, 16)), ev("d", "Лікар", local(12, 1, 16))],
                )
            ],
            "2026-12-04",
            "Йога",
            "У пʼятницю о 16:00 нічого немає. Котру: «Йога» чи «Лікар»?",
            "Змінити назву (сьогодні, 16:00): «Йога» на «Йога, нотатки»?",
        ),
    ],
    ids=["week-choice-days", "today-card-one-row", "today-card-choice-rows"],
)
def test_I5_a_named_day_without_a_row_opens_with_nothing_there_and_the_question_names_the_day(
    events: list[Ev],
    exchanges: list[dict[str, Any]],
    day: str,
    answer: str | None,
    opening: str,
    question: str,
) -> None:
    run = Run(events, exchanges, now=TUE)
    first = run.say(at_time="16:00", day=day)
    assert first.text == opening  # the day's form written by hand, not taken from actions.ACCUSATIVE
    asked = run.answer(first, answer) if answer else first
    assert asked is not None and asked.text == question  # the chosen row's own day
    assert run.google.writes == []
