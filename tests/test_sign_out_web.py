"""Contract tests of the slice sign-out: the markup and the wiring of «Вийти» (Seam 3, the source of
`index.html`, `app.js`, `help.js`).

Written by the slice tester from the sealed contract `.engine/slices/sign-out.md`, without the code: the
files are read as text by the test, comments blanked (`tests/dialog_web_parts.py`), so a word in a comment
does not count. The functions of the window are tested by node in
`src/mamamemory/web/sign_out_contract.test.js`.
"""

import re

from tests.dialog_web_parts import blank
from tests.sign_out_world import by_id, index_tree, web_source


def code_of(name: str) -> str:
    """The source of a web file with its comments blanked; string literals kept (ids live in them)."""
    return blank(web_source(name), strings=False)


def test_seam3_guide_is_a_div_with_guide_text_and_below_it_the_sign_out_button_vyity() -> None:
    root = index_tree()
    guide = by_id(root, "guide")
    assert guide.tag == "div", guide.tag
    text = by_id(root, "guide-text")
    button = by_id(root, "sign-out")
    assert text.inside(guide), "#guide-text is not inside #guide"
    assert button.inside(guide), "#sign-out is not inside #guide"
    assert not button.inside(text), "#sign-out stands inside #guide-text: writing the guide would erase it"
    order = root.walk()
    assert order.index(text) < order.index(button), "#sign-out is not below #guide-text"
    assert button.tag == "button", button.tag
    assert button.text() == "Вийти", button.text()


def test_seam3_vyity_stands_only_in_the_guide_block() -> None:
    root = index_tree()
    guide = by_id(root, "guide")
    window = by_id(root, "sign-out-window")  # the window itself may say what it is about
    vyity = [
        n
        for n in root.walk()
        if n.text() == "Вийти" and not any(c.text() == "Вийти" for c in n.walk()) and not n.inside(window)
    ]
    assert len(vyity) == 1, [(n.tag, n.attrs.get("id")) for n in vyity]
    assert vyity[0].attrs.get("id") == "sign-out", vyity[0].attrs
    assert vyity[0].inside(guide)
    conversation = [n for n in root.walk() if n.attrs.get("id") == "conversation"]
    for block in conversation:
        assert not vyity[0].inside(block), "«Вийти» stands inside #conversation"


def test_seam3_sign_out_window_holds_yes_and_no() -> None:
    root = index_tree()
    window = by_id(root, "sign-out-window")
    inside = window.walk()
    for word in ("так", "ні"):
        assert any(n.text() == word for n in inside), (word, window.text())


def test_seam3_sign_out_form_posts_to_auth_logout() -> None:
    root = index_tree()
    form = by_id(root, "sign-out-form")
    assert form.tag == "form", form.tag
    assert (form.attrs.get("method") or "").lower() == "post", form.attrs
    assert form.attrs.get("action") == "/auth/logout", form.attrs


def test_seam3_app_js_writes_the_guide_into_guide_text_not_into_the_text_content_of_guide() -> None:
    code = code_of("app.js")
    assert re.search(r"""(["'`])#?guide-text\1""", code), "app.js never names #guide-text"
    guide = r"""\(\s*(?P<q>["'`])#?guide(?P=q)\s*\)"""
    direct = re.search(guide + r"\s*\.\s*textContent\s*=(?!=)", code)
    assert direct is None, code[max(0, direct.start() - 80) : direct.end() + 40] if direct else ""
    # The names the #guide element is bound to: `const guide = $("guide")`, `{ guide: byId("#guide") }`, …
    bound = r"(?P<name>[A-Za-z_$][\w$]*)\s*[=:]\s*[^;,\n=:{]*?" + guide
    names = {m.group("name") for m in re.finditer(bound, code)}
    for name in names:
        written = re.search(rf"(?<![\w$]){re.escape(name)}\s*\.\s*textContent\s*=(?!=)", code)
        assert written is None, (name, code[written.start() : written.end() + 60] if written else "")


def test_seam3_leaving_shows_vykhodzhu_word_for_word() -> None:
    sources = "".join(web_source(name) for name in ("index.html", "app.js", "help.js"))
    assert "Виходжу…" in sources, (
        "no «Виходжу…» (with the one-character ellipsis) in index.html, app.js, help.js"
    )


def test_seam3_the_page_steps_the_window_by_next_sign_out_and_carries_out_its_effects() -> None:
    code = code_of("app.js") + "\n" + code_of("help.js")
    calls = len(re.findall(r"(?<![\w$])nextSignOut\s*\(", code))
    definitions = len(re.findall(r"function\s+nextSignOut\s*\(", code))
    assert calls > definitions, "nextSignOut is defined but never called"
    assert re.search(r"""addEventListener\(\s*(["'`])popstate\1|onpopstate\s*=""", code), (
        "no popstate listener"
    )
    assert re.search(r"\.pushState\s*\(|location\s*\.\s*hash\s*=(?!=)", code), "push: no history entry"
    assert re.search(r"history\s*\.\s*back\s*\(\s*\)", code), "back: no history.back()"
    assert re.search(r"location\s*\.\s*replace\s*\(", code), "reload: no location.replace"
