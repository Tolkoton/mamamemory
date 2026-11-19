"""Contract tests of the slice match-words: `mamamemory.matching`, the searches of `GoogleWork` over it,
several names in one phrase for `tasks_delete`, `tasks_complete`, `calendar_delete` (Seam 1-3, I1-I3).

Written by the slice tester from the sealed contract `.engine/slices/match-words.md`, without the code.
Every expected value is written by hand from the contract's `same_word` rule.
"""

from mamamemory import matching
from mamamemory.integrations.google_work import TaskItem
from tests.confirm_core_world import not_found, tool
from tests.match_words_world import (
    PROPOSING,
    TIME_MAX,
    TIME_MIN,
    ToolWorld,
    event,
    event_requests,
    google,
    task,
    tool_text,
)
from tests.test_one_task_google_work import query as query_of

NOTARY = "Написати нотаріусу, що ми готові зустрітися"
TASKS = [
    task("t-1", "Тестовий таск"),
    task("t-n", NOTARY),
    task("t-2", "Тестова таска"),
    task("t-3", "Купити ліки"),
    task("t-4", "Finanzamt Umsatzsteuer, Miete"),
    task("t-5", "Тестування"),
]
# Pages in time order, as Google gives them with orderBy=startTime; Berlin is UTC+1 in November.
PAGES = [
    [
        event("e-0", "Перукар", "2026-11-16T09:00:00+01:00", "2026-11-16T09:30:00+01:00"),
        event("e-1", "Лікар", "2026-11-16T10:00:00+01:00", "2026-11-16T10:30:00+01:00"),
        event("e-2", "Випити ліки", "2026-11-17T08:00:00+01:00", "2026-11-17T08:10:00+01:00"),
        event(
            "e-3",
            "Лікар повторно",
            "2026-11-18T10:00:00+01:00",
            "2026-11-18T10:30:00+01:00",
            status="cancelled",
        ),
    ],
    [
        {"id": "e-4", "status": "cancelled"},
        event("e-5", "до лікаря", "2026-11-19T12:00:00+01:00", "2026-11-19T13:00:00+01:00"),
    ],
]


def tasks_world() -> ToolWorld:
    work, _ = google(tasks=TASKS)
    return ToolWorld(work)


def events_world() -> ToolWorld:
    work, _ = google(pages=PAGES)
    return ToolWorld(work)


# --- words / same_word ------------------------------------------------------------------------------


def test_words_casefolds_and_drops_service_function_and_short_words() -> None:
    assert matching.words("Тестові ТАСКИ") == ["тестові"]
    assert matching.words("до лікаря о 10") == ["лікаря"]
    assert matching.words("про всі мої задачі") == []
    assert matching.words("Нагадування: випити ЛІКИ") == ["випити", "ліки"]
    assert matching.words("Straße") == ["strasse"]


def test_words_splits_on_everything_but_letters_digits_and_apostrophe() -> None:
    assert matching.words("лікар,перукар;нотаріус-2025 «тест»") == [
        "лікар",
        "перукар",
        "нотаріус",
        "2025",
        "тест",
    ]


def test_words_turns_every_apostrophe_into_one_and_cuts_it_at_the_edges() -> None:
    for said in ("Пʼятниця", "п’ятниця", "п`ятниця", "П'ятниця"):
        assert matching.words(said) == ["п'ятниця"], said
    assert matching.words("'тест'") == ["тест"]
    assert matching.words("’лікар`") == ["лікар"]


def test_same_word_differs_only_in_the_ending_by_its_numbers() -> None:
    # p >= 3 and tails <= 2
    assert matching.same_word("тестові", "тестовий") is True
    assert matching.same_word("лікар", "лікаря") is True
    assert matching.same_word("asxsa", "asxsa") is True
    # p >= 4 and tails <= 3
    assert matching.same_word("тест", "тестова") is True
    assert matching.same_word("ліки", "ліків") is True
    # p = 3 with a tail of 3
    assert matching.same_word("лікаря", "ліки") is False
    # superseded by match-endings: p = 3, tail «ка» holds «к», not one of ENDING_LETTERS
    assert matching.same_word("бул", "булка") is False
    assert matching.same_word("бульбу", "булку") is False
    # p = 4 with a tail of 4 or more
    assert matching.same_word("тест", "тестовий") is False
    assert matching.same_word("тест", "тестування") is False
    # no common start
    assert matching.same_word("sxs", "asxsa") is False


# --- Seam 1: matches -------------------------------------------------------------------------------


