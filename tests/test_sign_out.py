"""Contract tests of the slice sign-out: «Вийти» signs the account out and revokes its copied cookies.

Written by the slice tester from the sealed contract `.engine/slices/sign-out.md` and the public signatures
only, without the code. Seam 1 (the sign-out and the revocation), Seam 2 (the account chooser), Seam 3 (the
shell and the guide on the server), I1, I3. The window's functions in `help.js` and I2 are tested by node in
`src/mamamemory/web/sign_out_contract.test.js`; the markup in `tests/test_sign_out_web.py`. Disputed readings
(questions to the contract) live in `tests/test_sign_out_disputed.py`.
"""

from datetime import timedelta
from typing import Any
from urllib.parse import parse_qs, urlparse

from mamamemory import access
from mamamemory.errors import MissingScopes
from mamamemory.integrations.google_auth import GoogleAuth
from mamamemory.integrations.store import InMemoryStore
from tests.sign_in_pages_world import read_page, sign_in_page_answered
from tests.sign_out_world import (
    AGAIN,
    KEY,
    LOGIN,
    LOGIN_MAX_AGE_S,
    MAMA,
    OLENA,
    OTHER_KEY,
    SESSION,
    SIGNED_OUT,
    SUB_A,
    SUB_B,
    T0,
    TO_LOGIN,
    WALKER_EMAIL,
    WALKER_SUB,
    WALKER_TOKEN,
    WEEK_S,
    FakeGoogle,
    Rig,
    SignOutReadFails,
    directives,
    epoch,
    flags,
    forged,
    href_parts,
    location_path,
    login_cookie_of,
    make_config,
    session_at,
    session_removal,
    set_cookies,
)

HOUR = timedelta(hours=1)
SECOND = timedelta(seconds=1)
TASKS = "https://www.googleapis.com/auth/tasks"
VERIFIER = "verifier-1-" + "v" * 43


def signed_out_303(resp: Any) -> None:
    assert resp.status_code == 303, (resp.status_code, resp.text)
    assert location_path(resp) == SIGNED_OUT, resp.headers.get("location")
    assert urlparse(resp.headers["location"]).netloc in ("", "testserver"), resp.headers["location"]


def no_sign_out_anywhere(rig: Rig) -> None:
    for account in (SUB_A, SUB_B, WALKER_SUB):
        assert rig.sign_out_doc(account) is None, account


def page_button(resp: Any) -> str | None:
    """The one link-button of a sign-in page."""
    assert resp.status_code == 200, (resp.status_code, resp.headers.get("location"))
    links = read_page(resp.text).links
    assert len(links) == 1, links
    return links[0][0]


def is_again(href: str | None) -> bool:
    path, query = href_parts(href)
    return path == TO_LOGIN and query == {"again": ["1"]}


def is_plain(href: str | None) -> bool:
    path, query = href_parts(href)
    return path == TO_LOGIN and query == {}


def prompt_of(url: str) -> set[str]:
    """The `prompt` of a Google address, as the set of its space-separated values (`+` and `%20` alike)."""
    values = parse_qs(urlparse(url).query).get("prompt", [])
    assert len(values) == 1, url
    return set(values[0].split())


# ------------------------------------------------------------------ Seam 1: record_sign_out, signed_out_since


def test_seam1_record_sign_out_writes_at_as_the_epoch_second_of_now_for_that_account_only() -> None:
    store = InMemoryStore()
    access.record_sign_out(store, SUB_A, T0)
    assert store.get(SUB_A, access.SIGN_OUT_PATH) == {"at": 1795078800}  # 2026-11-19 09:00:00 UTC
    assert store.get(SUB_B, access.SIGN_OUT_PATH) is None
    access.record_sign_out(store, SUB_A, T0 + HOUR)
    assert store.get(SUB_A, access.SIGN_OUT_PATH) == {"at": 1795082400}
    assert access.SIGN_OUT_PATH == "private/sign_out"


