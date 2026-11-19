"""Contract tests of the slice stay-signed-in: the sign-in lasts until she signs out herself.

Written by the slice tester from the sealed contract `.engine/slices/stay-signed-in.md` and the public
signatures only, without the code. Seam 1 (the renewal on `GET /`), Seam 2 (`renewed_session_cookie`)
and I1. The reading that depends on a question to the contract (Q1, a signed payload that is not JSON)
is in `tests/test_stay_signed_in_disputed.py`.
"""

from datetime import datetime, timedelta
from typing import Any
from urllib.parse import urlparse

from mamamemory import access
from tests.stay_signed_in_world import (
    DAY_S,
    FOUR_HUNDRED_DAYS_S,
    KEY,
    MAMA,
    OTHER_KEY,
    SUB,
    T0,
    WALKER_EMAIL,
    WALKER_SUB,
    WALKER_TOKEN,
    WEEK_S,
    Rig,
    ago,
    attributes,
    claims_of,
    cookie_value,
    epoch,
    forged,
    renewed_header,
    session_at,
    session_headers,
    signed,
    signed_not_json,
)

STRANGER_SUB = "2000000000000000002"
STRANGER_EMAIL = "Stranger.Name+tag@Gmail.com"


def renew(cookie: str | None, now: datetime, max_age_s: int = WEEK_S) -> str | None:
    return access.renewed_session_cookie(cookie, now, key=KEY, max_age_s=max_age_s)


def to_login(resp: Any) -> bool:
    return bool(resp.status_code == 302 and urlparse(resp.headers["location"]).path == "/auth/login")


# ------------------------------------------------------------------ Seam 2: renewed_session_cookie


def test_seam2_a_cookie_younger_than_a_day_is_not_renewed() -> None:
    for age in (0, 1, 3600, DAY_S - 1):
        assert renew(session_at(ago(T0, age)), T0) is None, age


def test_seam2_a_cookie_older_than_a_day_is_renewed_with_the_same_sub_and_email_and_iat_now() -> None:
    for age in (2 * DAY_S, 6 * DAY_S):
        value = renew(session_at(ago(T0, age)), T0)
        assert value is not None, age
        claims = claims_of(value, T0)
        assert (claims.sub, claims.email, claims.iat) == (SUB, MAMA, epoch(T0)), age


def test_seam2_exactly_renew_after_s_is_not_older_one_second_more_is() -> None:
    assert access.RENEW_AFTER_S == 86400
    assert renew(session_at(ago(T0, 86400)), T0) is None
    value = renew(session_at(ago(T0, 86401)), T0)
    assert value is not None
    claims = claims_of(value, T0)
    assert (claims.sub, claims.email, claims.iat) == (SUB, MAMA, epoch(T0))


def test_seam2_an_expired_cookie_is_none_and_one_at_the_limit_is_still_renewed() -> None:
    for age in (WEEK_S + 1, 8 * DAY_S, 30 * DAY_S):
        assert renew(session_at(ago(T0, age)), T0) is None, age
    at_limit = renew(session_at(ago(T0, WEEK_S)), T0)
    assert at_limit is not None
    claims = claims_of(at_limit, T0)
    assert (claims.sub, claims.email, claims.iat) == (SUB, MAMA, epoch(T0))


def test_seam2_a_foreign_signature_is_none_without_an_exception() -> None:
    old = ago(T0, 2 * DAY_S)
    for label, cookie in (
        ("forged", forged(session_at(old))),
        ("another key", session_at(old, key=OTHER_KEY)),
        ("another key, any payload", signed({"sub": SUB, "email": MAMA, "iat": epoch(old)}, key=OTHER_KEY)),
    ):
        assert renew(cookie, T0) is None, label


# ------------------------------------------------------------------ Seam 1: the renewal on GET /


def test_seam1_root_with_a_two_day_old_session_is_200_with_a_renewed_mm_session_cookie() -> None:
    rig = Rig()
    young = rig.open_root(session_at(ago(T0, 3600)))
    assert young.status_code == 200
    resp = rig.open_root(session_at(ago(T0, 2 * DAY_S)))
    assert resp.status_code == 200
    assert resp.text == young.text, "the shell, as before"
    header = renewed_header(resp)
    claims = claims_of(cookie_value(header), T0)
    assert (claims.sub, claims.email, claims.iat) == (SUB, MAMA, epoch(T0))
    flags = attributes(header)
    assert {"secure", "httponly", "samesite=lax", f"max-age={WEEK_S}"} <= flags, flags
    signed_in = rig.sign_in(rig.client())
    assert flags == attributes(renewed_header(signed_in)), (
        "the same flags as the session cookie of the sign-in"
    )


