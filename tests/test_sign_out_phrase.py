"""Contract tests of the slice sign-out-phrase: «як вийти з акаунта?» gets the way to «Вийти» and the
sign-in stays as it was — the route intent `sign_out`, its hint, its reply, with the tools flag and without,
over HTTP.

Written by the slice tester from the sealed contract `.engine/slices/sign-out-phrase.md`, without the code.
Every expected text is written by hand from the contract. The readings that depend on a question to the
contract (the whole reply under every `reply_to`, the hint line word for word) live in
`tests/test_sign_out_phrase_disputed.py`.

Superseded in part by `.engine/slices/plan-edit-exits.md`: under a `plan` question the phrase goes to
`planning.answer_plan` first, which reads a sign-out request as `new_command` and passes it on
(`sign_out_phrase_world.plan_question`).
"""

import json
from collections import Counter
from typing import Any, get_args

from mamamemory import access, assistant
from mamamemory.replies import Question, QuestionKind, Reply
from tests.clarify_world import CLARIFY_PATH, clarified
from tests.sign_out_phrase_world import (
    ASK,
    PHRASES,
    SIGN_OUT,
    STATES,
    WRITES,
    PhraseScene,
    hint_before_other,
    run,
    text_of,
)
from tests.test_one_task_http import SUB, App

PLAN_Q = Question("plan", "p-1", "fp-1")
CASE_Q = Question("case", "m-1", None)
INTENTS_BEFORE = {
    "yes",
    "no",
    "not_needed",
    "case_name",
    "new_task",
    "edit",
    "note",
    "move",
    "plan_week",
    "unsure",
    "help",
    "working_on",
    "schedule",
    "tasks",
    "work_question",
    "recall",
    "other",
}
"""The route's intents before this slice (the sealed `ROUTE_SCHEMA` the slice adds one to)."""


def every_reply_to() -> list[Question | None]:
    """No `reply_to`, and one question of every kind a reply can carry."""
    kinds: tuple[QuestionKind, ...] = get_args(QuestionKind)
    return [None, *(Question(kind, f"q-{kind}", "fp" if kind == "plan" else None) for kind in kinds)]


def intents(schema: dict[str, Any]) -> list[str]:
    found: list[str] = schema["properties"]["intent"]["enum"]
    return found


# ------------------------------------------------------------------ Seam 1: the route


def test_seam1_sign_out_is_a_route_intent_under_none_a_plan_and_a_case_question_old_ones_kept() -> None:
    whole = intents(assistant.ROUTE_SCHEMA)
    assert "sign_out" in whole, whole
    assert len(whole) == len(set(whole)), whole
    assert INTENTS_BEFORE <= set(whole), INTENTS_BEFORE - set(whole)
    for reply_to in (None, PLAN_Q, CASE_Q):
        assert "sign_out" in intents(assistant.route_schema(reply_to)), reply_to
    # The schema the route model is handed for a phrase without a reply_to offers it too.
    scene = PhraseScene()
    scene.ai.plain_intent("sign_out")
    scene.send(ASK, "msg-1")
    handed = scene.ai.schemas.get("route", [])
    assert handed, "the route model was not asked"
    assert "sign_out" in intents(handed[-1]), handed[-1]


def test_seam1_sign_out_is_no_option_of_a_clarification_under_any_reply_to() -> None:
    for reply_to in every_reply_to():
        assert "sign_out" not in assistant.allowed(reply_to), reply_to
        options = assistant.route_schema(reply_to)["properties"].get("options")
        assert "sign_out" not in json.dumps(options, ensure_ascii=False), (reply_to, options)
    scene = PhraseScene()
    scene.ai.unsure("sign_out", "note")
    reply = scene.send("вийди з акаунта і запиши", "msg-1")
    assert reply.question is None or reply.question.kind != "clarify", reply
    assert scene.store.get(scene.session.account_id, CLARIFY_PATH) is None
    # Two lawful options are still a clarification: the refusal above was for `sign_out`.
    scene.ai.unsure("note", "new_task")
    clarified(scene.send("вийди з акаунта і запиши", "msg-2"))