def test_seam1_signed_out_since_is_true_for_iat_up_to_at_false_after_it_or_without_a_readable_doc() -> None:
    store = InMemoryStore()
    store.set(SUB_A, access.SIGN_OUT_PATH, {"at": 1795078800})
    assert access.signed_out_since(store, SUB_A, 1795078800) is True  # the very second: revoked (Q3)
    assert access.signed_out_since(store, SUB_A, 1795078799) is True
    assert access.signed_out_since(store, SUB_A, 1794992400) is True
    assert access.signed_out_since(store, SUB_A, 1795078801) is False
    assert access.signed_out_since(store, SUB_B, 1795078800) is False  # no document of B
    unreadables: list[dict[str, Any]] = [
        {},
        {"when": 1795078800},
        {"at": "x"},
        {"at": None},
        {"at": [1795078800]},
        {"at": {}},
    ]
    for unreadable in unreadables:
        store.set(SUB_A, access.SIGN_OUT_PATH, unreadable)
        assert access.signed_out_since(store, SUB_A, 1795078700) is False, unreadable


# ------------------------------------------------------------------ Seam 1: POST /auth/logout, the revocation


def test_seam1_logout_of_a_valid_session_is_303_to_signed_out_removes_the_cookie_and_records_now() -> None:
    rig = Rig()
    http = rig.browser()
    signed_in = rig.sign_in(http)
    given = [h for h in set_cookies(signed_in, SESSION) if "max-age=0" not in h.lower()]
    assert len(given) == 1, given
    rig.clock.at = T0 + HOUR
    resp = rig.logout(http)
    signed_out_303(resp)
    removal = session_removal(resp)
    assert {"secure", "httponly", "samesite=lax"} <= flags(removal), removal
    assert flags(removal) == flags(given[0]), (removal, given[0])
    assert rig.sign_out_doc(SUB_A) == {"at": 1795082400}  # 10:00:00, the clock of the sign-out


def test_seam1_after_logout_the_copy_saved_before_gets_the_sign_in_on_root_and_401_on_api() -> None:
    rig = Rig()
    http = rig.browser()
    rig.sign_in(http)
    copy = str(http.cookies.get(SESSION))
    assert rig.opens(copy)
    rig.clock.at = T0 + HOUR
    signed_out_303(rig.logout(http))
    root = rig.browser(copy).get("/")
    assert root.status_code == 302, root.status_code
    assert location_path(root) == TO_LOGIN, root.headers.get("location")
    assert rig.browser(copy).get("/api/guide").status_code == 401


def test_seam1_a_cookie_renewed_by_root_before_the_logout_is_refused_too() -> None:
    rig = Rig()
    phone = rig.browser()
    rig.sign_in(phone)
    rig.clock.at = T0 + 2 * timedelta(days=1)
    opened = phone.get("/")
    assert opened.status_code == 200
    renewed = [h for h in set_cookies(opened, SESSION) if "max-age=0" not in h.lower()]
    assert len(renewed) == 1, "GET / did not renew a two-day-old session"
    renewed_value = str(phone.cookies.get(SESSION))
    assert access.verify_session_cookie(renewed_value, rig.clock.at, key=KEY, max_age_s=WEEK_S).iat == epoch(
        T0 + 2 * timedelta(days=1)
    )
    tablet = rig.browser(renewed_value)
    rig.clock.at = T0 + 2 * timedelta(days=1) + HOUR
    signed_out_303(rig.logout(phone))
    assert rig.refused(renewed_value)
    assert tablet.get("/").status_code == 302


def test_seam1_a_new_sign_in_of_the_same_account_after_the_logout_opens_the_conversation() -> None:
    rig = Rig()
    http = rig.browser()
    rig.sign_in(http)
    rig.clock.at = T0 + HOUR
    signed_out_303(rig.logout(http))
    button = page_button(http.get(SIGNED_OUT))
    rig.clock.at = T0 + HOUR + 5 * SECOND
    rig.sign_in(http, "a", str(button))
    assert http.get("/").status_code == 200
    assert http.get("/api/guide").status_code == 200
    assert rig.opens(str(http.cookies.get(SESSION)))


