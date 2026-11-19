"""Contract tests of the slice action-ui on the web side (Seam 4): the route `GET /stale.js`, the wiring of
`app.js` to `retire` and `pendingText`, and the styles of `index.html`.

Written by the slice tester from the sealed contract `.engine/slices/action-ui.md`, without the code. The
wiring is checked on the text of `app.js`, as `tests/test_one_message_web.py` does; a call through a function
of `app.js` whose own body makes the call counts as the call.
"""

import re
from pathlib import Path

from fastapi.testclient import TestClient

from tests.read_aloud_world import SpeakApp
from tests.test_one_message_web import _code_only, _enclosing_openers, _matching

WEB = Path(__file__).resolve().parents[1] / "src" / "mamamemory" / "web"
FUNCTION = re.compile(
    r"\bfunction\s+([A-Za-z_$][\w$]*)\s*\(|\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*"
    r"(?:async\s*)?(?:function\b|\([^)]*\)\s*=>|[A-Za-z_$][\w$]*\s*=>)"
)


def _code() -> str:
    return _code_only((WEB / "app.js").read_text(encoding="utf-8"))


def _functions(code: str) -> dict[str, tuple[int, int]]:
    """Every named function of the text: its name and the span of its body braces."""
    found: dict[str, tuple[int, int]] = {}
    for match in FUNCTION.finditer(code):
        name = match.group(1) or match.group(2)
        brace = code.find("{", match.end())
        if brace < 0:
            continue
        end = _matching(code, brace)
        if end > brace:
            found.setdefault(name, (brace, end))
    return found


def _callers_of(code: str, target: str) -> set[str]:
    """`target` and every function whose body calls it, directly or through another such function."""
    functions = _functions(code)
    names = {target}
    grown = True
    while grown:
        grown = False
        for name, (start, end) in functions.items():
            if name in names:
                continue
            body = code[start:end]
            if any(re.search(rf"(?<![\w$.]){re.escape(n)}\s*\(", body) for n in names):
                names.add(name)
                grown = True
    return names


def _first_call(code: str, names: set[str], start: int, end: int) -> int:
    calls = [
        m.start() for n in names for m in re.finditer(rf"(?<![\w$.]){re.escape(n)}\s*\(", code[start:end])
    ]
    return start + min(calls) if calls else -1


def _body(code: str, name: str) -> tuple[int, int]:
    functions = _functions(code)
    assert name in functions, f"app.js has no function {name}"
    return functions[name]


def test_stale_js_is_served_like_the_other_scripts() -> None:
    app = SpeakApp(None)
    stale = app.client.get("/stale.js")
    help_js = app.client.get("/help.js")
    assert help_js.status_code == 200, "the reference script /help.js is not served"
    assert stale.status_code == 200
    assert stale.headers.get("content-type") == help_js.headers.get("content-type")
    assert stale.content == (WEB / "stale.js").read_bytes()

    signed_out = TestClient(app.client.app, base_url="https://testserver", follow_redirects=False)
    assert signed_out.get("/stale.js").status_code == signed_out.get("/help.js").status_code


def test_app_js_imports_retire_and_pending_text_from_stale_js() -> None:
    source = (WEB / "app.js").read_text(encoding="utf-8")
    imports = re.findall(r"import\s*\{([^}]*)\}\s*from\s*[\"']/stale\.js[\"']", source)
    names = {name.strip() for group in imports for name in group.split(",")}
    assert {"retire", "pendingText"} <= names, f"app.js imports {sorted(names)} from /stale.js"


def test_show_calls_retire_before_it_binds_the_new_buttons() -> None:
    code = _code()
    start, end = _body(code, "show")
    retiring = _first_call(code, _callers_of(code, "retire") - {"show"}, start, end)
    assert retiring > 0, "show does not call retire"
    binding = _first_call(code, {"bindButtons"}, start, end)
    assert binding < 0 or retiring < binding, "show calls retire after it binds the new message's buttons"


def test_retire_is_called_before_mamas_message_is_shown() -> None:
    code = _code()
    retiring = _callers_of(code, "retire") - {"renderMine"}
    start, end = _body(code, "renderMine")
    if _first_call(code, retiring, start, end) > 0:
        return
    functions = _functions(code)
    sites = [
        m.start()
        for m in re.finditer(r"(?<![\w$.])renderMine\s*\(", code)
        if not start <= m.start() <= end and not code[max(0, m.start() - 9) : m.start()].endswith("function ")
    ]
    assert sites, "renderMine is never called"
    for site in sites:
        openers = [o for o in _enclosing_openers(code, 0, site) if code[o] == "{"]
        assert openers, "renderMine is called outside a function"
        outer = openers[0]
        owner = next((n for n, (s, _) in functions.items() if s == outer), "?")
        assert _first_call(code, retiring, outer, site) > 0, (
            f"renderMine is called in {owner} with no retire before it, and renderMine does not call it"
        )


def test_pressed_writes_pending_text_while_the_request_runs() -> None:
    code = _code()
    start, end = _body(code, "pressed")
    assert _first_call(code, _callers_of(code, "pendingText") - {"pressed"}, start, end) > 0, (
        "pressed does not call pendingText"
    )


def _rules(html: str) -> list[tuple[list[str], str]]:
    styles = " ".join(re.findall(r"<style[^>]*>(.*?)</style>", html, flags=re.S))
    styles = re.sub(r"/\*.*?\*/", " ", styles, flags=re.S)
    return [
        ([s.strip() for s in selectors.split(",")], body)
        for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", styles)
    ]


def test_index_html_styles_button_stale_and_stale_note() -> None:
    rules = _rules((WEB / "index.html").read_text(encoding="utf-8"))
    stale = [body for selectors, body in rules if any(s.endswith("button.stale") for s in selectors)]
    note = [body for selectors, body in rules if any(s.endswith(".stale-note") for s in selectors)]
    assert any(re.search(r"\bbackground(-color)?\s*:", body) for body in stale), (
        "button.stale has no background"
    )
    assert any(re.search(r"(?<![\w-])color\s*:", body) for body in note), ".stale-note has no colour"
    assert any(re.search(r"\bfont-size\s*:", body) for body in note), ".stale-note has no font size"
