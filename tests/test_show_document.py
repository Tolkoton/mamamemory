"""Contract tests of the slice show-document (Seams 1 and 2, the tool, the routing, I1): `cases.documents`
`show` / `answer` / `press` / `remember` / `stored_file`, `tools.case_show_material` and the step of
`assistant.handle_message` under the documents' questions.

Written by the slice tester from the sealed contract `.engine/slices/show-document.md`, without the code.
`recall/last` is written only by the real `recall.recall` or `show` by name, never by hand (Seam 1).
"""

from mamamemory import tools
from mamamemory.cases import documents
from mamamemory.replies import Question, Reply
from tests.show_document_world import (
    CASE_QUESTION,
    CHOOSE,
    DAY_11,
    HEX32,
    KOVAL,
    NOT_ACTUAL,
    NOT_FOUND,
    SCHMIDT,
    STOPPED,
    T1,
    T2,
    THREE_LABELS,
    Docs,
    doc,
    list_text,
    no_documents,
    question_of,
    schmidt_three,
    shown,
    utc,
)
from tests.work_recall_world import ZoneCalendar

# ------------------------------------------------------------------ Seam 1: «щойно говорили»


def test_seam1_after_recall_the_nameless_show_shows_that_cases_photo() -> None:
    world = Docs()
    world.put_case("c-1", SCHMIDT)
    world.put_doc("p-1", "c-1", text="аналіз крові")
    world.recall_case(SCHMIDT)
    assert world.show(None) == shown(SCHMIDT, doc("p-1", SCHMIDT))


def test_seam1_a_second_case_in_recall_is_the_one_shown_next() -> None:
    world = Docs()
    world.put_case("c-1", SCHMIDT)
    world.put_case("c-2", KOVAL)
    world.put_doc("p-1", "c-1")
    world.put_doc("k-1", "c-2", created=T2)
    world.recall_case(SCHMIDT)
    world.recall_case(KOVAL)
    assert world.show(None) == shown(KOVAL, doc("k-1", KOVAL))


def test_seam1_a_recall_that_found_no_case_leaves_the_previous_case() -> None:
    world = Docs()
    world.put_case("c-1", SCHMIDT)
    world.put_case("c-2", KOVAL)
    world.put_doc("p-1", "c-1")
    world.recall_case(SCHMIDT)
    assert world.recall_case(None).text == NOT_FOUND
    assert world.show(None) == shown(SCHMIDT, doc("p-1", SCHMIDT))


def test_seam1_a_recall_with_nothing_recorded_still_remembers_the_case() -> None:
    world = Docs()
    world.put_case("c-1", SCHMIDT)
    world.put_case("c-2", KOVAL)
    world.put_doc("p-1", "c-1")
    assert world.recall_case(KOVAL).text == f"Про «{KOVAL}» поки нічого не записано."
    assert world.show(None) == Reply(no_documents(KOVAL))


def test_seam1_without_recall_the_nameless_show_asks_which_case() -> None:
    world = Docs()
    world.put_case("c-1", SCHMIDT)
    world.put_doc("p-1", "c-1")
    reply = world.show(None)
    assert reply.text == CASE_QUESTION
    question_of(reply, "document_case")
    assert reply.choices is None and reply.documents is None


def test_seam1_a_remembered_case_that_is_gone_asks_which_case() -> None:
    world = Docs()
    world.put_case("c-1", SCHMIDT)
    world.put_doc("p-1", "c-1")
    world.recall_case(SCHMIDT)
    world.drop_case("c-1")
    reply = world.show(None)
    assert reply.text == CASE_QUESTION
    question_of(reply, "document_case")


def test_seam1_remember_is_what_the_nameless_show_reads() -> None:
    world = Docs()
    world.put_case("c-1", SCHMIDT)
    world.put_case("c-2", KOVAL)
    world.put_doc("k-1", "c-2")
    documents.remember(world.session, world.store, "c-2")
    assert world.show(None) == shown(KOVAL, doc("k-1", KOVAL))
    documents.remember(world.session, world.store, "c-1")
    assert world.show(None) == Reply(no_documents(SCHMIDT))


def test_seam1_a_show_by_name_is_remembered_for_the_nameless_show() -> None:
    world = Docs()
    world.put_case("c-1", SCHMIDT)
    world.put_case("c-2", KOVAL)
    world.put_doc("k-1", "c-2")
    world.ai.pick(KOVAL)
    assert world.show("пана Коваля") == shown(KOVAL, doc("k-1", KOVAL))
    world.ai.picking = False
    assert world.show(None) == shown(KOVAL, doc("k-1", KOVAL))


