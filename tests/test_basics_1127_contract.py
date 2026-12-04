"""Contract tests of slice basics-1127, Seams B and C: the page's bars and field in `index.html`, the route
`GET /reveal.js`, the header `X-Voice` of `POST /api/speak`, and `tts.VOICE`.

Written by the slice tester from the sealed contract `.engine/slices/basics-1127.md` and the public
signatures, without the code. The app's speaker is `FakeSpeaker` of `tests/read_aloud_world.py` (the app's
own seam, not the Google client): the header comes from the constant, not from what the service answers.
"""

from dataclasses import dataclass, field
from html.parser import HTMLParser

from fastapi.testclient import TestClient

from mamamemory.integrations import tts
from tests.e2e_seam_2_page import WEB
from tests.read_aloud_world import THREE, FakeSpeaker, SpeakApp

VOID = {"meta", "link", "br", "img", "input", "hr", "source", "area", "base", "col", "embed", "track", "wbr"}


@dataclass
class Node:
    tag: str
    attrs: dict[str, str]
    parent: "Node | None" = None
    children: list["Node"] = field(default_factory=list)
    text: list[str] = field(default_factory=list)

    def all_text(self) -> str:
        return "".join(self.text) + "".join(child.all_text() for child in self.children)

    def walk(self) -> list["Node"]:
        found = [self]
        for child in self.children:
            found.extend(child.walk())
        return found

    def inside(self, tag: str) -> bool:
        node = self.parent
        while node is not None:
            if node.tag == tag:
                return True
            node = node.parent
        return False


class Tree(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.root = Node("#root", {})
        self.at = self.root

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        node = Node(tag, {k: v or "" for k, v in attrs}, self.at)
        self.at.children.append(node)
        if tag not in VOID:
            self.at = node

    def handle_endtag(self, tag: str) -> None:
        node: Node | None = self.at
        while node is not None and node.tag != tag:
            node = node.parent
        if node is not None and node.parent is not None:
            self.at = node.parent

    def handle_data(self, data: str) -> None:
        self.at.text.append(data)


def page() -> list[Node]:
    tree = Tree()
    tree.feed((WEB / "index.html").read_text(encoding="utf-8"))
    return tree.root.walk()


def by_id(nodes: list[Node], ident: str) -> Node:
    found = [n for n in nodes if n.attrs.get("id") == ident]
    assert len(found) == 1, f"index.html has {len(found)} elements with id={ident!r}"
    return found[0]


# ------------------------------------------------------------------ Seam B: index.html


def test_viewport_meta_resizes_content_for_the_keyboard() -> None:
    metas = [n for n in page() if n.tag == "meta" and n.attrs.get("name") == "viewport"]
    assert len(metas) == 1, metas
    content = [part.strip() for part in metas[0].attrs.get("content", "").split(",")]
    assert "interactive-widget=resizes-content" in content, content


def test_top_bar_is_a_header_with_title_and_what_i_can_do() -> None:
    headers = [n for n in page() if n.tag == "header"]
    assert len(headers) == 1, f"{len(headers)} <header> elements"
    text = headers[0].all_text()
    assert "Мамина пам'ять" in text, text
    assert "Що я вмію" in text, text


def test_bottom_dock_holds_status_field_and_the_three_buttons() -> None:
    nodes = page()
    dock = by_id(nodes, "dock")
    assert dock.tag == "footer", dock.tag
    status = by_id(nodes, "status")
    assert status.inside("footer"), "#status is not inside the dock"
    controls = [n for n in dock.walk() if "controls" in n.attrs.get("class", "").split()]
    assert controls, "the dock has no .controls"
    buttons = "".join(n.all_text() for n in controls)
    for sign in ("🎤", "➤", "＋"):
        assert sign in buttons, f"{sign} is not in the dock's .controls: {buttons!r}"


def test_draft_is_a_textarea_with_placeholder_and_two_rows_in_the_dock() -> None:
    draft = by_id(page(), "draft")
    assert draft.tag == "textarea", draft.tag
    assert draft.attrs.get("placeholder") == "Напишіть або натисніть 🎤", draft.attrs
    assert draft.attrs.get("rows") == "2", draft.attrs
    assert draft.inside("footer"), "#draft is not inside the dock"


def test_guide_and_conversation_are_in_the_flow_not_in_the_bars() -> None:
    nodes = page()
    for ident in ("guide", "conversation"):
        node = by_id(nodes, ident)
        assert not node.inside("header"), f"#{ident} is inside the top bar"
        assert not node.inside("footer"), f"#{ident} is inside the dock"


# ------------------------------------------------------------------ Seam C


def test_reveal_js_is_served_like_the_other_scripts() -> None:
    app = SpeakApp(None)
    reveal = app.client.get("/reveal.js")
    help_js = app.client.get("/help.js")
    assert help_js.status_code == 200, "the reference script /help.js is not served"
    assert reveal.status_code == 200, reveal.status_code
    assert reveal.headers.get("content-type") == help_js.headers.get("content-type")
    assert reveal.content == (WEB / "reveal.js").read_bytes()

    signed_out = TestClient(app.client.app, base_url="https://testserver", follow_redirects=False)
    assert signed_out.get("/reveal.js").status_code == signed_out.get("/help.js").status_code


def test_tts_voice_is_charon() -> None:
    assert tts.VOICE == "Charon"


def test_speak_200_carries_x_voice_charon() -> None:
    resp = SpeakApp(FakeSpeaker()).speak({"text": THREE, "part": 0})
    assert resp.status_code == 200, resp.text
    assert resp.headers.get("x-voice") == "Charon", dict(resp.headers)