def test_seam1_route_prompt_carries_the_sign_out_hint_its_three_examples_and_contrasts_before_other() -> None:
    scene = PhraseScene()
    scene.ai.plain_intent("other")
    scene.send("ну не знаю", "msg-1")
    prompts = scene.ai.prompts.get("route", [])
    assert prompts, "the route model was not asked"
    hint = hint_before_other(prompts[-1])
    for example in (*PHRASES, "нагадай вийти з дому"):
        assert example in hint, (example, hint)
    assert "help" in hint, hint
    assert "new_task" in hint, hint


def test_seam1_each_phrase_without_the_flag_gets_the_way_out_alone_and_nothing_but_the_route_is_asked() -> (
    None
):
    for n, phrase in enumerate(PHRASES):
        scene = PhraseScene()
        scene.ai.plain_intent("sign_out")
        reply = scene.send(phrase, f"msg-{n}")
        assert reply == Reply(SIGN_OUT), (phrase, reply)
        assert reply.question is None and reply.choices is None, reply
        assert scene.ai.calls == ["route"], (phrase, scene.ai.calls)
        assert scene.ai.loop_runs == [], "the tool loop ran without the flag"


# ------------------------------------------------------------------ Seam 2: with the flag


def test_seam2_with_the_flag_a_loop_that_calls_no_tool_hands_the_phrase_to_the_route_and_it_answers() -> None:
    for n, phrase in enumerate(PHRASES):
        scene = PhraseScene()
        scene.flag_on()
        scene.ai.loop_call = None
        scene.ai.plain_intent("sign_out")
        reply = scene.send(phrase, f"msg-{n}")
        assert text_of(reply) == SIGN_OUT, (phrase, reply)
        assert len(scene.ai.loop_runs) == 1, scene.ai.loop_runs
        assert scene.ai.calls.count("route") == 1, scene.ai.calls


def test_seam2_under_an_asking_when_question_the_parse_refuses_the_same_answer_and_the_draft_unchanged() -> (
    None
):
    scene = PhraseScene()
    question = scene.asking_when()
    scene.flag_on()
    before = scene.draft()
    assert before is not None
    scene.ai.plain_intent("sign_out")
    reply = scene.send(ASK, "msg-out", question)
    assert text_of(reply) == SIGN_OUT, reply
    assert scene.draft() == before


# ------------------------------------------------------------------ Seam 3: over HTTP


def test_seam3_http_message_gets_the_way_out_sets_no_session_cookie_and_the_session_still_opens_root() -> (
    None
):
    app = App()
    app.ai.route = {"intent": "sign_out"}
    app.sign_in()
    resp = app.client.post("/api/message", json={"text": ASK, "reply_to": None, "message_id": "msg-1"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["text"] == SIGN_OUT, resp.json()
    cookies = [str(h) for h in resp.headers.get_list("set-cookie")]
    assert not [h for h in cookies if h.startswith("mm_session=")], cookies
    assert app.store.get(SUB, access.SIGN_OUT_PATH) is None
    root = app.client.get("/")
    assert root.status_code == 200, (root.status_code, root.headers.get("location"))


# ------------------------------------------------------------------ I1


def test_I1_a_sign_out_phrase_never_changes_the_sign_in_and_does_nothing_beyond_other_on_the_same_path() -> (
    None
):
    runs = [(state, flag, 1) for state in STATES for flag in (False, True)]
    runs += [("nothing", False, 2), ("nothing", True, 2), ("case question", True, 2)]
    for n, (state, flag, times) in enumerate(runs):
        phrase = PHRASES[n % len(PHRASES)]
        sign = run(state, flag=flag, intent="sign_out", phrase=phrase, times=times)
        other = run(state, flag=flag, intent="other", phrase=phrase, times=times)
        where = (state, "flag" if flag else "no flag", phrase, times)
        assert "route" in sign.models, (where, "the phrase never reached the route", sign.models)
        if state == "plan question":
            # plan-edit-exits: «`reply_to.kind == "plan"` — у точці `PENDING_KINDS` (до циклу й `route`)»
            # — the phrase is read by `answer_plan` first (`new_command`), then goes the path without
            # a question.
            assert sign.models[0] == "parse_edit", (where, sign.models)
        assert text_of(sign.reply) == SIGN_OUT, (where, sign.reply)
        assert sign.signed_out is None, (where, sign.signed_out)
        assert sign.documents == other.documents, where
        assert not [call for call in sign.calendar if call in WRITES], (where, sign.calendar)
        beyond = Counter(sign.calendar) - Counter(other.calendar)
        assert not beyond, (where, "calendar calls beyond `other`", dict(beyond))
