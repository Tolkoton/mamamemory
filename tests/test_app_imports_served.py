"""Every script `app.js` imports is served (feedback 014 added `/picker.js`).

A module missing from the routes makes the whole page dead — no ＋, no 🎤 — so the check is over all
imports, not the new one alone."""

import re
from pathlib import Path

from tests.read_aloud_world import SpeakApp

WEB = Path(__file__).resolve().parents[1] / "src" / "mamamemory" / "web"


def test_every_module_app_js_imports_is_served_as_its_file() -> None:
    app = SpeakApp(None)
    imports = re.findall(r'from "(/[\w.]+\.js)"', (WEB / "app.js").read_text(encoding="utf-8"))
    assert "/picker.js" in imports
    for path in imports:
        resp = app.client.get(path)
        assert resp.status_code == 200, path
        assert resp.content == (WEB / path.lstrip("/")).read_bytes(), path
