"""Contract tests of the slice recent-turns in `mamamemory.recent`: `remember`, `exchanges`, `cut`,
`prompt_lines`, `unclear_reference` (Seam 1), I1 and I3.

Written by the slice tester from the sealed contract `.engine/slices/recent-turns.md`, without the code.
`dialog/recent` is read only through `recent.exchanges`; it is written directly only to lay down a starting
state of the form the contract names (or one that is not of that form).
"""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from mamamemory import recent
from mamamemory.integrations.store import InMemoryStore
from mamamemory.planning import schedule
from mamamemory.replies import Reply
from tests.confirm_core_world import FakeWork, task, work
from tests.recent_turns_world import (
    HEADER,
    NOW,
    RECENT,
    RecentStore,
    logged_failure,
    recent_failures,
    said_answered,
    tasks_config,
)
from tests.test_one_task_planning import make_session

SESSION = make_session()
OLD_AT = "2026-11-09T08:00:00+00:00"


def saved(store: InMemoryStore, conversation: str | None) -> list[tuple[str, str]]:
    return said_answered(SESSION, store, conversation)


def lay(store: InMemoryStore, document: dict[str, Any]) -> None:
    """A starting state of `dialog/recent` for the account."""
    store.set(SESSION.account_id, RECENT, document)


def old(n: int) -> dict[str, Any]:
    return {"said": f"стара {n}", "answered": f"стара відповідь {n}", "at": OLD_AT}


def lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.strip()]


# --- Seam 1: three last of one conversation -------------------------------------------------------


def test_seam1_four_remembers_keep_the_second_third_and_fourth_in_order() -> None:
    store = InMemoryStore()
    for i in range(1, 5):
        recent.remember(
            SESSION, store, "c-1", f"фраза {i}", Reply(f"відповідь {i}"), NOW + timedelta(minutes=i), f"m-{i}"
        )
    items = recent.exchanges(SESSION, store, "c-1")
    assert [(e["said"], e["answered"], e["at"]) for e in items] == [
        ("фраза 2", "відповідь 2", "2026-11-09T09:09:00+00:00"),
        ("фраза 3", "відповідь 3", "2026-11-09T09:10:00+00:00"),
        ("фраза 4", "відповідь 4", "2026-11-09T09:11:00+00:00"),
    ]


def test_seam1_a_new_conversation_starts_empty_and_the_old_one_is_gone() -> None:
    store = InMemoryStore()
    recent.remember(SESSION, store, "conv-A", "перша A", Reply("відповідь A1"), NOW, "m-1")
    recent.remember(SESSION, store, "conv-A", "друга A", Reply("відповідь A2"), NOW, "m-2")
    recent.remember(SESSION, store, "conv-B", "перша B", Reply("відповідь B1"), NOW, "m-3")
    assert saved(store, "conv-B") == [("перша B", "відповідь B1")]
    assert saved(store, "conv-A") == []


def test_seam1_exchanges_of_none_is_empty_without_reading() -> None:
    store = RecentStore()
    lay(store, {"conversation": "c-1", "items": [old(1)]})
    store.fail_get = RuntimeError("must not be read")
    store.fail_transact = RuntimeError("must not be read")
    assert recent.exchanges(SESSION, store, None) == []
    assert store.touched == []


def test_seam1_a_task_card_reply_is_stored_with_its_task_rows() -> None:
    card = schedule.tasks(
        calendar=work(FakeWork(tasks=[task("t-1", "Купити мило"), task("t-2", "aSXSA")])),
        config=tasks_config(),
    )
    store = InMemoryStore()
    recent.remember(SESSION, store, "c-1", "які в мене задачі?", card, NOW, "m-1")
    [(said, answered)] = saved(store, "c-1")
    assert said == "які в мене задачі?"
    assert answered == card.text
    assert "Купити мило" in answered and "aSXSA" in answered, answered


def test_seam1_a_long_phrase_and_reply_are_kept_as_1500_characters_ending_with_ellipsis() -> None:
    said = "ф" * 2000
    answered = "ю" * 1600 + "Finanzamt" + "ю" * 391
    store = InMemoryStore()
    recent.remember(SESSION, store, "c-1", said, Reply(answered), NOW, "m-1")
    [(got_said, got_answered)] = saved(store, "c-1")
    assert got_said == "ф" * 1499 + "…"
    assert got_answered == "ю" * 1499 + "…"
    assert len(got_said) == len(got_answered) == 1500
    assert "Finanzamt" not in got_answered


