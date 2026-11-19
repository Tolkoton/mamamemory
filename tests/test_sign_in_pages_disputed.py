"""Disputed contract tests of the slice sign-in-pages: each takes one reading of a line that can be read
two ways (questions Q1-Q3 to the contract `.engine/slices/sign-in-pages.md`). Sealed only after the slice
planner answers. Written by the slice tester from the contract and the public signatures, without the code.
"""

from mamamemory.http.app import sign_in_page
from tests.sign_in_pages_world import (
    HEADING,
    PAGES,
    TO_LOGIN,
    Rig,
    location_path,
    norm,
    read_page,
    session_given,
)


def test_q1_heading_is_a_heading_element_and_the_text_a_paragraph() -> None:
    """Q1: «заголовок» is a visible `<h1>`…`<h6>` (not only `<title>`), «абзац `text`» is a `<p>`."""
    text, button = PAGES["slow"]
    page = read_page(bytes(sign_in_page(text, button, TO_LOGIN).body).decode("utf-8"))
    headings = [t for tag in ("h1", "h2", "h3", "h4", "h5", "h6") for t in page.by_tag.get(tag, [])]
    assert HEADING in headings, page.by_tag
    assert norm(text) in page.by_tag.get("p", []), page.by_tag


def test_q2_single_quote_is_escaped_in_text_and_button() -> None:
    """Q2: «лапки» are both `"` and `'`: an apostrophe-quote in the text and the label is escaped too."""
    text = "Лікарка O'Brien сказала 'так'."
    button = "Увійти 'ще раз'"
    html = bytes(sign_in_page(text, button, TO_LOGIN).body).decode("utf-8")
    page = read_page(html)
    assert norm(text) in page.text, page.text
    assert page.links == [(TO_LOGIN, button)], page.links
    for raw in ("O'Brien", "'так'", "'ще раз'"):
        assert raw not in html, (raw, html)


def test_q3_callback_reloaded_after_a_successful_sign_in_redirects_home() -> None:
    """Q3: the callback reloaded after a sign-in that succeeded (Google refuses the used code a second time)
    answers 302 to `/` without a new session — not the page «Вхід не вдався»."""
    rig = Rig()
    state = rig.login_state()
    done = rig.callback(code="code-1", state=state)
    assert done.status_code == 302 and location_path(done) == "/", done.status_code
    assert session_given(done)
    again = rig.callback(code="code-1", state=state)
    assert again.status_code == 302, (again.status_code, again.text[:300])
    assert location_path(again) == "/", again.headers["location"]
    assert not session_given(again), again.headers.get_list("set-cookie")
