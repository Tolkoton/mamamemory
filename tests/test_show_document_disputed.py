"""Disputed contract tests of the slice show-document: each depends on a question to the contract
(its id in the test's name) and is sealed only after the slice planner answers.

Written by the slice tester from the sealed contract `.engine/slices/show-document.md`, without the code.
"""

from tests.show_document_world import (
    SCHMIDT,
    T1,
    T2,
    T3,
    Docs,
    doc,
    question_of,
)


def test_q1_repeat_under_the_list_is_the_whole_reply_again_documents_included() -> None:
    world = Docs()
    world.put_case("c-1", SCHMIDT)
    world.put_doc("p-1", "c-1", created=T1)
    world.put_doc("f-1", "c-1", kind="file", mime="application/pdf", created=T2)
    world.ai.pick(SCHMIDT)
    first = world.show(SCHMIDT)
    question = question_of(first, "document_choose")
    again = world.reply(question, "повтори")
    assert again == first
    assert again is not None and again.documents == [
        doc("p-1", SCHMIDT),
        doc("f-1", SCHMIDT, kind="file", mime="application/pdf"),
    ]


def test_q2_equal_labels_are_numbered_among_themselves_when_another_stands_between() -> None:
    world = Docs()
    world.put_case("c-1", SCHMIDT)
    world.put_doc("p-1", "c-1", created=T1)
    world.put_doc("f-1", "c-1", kind="file", mime="application/pdf", created=T2)
    world.put_doc("p-2", "c-1", created=T3)
    world.ai.pick(SCHMIDT)
    reply = world.show(SCHMIDT)
    assert reply.choices == ["фото · 11 листопада (1)", "файл · 11 листопада", "фото · 11 листопада (2)"]