def test_seam1_the_same_message_id_twice_is_one_exchange() -> None:
    store = InMemoryStore()
    recent.remember(SESSION, store, "c-1", "витри це завдання", Reply("перша відповідь"), NOW, "m-7")
    recent.remember(
        SESSION,
        store,
        "c-1",
        "витри це завдання",
        Reply("друга відповідь"),
        NOW + timedelta(seconds=5),
        "m-7",
    )
    assert saved(store, "c-1") == [("витри це завдання", "перша відповідь")]

    for no_id in (None, ""):
        other = InMemoryStore()
        recent.remember(SESSION, other, "c-1", "так", Reply("Видалила «aSXSA»."), NOW, no_id)
        recent.remember(SESSION, other, "c-1", "так", Reply("Видалила «aSXSA»."), NOW, no_id)
        assert saved(other, "c-1") == [("так", "Видалила «aSXSA».")] * 2, repr(no_id)


# --- remember / exchanges: the form, failures -----------------------------------------------------


def test_cut_keeps_up_to_1500_characters_and_cuts_a_longer_text_with_ellipsis() -> None:
    assert recent.cut("") == ""
    assert recent.cut("видали його") == "видали його"
    assert recent.cut("я" * 1500) == "я" * 1500
    assert recent.cut("я" * 1501) == "я" * 1499 + "…"
    assert recent.cut("я" * 1499 + "кінець") == "я" * 1499 + "…"


def test_remember_reads_a_document_not_of_the_form_as_empty_and_drops_bad_exchanges() -> None:
    mixed = {
        "conversation": "c-1",
        "items": [
            old(1),
            "не словник",
            {"said": 5, "answered": "x", "at": OLD_AT},
            {"said": "x", "answered": None, "at": OLD_AT},
            {"said": "x", "answered": "y", "at": "учора ввечері"},
            {"said": "x", "answered": "y"},
        ],
    }
    store = InMemoryStore()
    lay(store, mixed)
    recent.remember(SESSION, store, "c-1", "нова", Reply("нова відповідь"), NOW, "m-1")
    assert saved(store, "c-1") == [("стара 1", "стара відповідь 1"), ("нова", "нова відповідь")]

    for document in (
        {"conversation": "c-1", "items": "не список"},
        {"conversation": 7, "items": [old(1)]},
        {"items": [old(1)]},
        {"щось": "інше"},
    ):
        store = InMemoryStore()
        lay(store, document)
        recent.remember(SESSION, store, "c-1", "нова", Reply("нова відповідь"), NOW, "m-1")
        assert saved(store, "c-1") == [("нова", "нова відповідь")], document


