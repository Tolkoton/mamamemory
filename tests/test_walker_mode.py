"""Contract tests of the slice walker-mode: the walker signs in without Google where `WALKER_TOKEN` is set.

Written by the slice tester from the sealed contract `.engine/slices/walker-mode.md` and the public
signatures only, without the code. Seam 1 (off by default), Seam 2 (the sign-in), Seam 3 (the emulator under
the real `GoogleWork`), Seam 4 (`main`'s calendar factory), I1 and I2.
"""

from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from types import ModuleType
from typing import Any
from urllib.parse import urlencode, urlparse

import pytest

from mamamemory import access, walker
from mamamemory.access import Session
from mamamemory.config import load_config
from mamamemory.integrations.google_work import EVENTS_URL, TASKS_URL, TIMEZONE_URL, GoogleWork, event_id
from tests.walker_mode_world import (
    FORM,
    KEY,
    MAMA,
    NOW,
    SUB,
    TOKEN,
    WEEK_S,
    CredentialsCalled,
    Rig,
    at_berlin,
    attributes,
    berlin_day,
    cookie_value,
    entry_loader,
    environ,
    no_credentials,
    seeded,
    session_cookies,
    work,
)

SEEDED_TASKS = {"Купити ліки", "Подзвонити нотаріусу"}
WALKER_TASKS = ["Купити ліки", "Подзвонити нотаріусу", "Finanzamt Umsatzsteuer, Miete"]
"""The walker calendar through `main` is `journey_data(seeded(started))`, each task once (e2e-seam-2)."""


@pytest.fixture
def load_main(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[..., ModuleType]]:
    yield from entry_loader(monkeypatch)


def not_found(rig: Rig, method: str) -> Any:
    return rig.client().request(method, "/walker-no-such-route")


def assert_like_missing_route(rig: Rig, resp: Any, method: str) -> None:
    missing = not_found(rig, method)
    assert missing.status_code == 404
    assert resp.status_code == 404
    assert resp.content == missing.content
    assert session_cookies(resp) == []


def raises_on_status(resp: Any) -> bool:
    """The contract names no exception type for `raise_for_status()`: any exception counts."""
    try:
        resp.raise_for_status()
    except Exception:
        return True
    return False


def login(rig: Rig, body: bytes | str, *, query: str = "") -> Any:
    path = "/walker/login" + (f"?{query}" if query else "")
    return rig.client().post(path, content=body, headers=FORM)


# ------------------------------------------------------------------ the switch


def test_load_config_reads_walker_token_and_has_none_without_it() -> None:
    assert load_config(environ()).walker_token == ""
    assert load_config(environ(WALKER_TOKEN="")).walker_token == ""
    assert load_config(environ(WALKER_TOKEN=TOKEN)).walker_token == TOKEN


# ------------------------------------------------------------------ Seam 1: off by default


def test_seam1_without_token_walker_login_is_the_missing_route_404_for_post_and_get() -> None:
    rig = Rig(walker_token="")
    for body in (f"token={TOKEN}", "token=", "token=anything", ""):
        assert_like_missing_route(rig, login(rig, body), "POST")
    assert_like_missing_route(rig, rig.client().get("/walker/login"), "GET")


def test_seam1_without_token_a_walker_cookie_signed_with_the_key_is_401_on_api_and_login_on_root() -> None:
    rig = Rig(walker_token="")
    http = rig.client(walker.WALKER_ACCOUNT, walker.WALKER_EMAIL)
    assert http.get("/api/open").status_code == 401
    root = http.get("/")
    assert root.status_code == 302
    assert urlparse(root.headers["location"]).path == "/auth/login"
    assert rig.built_for == []


# ------------------------------------------------------------------ Seam 2: the sign-in