def test_seam1_a_name_the_model_does_not_find_is_not_found() -> None:
    world = Docs()
    world.put_case("c-1", SCHMIDT)
    world.put_doc("p-1", "c-1")
    world.ai.pick_value(None)
    assert world.show("пані Мюллер") == Reply(NOT_FOUND)


def test_seam1_repeat_under_the_case_question_asks_again_with_the_same_id_without_the_model() -> None:
    world = Docs()
    world.put_case("c-1", SCHMIDT)
    asked = world.show(None)
    question = question_of(asked, "document_case")
    calls = list(world.ai.calls)
    again = world.reply(question, "повтори")
    assert again == Reply(CASE_QUESTION, Question("document_case", question.id, None))
    assert world.ai.calls == calls


def test_seam1_stop_under_the_case_question_is_fine_and_the_question_is_gone() -> None:
    world = Docs()
    world.put_case("c-1", SCHMIDT)
    question = question_of(world.show(None), "document_case")
    calls = list(world.ai.calls)
    assert world.reply(question, "стоп") == Reply(STOPPED)
    assert world.ai.calls == calls
    assert world.reply(question, "повтори") is None


def test_seam1_the_third_repeat_under_the_case_question_stops_it() -> None:
    world = Docs()
    world.put_case("c-1", SCHMIDT)
    question = question_of(world.show(None), "document_case")
    same = Reply(CASE_QUESTION, Question("document_case", question.id, None))
    assert world.reply(question, "повтори") == same
    assert world.reply(question, "повтори") == same
    assert world.reply(question, "повтори") == Reply(STOPPED)
    assert world.reply(question, "повтори") is None


def test_seam1_a_name_under_the_case_question_shows_that_cases_documents() -> None:
    world = Docs()
    world.put_case("c-1", SCHMIDT)
    world.put_case("c-2", KOVAL)
    world.put_doc("k-1", "c-2")
    question = question_of(world.show(None), "document_case")
    world.ai.pick(KOVAL)
    assert world.reply(question, "пан Коваль") == shown(KOVAL, doc("k-1", KOVAL))


def test_seam1_a_name_not_found_under_the_case_question_is_no_answer() -> None:
    world = Docs()
    world.put_case("c-1", SCHMIDT)
    question = question_of(world.show(None), "document_case")
    world.ai.pick_value(None)
    assert world.reply(question, "що в мене завтра?") is None


def test_seam1_the_third_repeat_under_the_list_stops_it_and_a_press_is_not_actual() -> None:
    world = Docs()
    schmidt_three(world)
    world.ai.pick(SCHMIDT)
    first = world.show(SCHMIDT)
    question = question_of(first, "document_choose")
    for _ in range(2):
        again = world.reply(question, "повтори")
        assert again is not None
        assert (again.text, again.question, again.choices) == (first.text, first.question, first.choices)
    assert world.reply(question, "повтори") == Reply(STOPPED)
    assert world.press(question.id, "p-1") == Reply(NOT_ACTUAL)


def test_seam1_every_new_question_has_a_new_32_hex_id() -> None:
    world = Docs()
    schmidt_three(world)
    first = question_of(world.show(None), "document_case")
    second = question_of(world.show(None), "document_case")
    world.ai.pick(SCHMIDT)
    third = question_of(world.show(SCHMIDT), "document_choose")
    assert len({first.id, second.id, third.id}) == 3
    assert all(HEX32.fullmatch(q.id) for q in (first, second, third))


# ------------------------------------------------------------------ Seam 2: the list


def test_seam2_three_documents_are_three_labels_and_three_documents_oldest_first() -> None:
    world = Docs()
    expected = schmidt_three(world)
    world.ai.pick(SCHMIDT)
    reply = world.show(SCHMIDT)
    assert reply.text == list_text(SCHMIDT)
    question_of(reply, "document_choose")
    assert reply.choices == THREE_LABELS
    assert reply.documents == expected


