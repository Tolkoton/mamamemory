"""Contract tests of the slice row-press on the wiring of the page (Seam 6): the route `GET /shown_cards.js`,
and on the text of `app.js` — the one place that applies `redraw`, the registration of every drawn card,
`shown` in every body, and `pressRow`.

Written by the slice tester from the sealed contract `.engine/slices/row-press.md`, without the code. Read on
the text of `app.js` as the contract names it («у стилі `tests/test_action_ui_web.py`» and
`tests/e2e_seam_2_page.py`): a call through a function of `app.js` whose own text makes the call counts as the
call; the hubs `dispatch`, `show`, `message` are not followed (`Page`).
"""

import re

from fastapi.testclient import TestClient

from tests.e2e_seam_2_page import WEB, Function, Page
from tests.read_aloud_world import SpeakApp
from tests.test_e2e_seam_2_web import calls, emits, imported, writes
from tests.test_one_message_web import _enclosing_openers, _matching
from tests.test_recent_turns_web import _arguments

THINKING = "Думаю…"
PRESS_FAILED = "Не вдалося, натисніть ще раз."
NAMES = {"register", "shownOf", "withShown", "pressBody", "pressLabel", "applyRedraw", "oneAtATime"}


def call_sites(page: Page, name: str, function: Function | None = None) -> list[tuple[int, list[str]]]:
    """Where `name(` is called (inside `function`, or anywhere) and its top-level arguments."""
    start, end = (function.start, function.end) if function else (0, len(page.code))
    found = []
    for m in re.finditer(rf"(?<![\w$.]){re.escape(name)}\s*\(", page.code[start:end]):
        at = start + m.start()
        if re.search(r"function\s*\*?\s*$", page.code[max(0, at - 12) : at]):
            continue
        found.append((at, _arguments(page.code, start + m.end() - 1)))
    return found


def local(page: Page, name: str) -> str:
    return imported(page, "/shown_cards.js").get(name, name)


def _opening_of(code: str, close: int) -> int:
    """The `{` that the `}` at `close` closes."""
    depth = 0
    for k in range(close, -1, -1):
        if code[k] == "}":
            depth += 1
        elif code[k] == "{":
            depth -= 1
            if depth == 0:
                return k
    return -1


def under_a_card_test(page: Page, function: Function, at: int) -> bool:
    """The place `at` stands inside an `if (…)` block (or its `else`) whose condition names `card`."""
    for opener in _enclosing_openers(page.code, function.start + 1, at):
        if page.code[opener] != "{":
            continue
        before = page.code[:opener].rstrip()
        if before.endswith("else") and before[: -len("else")].rstrip().endswith("}"):
            before = page.code[: _opening_of(page.code, len(before[: -len("else")].rstrip()) - 1)].rstrip()
        condition = re.search(r"\bif\s*\(([^{}]*)\)\s*$", before)
        if condition and "card" in condition.group(1):
            return True
    return False


# ------------------------------------------------------------------ the module


def test_shown_cards_js_is_served_like_the_other_scripts() -> None:
    app = SpeakApp(None)
    module = app.client.get("/shown_cards.js")
    help_js = app.client.get("/help.js")
    assert help_js.status_code == 200, "the reference script /help.js is not served"
    assert module.status_code == 200, module.status_code
    assert module.headers.get("content-type") == help_js.headers.get("content-type")
    assert module.content == (WEB / "shown_cards.js").read_bytes()
    signed_out = TestClient(app.client.app, base_url="https://testserver", follow_redirects=False)
    assert signed_out.get("/shown_cards.js").status_code == signed_out.get("/help.js").status_code


def test_shown_cards_js_has_no_document_and_no_network() -> None:
    path = WEB / "shown_cards.js"
    assert path.exists(), "web/shown_cards.js does not exist yet"
    code = Page(path.read_text(encoding="utf-8")).code
    for word in ("document", "fetch", "XMLHttpRequest", "window"):
        assert not re.search(rf"(?<![\w$.]){word}\b", code), f"shown_cards.js uses {word}"


def test_app_js_imports_the_shown_cards_functions() -> None:
    names = set(imported(Page.app(), "/shown_cards.js"))
    assert names >= NAMES, f"app.js imports {sorted(names)} from /shown_cards.js"


# ------------------------------------------------------------------ show: redraw and register


def test_show_applies_the_redraw_of_every_reply_not_only_one_with_a_card() -> None:
    page = Page.app()
    show = page.body("show")
    sites = call_sites(page, local(page, "applyRedraw"), show)
    assert sites, "show does not call applyRedraw"
    at, arguments = sites[0]
    assert len(arguments) == 3, arguments
    assert arguments[0] == "cards", arguments
    assert re.fullmatch(r"reply\s*\.\s*redraw", arguments[1]), arguments
    for dep in ("buildCard", "make", "speakButton"):
        assert re.search(rf"(?<![\w$.]){dep}\b", arguments[2]), (
            f"applyRedraw is not given {dep}: {arguments[2]}"
        )
    assert not under_a_card_test(page, show, at), "show applies redraw only when the reply has a card"


