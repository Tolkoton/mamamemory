"""Disputed contract tests of the slice sign-out: each takes one reading of a line of the sealed contract
`.engine/slices/sign-out.md` that can be read two ways, and names its question (Q1, Q2 of the tester's
hand-in). This file is sealed only after the slice planner answers.

Written by the slice tester from the contract and the public signatures only, without the code.
"""

from datetime import timedelta

from tests.sign_out_world import SESSION, SUB_A, T0, Rig, by_id, index_tree, location_path, session_removal

HOUR = timedelta(hours=1)
MINUTE = timedelta(minutes=1)


def test_Q1_logout_with_a_copy_already_revoked_records_nothing_and_the_newer_sign_in_keeps_opening() -> None:
    """Q1: «чинна сесія — `record_sign_out(account, now)`» — a cookie an earlier logout revoked is not a valid
    session (`current_session` refuses it), so its `POST /auth/logout` only removes it: the `at` of the
    earlier logout stays, and a sign-in made after that logout is not cut off by the old copy."""
    rig = Rig()
    phone, tablet = rig.browser(), rig.browser()
    rig.sign_in(phone)
    tablet.cookies.set(SESSION, str(phone.cookies.get(SESSION)))  # the copy on another device

    rig.clock.at = T0 + HOUR
    first = rig.logout(phone)
    assert first.status_code == 303, first.status_code
    assert rig.sign_out_doc(SUB_A) == {"at": 1795082400}  # 10:00:00 UTC

    rig.clock.at = T0 + HOUR + MINUTE
    rig.sign_in(phone)
    newer = str(phone.cookies.get(SESSION))
    assert rig.opens(newer)

    rig.clock.at = T0 + HOUR + 2 * MINUTE
    old = rig.logout(tablet)
    assert old.status_code == 303, old.status_code
    assert location_path(old) == "/auth/signed-out", old.headers.get("location")
    session_removal(old)
    assert rig.sign_out_doc(SUB_A) == {"at": 1795082400}
    assert rig.opens(newer)


def test_Q2_the_sign_out_window_is_hidden_in_index_html_by_the_hidden_attribute() -> None:
    """Q2: «вікно `#sign-out-window` (прихований шар …)» — hidden when the page opens, by the `hidden`
    attribute in `index.html` (the reading taken), not only by a style or a script."""
    window = by_id(index_tree(), "sign-out-window")
    assert "hidden" in window.attrs, window.attrs
