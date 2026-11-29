"""Contract tests of the slice redraw-all on the wiring of `app.js` (Seam 4, I2, J-2#AC-38): every request —
`message`, `pressed`, `pressRow` — makes the page busy at its start and ends the busy in a `finally`;
`pressRow` stops the 🔊 that reads and discards the voice's waiting text before its request; `speakButton`
registers its reading; the voice's phases make the page busy too, apart from the three requests.

Written by the slice tester from the sealed contract `.engine/slices/redraw-all.md`, without the code. Read
on the text of `app.js` as the earlier slices' web tests read it (`tests/e2e_seam_2_page.py`): a call through
a function of `app.js` whose own text makes the call counts as the call; the helper's hubs (`HUBS` of
`tests/e2e_seam_2_page.py`) are not followed. A direct call of `setBusy` has `true` or `false` as its
second argument; a request is a call of `post` or `fetch`, or the text of its route.
"""

import re

from tests.e2e_seam_2_page import Function, Page
from tests.test_e2e_seam_2_web import calls, imported, writes
from tests.test_one_message_web import _matching
from tests.test_recent_turns_web import _arguments

REQUESTS = {"message": "/api/message", "pressed": "/api/action/answer", "pressRow": "/api/task/press"}


def local(page: Page, name: str) -> str:
    return imported(page, "/shown_cards.js").get(name, name)


def finally_blocks(page: Page, function: Function) -> list[tuple[int, int]]:
    found = []
    for m in re.finditer(r"\bfinally\s*\{", page.code[function.start : function.end]):
        brace = function.start + m.end() - 1
        found.append((brace, _matching(page.code, brace)))
    return found


def busy_hits(page: Page, function: Function, value: str) -> list[int]:
    """Where `function` reaches `setBusy`; a direct call counts only with `value` as its second argument."""
    name = local(page, "setBusy")
    found = []
    for at in page.hits(calls(name), function.start, function.end):
        if page.code.startswith(name, at):
            args = _arguments(page.code, page.code.index("(", at))
            if len(args) < 2 or args[1].strip() != value:
                continue
        found.append(at)
    return found


def first_request(page: Page, function: Function, route: str) -> int:
    found = [
        at
        for target in (calls("post"), calls("fetch"), writes(route))
        for at in page.hits(target, function.start, function.end)
    ]
    assert found, f"{function.name} makes no request"
    return min(found)


def test_app_js_imports_set_busy_stop_reading_and_reading_from_shown_cards_js() -> None:
    names = imported(Page.app(), "/shown_cards.js")
    for name in ("setBusy", "stopReading", "reading"):
        assert name in names, f"app.js does not import {name} from /shown_cards.js: {names}"


def test_seam4_every_request_is_busy_from_its_start_and_ends_the_busy_in_a_finally() -> None:
    page = Page.app()
    for name in REQUESTS:
        function = page.body(name, top_level=True)
        blocks = finally_blocks(page, function)
        assert blocks, f"{name} has no finally"
        starts = [at for at in busy_hits(page, function, "true") if not any(b <= at <= e for b, e in blocks)]
        ends = [at for at in busy_hits(page, function, "false") if any(b <= at <= e for b, e in blocks)]
        assert starts, f"{name} does not call setBusy(cards, true) outside a finally"
        assert ends, f"{name} does not call setBusy(cards, false) in a finally"
        assert min(starts) < max(ends), f"{name} ends the busy before it starts it"


def test_seam4_press_row_stops_the_reading_and_discards_the_voice_text_before_its_request() -> None:
    page = Page.app()
    function = page.body("pressRow", top_level=True)
    request = first_request(page, function, REQUESTS["pressRow"])
    stops = page.hits(calls(local(page, "stopReading")), function.start, function.end)
    assert stops and min(stops) < request, "pressRow does not call stopReading() before its request"
    discards = page.hits(writes("discard"), function.start, function.end)
    assert discards and min(discards) < request, "pressRow does not send the voice discard before its request"


def test_seam4_speak_button_registers_its_reading_with_an_abort_and_clears_it_with_null() -> None:
    page = Page.app()
    function = page.body("speakButton", top_level=True)
    name = local(page, "reading")
    arguments = [
        _arguments(page.code, page.code.index("(", at))
        for at in page.hits(calls(name), function.start, function.end)
        if page.code.startswith(name, at)
    ]
    assert any(args and "abort" in args[0] for args in arguments), f"no reading(…abort…): {arguments}"
    assert any(args and args[0].strip() == "null" for args in arguments), f"no reading(null): {arguments}"


def direct_busy(page: Page, start: int, end: int, value: str) -> list[int]:
    """The direct calls `setBusy(…, value)` between `start` and `end`."""
    name = local(page, "setBusy")
    found = []
    for m in re.finditer(rf"(?<![\w$.]){re.escape(name)}\s*\(", page.code[start:end]):
        at = start + m.start()
        args = _arguments(page.code, page.code.index("(", at))
        if len(args) >= 2 and args[1].strip() == value:
            found.append(at)
    return found


def test_seam4_the_voice_makes_the_page_busy_and_frees_it_apart_from_the_requests() -> None:
    # The voice's phases (RECORDING, TRANSCRIBING) are not a request of `message`, `pressed` or `pressRow`:
    # their busy is a call of `setBusy` with `true` and one with `false` outside those three functions.
    page = Page.app()
    inside = [page.body(name, top_level=True) for name in REQUESTS]
    outside = [
        at
        for value in ("true", "false")
        for at in direct_busy(page, 0, len(page.code), value)
        if not any(f.start <= at <= f.end for f in inside)
    ]
    trues = [at for at in direct_busy(page, 0, len(page.code), "true") if at in outside]
    falses = [at for at in direct_busy(page, 0, len(page.code), "false") if at in outside]
    assert trues, "the voice never calls setBusy(cards, true) outside the requests"
    assert falses, "the voice never calls setBusy(cards, false) outside the requests"
