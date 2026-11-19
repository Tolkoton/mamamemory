"""Contract tests of the slice sign-in-pages: the app says why the sign-in did not finish.

Written by the slice tester from the sealed contract `.engine/slices/sign-in-pages.md` and the public
signatures only, without the code. Seam 1 (the table of the callback, on a fake Google), Seam 1a (Google's
timeout, on the real `GoogleAuth` over a stand-in transport), Seam 2 (the login cookie), Seam 3 (the page),
I1.
Disputed readings (questions to the contract) live in `tests/test_sign_in_pages_disputed.py`.
"""

from collections.abc import Callable
from datetime import timedelta
from typing import Any
from urllib.parse import urlparse

import pytest
import requests

from mamamemory import access
from mamamemory.errors import MissingScopes, NotSignedIn
from mamamemory.http.app import SIGN_IN_PAGES, sign_in_page
from tests.sign_in_pages_world import (
    HEADING,
    KEY,
    LOGIN_COOKIE_S,
    PAGES,
    SUB,
    T0,
    TO_LOGIN,
    WEEK_S,
    FailingStore,
    FakeGoogle,
    GoogleServers,
    Rig,
    callback_errors,
    id_token_for,
    journal_lines,
    location_path,
    logged,
    login_cookie_removed,
    norm,
    read_page,
    real_google,
    session_given,
    set_cookies,
    sign_in_page_answered,
)

TASKS = "https://www.googleapis.com/auth/tasks"
VERIFIER = "verifier-1-" + "v" * 43
MIN = timedelta(minutes=1)


class TokenServerBroke(Exception):
    """An exception of `exchange` the table does not name."""


class IdTokenRefused(Exception):
    """An exception of `verify_id_token` the table does not name."""


def body_of(resp: Any) -> str:
    return bytes(resp.body).decode("utf-8")


def raw_set_cookies(resp: Any) -> list[str]:
    return [v.decode("latin-1") for k, v in resp.raw_headers if k.decode("latin-1").lower() == "set-cookie"]


def expired_session() -> str:
    return access.session_cookie_value(SUB, "mama@example.com", T0 - timedelta(days=8), key=KEY)


# ------------------------------------------------------------------ Seam 3: the page


def test_sign_in_page_answers_200_text_html_utf8() -> None:
    text, button = PAGES["failed"]
    resp = sign_in_page(text, button, TO_LOGIN)
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "text/html; charset=utf-8"


def test_sign_in_page_shows_the_heading_the_text_and_one_link_button_to_href() -> None:
    text, button = PAGES["scopes"]
    page = read_page(body_of(sign_in_page(text, button, TO_LOGIN)))
    assert HEADING in page.text, page.text
    assert norm(text) in page.text, page.text
    assert page.links == [(TO_LOGIN, button)], page.links
    assert "button" not in page.tags, page.tags


def test_sign_in_page_has_no_script_sets_no_session_and_is_no_store() -> None:
    text, button = PAGES["cancelled"]
    resp = sign_in_page(text, button, TO_LOGIN)
    directives = [d.strip().lower() for d in resp.headers.get("cache-control", "").split(",")]
    assert "no-store" in directives, resp.headers.get("cache-control")
    page = read_page(body_of(resp))
    assert "script" not in page.tags, page.tags
    assert page.handlers == [], page.handlers
    assert not any(h.startswith("mm_session=") for h in raw_set_cookies(resp)), raw_set_cookies(resp)


def test_sign_in_page_escapes_lt_amp_and_double_quotes_in_text_and_button() -> None:
    text = 'Том & Джері: <b>жирно</b> і <script>alert(1)</script>, &lt; буквально, "лапки"'
    button = 'Кнопка <i>курсив</i> & "так"'
    html = body_of(sign_in_page(text, button, TO_LOGIN))
    page = read_page(html)
    assert norm(text) in page.text, page.text
    assert page.links == [(TO_LOGIN, norm(button))], page.links
    for tag in ("b", "i", "script"):
        assert tag not in page.tags, (tag, page.tags)
    for raw in (
        "<b>",
        "<i>",
        "<script>",
        "Том & Джері",
        "Кнопка <i>",
        '"лапки"',
        '"так"',
        '& "так',
        " &lt; ",
    ):
        assert raw not in html, (raw, html)


def test_sign_in_page_puts_exactly_the_given_href_escaped() -> None:
    href = "/auth/login?again=1&x=<"
    text, button = PAGES["failed"]
    html = body_of(sign_in_page(text, button, href))
    page = read_page(html)
    assert page.links == [(href, button)], page.links
    assert "again=1&x" not in html, html
    assert "x=<" not in html, html


