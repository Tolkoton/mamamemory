"""Integration tests of the feature f7-sign-in (closed with S4 sign-out-phrase): one test for every line of
«Inter-slice contracts» (S1 -> S2, S1 -> S3, S3 -> S4) and one for every acceptance criterion J-4#AC-1 ..
AC-12 and the [тех] line of the texts.

Written by the slice tester (mode block) from `.engine/architecture/feature/f7-sign-in.md`, the journey
`.engine/journeys/J-4-uviity-i-vyity.md` it quotes and the public signatures, without the code. Every test
drives the app through its routes as a phone's browser does: the sign-in through `/auth/login` and the
callback, the window through the page's own `help.js` run in Node, the form `POST /auth/logout`, the phrases
through `/api/message`. The rigs are `tests/f7_sign_in_world.py` (the whole app with two accounts) and, where
the real exchange with Google decides the screen (the checkboxes, a timeout), `tests/sign_in_pages_world.py`
with the real `GoogleAuth` over its stand-in Google servers. The reading that depends on a question to the
contract (B's files) lives in `tests/test_f7_sign_in_integration_disputed.py`.
"""

import re
from datetime import datetime, timedelta
from pathlib import Path

import httpx
import requests

from mamamemory import access
from mamamemory.errors import MissingScopes
from tests.f7_sign_in_world import (
    AGAIN,
    AGAIN_BUTTON,
    CALLBACK,
    DAY,
    FORM,
    GUIDE_START,
    KEY,
    LOGIN_MAX_AGE_S,
    MAMA,
    OLENA,
    S3_TEXT,
    S4_TEXT,
    S6_LEAVING,
    S6_TEXT,
    S7_TEXT,
    S8_TEXT,
    SESSION,
    SESSION_MAX_AGE_S,
    SIGN_IN_BUTTON,
    SIGNED_OUT,
    SUB_A,
    T0,
    TO_LOGIN,
    WAY_OUT,
    F7App,
    by_id,
    directives,
    location_path,
    norm,
    page_of,
    page_sources,
    prompt_of,
    run_help,
    s5_text,
    served_tree,
    session_given,
    set_cookies,
    shows,
    state_of,
)
from tests.sign_in_pages_world import GoogleServers, Rig, real_google, token_body

PHRASES = ("як вийти з акаунта?", "вийди з акаунта", "як мені вилогінитись?")
CALENDAR_ONLY = (
    "openid https://www.googleapis.com/auth/userinfo.email "
    "https://www.googleapis.com/auth/calendar.events https://www.googleapis.com/auth/calendar.readonly"
)
NO_CHECKBOX = "openid https://www.googleapis.com/auth/userinfo.email"


def epoch(at: datetime) -> int:
    return int(at.timestamp())


def real_rig(servers: GoogleServers | None = None) -> Rig:
    """The sign-in-pages rig (30 minutes for the sign-in) with the real `GoogleAuth` over stand-in servers."""
    return Rig(google=real_google(servers if servers is not None else GoogleServers()))


def back_from_google(rig: Rig, state: str) -> httpx.Response:
    resp: httpx.Response = rig.callback(code="google-code-1", state=state)
    return resp


# ------------------------------------------------------------------ Inter-slice contracts


