"""Disputed contract tests of the slice sign-out-phrase: each fixes the reading taken on one question to the
contract `.engine/slices/sign-out-phrase.md`, and the file is sealed only after the slice planner answers.

Written by the slice tester from the sealed contract and the public signatures, without the code.
- Q1: «відповідь — рівно `SIGN_OUT_TEXT`» (I1) and «та сама відповідь» (Seam 2) — the whole reply is
  `Reply(SIGN_OUT_TEXT)` under every `reply_to` (no question, plan, buttons, card, documents), not just
  its text. Under a `plan` question (plan-edit-exits) the phrase is `new_command` to `answer_plan` and goes
  the path without a question, so the reply is the same `Reply(SIGN_OUT_TEXT)`.
- Q2: the route prompt carries the Seam's line «sign_out — …» word for word, before «other — щось інше.».
"""

from mamamemory.replies import Reply
from tests.sign_out_phrase_world import ASK, OTHER_HINT, PHRASES, SIGN_OUT, STATES, PhraseScene, run

HINT_LINE = (
    "sign_out — мама питає, як вийти з акаунта, чи просить вийти («як вийти з акаунта?», «вийди з акаунта», "
    "«як мені вилогінитись?»); це не help (що вміє асистент) і не new_task («нагадай вийти з дому» — задача)."
)
"""The Seam's line, word for word (the spike's text)."""


def test_Q1_the_whole_reply_is_the_way_out_alone_under_every_reply_to_with_the_flag_and_without() -> None:
    for n, state in enumerate(STATES):
        for flag in (False, True):
            phrase = PHRASES[n % len(PHRASES)]
            outcome = run(state, flag=flag, intent="sign_out", phrase=phrase)
            assert outcome.reply == Reply(SIGN_OUT), (state, flag, phrase, outcome.reply)


def test_Q2_route_prompt_carries_the_sign_out_line_word_for_word_before_other() -> None:
    scene = PhraseScene()
    scene.ai.plain_intent("sign_out")
    scene.send(ASK, "msg-1")
    prompts = scene.ai.prompts.get("route", [])
    assert prompts, "the route model was not asked"
    prompt = prompts[-1]
    assert HINT_LINE in prompt, prompt
    assert prompt.index(HINT_LINE) < prompt.index(OTHER_HINT), prompt