def test_seam1_another_account_b_is_not_touched_by_the_logout_of_a() -> None:
    rig = Rig()
    mama, olena = rig.browser(), rig.browser()
    rig.sign_in(mama, "a")
    rig.sign_in(olena, "b")
    rig.clock.at = T0 + HOUR
    signed_out_303(rig.logout(mama))
    assert rig.sign_out_doc(SUB_B) is None
    assert olena.get("/").status_code == 200
    assert olena.get("/api/guide").status_code == 200
    assert rig.opens(str(olena.cookies.get(SESSION)))


def test_seam1_logout_without_a_cookie_is_303_with_no_set_cookie_and_no_record() -> None:
    rig = Rig()
    rig.clock.at = T0 + HOUR
    resp = rig.logout(rig.browser())
    signed_out_303(resp)
    assert resp.headers.get_list("set-cookie") == []
    no_sign_out_anywhere(rig)


def test_seam1_logout_with_an_invalid_cookie_is_303_removes_it_and_records_nothing() -> None:
    now = T0 + HOUR
    valid = session_at(T0)
    invalid = [
        ("forged", forged(valid, session_at(T0, sub=SUB_B, email=OLENA))),
        ("another key", session_at(T0, key=OTHER_KEY)),
        ("expired", session_at(now - timedelta(seconds=WEEK_S + 60))),
        ("garbage", "garbage"),
        ("walker cookie on a service without WALKER_TOKEN", session_at(T0, WALKER_SUB, WALKER_EMAIL)),
    ]
    for label, cookie in invalid:
        rig = Rig()
        rig.clock.at = now
        resp = rig.logout(rig.browser(cookie))
        signed_out_303(resp)
        removal = session_removal(resp)
        assert {"secure", "httponly", "samesite=lax"} <= flags(removal), (label, removal)
        no_sign_out_anywhere(rig)


def test_seam1_get_auth_logout_is_405_and_signs_nothing_out_only_post_does() -> None:
    rig = Rig()
    http = rig.browser()
    rig.sign_in(http)
    copy = str(http.cookies.get(SESSION))
    rig.clock.at = T0 + HOUR
    got = http.get("/auth/logout")
    assert got.status_code == 405, got.status_code
    assert rig.sign_out_doc(SUB_A) is None
    assert rig.opens(copy)
    signed_out_303(rig.logout(http))
    assert rig.refused(copy)


def test_seam1_signed_out_page_is_200_with_its_text_one_button_to_login_again_and_no_store() -> None:
    rig = Rig()
    resp = rig.browser().get(SIGNED_OUT)
    assert resp.status_code == 200, (resp.status_code, resp.headers.get("location"))
    assert resp.headers.get("content-type", "").startswith("text/html"), resp.headers.get("content-type")
    page = read_page(resp.text)
    assert "Ви вийшли." in page.text, page.text
    assert "Мамина пам'ять" in page.text, page.text
    assert len(page.links) == 1, page.links
    href, label = page.links[0]
    assert label == "Увійти", label
    assert is_again(href), href
    assert "no-store" in directives(resp.headers.get("cache-control")), resp.headers.get("cache-control")
    assert [h for h in set_cookies(resp, SESSION) if "max-age=0" not in h.lower()] == []


def test_seam1_a_store_failure_on_the_sign_out_read_is_raised_as_on_any_other_read() -> None:
    rig = Rig(store=SignOutReadFails())
    cookie = session_at(T0)
    guide = rig.browser(cookie).get("/api/guide")
    assert guide.status_code == 500, guide.status_code
    root = rig.browser(cookie).get("/")
    assert root.status_code == 500, root.status_code