def test_S1_to_S2_the_callbacks_cookie_is_renewed_on_open_and_a_stale_session_still_goes_to_sign_in() -> None:
    app = F7App()
    http = app.browser()
    first = app.sign_in(http, "a")
    claims = access.verify_session_cookie(first, T0, key=KEY, max_age_s=SESSION_MAX_AGE_S)
    assert (claims.sub, claims.email, claims.iat) == (SUB_A, MAMA, epoch(T0))

    # S2 renews the cookie S1's callback gave, with the same sub and email.
    app.tick(2 * DAY)
    shell = http.get("/")
    assert shell.status_code == 200, (shell.status_code, shell.headers.get("location"))
    renewed = [h for h in set_cookies(shell, SESSION) if "max-age=0" not in h.lower()]
    assert len(renewed) == 1, shell.headers.get_list("set-cookie")
    assert f"max-age={SESSION_MAX_AGE_S}" in renewed[0].lower(), renewed[0]
    value = renewed[0].split(";", 1)[0].split("=", 1)[1].strip('"')
    again = access.verify_session_cookie(value, app.clock.at, key=KEY, max_age_s=SESSION_MAX_AGE_S)
    assert (again.sub, again.email, again.iat) == (SUB_A, MAMA, epoch(T0 + 2 * DAY))

    # S1's row «сесія чинна» takes S2's renewed cookie: a reloaded callback goes to the conversation.
    reloaded = http.get(CALLBACK, params={"code": "a-9", "state": "state-old"})
    assert reloaded.status_code == 302, (reloaded.status_code, reloaded.text[:200])
    assert location_path(reloaded) == "/", reloaded.headers.get("location")

    # A stale session (older than the session's life) is the sign-in as today — no page of S1.
    stale = access.session_cookie_value(SUB_A, MAMA, app.clock.at - timedelta(days=401), key=KEY)
    root = app.browser(stale).get("/")
    assert root.status_code == 302, (root.status_code, root.text[:200])
    assert location_path(root) == TO_LOGIN, root.headers.get("location")
    assert app.browser(stale).get("/api/guide").status_code == 401


def test_S1_to_S3_signed_out_is_the_sign_in_pages_form_with_one_button_to_login_again() -> None:
    app = F7App()
    http = app.browser()
    app.sign_in(http, "a")
    app.tick()
    out = app.logout(http)
    assert out.status_code == 303, (out.status_code, out.text[:200])
    assert location_path(out) == SIGNED_OUT, out.headers.get("location")

    page_resp = http.get(out.headers["location"])
    page = page_of(page_resp)
    assert "no-store" in directives(page_resp.headers.get("cache-control")), page_resp.headers

    # The same form as a page of S1: S8 «не вдався» from a callback with no sign-in going on.
    failed = page_of(app.browser().get(CALLBACK, params={"code": "x", "state": "y"}))
    assert page.tags == failed.tags, (page.tags, failed.tags)
    assert not page.handlers and "script" not in page.tags, page.handlers
    assert norm("Ви вийшли.") in norm(page.text), page.text
    assert len(page.links) == 1, page.links
    href, label = page.links[0]
    assert label == "Увійти", label
    assert href == AGAIN, href


def test_S3_to_S4_the_way_out_names_the_help_button_and_the_sign_out_button_in_its_block() -> None:
    app = F7App()
    http = app.browser()
    app.sign_in(http, "a")
    app.ai.plain_intent("sign_out")
    reply = app.message(http, PHRASES[0], "msg-1")
    assert reply["text"] == WAY_OUT, reply
    named = re.findall(r"«([^«»]+)»", reply["text"])
    assert named == ["Що я вмію", "Вийти"], named

    shell = http.get("/")
    assert shell.status_code == 200, shell.status_code
    root = served_tree(shell.text)
    assert by_id(root, "help").text() == named[0]
    guide, sign_out = by_id(root, "guide"), by_id(root, "sign-out")
    assert sign_out.text() == named[1]
    assert sign_out.inside(guide), "«Вийти» is not in the block «Що я вмію» opens"
    in_guide = guide.walk()
    assert in_guide.index(sign_out) > in_guide.index(by_id(root, "guide-text")), (
        "«Вийти» is not below the guide"
    )
    exactly = [
        n for n in root.walk() if n.text() == named[1] and not any(c.text() == named[1] for c in n.walk())
    ]
    assert exactly == [sign_out], [n.attrs for n in exactly]


# ------------------------------------------------------------------ Acceptance criteria


def test_AC1_first_sign_in_with_both_checkboxes_opens_the_conversation_with_the_guide() -> None:
    app = F7App()
    http = app.browser()
    first = http.get("/")
    assert first.status_code == 302, first.status_code
    assert location_path(first) == TO_LOGIN, first.headers.get("location")

    app.sign_in(http, "a")
    shell = http.get("/")
    assert shell.status_code == 200, (shell.status_code, shell.headers.get("location"))
    by_id(served_tree(shell.text), "conversation")
    replies = app.open(http)
    assert replies, replies
    assert norm(replies[0]["text"]).startswith(norm(GUIDE_START)), replies[0]