def test_seam1_root_with_a_session_exactly_one_day_old_is_not_renewed_one_second_older_is() -> None:
    rig = Rig()
    exact = rig.open_root(session_at(ago(T0, 86400)))
    assert exact.status_code == 200
    assert session_headers(exact) == []
    older = rig.open_root(session_at(ago(T0, 86401)))
    assert older.status_code == 200
    claims = claims_of(cookie_value(renewed_header(older)), T0)
    assert (claims.sub, claims.email, claims.iat) == (SUB, MAMA, epoch(T0))


def test_seam1_root_with_a_one_hour_old_session_is_200_without_set_cookie() -> None:
    rig = Rig()
    resp = rig.open_root(session_at(ago(T0, 3600)))
    assert resp.status_code == 200
    assert session_headers(resp) == []


def test_seam1_root_without_a_cookie_or_with_a_forged_one_is_302_to_login_without_set_cookie() -> None:
    rig = Rig()
    old = ago(T0, 2 * DAY_S)
    for label, cookie in (
        ("no cookie", None),
        ("empty cookie", ""),
        ("forged, two days old", forged(session_at(old))),
        ("another key, two days old", session_at(old, key=OTHER_KEY)),
    ):
        resp = rig.open_root(cookie)
        assert to_login(resp), (label, resp.status_code)
        assert session_headers(resp) == [], label


def test_seam1_walker_cookie_two_days_old_on_a_service_without_walker_token_is_302_without_set_cookie() -> (
    None
):
    rig = Rig(walker_token="")
    resp = rig.open_root(session_at(ago(T0, 2 * DAY_S), sub=WALKER_SUB, email=WALKER_EMAIL))
    assert to_login(resp), resp.status_code
    assert session_headers(resp) == []


def test_seam1_J4_AC8_with_400_days_an_eight_day_old_session_opens_the_conversation_and_is_renewed() -> None:
    rig = Rig(session_max_age_s=FOUR_HUNDRED_DAYS_S)
    shell = rig.open_root(session_at(T0))
    assert shell.status_code == 200
    resp = rig.open_root(session_at(ago(T0, 8 * DAY_S)))
    assert resp.status_code == 200, resp.headers.get("location")  # the conversation, not Google's sign-in
    assert resp.text == shell.text
    header = renewed_header(resp)
    assert f"max-age={FOUR_HUNDRED_DAYS_S}" in attributes(header), header
    claims = claims_of(cookie_value(header), T0, FOUR_HUNDRED_DAYS_S)
    assert (claims.sub, claims.email, claims.iat) == (SUB, MAMA, epoch(T0))


def test_seam1_chain_signed_in_at_t0_opened_at_day_6_and_at_day_10_with_a_week_stays_signed_in() -> None:
    rig = Rig(session_max_age_s=WEEK_S)
    http = rig.client()
    signed_in = rig.sign_in(http)
    assert signed_in.status_code == 302
    assert urlparse(signed_in.headers["location"]).path == "/"
    assert claims_of(cookie_value(renewed_header(signed_in)), T0).iat == epoch(T0)

    day6 = T0 + timedelta(days=6)
    rig.clock.at = day6
    opened = http.get("/")
    assert opened.status_code == 200, opened.headers.get("location")
    claims = claims_of(cookie_value(renewed_header(opened)), day6)
    assert (claims.sub, claims.email, claims.iat) == (SUB, MAMA, epoch(day6))
    assert [cookie.name for cookie in http.cookies.jar].count("mm_session") == 1

    rig.clock.at = T0 + timedelta(days=10)
    again = http.get("/")
    assert again.status_code == 200, again.headers.get("location")  # the session outlived its first week


def test_api_routes_do_not_renew_a_two_day_old_session() -> None:
    rig = Rig()
    http = rig.client()
    http.cookies.set("mm_session", session_at(ago(T0, 2 * DAY_S)))
    resp = http.get("/api/guide")
    assert resp.status_code == 200
    assert session_headers(resp) == []


# ------------------------------------------------------------------ I1