# ------------------------------------------------------------------ Seam 2: the account chooser


def test_seam2_real_google_auth_asks_for_the_account_chooser_only_with_choose_account() -> None:
    google = GoogleAuth(make_config())
    url, state, verifier = google.authorization_url(choose_account=True)
    assert prompt_of(url) == {"select_account", "consent"}, url
    assert state and verifier
    plain, _, _ = google.authorization_url()
    assert prompt_of(plain) == {"consent"}, plain
    explicit, _, _ = google.authorization_url(choose_account=False)
    assert prompt_of(explicit) == {"consent"}, explicit


def test_seam2_login_with_again_1_calls_google_with_choose_account_and_marks_mm_login_again() -> None:
    rig = Rig()
    http = rig.browser()
    again = http.get(AGAIN)
    assert again.status_code == 302, again.status_code
    assert rig.google.calls == [{"choose_account": True}]
    assert access.login_cookie_again(login_cookie_of(again), key=KEY) is True
    plain = http.get(TO_LOGIN)
    assert plain.status_code == 302, plain.status_code
    assert rig.google.calls == [{"choose_account": True}, {}]
    assert access.login_cookie_again(login_cookie_of(plain), key=KEY) is False


def test_seam2_login_cookie_again_is_true_only_for_a_validly_signed_again_cookie_and_never_raises() -> None:
    again = access.login_cookie_value("state-1", VERIFIER, T0, key=KEY, again=True)
    plain = access.login_cookie_value("state-1", VERIFIER, T0, key=KEY)
    assert access.login_cookie_again(again, key=KEY) is True
    assert access.login_cookie_again(plain, key=KEY) is False
    assert (
        access.login_cookie_again(access.login_cookie_value("s", VERIFIER, T0, key=KEY, again=False), key=KEY)
        is False
    )
    for label, value in [
        ("none", None),
        ("empty", ""),
        ("garbage", "garbage"),
        ("another key", access.login_cookie_value("state-1", VERIFIER, T0, key=OTHER_KEY, again=True)),
        ("forged", forged(again, plain)),
        ("a session cookie", session_at(T0)),
    ]:
        assert access.login_cookie_again(value, key=KEY) is False, label
    # The age is the callback's business: an old again cookie is still read as again («задовго» → again=1).
    old = access.login_cookie_value("state-1", VERIFIER, T0 - timedelta(days=30), key=KEY, again=True)
    assert access.login_cookie_again(old, key=KEY) is True
    state, verifier = access.read_login_cookie(again, T0, key=KEY, max_age_s=LOGIN_MAX_AGE_S)
    assert (state, verifier) == ("state-1", VERIFIER)


def test_seam2_sign_in_pages_button_goes_to_login_again_when_mm_login_is_again_else_to_login() -> None:
    def cancelled(rig: Rig, start: str) -> Any:
        http = rig.browser()
        state = rig.login(http, start)
        return http.get("/auth/callback", params={"error": "access_denied", "state": state})

    def slow(rig: Rig, start: str) -> Any:
        http = rig.browser()
        state = rig.login(http, start)
        rig.clock.at = rig.clock.at + timedelta(seconds=LOGIN_MAX_AGE_S + 60)
        return http.get("/auth/callback", params={"code": "a-1", "state": state})

    def failed(rig: Rig, start: str) -> Any:
        http = rig.browser()
        state = rig.login(http, start)
        return http.get("/auth/callback", params={"error": "server_error", "state": state})

    def scopes(rig: Rig, start: str) -> Any:
        http = rig.browser()
        state = rig.login(http, start)
        return http.get("/auth/callback", params={"code": "a-1", "state": state})

    cases = [
        ("cancelled", cancelled, None),
        ("slow", slow, None),
        ("failed", failed, None),
        ("scopes", scopes, MissingScopes(frozenset({TASKS}))),
    ]
    for reason, page, error in cases:
        again_page = page(Rig(google=FakeGoogle(exchange_error=error)), AGAIN)
        sign_in_page_answered(again_page, reason)
        assert is_again(page_button(again_page)), (reason, page_button(again_page))
        plain_page = page(Rig(google=FakeGoogle(exchange_error=error)), TO_LOGIN)
        sign_in_page_answered(plain_page, reason)
        assert is_plain(page_button(plain_page)), (reason, page_button(plain_page))