def test_seam1_matches_yes_cases() -> None:
    yes = [
        ("тестові таски", "Тестовий таск"),
        ("тестові таски", "Тестова таска"),
        ("написати нотаріусу", NOTARY),
        ("лікаря", "Лікар"),
        ("ліки", "Купити ліки"),
        ("aSXSA", "aSXSA"),
        ("п'ятниця", "пʼятниця"),
        ("тест", "Тестова таска"),
        ("ліки", "Ліків купити"),
        ("про лікаря", "Лікар"),
    ]
    for query, title in yes:
        assert matching.matches(query, title) is True, (query, title)


def test_seam1_matches_no_cases() -> None:
    no = [
        ("тестові", "Finanzamt Umsatzsteuer, Miete"),
        ("таски", "Тестовий таск"),
        ("таски", "таски"),
        ("таски", "Купити ліки"),
        ("лікаря", "Випити ліки"),
        ("бульбу", "Купити булку"),
        ("тест", "Тестування"),
        ("SXS", "aSXSA"),
    ]
    for query, title in no:
        assert matching.matches(query, title) is False, (query, title)


# --- Seam 2: the searches ----------------------------------------------------------------------------


def test_seam2_find_tasks_finds_the_open_tasks_in_any_ending() -> None:
    work, _ = google(tasks=TASKS)
    assert work.find_tasks("тестові таски") == [
        TaskItem("t-1", "Тестовий таск"),
        TaskItem("t-2", "Тестова таска"),
    ]


def test_seam2_find_events_sends_no_q_reads_every_page_and_filters_by_matches() -> None:
    work, transport = google(pages=PAGES)
    found = work.find_events("лікаря", TIME_MIN, TIME_MAX)
    assert [(f.id, f.title) for f in found] == [("e-1", "Лікар"), ("e-5", "до лікаря")]
    sent = event_requests(transport)
    assert len(sent) == 2
    for request in sent:
        assert "q" not in query_of(request)


def test_seam2_find_events_any_one_pass_events_matching_any_text_in_time_order() -> None:
    work, transport = google(pages=PAGES)
    found = work.find_events_any(["лікар", "перукар", "таски"], TIME_MIN, TIME_MAX)
    assert [(f.id, f.title) for f in found] == [("e-0", "Перукар"), ("e-1", "Лікар"), ("e-5", "до лікаря")]
    sent = event_requests(transport)
    assert len(sent) == 2
    for request in sent:
        assert "q" not in query_of(request)


# --- Seam 3: several names ---------------------------------------------------------------------------


def test_seam3_titles_schema_has_optional_other_titles_array_of_strings() -> None:
    for name in PROPOSING:
        schema = tool(name).parameters_json_schema
        assert "title" in schema["required"], name
        assert "other_titles" not in schema.get("required", []), name
        other = schema["properties"]["other_titles"]
        assert other["type"] == "array", name
        assert other["items"]["type"] == "string", name
        assert "more names when she names several in one phrase" in other["description"], name


def test_seam3_descriptions_say_same_words_in_any_ending_not_contains() -> None:
    for name in PROPOSING:
        text = tool_text(name)
        assert "whose title contains the given name" not in text, name
        assert "part of the name" not in text, name
        assert "same words, in any ending" in text, name


def test_seam3_tasks_title_first_then_other_titles_one_queue() -> None:
    world = tasks_world()
    text = world.run("tasks_delete", {"title": "написати нотаріусу", "other_titles": ["тестові таски"]})
    assert text == f"Видалити «{NOTARY}» (1 з 3)?"
    assert world.proposed() == ["t-n", "t-1", "t-2"]


def test_seam3_calendar_delete_several_names_in_time_order() -> None:
    world = events_world()
    text = world.run("calendar_delete", {"title": "лікар", "other_titles": ["перукар"]})
    assert text.startswith("Видалити подію «Перукар» (")
    assert text.endswith("(1 з 3)?")
    assert world.proposed() == ["e-0", "e-1", "e-5"]


def test_seam3_other_titles_string_is_one_name_other_types_are_skipped() -> None:
    cases: list[tuple[object, list[str]]] = [
        ("тестові таски", ["t-n", "t-1", "t-2"]),
        (5, ["t-n"]),
        ({"x": "тестові"}, ["t-n"]),
        ([5, "тестові таски", None], ["t-n", "t-1", "t-2"]),
    ]
    for other, expected in cases:
        world = tasks_world()
        world.run("tasks_delete", {"title": "написати нотаріусу", "other_titles": other})
        assert world.proposed() == expected, other


