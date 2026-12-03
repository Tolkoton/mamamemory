"""Builder's tests of slice basics-1127, Seam C (`.engine/slices/basics-1127.md`): the script `/reveal.js` is
served like the other web modules, and `/api/speak` names the voice it asked for (`X-Voice`)."""

from fastapi.testclient import TestClient

from mamamemory.integrations import tts
from tests.e2e_seam_2_page import WEB
from tests.read_aloud_world import THREE, FakeSpeaker, SpeakApp


def test_reveal_js_is_served_like_the_other_scripts() -> None:
    app = SpeakApp(None)
    reveal = app.client.get("/reveal.js")
    help_js = app.client.get("/help.js")
    assert reveal.status_code == 200, reveal.status_code
    assert reveal.headers.get("content-type") == help_js.headers.get("content-type")
    assert reveal.content == (WEB / "reveal.js").read_bytes()
    signed_out = TestClient(app.client.app, base_url="https://testserver", follow_redirects=False)
    assert signed_out.get("/reveal.js").status_code == signed_out.get("/help.js").status_code


def test_the_voice_is_charon() -> None:
    assert tts.VOICE == "Charon"


def test_speak_answer_names_the_voice_it_asked_for() -> None:
    resp = SpeakApp(FakeSpeaker()).speak({"text": THREE, "part": 0})
    assert resp.status_code == 200, resp.text
    assert resp.headers["x-voice"] == "Charon"