def test_seam2_right_token_302_home_with_a_walker_session_that_opens_api() -> None:
    rig = Rig(walker_token=TOKEN)
    http = rig.client()
    resp = http.post("/walker/login", content=f"token={TOKEN}", headers=FORM)
    assert resp.status_code == 302
    assert urlparse(resp.headers["location"]).path == "/"
    found = session_cookies(resp)
    assert len(found) == 1
    claims = access.verify_session_cookie(cookie_value(found[0]), NOW, key=KEY, max_age_s=WEEK_S)
    assert claims.sub == "walker"
    assert claims.email == "walker@mamamemory.invalid"
    opened = http.get("/api/open")
    assert opened.status_code == 200


def test_seam2_walker_cookie_has_the_same_attributes_as_after_google_sign_in() -> None:
    rig = Rig(walker_token=TOKEN)
    google = rig.client()
    google.get("/auth/login")
    after_google = google.get("/auth/callback", params={"code": "c1", "state": "s1"})
    google_cookie = session_cookies(after_google)
    assert len(google_cookie) == 1
    resp = login(rig, f"token={TOKEN}")
    walker_cookie = session_cookies(resp)
    assert len(walker_cookie) == 1
    assert {"secure", "httponly", "samesite=lax"} <= attributes(walker_cookie[0])
    assert attributes(walker_cookie[0]) == attributes(google_cookie[0])


def test_seam2_wrong_empty_missing_cyrillic_token_and_bad_body_are_the_missing_route_404() -> None:
    rig = Rig(walker_token=TOKEN)
    assert login(rig, f"token={TOKEN}").status_code == 302
    bodies: list[bytes | str] = [
        "token=0000",
        "token=",
        "",
        "other=1",
        urlencode({"token": "токен"}),
        b"\xff\xfe\x00garbage",
        "%%%",
    ]
    for body in bodies:
        assert_like_missing_route(rig, login(rig, body), "POST")


def test_seam2_get_head_put_and_other_methods_are_the_missing_route_404_not_405() -> None:
    rig = Rig(walker_token=TOKEN)
    assert login(rig, f"token={TOKEN}").status_code == 302
    http = rig.client()
    for method in ("GET", "PUT", "PATCH", "DELETE"):
        resp = http.request(method, "/walker/login", content=f"token={TOKEN}", headers=FORM)
        assert_like_missing_route(rig, resp, method)
    get_with_query = http.get("/walker/login", params={"token": TOKEN})
    assert_like_missing_route(rig, get_with_query, "GET")
    head = http.head("/walker/login")
    assert head.status_code == 404
    assert head.status_code == not_found(rig, "HEAD").status_code
    assert session_cookies(head) == []


# ------------------------------------------------------------------ Seam 3: the emulator under GoogleWork


def test_seam3_seeded_timezone_today_agenda_and_two_open_tasks() -> None:
    """Superseded by walker-seed: «Лікар» today at 23:00–23:30 in the zone (22:00–22:30 UTC in CET)."""
    google = work(seeded())
    assert google.timezone() == "Europe/Berlin"
    today = google.list_agenda(*berlin_day(2026, 11, 18))
    assert [(i.title, i.start, i.end, i.day) for i in today] == [
        (
            "Лікар",
            datetime(2026, 11, 18, 22, 0, tzinfo=UTC),
            datetime(2026, 11, 18, 22, 30, tzinfo=UTC),
            date(2026, 11, 18),
        )
    ]
    tomorrow = google.list_agenda(*berlin_day(2026, 11, 19))
    assert [(i.title, i.start, i.end) for i in tomorrow] == [
        ("Перукар", datetime(2026, 11, 19, 14, 0, tzinfo=UTC), datetime(2026, 11, 19, 15, 0, tzinfo=UTC))
    ]
    assert {t.title for t in google.list_open_tasks()} == SEEDED_TASKS
    assert len(google.list_open_tasks()) == 2