def test_seam2_documents_created_at_the_same_moment_go_by_material_id() -> None:
    world = Docs()
    world.put_case("c-1", SCHMIDT)
    world.put_doc("m-b", "c-1", created=T2)
    world.put_doc("m-a", "c-1", kind="file", mime="application/pdf", created=T2)
    world.ai.pick(SCHMIDT)
    reply = world.show(SCHMIDT)
    assert reply.choices == ["файл · 11 листопада", "фото · 11 листопада"]
    assert reply.documents == [
        doc("m-a", SCHMIDT, kind="file", mime="application/pdf"),
        doc("m-b", SCHMIDT),
    ]


def test_seam2_a_case_with_notes_only_has_no_documents() -> None:
    world = Docs()
    world.put_case("c-1", SCHMIDT)
    world.put_case("c-2", KOVAL)
    world.put_note("n-1", "c-1")
    world.put_doc("k-1", "c-2")
    world.ai.pick(SCHMIDT)
    assert world.show(SCHMIDT) == Reply(no_documents(SCHMIDT))


def test_seam2_the_date_is_the_day_in_the_calendars_zone() -> None:
    world = Docs(calendar=ZoneCalendar("America/New_York"))
    world.put_case("c-1", SCHMIDT)
    # 11 Nov 03:00Z is 10 Nov 22:00 in New York.
    world.put_doc("p-1", "c-1", created=utc(2026, 11, 11, 3, 0))
    world.ai.pick(SCHMIDT)
    assert world.show(SCHMIDT) == shown(SCHMIDT, doc("p-1", SCHMIDT, date="10 листопада"))
    berlin = Docs()
    berlin.put_case("c-1", SCHMIDT)
    berlin.put_doc("p-1", "c-1", created=T1)
    berlin.ai.pick(SCHMIDT)
    assert berlin.show(SCHMIDT) == shown(SCHMIDT, doc("p-1", SCHMIDT, date=DAY_11))


def test_seam2_pressing_the_second_shows_exactly_it() -> None:
    world = Docs()
    expected = schmidt_three(world)
    world.ai.pick(SCHMIDT)
    question = question_of(world.show(SCHMIDT), "document_choose")
    assert world.press(question.id, "p-2") == shown(SCHMIDT, expected[1])


def test_seam2_a_second_press_is_not_actual() -> None:
    world = Docs()
    schmidt_three(world)
    world.ai.pick(SCHMIDT)
    question = question_of(world.show(SCHMIDT), "document_choose")
    world.press(question.id, "p-2")
    assert world.press(question.id, "p-2") == Reply(NOT_ACTUAL)
    assert world.press(question.id, "p-1") == Reply(NOT_ACTUAL)


def test_seam2_a_press_under_an_older_question_is_not_actual() -> None:
    world = Docs()
    expected = schmidt_three(world)
    world.ai.pick(SCHMIDT)
    old = question_of(world.show(SCHMIDT), "document_choose")
    new = question_of(world.show(SCHMIDT), "document_choose")
    assert world.press(old.id, "p-1") == Reply(NOT_ACTUAL)
    assert world.press(new.id, "p-1") == shown(SCHMIDT, expected[0])


def test_seam2_a_press_of_a_material_not_in_the_list_is_not_actual() -> None:
    world = Docs()
    schmidt_three(world)
    world.ai.pick(SCHMIDT)
    question = question_of(world.show(SCHMIDT), "document_choose")
    assert world.press(question.id, "k-1") == Reply(NOT_ACTUAL)
    assert world.press(question.id, "n-1") == Reply(NOT_ACTUAL)
    assert world.press(question.id, "nope") == Reply(NOT_ACTUAL)


def test_seam2_a_press_of_a_material_moved_to_another_case_is_not_actual() -> None:
    world = Docs()
    expected = schmidt_three(world)
    world.ai.pick(SCHMIDT)
    question = question_of(world.show(SCHMIDT), "document_choose")
    world.move("p-2", "c-2")
    assert world.press(question.id, "p-2") == Reply(NOT_ACTUAL)
    assert world.press(question.id, "f-1") == shown(SCHMIDT, expected[2])


def test_seam2_a_press_of_a_material_that_lost_its_original_is_not_actual() -> None:
    world = Docs()
    schmidt_three(world)
    world.ai.pick(SCHMIDT)
    question = question_of(world.show(SCHMIDT), "document_choose")
    world.drop_uri("p-1")
    assert world.press(question.id, "p-1") == Reply(NOT_ACTUAL)