def test_show_registers_the_card_after_its_speak_button_with_source_and_press_row() -> None:
    page = Page.app()
    show = page.body("show")
    sites = call_sites(page, local(page, "register"), show)
    assert sites, "show does not call register"
    at, arguments = sites[0]
    assert len(arguments) == 5, arguments
    assert arguments[0] == "cards", arguments
    assert re.fullmatch(r"reply\s*\.\s*card\s*\.\s*source", arguments[3]), (
        f"the fourth argument: {arguments[3]}"
    )
    assert arguments[4] == "pressRow", f"the fifth argument: {arguments[4]}"
    speak = page.first(calls("speakButton"), show)
    assert 0 < speak < at, "show registers the card before it adds the card's 🔊"


# ------------------------------------------------------------------ shown in every body


def test_message_is_the_only_caller_of_send_message_and_passes_shown_of_cards() -> None:
    page = Page.app()
    message = page.body("message")
    every = call_sites(page, "sendMessage")
    assert every, "app.js calls no sendMessage"
    for at, arguments in every:
        assert message.start <= at < message.end, "sendMessage is called outside message()"
        assert len(arguments) == 6, f"sendMessage({', '.join(arguments)}) has no sixth argument"
        assert re.fullmatch(rf"{re.escape(local(page, 'shownOf'))}\s*\(\s*cards\s*\)", arguments[5]), (
            arguments[5]
        )


def test_pressed_sends_the_clarify_button_bodies_through_with_shown_and_shows_through_show() -> None:
    page = Page.app()
    pressed = page.body("pressed")
    assert page.first(calls(local(page, "withShown")), pressed) > 0, (
        "pressed does not wrap the body in withShown"
    )
    assert page.first(calls("show"), pressed) > 0, "pressed does not show the answer through show"


# ------------------------------------------------------------------ pressRow


def test_press_row_says_the_label_and_posts_the_press_body_through_the_guard() -> None:
    page = Page.app()
    press_row = page.body("pressRow")
    mine = [args for _, args in call_sites(page, "renderMine", press_row)]
    label = local(page, "pressLabel")
    assert any(args and re.match(rf"{re.escape(label)}\s*\(", args[0]) for args in mine), (
        "pressRow does not call renderMine(pressLabel(…))"
    )
    body = [args for _, args in call_sites(page, local(page, "pressBody"), press_row)]
    assert ["row", "conversationId", "cards"] in body, f"pressBody is called with {body}"
    assert page.first(writes("/api/task/press"), press_row) > 0, "pressRow does not post /api/task/press"
    assert page.first(calls("show"), press_row) > 0, "pressRow does not show the answer through show"
    made = rf"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*{re.escape(local(page, 'oneAtATime'))}\s*\(\s*\)"
    guards = [m.group(1) for m in re.finditer(made, page.code)]
    assert guards, "app.js makes no guard with oneAtATime()"
    assert any(page.first(calls(g), press_row) > 0 for g in guards), "pressRow does not go through the guard"


def test_press_row_emits_request_start_then_request_end_before_show_and_says_thinking() -> None:
    page = Page.app()
    press_row = page.body("pressRow")
    start = page.first(emits("request_start"), press_row)
    end = page.first(emits("request_end"), press_row)
    shown = page.first(calls("show"), press_row)
    assert start > 0, "pressRow does not emit request_start"
    assert end > 0, "pressRow does not emit request_end"
    assert start < end, "pressRow emits request_end before request_start"
    assert shown < 0 or end < shown, "pressRow shows the answer before it emits request_end"
    assert page.first(writes(THINKING), press_row) > 0 or any(
        page.first(calls(name), press_row) > 0 for name in _thinking_writers(page)
    ), "pressRow does not put «Думаю…» in the status line"


def test_press_row_emits_offline_and_http_failed_and_request_end_on_a_failure() -> None:
    page = Page.app()
    press_row = page.body("pressRow")
    assert page.first(emits("offline"), press_row) > 0, "a failed press emits no offline"
    assert page.first(emits("http_failed"), press_row) > 0, "a press answered not 2xx emits no http_failed"
    for start, end in page.catch_blocks(press_row):
        assert page.hits(emits("request_end"), start, end) or _after_the_try(page, press_row, start), (
            "a catch of pressRow ends without request_end"
        )


def test_press_row_failure_says_press_again() -> None:
    page = Page.app()
    press_row = page.body("pressRow")
    direct = page.first(writes(PRESS_FAILED), press_row) > 0
    constants = [
        m.group(1)
        for m in re.finditer(r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=", page.code)
        if PRESS_FAILED in page.text[m.end() : _statement_end(page.text, m.end())]
    ]
    named = any(
        re.search(rf"(?<![\w$.]){re.escape(c)}\b", page.code[press_row.start : press_row.end])
        for c in constants
    )
    assert direct or named, "pressRow does not say «Не вдалося, натисніть ще раз.» on a failure"


def _statement_end(text: str, at: int) -> int:
    end = text.find(";", at)
    return len(text) if end < 0 else end


def _thinking_writers(page: Page) -> list[str]:
    """The functions of `app.js` whose own text writes «Думаю…»."""
    return [f.name for f in page.functions if page.hits(writes(THINKING), f.start, f.end)]


def _after_the_try(page: Page, function: Function, catch_at: int) -> bool:
    """After the `catch` block at `catch_at` closes, the rest of `function` emits request_end."""
    close = _matching(page.code, catch_at)
    return close > 0 and bool(page.hits(emits("request_end"), close, function.end))