# ------------------------------------------------------------------ Seam 3: the shell and the guide


def test_seam3_root_with_a_session_is_no_cache_no_store() -> None:
    rig = Rig()
    http = rig.browser()
    rig.sign_in(http)
    resp = http.get("/")
    assert resp.status_code == 200
    assert directives(resp.headers.get("cache-control")) == {"no-cache", "no-store"}, resp.headers.get(
        "cache-control"
    )


def test_seam3_manifest_and_scripts_stay_no_cache() -> None:
    rig = Rig()
    http = rig.browser()
    rig.sign_in(http)
    for path in ("/manifest.webmanifest", "/help.js"):
        resp = http.get(path)
        assert resp.status_code == 200, (path, resp.status_code)
        assert resp.headers.get("cache-control") == "no-cache", (path, resp.headers.get("cache-control"))


def test_seam3_api_guide_answers_the_email_of_the_sessions_account_beside_the_reply() -> None:
    rig = Rig()
    mama, olena = rig.browser(), rig.browser()
    rig.sign_in(mama, "a")
    rig.sign_in(olena, "b")
    for http, email in ((mama, MAMA), (olena, OLENA)):
        resp = http.get("/api/guide")
        assert resp.status_code == 200, resp.status_code
        body = resp.json()
        assert body.get("email") == email, body
        assert isinstance(body["reply"]["text"], str) and body["reply"]["text"], body


def test_seam3_walker_logout_on_its_service_removes_the_cookie_records_nothing_its_file_still_opens() -> None:
    rig = Rig(walker_token=WALKER_TOKEN)
    http = rig.browser()
    login_file = rig.walker_login(http)
    assert http.get("/").status_code == 200
    rig.clock.at = T0 + HOUR
    resp = rig.logout(http)
    signed_out_303(resp)
    session_removal(resp)
    assert rig.sign_out_doc(WALKER_SUB) is None
    no_sign_out_anywhere(rig)
    for _ in range(3):  # three passes a run, each loading the same login file
        rig.clock.at = rig.clock.at + timedelta(minutes=5)
        assert rig.browser(login_file).get("/").status_code == 200
        signed_out_303(rig.logout(rig.browser(login_file)))
    assert rig.browser(login_file).get("/api/guide").status_code == 200


def test_seam3_callback_without_mm_login_when_the_sign_out_read_fails_is_the_failed_page_not_500() -> None:
    rig = Rig(store=SignOutReadFails())
    http = rig.browser(session_at(T0))
    resp = http.get("/auth/callback", params={"code": "a-1", "state": "state-1"})
    sign_in_page_answered(resp, "failed")


# ------------------------------------------------------------------ I1


