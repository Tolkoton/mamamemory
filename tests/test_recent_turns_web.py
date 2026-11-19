"""Contract tests of the slice recent-turns on the wiring of `app.js` (Seam 4): the conversation id is made
once a load, at the level of the module, and the same identifier goes to `sendMessage` and `clarifyButtons`.

Written by the slice tester from the sealed contract `.engine/slices/recent-turns.md`, without the code.
Checked on the text of `app.js`, as `tests/test_one_message_web.py` does (comments and string insides
blanked).
"""

import re
from pathlib import Path

from tests.test_one_message_web import _code_only, _enclosing_openers, _matching

WEB = Path(__file__).resolve().parents[1] / "src" / "mamamemory" / "web"
MADE = re.compile(
    r"\b(?:const|let|var)\s+conversationId\s*=\s*(?:(?:window|globalThis|self)\s*\.\s*)?crypto\s*\.\s*randomUUID\s*\(\s*\)"
)


def _code() -> str:
    return _code_only((WEB / "app.js").read_text(encoding="utf-8"))


def _arguments(code: str, open_at: int) -> list[str]:
    """The top-level arguments of the call whose `(` stands at `open_at`."""
    close = _matching(code, open_at)
    assert close > open_at, "a call is not closed"
    parts, depth, start = [], 0, open_at + 1
    for k in range(open_at + 1, close):
        c = code[k]
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif c == "," and depth == 0:
            parts.append(code[start:k].strip())
            start = k + 1
    last = code[start:close].strip()
    if last:
        parts.append(last)
    return parts


def _calls(code: str, name: str) -> list[list[str]]:
    return [_arguments(code, m.end() - 1) for m in re.finditer(rf"(?<![\w$.]){re.escape(name)}\s*\(", code)]


def test_seam4_app_js_makes_the_conversation_id_once_at_the_level_of_the_module() -> None:
    code = _code()
    made = list(MADE.finditer(code))
    assert len(made) == 1, f"`const conversationId = crypto.randomUUID()` stands {len(made)} times in app.js"
    assert _enclosing_openers(code, 0, made[0].start()) == [], (
        "conversationId is made inside a function, a block or a loop, not at the level of the module"
    )
    assigned = re.findall(r"(?<![\w$.])conversationId\s*=(?!=)", code)
    assert len(assigned) == 1, "conversationId is assigned again after it is made"


def test_seam4_app_js_passes_the_same_conversation_id_to_send_message_and_clarify_buttons() -> None:
    code = _code()
    sends = _calls(code, "sendMessage")
    buttons = _calls(code, "clarifyButtons")
    assert sends, "app.js calls no sendMessage"
    assert buttons, "app.js calls no clarifyButtons"
    for arguments in sends:
        assert len(arguments) >= 5 and arguments[4] == "conversationId", (
            f"sendMessage({', '.join(arguments)}) — the fifth argument is not conversationId"
        )
    for arguments in buttons:
        assert len(arguments) >= 2 and arguments[1] == "conversationId", (
            f"clarifyButtons({', '.join(arguments)}) — the second argument is not conversationId"
        )
