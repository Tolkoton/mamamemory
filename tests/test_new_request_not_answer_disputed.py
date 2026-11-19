"""Disputed contract tests of the slice new-request-not-answer: each depends on a question to the contract
(Q1-Q3 of the tester's hand-in) and fixes the reading the tester took; the file is sealed after the slice
planner's answer.

Written by the slice tester from the sealed contract `.engine/slices/new-request-not-answer.md`, without the
code. The tools-all scene's `NOW` is Thursday 12 November 2026, 09:07Z.
"""

from mamamemory import planning
from tests.new_request_world import BREAD, FITTER, RequestScene, asks_when_about


def test_Q1_the_punctuation_marks_of_the_language_at_the_edges_of_the_first_word_are_stripped() -> None:
    # Reading taken: «розділові знаки» are every punctuation mark (Unicode P*), not only ASCII ones.
    for text in ("«Додай» задачу купити хліб", "Додай… купити хліб", "„Додай“ чай", "—Додай хліб"):
        assert planning.new_request(text) is True, text


def test_Q2_a_first_word_with_a_hyphenated_particle_is_not_a_request_verb() -> None:
    # Reading taken: the first word is the first whitespace-separated word; a hyphen inside it is no edge.
    for text in ("додай-но задачу купити хліб", "Додай-но хліб"):
        assert planning.new_request(text) is False, text


def test_Q3_a_new_task_chosen_by_the_clarification_button_drops_the_asking_draft() -> None:
    # Reading taken: the clarification saved by `handle_message` carries `replace_asking` True (from its
    # first line), and the button replays it: the asking draft is dropped as by the route.
    s = RequestScene()
    s.asking_when()
    s.task_said(BREAD)
    clarify = s.clarification("купити хліб")
    reply = s.button(clarify.id, 1)
    asks_when_about(reply, BREAD)
    assert FITTER not in reply.text, reply
    assert s.titles() == [BREAD]