def test_seam2_the_word_second_is_the_second_and_the_question_is_gone() -> None:
    world = Docs()
    expected = schmidt_three(world)
    world.ai.pick(SCHMIDT)
    question = question_of(world.show(SCHMIDT), "document_choose")
    world.ai.choose = 2
    assert world.reply(question, "другий") == shown(SCHMIDT, expected[1])
    assert world.ai.calls.count(CHOOSE) == 1
    assert world.press(question.id, "p-1") == Reply(NOT_ACTUAL)


def test_seam2_a_number_outside_the_list_or_not_whole_is_no_answer() -> None:
    for number in (None, 0, 4, -1, 2.5):
        world = Docs()
        schmidt_three(world)
        world.ai.pick(SCHMIDT)
        question = question_of(world.show(SCHMIDT), "document_choose")
        world.ai.choose = number
        assert world.reply(question, "той, що з печаткою") is None, number


def test_seam2_the_choose_prompt_holds_the_labels_and_the_first_words_of_the_texts() -> None:
    world = Docs()
    schmidt_three(world)
    world.ai.pick(SCHMIDT)
    question = question_of(world.show(SCHMIDT), "document_choose")
    world.ai.choose = 1
    world.reply(question, "той, де аналіз")
    prompts = world.ai.choose_prompts()
    assert len(prompts) == 1
    for label in THREE_LABELS:
        assert label in prompts[0], label
    for first_word in ("аналіз", "рецепт", "лист"):
        assert first_word in prompts[0], first_word


def test_seam2_repeat_under_the_list_is_the_same_question_and_labels() -> None:
    world = Docs()
    expected = schmidt_three(world)
    world.ai.pick(SCHMIDT)
    first = world.show(SCHMIDT)
    question = question_of(first, "document_choose")
    calls = list(world.ai.calls)
    again = world.reply(question, "повтори")
    assert again is not None
    assert again.text == list_text(SCHMIDT)
    assert again.question == Question("document_choose", question.id, None)
    assert again.choices == THREE_LABELS
    assert world.ai.calls == calls
    assert world.press(question.id, "f-1") == shown(SCHMIDT, expected[2])


def test_seam2_no_under_the_list_is_fine_without_the_model() -> None:
    world = Docs()
    schmidt_three(world)
    world.ai.pick(SCHMIDT)
    question = question_of(world.show(SCHMIDT), "document_choose")
    calls = list(world.ai.calls)
    assert world.reply(question, "ні") == Reply(STOPPED)
    assert world.ai.calls == calls
    assert world.press(question.id, "p-1") == Reply(NOT_ACTUAL)


def test_seam2_words_under_a_question_that_is_not_current_are_no_answer() -> None:
    world = Docs()
    schmidt_three(world)
    world.ai.pick(SCHMIDT)
    old = question_of(world.show(SCHMIDT), "document_choose")
    question_of(world.show(SCHMIDT), "document_choose")
    world.ai.choose = 1
    assert world.reply(old, "перший") is None
    assert world.reply(old, "стоп") is None
    fresh = Docs()
    assert fresh.reply(Question("document_case", "0" * 32, None), "стоп") is None


def test_seam2_null_under_the_list_goes_on_through_handle_message() -> None:
    world = Docs()
    schmidt_three(world)
    world.ai.pick(SCHMIDT)
    question = question_of(world.show(SCHMIDT), "document_choose")
    world.ai.choose = None
    world.put("w-1", "договір", "2026-11-11T11:00:00+00:00")
    world.ai.plain_intent("work_question")
    reply = world.message_any("що я робила вчора?", "msg-1", question)
    assert reply.text == "Учора о 12:00 ви працювали над договором."
    assert world.ai.calls.count(CHOOSE) == 1


def test_seam2_handle_message_routes_words_under_the_list_to_documents() -> None:
    world = Docs()
    expected = schmidt_three(world)
    world.ai.pick(SCHMIDT)
    question = question_of(world.show(SCHMIDT), "document_choose")
    world.ai.choose = 3
    world.ai.plain_intent("work_question")
    assert world.message_any("третій", "msg-1", question) == shown(SCHMIDT, expected[2])


def test_seam2_handle_message_routes_stop_under_the_case_question_to_documents() -> None:
    world = Docs()
    world.put_case("c-1", SCHMIDT)
    question = question_of(world.show(None), "document_case")
    world.ai.plain_intent("work_question")
    assert world.message_any("стоп", "msg-1", question) == Reply(STOPPED)


# ------------------------------------------------------------------ stored_file


