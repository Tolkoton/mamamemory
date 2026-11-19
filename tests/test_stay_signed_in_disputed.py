"""Disputed contract tests of the slice stay-signed-in: sealed only after the slice planner answers.

Written by the slice tester from the sealed contract `.engine/slices/stay-signed-in.md` and the public
signatures only, without the code. Q1: a cookie signed with the session key and salt whose payload is not
JSON — is it «нечинне», so `renewed_session_cookie` gives `None` without an exception?
"""

from mamamemory import access
from tests.stay_signed_in_world import DAY_S, KEY, T0, WEEK_S, ago, session_at, signed_not_json


def test_Q1_a_cookie_signed_with_the_session_key_whose_payload_is_not_json_is_none_without_an_exception() -> (
    None
):
    # The anchor: the same key and salt sign a lawful session older than a day, and that one is renewed.
    assert (
        access.renewed_session_cookie(session_at(ago(T0, 2 * DAY_S)), T0, key=KEY, max_age_s=WEEK_S)
        is not None
    )
    assert access.renewed_session_cookie(signed_not_json(), T0, key=KEY, max_age_s=WEEK_S) is None