def test_I1_no_cookie_of_a_issued_up_to_its_logout_opens_root_or_api_a_new_sign_in_does_others_kept() -> None:
    rig = Rig()
    phone, tablet, olena = rig.browser(), rig.browser(), rig.browser()
    rig.sign_in(phone, "a")
    first = str(phone.cookies.get(SESSION))
    tablet.cookies.set(SESSION, first)  # the copy on another device
    rig.sign_in(olena, "b")
    b_cookie = str(olena.cookies.get(SESSION))

    rig.clock.at = T0 + timedelta(days=2)
    assert phone.get("/").status_code == 200  # renewed: a new iat, the same account
    renewed = str(phone.cookies.get(SESSION))
    assert renewed != first

    out1 = T0 + timedelta(days=2, hours=1)
    rig.clock.at = out1
    signed_out_303(rig.logout(phone))
    same_second = session_at(out1)
    for label, cookie in [
        ("the copy of the first sign-in", first),
        ("the renewed cookie that signed out", renewed),
        ("issued in the very second of the logout", same_second),
        ("issued an hour before", session_at(out1 - HOUR)),
    ]:
        assert rig.refused(cookie), label
    assert tablet.get("/").status_code == 302
    assert rig.opens(b_cookie)
    assert rig.sign_out_doc(SUB_B) is None

    rig.clock.at = out1 + SECOND
    rig.sign_in(phone, "a", AGAIN)
    second = str(phone.cookies.get(SESSION))
    assert rig.opens(second)
    assert rig.opens(session_at(out1 + SECOND))  # one second after the logout

    out2 = out1 + timedelta(days=1)
    rig.clock.at = out2
    signed_out_303(rig.logout(phone))
    for label, cookie in [
        ("first", first),
        ("renewed", renewed),
        ("the second sign-in", second),
        ("the very second of the second logout", session_at(out2)),
    ]:
        assert rig.refused(cookie), label
    assert rig.opens(b_cookie)

    rig.clock.at = out2 + timedelta(minutes=2)
    rig.sign_in(phone, "a", AGAIN)
    assert rig.opens(str(phone.cookies.get(SESSION)))
    assert rig.refused(second)

    # A document that records no logout: absent, without `at`, `at` not a number — the cookie opens, no error.
    for doc in (None, {}, {"when": epoch(out2)}, {"at": "x"}, {"at": None}, {"at": [epoch(out2)]}):
        fresh = Rig()
        if doc is not None:
            fresh.store.set(SUB_A, access.SIGN_OUT_PATH, doc)
        assert fresh.opens(session_at(T0)), doc

    # The walker on its service is like B: the logout of A does not touch it.
    walker_rig = Rig(walker_token=WALKER_TOKEN)
    walker_file = walker_rig.walker_login(walker_rig.browser())
    mama = walker_rig.browser()
    walker_rig.sign_in(mama, "a")
    mama_cookie = str(mama.cookies.get(SESSION))
    walker_rig.clock.at = T0 + HOUR
    signed_out_303(walker_rig.logout(mama))
    assert walker_rig.refused(mama_cookie)
    assert walker_rig.opens(walker_file)
    assert walker_rig.sign_out_doc(WALKER_SUB) is None


# ------------------------------------------------------------------ I3