def test_seam3_inserted_event_is_found_by_get_event() -> None:
    google = work(seeded())
    eid = event_id("plan1", "task1")
    start, end = at_berlin(2026, 11, 20, 12), at_berlin(2026, 11, 20, 13)
    assert google.insert_event(eid, "Аптека", start, end) == eid
    got = google.get_event(eid)
    assert got is not None
    assert (got.id, got.start, got.end) == (eid, start, end)
    assert google.get_event(event_id("plan1", "never")) is None
    titles = [i.title for i in google.list_agenda(*berlin_day(2026, 11, 20))]
    assert titles == ["Аптека"]


def test_seam3_find_tasks_finds_the_seeded_task_by_a_word() -> None:
    found = work(seeded()).find_tasks("ліки")
    assert [t.title for t in found] == ["Купити ліки"]


def test_seam3_delete_task_true_then_false_and_gone_from_the_list() -> None:
    google = work(seeded())
    task = next(t for t in google.list_open_tasks() if t.title == "Купити ліки")
    assert google.delete_task(task.id) is True
    assert google.delete_task(task.id) is False
    assert {t.title for t in google.list_open_tasks()} == {"Подзвонити нотаріусу"}


def test_seam3_move_event_changes_the_time() -> None:
    google = work(seeded())
    doctor = google.list_agenda(*berlin_day(2026, 11, 18))[0]
    new_start, new_end = at_berlin(2026, 11, 18, 12), at_berlin(2026, 11, 18, 13)
    assert google.move_event(doctor.id, new_start, new_end) is True
    got = google.get_event(doctor.id)
    assert got is not None
    assert (got.start, got.end) == (new_start, new_end)
    shown = google.list_agenda(*berlin_day(2026, 11, 18))
    assert [(i.title, i.start) for i in shown] == [("Лікар", datetime(2026, 11, 18, 11, 0, tzinfo=UTC))]


def test_seam3_complete_task_removes_it_from_open_tasks() -> None:
    google = work(seeded())
    task = next(t for t in google.list_open_tasks() if t.title == "Подзвонити нотаріусу")
    google.complete_task(task.id)
    assert {t.title for t in google.list_open_tasks()} == {"Купити ліки"}


def test_seam3_insert_task_and_patch_task_through_google_work() -> None:
    google = work(seeded())
    new_id = google.insert_task("Забрати окуляри")
    assert {t.title for t in google.list_open_tasks()} == SEEDED_TASKS | {"Забрати окуляри"}
    assert google.patch_task(new_id, title="Забрати нові окуляри") is True
    assert {t.title for t in google.list_open_tasks()} == SEEDED_TASKS | {"Забрати нові окуляри"}


def test_seam3_event_at_half_past_midnight_in_berlin_belongs_to_that_day_by_the_answers_time_zone() -> None:
    google = work(seeded())
    eid = event_id("plan2", "task2")
    google.insert_event(eid, "Нічна", at_berlin(2026, 11, 20, 0, 30), at_berlin(2026, 11, 20, 1, 0))
    items = [i for i in google.list_agenda(*berlin_day(2026, 11, 20)) if i.title == "Нічна"]
    assert len(items) == 1
    assert items[0].day == date(2026, 11, 20)
    assert items[0].start == datetime(2026, 11, 19, 23, 30, tzinfo=UTC)


def test_seam3_get_events_answer_carries_the_emulators_time_zone() -> None:
    for zone in ("Europe/Berlin", "America/New_York"):
        memory = walker.MemoryGoogle(NOW, zone=zone)
        resp = memory.request(
            "GET",
            EVENTS_URL,
            params={
                "timeMin": "2026-11-17T00:00:00Z",
                "timeMax": "2026-11-20T00:00:00Z",
                "singleEvents": "true",
                "orderBy": "startTime",
            },
            timeout=10,
        )
        assert resp.status_code == 200
        assert resp.json()["timeZone"] == zone
        assert work(memory).timezone() == zone
        tz = memory.request("GET", TIMEZONE_URL, timeout=10)
        assert tz.status_code == 200
        tz.raise_for_status()