def test_stored_file_is_the_accounts_material_with_an_original_else_none() -> None:
    world = Docs()
    schmidt_three(world)
    world.put_doc("bare", "c-1", gs_uri=False)
    other = world.other()
    other.put_doc("x-1", "c-1")
    found = documents.stored_file(world.session, world.store, "p-1")
    assert found is not None
    assert (found.material_id, found.gs_uri, found.mime) == (
        "p-1",
        "gs://test-bucket/acc-1/p-1",
        "image/jpeg",
    )
    for missing in ("n-1", "bare", "x-1", "nope"):
        assert documents.stored_file(world.session, world.store, missing) is None, missing


# ------------------------------------------------------------------ the tool


def test_case_show_material_is_a_tool_with_an_optional_case_name_and_runs_show() -> None:
    assert tools.case_show_material in tools.TOOLS
    assert tools.case_show_material.name == "case_show_material"
    schema = tools.case_show_material.parameters_json_schema
    assert set(schema["properties"]) == {"case_name"}
    assert schema["properties"]["case_name"]["type"] == "string"
    assert "case_name" not in schema.get("required", [])
    for example in ("покажи мені сам документ", "покажи аналізи пані Шмідт", "відкрий документ"):
        assert example in tools.case_show_material.description, example

    world = Docs()
    expected = schmidt_three(world)
    for args in ({}, {"case_name": ""}):
        result = world.tool(args)
        assert result.reply is not None
        assert result.reply.text == CASE_QUESTION
        question_of(result.reply, "document_case")
        assert result.summary == CASE_QUESTION
    world.ai.pick(SCHMIDT)
    named = world.tool({"case_name": "пані Шмідт"}, "покажи аналізи пані Шмідт")
    assert named.reply is not None
    assert named.reply.text == list_text(SCHMIDT)
    assert named.reply.documents == expected
    assert named.summary == named.reply.text


# ------------------------------------------------------------------ I1


def test_I1_documents_shown_are_only_the_sessions_with_an_original_of_the_named_case() -> None:
    world = Docs()
    expected = schmidt_three(world)
    world.put_doc("u-1", None, created=T1)  # an unplaced photo with its original
    world.put_doc("bare", "c-1", gs_uri=False, created=T1)  # a photo of the case without an original
    other = world.other()
    other.put_case("c-1", SCHMIDT)
    other.put_case("c-9", "пані Мюллер")
    other.put_doc("x-1", "c-1", created=T1)  # the other account's photo in a case with the same id
    other.put_doc("p-3", "c-1", created=T1)  # the other account's photo with an id mama does not have
    other.recall_case("пані Мюллер")  # the other account's recall/last
    koval = [doc("k-1", KOVAL)]

    # by name
    world.ai.pick(SCHMIDT)
    listed = world.show("Шмідтової")
    assert listed.text == list_text(SCHMIDT)
    assert listed.documents == expected
    world.ai.pick(KOVAL)
    assert world.show(KOVAL) == Reply(f"{KOVAL} · {DAY_11}", documents=koval)

    # nameless: the other account's recall/last is not mama's
    fresh = Docs(store=world.store, ai=world.ai, calendar=world.calendar)
    fresh.session = world.other("acc-3").session
    fresh.put_case("c-1", SCHMIDT)
    fresh.put_doc("y-1", "c-1")
    assert fresh.show(None).text == CASE_QUESTION
    # nameless after mama's own recall
    world.recall_case(SCHMIDT)
    assert world.show(None).documents == expected

    # presses: own, other account's, another case's, unplaced, without original
    world.ai.pick(SCHMIDT)
    for material_id in ("x-1", "p-3", "k-1", "u-1", "bare", "n-1"):
        question = question_of(world.show(SCHMIDT), "document_choose")
        assert world.press(question.id, material_id) == Reply(NOT_ACTUAL), material_id
    for index, item in enumerate(expected):
        question = question_of(world.show(SCHMIDT), "document_choose")
        assert world.press(question.id, item.material_id) == shown(SCHMIDT, item)
        # words under the list: the same index by the model's number
        question = question_of(world.show(SCHMIDT), "document_choose")
        world.ai.choose = index + 1
        assert world.reply(question, "оцей") == shown(SCHMIDT, item)
    # a press after a refused press under the same question still works
    question = question_of(world.show(SCHMIDT), "document_choose")
    assert world.press(question.id, "x-1") == Reply(NOT_ACTUAL)
    assert world.press(question.id, "p-1") == shown(SCHMIDT, expected[0])