def test_I3_a_sign_in_from_signed_out_or_its_pages_always_asks_for_the_chooser_any_other_as_before() -> None:
    # The real GoogleAuth inside the app: the address `/auth/login` redirects to.
    real = Rig(google=GoogleAuth(make_config()))
    for path, expected in [
        (AGAIN, {"select_account", "consent"}),
        (TO_LOGIN, {"consent"}),
        ("/auth/login?again=0", {"consent"}),
        ("/auth/login?again=true", {"consent"}),
        ("/auth/login?again=", {"consent"}),
        ("/auth/login?again=2", {"consent"}),
        ("/auth/login?again=yes", {"consent"}),
    ]:
        resp = real.browser().get(path)
        assert resp.status_code == 302, (path, resp.status_code)
        assert prompt_of(resp.headers["location"]) == expected, (path, resp.headers["location"])

    # The recording fake: what the app asks of Google, and what it remembers in `mm_login`.
    rig = Rig()
    for path, call, again in [
        (AGAIN, {"choose_account": True}, True),
        (TO_LOGIN, {}, False),
        ("/auth/login?again=0", {}, False),
        ("/auth/login?again=true", {}, False),
        ("/auth/login?again=", {}, False),
        ("/auth/login?again=2", {}, False),
    ]:
        resp = rig.browser().get(path)
        assert resp.status_code == 302, (path, resp.status_code)
        assert rig.google.calls[-1] == call, (path, rig.google.calls[-1])
        assert access.login_cookie_again(login_cookie_of(resp), key=KEY) is again, path

    # From «Ви вийшли.»: «Увійти» → chooser; a page of that sign-in → its button → chooser again, and again.
    chain = Rig()
    http = chain.browser()
    start = page_button(http.get(SIGNED_OUT))
    state = chain.login(http, str(start))
    assert chain.google.calls[-1] == {"choose_account": True}
    cancelled = http.get("/auth/callback", params={"error": "access_denied", "state": state})
    sign_in_page_answered(cancelled, "cancelled")
    retry = page_button(cancelled)
    assert is_again(retry), retry
    state = chain.login(http, str(retry))
    assert chain.google.calls[-1] == {"choose_account": True}
    chain.clock.at = T0 + timedelta(seconds=LOGIN_MAX_AGE_S + 60)
    slow = http.get("/auth/callback", params={"code": "a-1", "state": state})
    sign_in_page_answered(slow, "slow")
    retry = page_button(slow)
    assert is_again(retry), retry
    state = chain.login(http, str(retry))
    assert chain.google.calls[-1] == {"choose_account": True}
    done = http.get("/auth/callback", params={"code": "a-2", "state": state})
    assert done.status_code == 302 and location_path(done) == "/", done.status_code
    assert http.get("/").status_code == 200

    # The pages with `mm_login` again, without it, forged and absent; following the button.
    again_cookie = access.login_cookie_value("state-1", VERIFIER, T0, key=KEY, again=True)
    plain_cookie = access.login_cookie_value("state-1", VERIFIER, T0, key=KEY)
    forged_cookies = [
        access.login_cookie_value("state-1", VERIFIER, T0, key=OTHER_KEY, again=True),
        forged(again_cookie, plain_cookie),
    ]

    def follow(page: Rig, browser: Any, resp: Any, reason: str, expect_again: bool) -> None:
        sign_in_page_answered(resp, reason)
        href = page_button(resp)
        assert is_again(href) if expect_again else is_plain(href), (reason, expect_again, href)
        page.login(browser, str(href))
        assert page.google.calls[-1] == ({"choose_account": True} if expect_again else {}), reason

    for start_path, expect_again in ((AGAIN, True), (TO_LOGIN, False)):
        for reason, error in [("cancelled", None), ("slow", None), ("failed", None), ("scopes", TASKS)]:
            page = Rig(google=FakeGoogle(exchange_error=MissingScopes(frozenset({TASKS})) if error else None))
            browser = page.browser()
            state = page.login(browser, start_path)
            if reason == "cancelled":
                params = {"error": "access_denied", "state": state}
            elif reason == "failed":
                params = {"state": state}  # no code
            else:
                params = {"code": "a-1", "state": state}
            if reason == "slow":
                page.clock.at = T0 + timedelta(seconds=LOGIN_MAX_AGE_S + 60)
            follow(page, browser, browser.get("/auth/callback", params=params), reason, expect_again)

    for value in forged_cookies:
        for reason, params in [
            ("cancelled", {"error": "access_denied", "state": "state-1"}),
            ("failed", {"code": "a-1", "state": "state-1"}),
        ]:
            page = Rig()
            browser = page.browser()
            browser.cookies.set(LOGIN, value)
            follow(page, browser, browser.get("/auth/callback", params=params), reason, False)

    for reason, params in [
        ("cancelled", {"error": "access_denied", "state": "state-1"}),
        ("failed", {"code": "a-1", "state": "state-1"}),
    ]:
        page = Rig()
        browser = page.browser()
        follow(page, browser, browser.get("/auth/callback", params=params), reason, False)

    # Any other sign-in is as before: a fresh `/auth/login` asks Google without the chooser.
    fresh = Rig()
    fresh.sign_in(fresh.browser())
    assert fresh.google.calls == [{}]