def test_AC2_one_or_no_checkbox_shows_the_scopes_page_with_sign_in_again_not_google() -> None:
    for scope in (CALENDAR_ONLY, NO_CHECKBOX):
        body = token_body()
        body["scope"] = scope
        rig = real_rig(GoogleServers(token=body))
        resp = back_from_google(rig, rig.login_state())
        assert resp.status_code != 302, (scope, resp.headers.get("location"))
        href = shows(resp, S3_TEXT, AGAIN_BUTTON)
        again = rig.client.get(href)
        assert again.status_code == 302, again.status_code
        assert "accounts.google.com" in again.headers["location"], again.headers["location"]


def test_AC3_cancel_on_google_shows_cancelled_with_the_sign_in_button() -> None:
    rig = real_rig()
    state = rig.login_state()
    resp = rig.callback(error="access_denied", state=state)
    href = shows(resp, S4_TEXT, SIGN_IN_BUTTON)
    assert rig.client.get(href).status_code == 302


def test_AC4_twenty_minutes_on_google_still_signs_in() -> None:
    rig = real_rig()
    state = rig.login_state()
    rig.clock.at = rig.clock.at + timedelta(minutes=20)
    done = back_from_google(rig, state)
    assert done.status_code == 302, (done.status_code, done.text[:300])
    assert location_path(done) == "/", done.headers.get("location")
    assert session_given(done), done.headers.get_list("set-cookie")
    shell = rig.client.get("/")
    assert shell.status_code == 200, (shell.status_code, shell.headers.get("location"))
    by_id(served_tree(shell.text), "conversation")


def test_AC5_over_thirty_minutes_on_google_shows_too_slow_with_sign_in_again() -> None:
    for late in (timedelta(seconds=LOGIN_MAX_AGE_S + 1), timedelta(minutes=31), timedelta(days=3)):
        rig = real_rig()
        state = rig.login_state()
        rig.clock.at = rig.clock.at + late
        resp = back_from_google(rig, state)
        assert resp.status_code == 200, (late, resp.status_code, resp.headers.get("location"))
        shows(resp, S7_TEXT, AGAIN_BUTTON)


def test_AC6_vyity_and_yes_show_signed_out_and_its_button_asks_google_for_the_account_chooser(
    tmp_path: Path,
) -> None:
    app = F7App()
    http = app.browser()
    app.sign_in(http, "a")
    root = served_tree(http.get("/").text)
    form = by_id(root, "sign-out-form")
    assert (form.attrs.get("method") or "").lower() == "post", form.attrs
    assert form.attrs.get("action") == "/auth/logout", form.attrs

    # «Вийти» opens the window; «так» leaves and posts the form.
    opened, yes = run_help(http, tmp_path, [["next", "closed", "open"], ["next", "asking", "yes"]])
    assert opened == {"state": "asking", "effect": "push"}, opened
    assert yes == {"state": "leaving", "effect": "post"}, yes

    app.tick()
    out = http.post(str(form.attrs["action"]), content=b"", headers=FORM)
    assert out.status_code == 303, (out.status_code, out.text[:200])
    signed_out = http.get(out.headers["location"])
    href = shows(signed_out, S6_TEXT, SIGN_IN_BUTTON)
    after = http.get("/")
    assert after.status_code == 302 and location_path(after) == TO_LOGIN, after.status_code

    chooser = http.get(href)
    assert chooser.status_code == 302, chooser.status_code
    assert "accounts.google.com" in chooser.headers["location"], chooser.headers["location"]
    assert "select_account" in prompt_of(chooser), chooser.headers["location"]