def test_I1_a_renewed_cookie_carries_the_old_sub_and_email_and_none_is_issued_without_a_valid_old_one() -> (
    None
):
    now = T0 + timedelta(days=30)
    old = ago(now, 2 * DAY_S)
    # The anchor: a payload signed by `signed` is read as a session, so the shapes below are real candidates.
    assert claims_of(signed({"sub": SUB, "email": MAMA, "iat": epoch(old)}), now).sub == SUB

    not_issued: list[tuple[str, str | None]] = [
        ("no cookie", None),
        ("empty", ""),
        ("garbage", "garbage"),
        ("dots only", "a.b.c"),
        ("forged", forged(session_at(old))),
        ("forged walker", forged(session_at(old, sub=WALKER_SUB, email=WALKER_EMAIL))),
        ("another key", session_at(old, key=OTHER_KEY)),
        ("the sign-in cookie as a session", access.login_cookie_value("state-1", "v" * 43, old, key=KEY)),
        ("empty object", signed({})),
        ("a list", signed([SUB, MAMA, epoch(old)])),
        ("a string", signed(SUB)),
        ("null", signed(None)),
        ("no sub", signed({"email": MAMA, "iat": epoch(old)})),
        ("no email", signed({"sub": SUB, "iat": epoch(old)})),
        ("no iat", signed({"sub": SUB, "email": MAMA})),
        ("iat not a number", signed({"sub": SUB, "email": MAMA, "iat": "yesterday"})),
        ("expired by one second", session_at(ago(now, WEEK_S + 1))),
        ("expired long ago", session_at(ago(now, 29 * DAY_S))),
        ("age 0", session_at(now)),
        ("an hour", session_at(ago(now, 3600))),
        ("exactly a day", session_at(ago(now, DAY_S))),
        ("issued in the future", session_at(now + timedelta(days=2))),
    ]
    for label, cookie in not_issued:
        assert renew(cookie, now) is None, label

    # Signed with the session key, the payload not JSON: not issued (whether it may raise instead is Q1).
    try:
        not_json = renew(signed_not_json(), now)
    except NotImplementedError:
        raise
    except Exception:
        not_json = None
    assert not_json is None

    # After the refusals, every account's cookie older than a day and up to the limit: its own sub and email.
    accounts = [
        (SUB, MAMA),
        (STRANGER_SUB, STRANGER_EMAIL),
        ("0042", "мама@приклад.укр"),
        (WALKER_SUB, WALKER_EMAIL),
    ]
    for sub, email in accounts:
        for age in (DAY_S + 1, 2 * DAY_S, WEEK_S):
            value = renew(session_at(ago(now, age), sub=sub, email=email), now)
            assert value is not None, (sub, age)
            claims = claims_of(value, now)
            assert (claims.sub, claims.email, claims.iat) == (sub, email, epoch(now)), (sub, age)

    # The limit is `max_age_s`: eight days are expired under a week and lawful under 400 days.
    eight_days = session_at(ago(now, 8 * DAY_S), sub=STRANGER_SUB, email=STRANGER_EMAIL)
    assert renew(eight_days, now) is None
    long_lived = renew(eight_days, now, FOUR_HUNDRED_DAYS_S)
    assert long_lived is not None
    claims = claims_of(long_lived, now, FOUR_HUNDRED_DAYS_S)
    assert (claims.sub, claims.email, claims.iat) == (STRANGER_SUB, STRANGER_EMAIL, epoch(now))
    at_limit = renew(session_at(ago(now, FOUR_HUNDRED_DAYS_S)), now, FOUR_HUNDRED_DAYS_S)
    assert at_limit is not None
    assert (claims_of(at_limit, now).sub, claims_of(at_limit, now).email) == (SUB, MAMA)
    assert renew(session_at(ago(now, FOUR_HUNDRED_DAYS_S + 1)), now, FOUR_HUNDRED_DAYS_S) is None

    # A repeat: the renewed cookie is young again for a day, then renewed with the same sub and email.
    first = renew(session_at(old, sub=STRANGER_SUB, email=STRANGER_EMAIL), now)
    assert first is not None
    assert renew(first, now + timedelta(hours=1)) is None
    later = now + timedelta(days=3)
    second = renew(first, later)
    assert second is not None
    claims = claims_of(second, later)
    assert (claims.sub, claims.email, claims.iat) == (STRANGER_SUB, STRANGER_EMAIL, epoch(later))

    # Over HTTP, on the walker's service (WALKER_TOKEN set): each account is renewed as itself;
    # without a valid cookie, nothing is issued.
    rig = Rig(walker_token=WALKER_TOKEN, at=now)
    for sub, email in ((WALKER_SUB, WALKER_EMAIL), (SUB, MAMA), (STRANGER_SUB, STRANGER_EMAIL)):
        resp = rig.open_root(session_at(old, sub=sub, email=email))
        assert resp.status_code == 200, (sub, resp.status_code)
        claims = claims_of(cookie_value(renewed_header(resp)), now)
        assert (claims.sub, claims.email, claims.iat) == (sub, email, epoch(now)), sub
    for label, cookie in (
        ("expired by one second", session_at(ago(now, WEEK_S + 1))),
        ("forged", forged(session_at(old))),
        ("another key", session_at(old, key=OTHER_KEY)),
        ("empty object", signed({})),
        ("no iat", signed({"sub": SUB, "email": MAMA})),
    ):
        resp = rig.open_root(cookie)
        assert to_login(resp), (label, resp.status_code)
        assert session_headers(resp) == [], label