def test_sign_in_pages_holds_the_four_reasons_word_for_word_and_each_renders() -> None:
    assert SIGN_IN_PAGES == PAGES
    for reason, (text, button) in PAGES.items():
        page = read_page(body_of(sign_in_page(text, button, TO_LOGIN)))
        assert norm(text) in page.text, (reason, page.text)
        assert page.links == [(TO_LOGIN, button)], (reason, page.links)


# ------------------------------------------------------------------ Seam 2: the login cookie


def test_login_sets_mm_login_with_max_age_of_400_days() -> None:
    rig = Rig()
    resp = rig.login()
    assert resp.status_code == 302
    assert resp.headers["location"].startswith("https://accounts.google.com/"), resp.headers["location"]
    headers = set_cookies(resp, "mm_login")
    assert headers, resp.headers.get_list("set-cookie")
    flags = {part.strip().lower() for part in headers[-1].split(";")[1:]}
    assert f"max-age={LOGIN_COOKIE_S}" in flags, flags
    assert LOGIN_COOKIE_S > rig.config.login_max_age_s


def test_read_login_cookie_older_than_max_age_is_login_too_slow_up_to_it_is_read() -> None:
    value = access.login_cookie_value("state-1", VERIFIER, T0, key=KEY)
    at_edge = access.read_login_cookie(value, T0 + timedelta(seconds=1800), key=KEY, max_age_s=1800)
    assert at_edge == ("state-1", VERIFIER)
    for late in (timedelta(seconds=1801), 31 * MIN, timedelta(days=399)):
        try:
            access.read_login_cookie(value, T0 + late, key=KEY, max_age_s=1800)
        except NotSignedIn as exc:
            assert isinstance(exc, access.LoginTooSlow), (late, type(exc))
        else:
            pytest.fail(f"a login cookie {late} old was read under a limit of 1800 s")
    assert issubclass(access.LoginTooSlow, NotSignedIn)


def test_read_login_cookie_missing_foreign_or_unreadable_is_not_signed_in_not_too_slow() -> None:
    good = access.login_cookie_value("state-1", VERIFIER, T0, key=KEY)
    other = access.login_cookie_value("state-2", "verifier-2-" + "v" * 43, T0, key=KEY)
    forged = good.rsplit(".", 1)[0] + "." + other.rsplit(".", 1)[1]
    foreign = access.login_cookie_value("state-1", VERIFIER, T0, key="another-key")
    for value, at in [
        (None, T0),
        ("", T0),
        ("garbage", T0),
        ("{not json", T0),
        ("bm90IGpzb24.c2lnbmF0dXJl", T0),
        (forged, T0),
        (foreign, T0),
        (foreign, T0 + 31 * MIN),
        (forged, T0 + timedelta(days=2)),
    ]:
        with pytest.raises(NotSignedIn) as caught:
            access.read_login_cookie(value, at, key=KEY, max_age_s=1800)
        assert not isinstance(caught.value, access.LoginTooSlow), (value, at)


# ------------------------------------------------------------------ Seam 1: the table of the callback