def test_AC7_no_in_the_window_keeps_the_conversation_and_the_next_question_is_answered(
    tmp_path: Path,
) -> None:
    app = F7App()
    http = app.browser()
    cookie = app.sign_in(http, "a")
    guide = http.get("/api/guide")
    assert guide.status_code == 200, guide.status_code
    email = guide.json()["email"]
    assert email == MAMA, guide.json()

    asked, opened, no = run_help(
        http, tmp_path, [["question", email], ["next", "closed", "open"], ["next", "asking", "no"]]
    )
    assert asked == s5_text(MAMA), asked
    assert opened == {"state": "asking", "effect": "push"}, opened
    assert no == {"state": "closed", "effect": "back"}, no

    app.tick()
    app.ai.plain_intent("tasks")
    resp = app.send(http, "які в мене задачі?", "msg-after-no")
    assert resp.status_code == 200, (resp.status_code, resp.text[:200])
    assert "Купити ліки" in resp.json()["text"], resp.json()
    assert not session_given(resp)
    assert http.get("/").status_code == 200
    assert app.browser(cookie).get("/").status_code == 200
    assert app.sign_out_doc(SUB_A) is None


def test_AC8_eight_days_after_the_sign_in_the_app_opens_the_conversation() -> None:
    app = F7App()
    http = app.browser()
    app.sign_in(http, "a")
    app.tick(8 * DAY)
    shell = http.get("/")
    assert shell.status_code == 200, (shell.status_code, shell.headers.get("location"))
    by_id(served_tree(shell.text), "conversation")
    assert http.get("/api/open").status_code == 200


def test_AC9_google_not_answering_or_a_second_sign_in_shows_failed_with_sign_in_again() -> None:
    for servers in (
        GoogleServers(token_error=requests.exceptions.ReadTimeout("token endpoint silent")),
        GoogleServers(certs_error=requests.exceptions.ReadTimeout("certs silent")),
    ):
        rig = real_rig(servers)
        resp = back_from_google(rig, rig.login_state())
        shows(resp, S8_TEXT, AGAIN_BUTTON)

    twice = real_rig()
    first = twice.login_state()
    twice.login_state()
    resp = back_from_google(twice, first)
    shows(resp, S8_TEXT, AGAIN_BUTTON)


def test_AC10_after_signing_out_of_a_account_b_sees_only_its_guide_and_its_tasks() -> None:
    app = F7App()
    http = app.browser()
    app.sign_in(http, "a")
    assert norm(app.open(http)[0]["text"]).startswith(norm(GUIDE_START))
    app.ai.plain_intent("note")
    app.ai.new_case("пані Вебер")
    app.ai.default_name = "пані Вебер"
    asked = app.message(http, "запиши: пані Вебер просила рецепт", "msg-note")
    assert asked["question"] is not None and asked["question"]["kind"] == "case", asked
    app.tick()
    reopened = app.open(http)
    assert any("Вебер" in r["text"] for r in reopened), ("A's open shows A's case question", reopened)
    app.ai.plain_intent("tasks")
    assert "Купити ліки" in app.message(http, "які в мене задачі?", "msg-a-tasks")["text"]
    app.tick()
    assert app.logout(http).status_code == 303

    app.tick()
    app.sign_in(http, "b", AGAIN)
    replies = app.open(http)
    assert len(replies) == 1, replies
    assert norm(replies[0]["text"]).startswith(norm(GUIDE_START)), replies
    assert replies[0]["question"] is None, replies
    assert "Вебер" not in replies[0]["text"], replies

    app.ai.plain_intent("tasks")
    tasks = app.message(http, "які в мене задачі?", "msg-b-tasks")
    assert "Замовити таксі" in tasks["text"], tasks
    assert "Купити ліки" not in tasks["text"] and "нотаріусу" not in tasks["text"], tasks
    shell = http.get("/")
    assert shell.status_code == 200
    assert "no-store" in directives(shell.headers.get("cache-control")), shell.headers.get("cache-control")
    guide = http.get("/api/guide")
    assert guide.json().get("email") == OLENA, guide.json()