def test_remember_failure_is_a_recent_failed_journal_line_and_no_exception(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG")
    store = RecentStore()
    store.fail_transact = RuntimeError("store down")
    store.fail_get = RuntimeError("store down")
    recent.remember(SESSION, store, "c-1", "видали його", Reply("відповідь"), NOW, "m-1")  # nothing goes up
    assert logged_failure(recent_failures(capsys, caplog), "RuntimeError")


def test_exchanges_drop_bad_exchanges_and_a_document_not_of_the_form_is_empty() -> None:
    store = InMemoryStore()
    lay(
        store,
        {
            "conversation": "c-1",
            "items": [old(1), ["не", "словник"], {"said": "x", "answered": 3, "at": OLD_AT}, old(2)],
        },
    )
    assert saved(store, "c-1") == [("стара 1", "стара відповідь 1"), ("стара 2", "стара відповідь 2")]

    for document in (
        {"conversation": "c-1", "items": {"0": old(1)}},
        {"conversation": ["c-1"], "items": [old(1)]},
        {"items": [old(1)]},
    ):
        store = InMemoryStore()
        lay(store, document)
        assert recent.exchanges(SESSION, store, "c-1") == [], document


def test_exchanges_read_failure_is_empty_and_a_recent_failed_journal_line(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG")
    store = RecentStore()
    lay(store, {"conversation": "c-1", "items": [old(1)]})
    store.fail_get = ValueError("store down")
    store.fail_transact = ValueError("store down")
    assert recent.exchanges(SESSION, store, "c-1") == []
    assert logged_failure(recent_failures(capsys, caplog), "ValueError")


# --- prompt_lines ---------------------------------------------------------------------------------


def test_prompt_lines_of_no_exchanges_is_empty() -> None:
    assert recent.prompt_lines([], "Europe/Berlin") == ""


def test_prompt_lines_header_then_two_dated_lines_per_exchange_in_the_calendar_zone() -> None:
    items = [
        {"said": "Покажи задачі", "answered": "Ваші задачі: Купити мило", "at": "2026-11-08T23:30:00+00:00"},
        {
            "said": "видали його",
            "answered": "Не зрозуміла, котру саме. Скажіть її назву.",
            "at": "2026-11-09T09:07:00+00:00",
            "message_id": "m-2",
        },
    ]
    assert lines(recent.prompt_lines(items, "Europe/Berlin")) == [
        HEADER,
        "[2026-11-09 00:30] Людина: «Покажи задачі»",
        "[2026-11-09 00:30] Ти: «Ваші задачі: Купити мило»",
        "[2026-11-09 10:07] Людина: «видали його»",
        "[2026-11-09 10:07] Ти: «Не зрозуміла, котру саме. Скажіть її назву.»",
    ]
    assert lines(recent.prompt_lines(items, "Asia/Tokyo")) == [
        HEADER,
        "[2026-11-09 08:30] Людина: «Покажи задачі»",
        "[2026-11-09 08:30] Ти: «Ваші задачі: Купити мило»",
        "[2026-11-09 18:07] Людина: «видали його»",
        "[2026-11-09 18:07] Ти: «Не зрозуміла, котру саме. Скажіть її назву.»",
    ]


# --- unclear_reference ----------------------------------------------------------------------------


def test_unclear_reference_on_the_contract_examples() -> None:
    for text in ("видали його", "Витри це завдання", "я зробила це", "перенеси його на четвер"):
        assert recent.unclear_reference(text) is True, text
    for text in ("видали задачу купити ліки", "ну не знаю", "що це?"):
        assert recent.unclear_reference(text) is False, text


def test_unclear_reference_takes_casefolded_words_of_letters_an_act_by_its_start_and_a_whole_pointer() -> (
    None
):
    for text in (
        "ВИДАЛИ, будь ласка, ЙОГО!",
        "Прибери ту задачу",
        "познач її виконаною",
        "відміть цю",
        "скасуй цей запис",
        "зітри їх",
        "видали той Finanzamt",
        "його видалити",
        "Витри,це!",
    ):
        assert recent.unclear_reference(text) is True, text
    for text in (
        "",
        "видали задачу про цемент",
        "перевидали його",
        "видали цього",
        "відміть їхню задачу",
        "скасуй туристичну поїздку",
        "ну його",
    ):
        assert recent.unclear_reference(text) is False, text


# --- I1, I3 ---------------------------------------------------------------------------------------

LONG = "д" * 2000
LONG_KEPT = "д" * 1499 + "…"
QUOTES = 'з лапками «так» і "ні"'
WRITES = [
    ("", "", "w1"),
    (QUOTES, "відповідь 2", "w2"),
    (LONG, LONG, "w3"),
    ("фраза 4", "", "w4"),
    ("фраза 5", QUOTES, "w5"),
    ("фраза 6", "відповідь 6", "w6"),
    ("фраза 7", "відповідь 7", "w7"),
    ("фраза 8", "відповідь 8", "w8"),
    ("фраза 9", "відповідь 9", "w9"),
    ("фраза 10", "відповідь 10", "w10"),
]
KEPT = {
    "w1": ("", ""),
    "w2": (QUOTES, "відповідь 2"),
    "w3": (LONG_KEPT, LONG_KEPT),
    "w4": ("фраза 4", ""),
    "w5": ("фраза 5", QUOTES),
    "w6": ("фраза 6", "відповідь 6"),
    "w7": ("фраза 7", "відповідь 7"),
    "w8": ("фраза 8", "відповідь 8"),
    "w9": ("фраза 9", "відповідь 9"),
    "w10": ("фраза 10", "відповідь 10"),
    "o1": ("стара 1", "стара відповідь 1"),
    "o2": ("стара 2", "стара відповідь 2"),
    "o3": ("стара 3", "стара відповідь 3"),
}
NO_OLD = {
    0: [],
    1: ["w1"],
    2: ["w1", "w2"],
    3: ["w1", "w2", "w3"],
    4: ["w2", "w3", "w4"],
    10: ["w8", "w9", "w10"],
}
STATES: dict[str, tuple[dict[str, Any] | None, dict[int, list[str]]]] = {
    "no document": (None, NO_OLD),
    "an empty list": ({"conversation": "c-1", "items": []}, NO_OLD),
    "three of another conversation": ({"conversation": "c-2", "items": [old(1), old(2), old(3)]}, NO_OLD),
    "items not a list": ({"conversation": "c-1", "items": "зламано"}, NO_OLD),
    "no conversation": ({"items": [old(1), old(2), old(3)]}, NO_OLD),
    "one of this conversation": (
        {"conversation": "c-1", "items": [old(1)]},
        {
            0: ["o1"],
            1: ["o1", "w1"],
            2: ["o1", "w1", "w2"],
            3: ["w1", "w2", "w3"],
            4: ["w2", "w3", "w4"],
            10: ["w8", "w9", "w10"],
        },
    ),
    "two of this conversation and a broken one between": (
        {"conversation": "c-1", "items": [old(1), {"said": "зламаний"}, old(2)]},
        {
            0: ["o1", "o2"],
            1: ["o1", "o2", "w1"],
            2: ["o2", "w1", "w2"],
            3: ["w1", "w2", "w3"],
            4: ["w2", "w3", "w4"],
            10: ["w8", "w9", "w10"],
        },
    ),
    "three of this conversation": (
        {"conversation": "c-1", "items": [old(1), old(2), old(3)]},
        {
            0: ["o1", "o2", "o3"],
            1: ["o2", "o3", "w1"],
            2: ["o3", "w1", "w2"],
            3: ["w1", "w2", "w3"],
            4: ["w2", "w3", "w4"],
            10: ["w8", "w9", "w10"],
        },
    ),
}


def test_I1_any_run_of_remember_in_one_conversation_keeps_exactly_the_last_min_k_plus_n_3_in_order() -> None:
    for state, (document, expected) in STATES.items():
        for n, labels in expected.items():
            store = InMemoryStore()
            if document is not None:
                lay(store, document)
            for i, (said, answered, message_id) in enumerate(WRITES[:n]):
                at = datetime(2026, 11, 9, 9, 10 + i, tzinfo=UTC)
                recent.remember(SESSION, store, "c-1", said, Reply(answered), at, message_id)
            assert saved(store, "c-1") == [KEPT[label] for label in labels], (state, n)


def test_I3_an_exchange_of_one_conversation_never_shows_under_another_id_or_none() -> None:
    sequences: list[tuple[list[str], dict[str, list[tuple[str, str]]]]] = [
        (["c-1", "c-1"], {"c-1": [("c-1 #1", "a"), ("c-1 #2", "a")], "c-2": [], "c-10": []}),
        (["c-1", "c-2"], {"c-1": [], "c-2": [("c-2 #2", "a")], "c-10": []}),
        (["c-1", "c-2", "c-1"], {"c-1": [("c-1 #3", "a")], "c-2": [], "C-1": []}),
        (["c-1", "c-2", "c-10"], {"c-1": [], "c-2": [], "c-10": [("c-10 #3", "a")]}),
        (["c-10", "c-10", "c-1"], {"c-10": [], "c-1": [("c-1 #3", "a")]}),
    ]
    for ids, expected in sequences:
        store = InMemoryStore()
        for i, conversation in enumerate(ids, start=1):
            recent.remember(SESSION, store, conversation, f"{conversation} #{i}", Reply("a"), NOW, f"m-{i}")
        for conversation, pairs in expected.items():
            assert saved(store, conversation) == pairs, (ids, conversation)
        assert recent.exchanges(SESSION, store, None) == [], ids