def test_callback_access_denied_gives_cancelled_page_logged_sign_in_cancelled(
    capfd: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    rig = Rig()
    state = rig.login_state()
    journal_lines(capfd, caplog)
    resp = rig.callback(error="access_denied", state=state)
    sign_in_page_answered(resp, "cancelled")
    assert logged(journal_lines(capfd, caplog), "SignInCancelled")
    assert login_cookie_removed(resp), resp.headers.get_list("set-cookie")


def test_callback_access_denied_without_login_cookie_is_cancelled_with_or_without_session(
    capfd: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    rig = Rig()
    journal_lines(capfd, caplog)
    resp = rig.callback(error="access_denied", state="state-1")
    sign_in_page_answered(resp, "cancelled")
    assert logged(journal_lines(capfd, caplog), "SignInCancelled")

    signed_in = Rig()
    signed_in.signed_in()
    resp = signed_in.callback(error="access_denied", state="state-1")
    sign_in_page_answered(resp, "cancelled")


def test_callback_other_error_or_no_code_gives_failed_page_logged_sign_in_error(
    capfd: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    for params in (
        {"error": "server_error"},
        {},
        {"error": "temporarily_unavailable", "code": "code-1"},
    ):
        rig = Rig()
        state = rig.login_state()
        journal_lines(capfd, caplog)
        resp = rig.callback(state=state, **params)
        sign_in_page_answered(resp, "failed")
        assert logged(journal_lines(capfd, caplog), "SignInError"), params
        assert login_cookie_removed(resp), (params, resp.headers.get_list("set-cookie"))


def test_callback_error_of_an_older_attempt_keeps_the_newer_login_cookie() -> None:
    rig = Rig()
    first = rig.login_state()
    second = rig.login_state()
    assert first != second
    resp = rig.callback(error="access_denied", state=first)
    sign_in_page_answered(resp, "cancelled")
    assert not login_cookie_removed(resp), resp.headers.get_list("set-cookie")
    done = rig.callback(code="code-2", state=second)
    assert done.status_code == 302, done.status_code
    assert location_path(done) == "/"
    assert session_given(done)


def test_callback_without_readable_login_cookie_and_without_valid_session_gives_failed_page(
    capfd: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    foreign = access.login_cookie_value("state-1", VERIFIER, T0, key="another-key")
    other_key_session = access.session_cookie_value(SUB, "mama@example.com", T0, key="another-key")
    for label, login, session in [
        ("no cookies", None, None),
        ("unreadable mm_login", "garbage", None),
        ("mm_login of another key", foreign, None),
        ("expired session", None, expired_session()),
        ("session of another key", None, other_key_session),
    ]:
        rig = Rig()
        if login is not None:
            rig.client.cookies.set("mm_login", login)
        if session is not None:
            rig.client.cookies.set("mm_session", session)
        journal_lines(capfd, caplog)
        resp = rig.callback(code="code-1", state="state-1")
        sign_in_page_answered(resp, "failed")
        assert logged(journal_lines(capfd, caplog), "NotSignedIn"), label
        if login is not None:
            assert login_cookie_removed(resp), (label, resp.headers.get_list("set-cookie"))


def test_callback_without_readable_login_cookie_with_valid_session_redirects_home(
    capfd: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    for login in (None, "garbage"):
        rig = Rig()
        rig.signed_in()
        if login is not None:
            rig.client.cookies.set("mm_login", login)
        journal_lines(capfd, caplog)
        resp = rig.callback(code="code-1", state="state-1")
        assert resp.status_code == 302, (login, resp.status_code)
        assert location_path(resp) == "/", resp.headers["location"]
        assert not session_given(resp), resp.headers.get_list("set-cookie")
        assert callback_errors(journal_lines(capfd, caplog)) == [], login


def test_callback_after_more_than_login_max_age_gives_slow_page(
    capfd: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    rig = Rig(login_max_age_s=1800)
    state = rig.login_state()
    rig.clock.at = T0 + 31 * MIN
    journal_lines(capfd, caplog)
    resp = rig.callback(code="code-1", state=state)
    sign_in_page_answered(resp, "slow")
    assert logged(journal_lines(capfd, caplog), "LoginTooSlow")
    assert login_cookie_removed(resp), resp.headers.get_list("set-cookie")
    assert not rig.tokens_stored()


def test_callback_twenty_minutes_after_login_signs_in() -> None:
    rig = Rig(login_max_age_s=1800)
    state = rig.login_state()
    rig.clock.at = T0 + 20 * MIN
    resp = rig.callback(code="code-1", state=state)
    assert resp.status_code == 302, resp.status_code
    assert location_path(resp) == "/"
    assert rig.tokens_stored()
    value = resp.cookies.get("mm_session")
    assert value
    claims = access.verify_session_cookie(value, T0 + 20 * MIN, key=KEY, max_age_s=WEEK_S)
    assert claims.sub == SUB
    assert rig.client.get("/").status_code == 200


def test_callback_state_not_of_the_login_cookie_gives_failed_page_and_keeps_the_newer_attempt(
    capfd: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    forged = Rig()
    forged.login_state()
    journal_lines(capfd, caplog)
    resp = forged.callback(code="code-1", state="state-forged")
    sign_in_page_answered(resp, "failed")
    assert logged(journal_lines(capfd, caplog), "OAuthStateMismatch")
    assert not login_cookie_removed(resp), resp.headers.get_list("set-cookie")

    twice = Rig()
    first = twice.login_state()
    second = twice.login_state()
    resp = twice.callback(code="code-1", state=first)
    sign_in_page_answered(resp, "failed")
    assert not login_cookie_removed(resp), resp.headers.get_list("set-cookie")
    done = twice.callback(code="code-2", state=second)
    assert done.status_code == 302, done.status_code
    assert location_path(done) == "/"
    assert session_given(done)


def test_callback_missing_scopes_gives_scopes_page(
    capfd: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    rig = Rig(google=FakeGoogle(exchange_error=MissingScopes(frozenset({TASKS}))))
    state = rig.login_state()
    journal_lines(capfd, caplog)
    resp = rig.callback(code="code-1", state=state)
    sign_in_page_answered(resp, "scopes")
    assert logged(journal_lines(capfd, caplog), "MissingScopes")
    assert login_cookie_removed(resp), resp.headers.get_list("set-cookie")


def test_callback_other_exception_of_exchange_or_verify_id_token_gives_failed_page_logged_by_type(
    capfd: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    for google, kind in [
        (FakeGoogle(exchange_error=TokenServerBroke("token server")), "TokenServerBroke"),
        (FakeGoogle(verify_error=IdTokenRefused("id token")), "IdTokenRefused"),
    ]:
        rig = Rig(google=google)
        state = rig.login_state()
        journal_lines(capfd, caplog)
        resp = rig.callback(code="code-1", state=state)
        sign_in_page_answered(resp, "failed")
        assert logged(journal_lines(capfd, caplog), kind), kind
        assert login_cookie_removed(resp), (kind, resp.headers.get_list("set-cookie"))


def test_callback_store_set_of_tokens_failing_gives_failed_page_and_no_session(
    capfd: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    rig = Rig(store=FailingStore())
    state = rig.login_state()
    journal_lines(capfd, caplog)
    resp = rig.callback(code="code-1", state=state)
    sign_in_page_answered(resp, "failed")
    assert logged(journal_lines(capfd, caplog), "TokensNotWritten")
    assert login_cookie_removed(resp), resp.headers.get_list("set-cookie")
    home = rig.client.get("/")
    assert home.status_code == 302 and location_path(home) == TO_LOGIN, home.status_code


def test_expired_or_missing_session_on_root_and_api_is_as_before() -> None:
    rig = Rig()
    resp = rig.client.get("/")
    assert resp.status_code == 302 and location_path(resp) == TO_LOGIN, resp.status_code
    rig.client.cookies.set("mm_session", expired_session())
    resp = rig.client.get("/")
    assert resp.status_code == 302 and location_path(resp) == TO_LOGIN, resp.status_code
    assert rig.client.get("/api/open").status_code == 401


# ------------------------------------------------------------------ Seam 1a: Google's timeout


def test_exchange_sends_the_token_request_with_timeout_of_call_timeout_s() -> None:
    servers = GoogleServers()
    google = real_google(servers)
    _url, _state, verifier = google.authorization_url()
    tokens = google.exchange("code-1", verifier)
    assert tokens.access_token == "at-real"
    assert servers.timeouts("POST") == [10], servers.timeouts("POST")


def test_verify_id_token_asks_for_certificates_with_timeout_of_call_timeout_s() -> None:
    servers = GoogleServers()
    google = real_google(servers)
    claims = google.verify_id_token(id_token_for())
    assert claims.sub == SUB
    assert servers.timeouts("GET"), servers.sent
    assert set(servers.timeouts("GET")) == {10}, servers.timeouts("GET")


def test_callback_when_the_token_server_times_out_gives_failed_page(
    capfd: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    servers = GoogleServers(token_error=requests.exceptions.ReadTimeout("read timed out"))
    rig = Rig(google=real_google(servers))
    state = rig.login_state()
    journal_lines(capfd, caplog)
    resp = rig.callback(code="code-1", state=state)
    sign_in_page_answered(resp, "failed")
    lines = callback_errors(journal_lines(capfd, caplog))
    assert any(line.get("status") == 200 and line.get("kind") for line in lines), lines
    assert login_cookie_removed(resp), resp.headers.get_list("set-cookie")
    assert servers.timeouts("POST"), servers.sent


# ------------------------------------------------------------------ I1


def i1_holds(label: str, resp: Any, session_valid: bool) -> None:
    """Either the sign-in page with one button to /auth/login, or (the session already valid) 302 to /;
    never `mm_session`."""
    assert not session_given(resp), (label, resp.headers.get_list("set-cookie"))
    if resp.status_code == 302:
        assert session_valid, (label, resp.headers["location"])
        assert location_path(resp) == "/", (label, resp.headers["location"])
        return
    assert resp.status_code == 200, (label, resp.status_code)
    assert resp.headers.get("content-type", "").startswith("text/html"), (label, resp.headers)
    page = read_page(resp.text)
    assert len(page.links) == 1, (label, page.links)
    href, button = page.links[0]
    assert href is not None and urlparse(href).path == TO_LOGIN, (label, href)
    assert button, label
    assert "button" not in page.tags, (label, page.tags)
    assert any(norm(text) in page.text for text, _ in PAGES.values()), (label, page.text)


def test_I1_no_unfinished_callback_redirects_to_login_or_answers_without_a_button_or_gives_a_session() -> (
    None
):
    foreign = access.login_cookie_value("state-1", VERIFIER, T0, key="another-key")
    invalid_grant = {"error": "invalid_grant", "error_description": "Bad Request"}

    def plain(params: dict[str, str], *, login: bool = True, session: bool = False) -> tuple[Any, bool]:
        rig = Rig()
        if login:
            state = rig.login_state()
            params = {k: (state if v == "<login>" else v) for k, v in params.items()}
        if session:
            rig.signed_in()
        return rig.callback(**params), session

    def with_login_cookie(value: str, session: str | None) -> tuple[Any, bool]:
        rig = Rig()
        rig.client.cookies.set("mm_login", value)
        if session is not None:
            rig.client.cookies.set("mm_session", session)
        return rig.callback(code="code-1", state="state-1"), False

    def late(session: bool) -> tuple[Any, bool]:
        rig = Rig(login_max_age_s=1800)
        state = rig.login_state()
        if session:
            rig.signed_in()
        rig.clock.at = T0 + 31 * MIN
        return rig.callback(code="code-1", state=state), session

    def older_attempt() -> tuple[Any, bool]:
        rig = Rig()
        first = rig.login_state()
        rig.login_state()
        return rig.callback(code="code-1", state=first), False

    def failing(google: Any = None, store: Any = None) -> tuple[Any, bool]:
        rig = Rig(google=google, store=store)
        state = rig.login_state()
        return rig.callback(code="code-1", state=state), False

    def reloaded_failure() -> tuple[Any, bool]:
        rig = Rig(google=FakeGoogle(exchange_error=MissingScopes(frozenset({TASKS}))))
        state = rig.login_state()
        i1_holds("scopes, first", rig.callback(code="code-1", state=state), False)
        return rig.callback(code="code-1", state=state), False

    cases: list[tuple[str, Callable[[], tuple[Any, bool]]]] = [
        ("no parameters, no cookies", lambda: plain({}, login=False)),
        ("access_denied alone", lambda: plain({"error": "access_denied"}, login=False)),
        (
            "access_denied with code and state",
            lambda: plain({"error": "access_denied", "code": "c", "state": "<login>"}),
        ),
        ("empty error, no code", lambda: plain({"error": "", "state": "<login>"})),
        ("other error, valid session", lambda: plain({"error": "server_error", "state": "s"}, session=True)),
        ("code without state", lambda: plain({"code": "code-1"})),
        ("state without code", lambda: plain({"state": "<login>"})),
        ("odd state", lambda: plain({"code": "code-1", "state": '"><script>x</script>'})),
        ("no mm_login, no session", lambda: plain({"code": "code-1", "state": "state-1"}, login=False)),
        ("no mm_login, valid session", lambda: plain({"code": "c", "state": "s"}, login=False, session=True)),
        ("unreadable mm_login, no session", lambda: with_login_cookie("garbage", None)),
        ("mm_login of another key, expired session", lambda: with_login_cookie(foreign, expired_session())),
        ("login too slow, no session", lambda: late(False)),
        ("login too slow, valid session", lambda: late(True)),
        ("state of an older attempt", older_attempt),
        ("MissingScopes", lambda: failing(FakeGoogle(exchange_error=MissingScopes(frozenset({TASKS}))))),
        ("exchange ValueError", lambda: failing(FakeGoogle(exchange_error=ValueError("x")))),
        (
            "exchange ConnectionError",
            lambda: failing(FakeGoogle(exchange_error=requests.ConnectionError("x"))),
        ),
        ("verify_id_token KeyError", lambda: failing(FakeGoogle(verify_error=KeyError("kid")))),
        ("store.set of tokens fails", lambda: failing(store=FailingStore())),
        (
            "token server slower than call_timeout_s",
            lambda: failing(real_google(GoogleServers(token_error=requests.exceptions.ReadTimeout("t")))),
        ),
        (
            "certificates slower than call_timeout_s",
            lambda: failing(real_google(GoogleServers(certs_error=requests.exceptions.ReadTimeout("t")))),
        ),
        (
            "token server refuses the code",
            lambda: failing(real_google(GoogleServers(token_status=400, token=invalid_grant))),
        ),
        ("the failed callback reloaded", reloaded_failure),
    ]
    for label, run in cases:
        resp, session_valid = run()
        i1_holds(label, resp, session_valid)