def test_AC11_the_sign_out_phrases_get_the_way_out_and_the_sign_in_is_unchanged() -> None:
    app = F7App()
    http = app.browser()
    cookie = app.sign_in(http, "a")
    for flag in (False, True):
        if flag:
            app.flag_on(SUB_A)
        for n, phrase in enumerate(PHRASES):
            app.tick()
            app.ai.plain_intent("sign_out")
            resp = app.send(http, phrase, f"msg-{int(flag)}-{n}")
            assert resp.status_code == 200, (phrase, flag, resp.status_code, resp.text[:200])
            assert resp.json()["text"] == WAY_OUT, (phrase, flag, resp.json())
            assert not set_cookies(resp, SESSION), (phrase, flag, resp.headers.get_list("set-cookie"))
            assert app.sign_out_doc(SUB_A) is None, (phrase, flag)
            assert http.cookies.get(SESSION) == cookie, (phrase, flag)
            assert http.get("/").status_code == 200, (phrase, flag)
            assert http.get("/api/guide").status_code == 200, (phrase, flag)


def test_AC12_signing_in_again_as_a_shows_the_same_cases_and_files() -> None:
    app = F7App()
    app.flag_on(SUB_A)
    app.put_case(SUB_A, "c-1", "пані Шмідт", "лікарка, аналізи")
    app.put_file(SUB_A, "p-1", "c-1", "аналіз крові пані Шмідт", T0 - 3 * DAY)
    app.put_file(SUB_A, "p-2", None, "рецепт на окуляри", T0 - 2 * DAY)
    http = app.browser()
    app.sign_in(http, "a")
    app.ai.loop_call = "documents_list"
    before = app.message(http, "які в мене файли?", "msg-files-1")
    assert before.get("card") is not None, before
    assert "аналіз крові пані Шмідт" in str(before["card"]) and "рецепт на окуляри" in str(before["card"]), (
        before
    )

    app.tick()
    assert app.logout(http).status_code == 303
    app.tick()
    app.sign_in(http, "a", AGAIN)
    after = app.message(http, "які в мене файли?", "msg-files-2")
    assert after["text"] == before["text"], (before["text"], after["text"])
    assert after["card"] == before["card"], (before["card"], after["card"])
    assert after.get("documents") == before.get("documents"), (
        before.get("documents"),
        after.get("documents"),
    )
    assert after.get("choices") == before.get("choices"), (before.get("choices"), after.get("choices"))


def test_tech_the_screens_texts_are_word_for_word_those_of_j4(tmp_path: Path) -> None:
    # S3, S4, S7, S8 — the pages of the callback.
    app = F7App()
    browser = app.browser()
    state = state_of(app.start(browser))
    shows(browser.get(CALLBACK, params={"error": "access_denied", "state": state}), S4_TEXT, SIGN_IN_BUTTON)
    browser = app.browser()
    state = state_of(app.start(browser))
    app.tick(timedelta(minutes=31))
    shows(browser.get(CALLBACK, params={"code": "a-1", "state": state}), S7_TEXT, AGAIN_BUTTON)
    shows(app.browser().get(CALLBACK, params={"code": "a-2", "state": "y"}), S8_TEXT, AGAIN_BUTTON)
    app.google.exchange_error = MissingScopes(frozenset({"https://www.googleapis.com/auth/tasks"}))
    browser = app.browser()
    state = state_of(app.start(browser))
    shows(browser.get(CALLBACK, params={"code": "a-3", "state": state}), S3_TEXT, AGAIN_BUTTON)
    app.google.exchange_error = None

    # S5 — the window's question with the account's address; 4b — the answer to the phrase.
    http = app.browser()
    app.sign_in(http, "a")
    (asked,) = run_help(http, tmp_path, [["question", MAMA]])
    assert asked == s5_text(MAMA), asked
    app.ai.plain_intent("sign_out")
    assert app.message(http, PHRASES[1], "msg-4b")["text"] == WAY_OUT

    # S6 — «Виходжу…» on the page while it leaves, then «Ви вийшли.» with «Увійти».
    assert S6_LEAVING in page_sources(http), "«Виходжу…» is nowhere in the page or the scripts it loads"
    app.tick()
    out = app.logout(http)
    shows(http.get(out.headers["location"]), S6_TEXT, SIGN_IN_BUTTON)