def test_seam3_every_name_is_searched_and_nothing_found_by_any_is_not_found_of_title() -> None:
    world = tasks_world()
    text = world.run("tasks_complete", {"title": "бухгалтер", "other_titles": ["тестові"]})
    # Superseded by task-names: the name with no task and no guess is named before the first question.
    assert text == "Не знайшла «бухгалтер». Позначити «Тестовий таск» виконаною (1 з 2)?"
    assert world.proposed() == ["t-1", "t-2"]
    for name, nobody in (
        ("tasks_delete", tasks_world()),
        ("tasks_complete", tasks_world()),
        ("calendar_delete", events_world()),
    ):
        text = nobody.run(name, {"title": "бухгалтер", "other_titles": ["садівник", "таски"]})
        assert text == not_found("бухгалтер"), name
        assert nobody.proposed() == [], name


def test_edit_tools_find_through_the_new_matching() -> None:
    tasks = tasks_world()
    found_task = tasks.run("tasks_edit", {"title": "тестові", "new_day": "2026-11-20"})
    assert found_task != not_found("тестові")
    events = events_world()
    found_event = events.run("calendar_edit", {"title": "лікаря", "new_start_local": "2026-11-20T10:00"})
    assert found_event != not_found("лікаря")


def test_edit_tools_take_no_other_titles() -> None:
    for name in ("calendar_edit", "tasks_edit"):
        assert "other_titles" not in tool(name).parameters_json_schema["properties"], name


# --- Invariants ------------------------------------------------------------------------------------


def test_I1_matches_any_query_of_the_titles_own_words_full_or_cut_by_one_or_two() -> None:
    cases = [
        ("ТЕСТОВИЙ", "Тестовий таск"),  # full word, another case, a service word in the title
        ("тестови", "Тестовий таск"),  # 8 letters less one
        ("тестов", "Тестовий таск"),  # 8 letters less two
        ("тестов", "Тестова таска"),  # 7 letters less one
        ("лік", "Ліків купити"),  # 5 letters less two (ending letters «ів»): the shortest form
        ("лікі", "Ліків купити"),  # 5 letters less one (ending letter «в»)
        ("нотаріусу написати написати", NOTARY),  # several words, reversed, repeated
        ("готов зустріти", NOTARY),  # two cut words together
        ("П’ятниц", "Пʼятниця з мамою"),  # another apostrophe, cut by one
        ("'лікар'", "Лікар"),  # apostrophes at the edges
        ("ASXSA", "aSXSA підписати"),  # Latin, another case
        ("2025", "Податок 2025"),  # digits
        ("ліки", "Нагадування про ліки"),  # service and function words around it
        ("до лікаря", "до лікаря"),  # a short word of the title in the query
        ("купит", "Ліків купити"),  # the second word of the title
    ]
    for query, title in cases:
        assert matching.matches(query, title) is True, (query, title)


def test_I2_several_names_propose_each_found_item_exactly_once() -> None:
    task_cases: list[tuple[str, dict[str, object], list[str]]] = [
        ("tasks_delete", {"title": "тестовий таск", "other_titles": ["тестова таска"]}, ["t-1", "t-2"]),
        (
            "tasks_complete",
            {"title": "написати нотаріусу", "other_titles": ["написати нотаріусу", "тестові", "тестова"]},
            ["t-n", "t-1", "t-2"],
        ),
        ("tasks_delete", {"title": "", "other_titles": ["тестові"]}, ["t-1", "t-2"]),
        ("tasks_delete", {"title": "тестові", "other_titles": []}, ["t-1", "t-2"]),
        ("tasks_delete", {"title": "тестові", "other_titles": ["", "таски", "тестові"]}, ["t-1", "t-2"]),
    ]
    for name, args, expected in task_cases:
        world = tasks_world()
        world.run(name, args)
        assert world.proposed() == expected, (name, args)
    world = events_world()
    world.run("calendar_delete", {"title": "лікар", "other_titles": ["лікаря", "перукар", "лікар"]})
    assert world.proposed() == ["e-0", "e-1", "e-5"]


def test_I3_matches_is_false_when_a_query_word_has_no_word_differing_only_in_ending() -> None:
    cases = [
        ("лікаря", "Випити ліки"),  # common start 3, tail 3
        ("лікаря", "ЛІКИ"),
        ("бульбу", "Купити булку"),  # common start 3, tails 3 and 2
        ("тест", "Тестування"),  # common start 4, tail 6
        ("тест", "Тестовий таск"),  # common start 4, tail 4
        ("тестування", "Тест план"),  # the long tail on the query's side
        ("SXS", "aSXSA"),  # a part from the middle
        ("тестові нотаріусу", "Тестовий таск"),  # one word fits, the other does not
        ("таскові", "Тестовий таск"),  # would fit only the service word «таск»
        ("тестові", "Нагадування"),  # the title has only service words
        ("тестові", ""),
    ]
    for query, title in cases:
        assert matching.matches(query, title) is False, (query, title)