def test_seam3_unknown_address_is_404_and_raise_for_status_raises() -> None:
    memory = seeded()
    for method, url in (
        ("GET", "https://www.googleapis.com/calendar/v3/calendars/other/events"),
        ("POST", "https://www.googleapis.com/drive/v3/files"),
        ("GET", "https://tasks.googleapis.com/tasks/v1/users/@me/lists"),
    ):
        resp = memory.request(method, url, timeout=10)
        assert resp.status_code == 404
        assert raises_on_status(resp)


def test_seam3_foreign_page_token_is_an_empty_last_page_and_list_agenda_ends() -> None:
    memory = seeded()
    resp = memory.request(
        "GET",
        EVENTS_URL,
        params={
            "timeMin": "2026-11-17T00:00:00Z",
            "timeMax": "2026-11-20T00:00:00Z",
            "singleEvents": "true",
            "orderBy": "startTime",
            "pageToken": "never-issued-by-the-emulator",
        },
        timeout=10,
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body.get("items", []) == []
    assert "nextPageToken" not in body
    week = work(memory).list_agenda(at_berlin(2026, 11, 16, 0), at_berlin(2026, 11, 23, 0))
    assert [i.title for i in week] == ["Лікар", "Перукар"]


def test_seam3_unknown_event_id_is_404_or_410_like_google() -> None:
    memory = seeded()
    missing = f"{EVENTS_URL}/{event_id('plan9', 'none')}"
    for method, body in (("GET", None), ("PATCH", {"summary": "x"}), ("DELETE", None)):
        resp = memory.request(method, missing, json=body, timeout=10)
        assert resp.status_code in (404, 410)
    google = work(memory)
    assert google.delete_event(event_id("plan9", "none")) is False
    assert (
        google.move_event(event_id("plan9", "none"), at_berlin(2026, 11, 20, 9), at_berlin(2026, 11, 20, 10))
        is False
    )
    gone_task = memory.request("DELETE", f"{TASKS_URL}/never-a-task", timeout=10)
    assert gone_task.status_code in (404, 410)


def test_seam3_post_event_with_an_existing_id_is_409() -> None:
    memory = seeded()
    eid = event_id("plan3", "task3")
    body = {
        "id": eid,
        "summary": "Аптека",
        "start": {"dateTime": "2026-11-20T11:00:00Z"},
        "end": {"dateTime": "2026-11-20T12:00:00Z"},
    }
    first = memory.request("POST", EVENTS_URL, json=body, timeout=10)
    assert first.status_code in (200, 201)
    again = memory.request("POST", EVENTS_URL, json={**body, "summary": "Інше"}, timeout=10)
    assert again.status_code == 409
    google = work(memory)
    titles = [i.title for i in google.list_agenda(*berlin_day(2026, 11, 20))]
    assert titles == ["Аптека"]
    assert google.insert_event(eid, "Аптека", at_berlin(2026, 11, 20, 12), at_berlin(2026, 11, 20, 13)) == (
        eid
    )
    assert [i.title for i in google.list_agenda(*berlin_day(2026, 11, 20))] == ["Аптека"]


# ------------------------------------------------------------------ Seam 4: main's calendar factory


def test_seam4_with_token_the_walker_calendar_does_not_ask_for_google_credentials(
    load_main: Callable[..., ModuleType],
) -> None:
    """Superseded by e2e-seam-2: the open tasks also hold «Finanzamt Umsatzsteuer, Miete» (`journey_data`)."""
    main = load_main(WALKER_TOKEN=TOKEN)
    build = main.app.state.calendar
    google = build(Session(account_id="walker", google_credentials=no_credentials), NOW)
    assert isinstance(google, GoogleWork)
    assert sorted(t.title for t in google.list_open_tasks()) == sorted(WALKER_TASKS)
    with pytest.raises(CredentialsCalled):
        other = build(Session(account_id=SUB, google_credentials=no_credentials), NOW)
        other.timezone()


def test_seam4_with_token_one_emulator_per_process_for_the_walker(
    load_main: Callable[..., ModuleType],
) -> None:
    """Superseded by e2e-seam-2: the open tasks also hold «Finanzamt Umsatzsteuer, Miete» (`journey_data`)."""
    main = load_main(WALKER_TOKEN=TOKEN)
    build = main.app.state.calendar
    walker_session = Session(account_id="walker", google_credentials=no_credentials)
    first = build(walker_session, NOW)
    first.insert_task("Перевірити пошту")
    second = build(walker_session, NOW + timedelta(seconds=5))
    assert sorted(t.title for t in second.list_open_tasks()) == sorted([*WALKER_TASKS, "Перевірити пошту"])


def test_seam4_without_token_the_walker_goes_the_usual_way_and_asks_for_credentials(
    load_main: Callable[..., ModuleType],
) -> None:
    main = load_main()
    build = main.app.state.calendar
    for account in ("walker", SUB):
        with pytest.raises(CredentialsCalled):
            google = build(Session(account_id=account, google_credentials=no_credentials), NOW)
            google.timezone()


# ------------------------------------------------------------------ invariants


def test_I1_without_token_no_walker_route_for_any_method_and_no_walker_session_or_emulator() -> None:
    rig = Rig(walker_token="")
    anon = rig.client()
    for method in ("GET", "POST", "PUT", "PATCH", "DELETE"):
        for body in (f"token={TOKEN}", "token=", ""):
            resp = anon.request(method, "/walker/login", content=body, headers=FORM)
            assert_like_missing_route(rig, resp, method)
    assert anon.head("/walker/login").status_code == 404
    walker_http = rig.client("walker", "walker@mamamemory.invalid")
    assert walker_http.get("/api/open").status_code == 401
    assert walker_http.post(
        "/api/message", json={"text": "що в мене на сьогодні?", "reply_to": None}
    ).status_code == (401)
    root = walker_http.get("/")
    assert root.status_code == 302
    assert urlparse(root.headers["location"]).path == "/auth/login"
    assert "walker" not in rig.built_for
    other_email = rig.client("walker", MAMA)
    assert other_email.get("/api/open").status_code == 401
    mama = rig.client(SUB, MAMA)
    assert mama.get("/api/open").status_code == 200
    assert mama.get("/").status_code == 200


def test_I2_only_the_exact_token_gives_a_cookie_and_only_for_the_walker_account() -> None:
    rig = Rig(walker_token=TOKEN)
    wrong: list[bytes | str] = [
        "token=",
        f"token={TOKEN[:-1]}",
        f"token={TOKEN}0",
        f"token={TOKEN.upper()}",
        f"token=%20{TOKEN}",
        urlencode({"token": "ї" + TOKEN[1:]}),
        urlencode({"token": "токен"}),
        "token=%ff%fe",
        b"token=\xd1\x82\xff",
        "",
        "&&&==",
        f"sub=walker&email=walker%40mamamemory.invalid&tok={TOKEN}",
    ]
    for body in wrong:
        assert_like_missing_route(rig, login(rig, body), "POST")
    in_address = login(rig, "", query=urlencode({"token": TOKEN}))
    assert_like_missing_route(rig, in_address, "POST")

    for body in (
        f"token={TOKEN}",
        f"token={TOKEN}&sub={SUB}&email=mama%40example.com",
        f"sub={SUB}&token={TOKEN}&account=other",
    ):
        resp = login(rig, body, query=f"sub={SUB}")
        assert resp.status_code == 302
        found = session_cookies(resp)
        assert len(found) == 1
        claims = access.verify_session_cookie(cookie_value(found[0]), NOW, key=KEY, max_age_s=WEEK_S)
        assert (claims.sub, claims.email) == ("walker", "walker@mamamemory.invalid")
