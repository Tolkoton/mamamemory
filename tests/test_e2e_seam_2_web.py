"""Contract tests of the slice e2e-seam-2 on the web side (Seam 2): the route `GET /screen_state.js`, the
one `emit` of `app.js`, every event of the table emitted at its own point, «Думаю…» in the status line
while a phrase waits for its answer.

Written by the slice tester from the sealed contract `.engine/slices/e2e-seam-2.md` («Seam (contract)»,
«Hardest seams») and the public signatures, without the code. The wiring is checked on the text of
`app.js`, as the contract names it (like `tests/test_action_ui_web.py`); how a point «emits» is said in
`tests/e2e_seam_2_page.py`. The points are the contract's: `dispatch`, `show`, `retirePrevious`, `message`,
`pressed`, `upload`, the `catch` in `post` / `message`, `answerOf`, `recording_failed`, `transcribe` (where
`transcribed` is made from the answer of `/api/transcribe` — the critics' note (1)) and `recorder.onNoAudio`.
"""

import re

from fastapi.testclient import TestClient

from tests.e2e_seam_2_page import WEB, Page
from tests.read_aloud_world import SpeakApp

THINKING = "Думаю…"
SENDING = "Надсилаю…"


def emits(event: str) -> tuple[str, str]:
    return ("emit", event)


def calls(name: str) -> tuple[str, str]:
    return ("call", name)


def writes(words: str) -> tuple[str, str]:
    return ("text", words)


def imported(page: Page, module: str) -> dict[str, str]:
    """The names `app.js` imports from `module`: imported name → the local name."""
    found: dict[str, str] = {}
    pattern = rf"import\s*\{{([^}}]*)\}}\s*from\s*[\"']{re.escape(module)}[\"']"
    for group in re.findall(pattern, page.source):
        for part in group.split(","):
            words = part.split()
            if len(words) == 3 and words[1] == "as":
                found[words[0]] = words[2]
            elif len(words) == 1:
                found[words[0]] = words[0]
    return found


# --- the module and the one emit ----------------------------------------------------------------------------


def test_screen_state_js_is_served_like_the_other_scripts() -> None:
    app = SpeakApp(None)
    screen = app.client.get("/screen_state.js")
    help_js = app.client.get("/help.js")
    assert help_js.status_code == 200, "the reference script /help.js is not served"
    assert screen.status_code == 200, screen.status_code
    assert screen.headers.get("content-type") == help_js.headers.get("content-type")
    assert screen.content == (WEB / "screen_state.js").read_bytes()

    signed_out = TestClient(app.client.app, base_url="https://testserver", follow_redirects=False)
    assert signed_out.get("/screen_state.js").status_code == signed_out.get("/help.js").status_code


def test_one_emit_sets_the_facts_by_next_and_the_shells_data_state_by_kind_of() -> None:
    page = Page.app()
    names = imported(page, "/screen_state.js")
    assert {"next", "kindOf"} <= set(names), f"app.js imports {sorted(names)} from /screen_state.js"
    emit = page.named("emit")
    assert len(emit) == 1, f"app.js has {len(emit)} functions named emit, not one"
    body = page.code[emit[0].start : emit[0].end]
    reduced = re.search(rf"\bfacts\s*=\s*{re.escape(names['next'])}\s*\(\s*facts\s*,", body)
    assert reduced, "emit does not set facts = next(facts, event)"
    moved = emit[0].start + reduced.start()
    painted = [at for at in page.hits(calls(names["kindOf"]), emit[0].start, emit[0].end) if at > moved]
    assert painted, "emit does not take kindOf after it moves the facts"
    written = [
        at
        for words in (".dataset.state", "data-state")
        for at in page.hits(writes(words), emit[0].start, emit[0].end)
    ]
    assert written, "emit does not write the data-state"
    assert "mamamemory-shell" in page.text, "app.js never names #mamamemory-shell"
    assert re.search(r"\b(?:let|var)\s+facts\b", page.code), "app.js keeps no state facts"


# --- every event at its point -------------------------------------------------------------------------------


def test_dispatch_emits_the_voice_phase() -> None:
    page = Page.app()
    dispatch = page.body("dispatch", top_level=True)
    assert page.first(emits("voice"), dispatch) > 0, "dispatch does not emit voice"


def test_message_emits_request_start_then_request_end_before_show() -> None:
    page = Page.app()
    message = page.body("message")
    start = page.first(emits("request_start"), message)
    end = page.first(emits("request_end"), message)
    shown = page.first(calls("show"), message)
    assert start > 0, "message does not emit request_start"
    assert end > 0, "message does not emit request_end"
    assert start < end, "message emits request_end before request_start"
    assert shown < 0 or end < shown, "message shows the answer before it emits request_end"


def test_show_emits_reply_after_retire_previous() -> None:
    page = Page.app()
    show = page.body("show")
    retired = page.first(calls("retirePrevious"), show)
    replied = page.first(emits("reply"), show)
    assert replied > 0, "show does not emit reply"
    assert retired > 0, "show does not call retirePrevious"
    assert retired < replied, "show emits reply before retirePrevious()"


def test_show_sends_no_reply_event_for_not_sent() -> None:
    page = Page.app()
    show = page.body("show")
    replied = page.first(emits("reply"), show)
    assert replied > 0, "show does not emit reply"
    assert re.search(r"\bfailed\b|\bNOT_SENT\b", page.code[show.start : replied]), (
        "show emits reply with no look at reply.failed before it"
    )


def test_retire_previous_emits_retire_only_under_a_condition() -> None:
    page = Page.app()
    retire_previous = page.body("retirePrevious")
    retired = page.first(emits("retire"), retire_previous)
    assert retired > 0, "retirePrevious does not emit retire"
    assert re.search(r"\bif\b|&&|\?", page.code[retire_previous.start : retired]), (
        "retirePrevious emits retire whether or not it greyed something"
    )


def test_pressed_emits_execute_start_and_no_request_start() -> None:
    page = Page.app()
    pressed = page.body("pressed")
    assert page.first(emits("execute_start"), pressed) > 0, "pressed does not emit execute_start"
    assert page.first(emits("request_start"), pressed) < 0, (
        "pressed emits request_start: a press is not a wait"
    )


def test_upload_emits_request_start_then_request_end() -> None:
    page = Page.app()
    upload = page.body("upload")
    start = page.first(emits("request_start"), upload)
    end = page.first(emits("request_end"), upload)
    assert start > 0, "upload does not emit request_start"
    assert end > 0, "upload does not emit request_end"
    assert start < end, "upload emits request_end before request_start"


def test_the_catch_around_fetch_in_post_and_message_emits_offline() -> None:
    page = Page.app()
    for name in ("post", "message"):
        function = page.body(name)
        blocks = page.catch_blocks(function)
        through_post = name == "message" and page.first(calls("post"), function) > 0
        assert blocks or through_post, f"{name} has no catch"
        assert through_post or any(page.hits(emits("offline"), s, e) for s, e in blocks), (
            f"no catch of {name} emits offline"
        )


def test_answer_of_emits_http_failed() -> None:
    page = Page.app()
    assert page.first(emits("http_failed"), page.body("answerOf")) > 0, "answerOf does not emit http_failed"


def test_recording_failed_emits_mic_refused() -> None:
    page = Page.app()
    sites = [
        m.start()
        for m in re.finditer(r"""\btype\s*:\s*["']recording_failed["']""", page.text)
        if page.code[m.start() : m.start() + 4] == "type"
    ]
    assert sites, "app.js dispatches no recording_failed"
    for site in sites:
        assert page.reaches_from(emits("mic_refused"), site, page.hubs("show", "message")), (
            f"recording_failed at {page.source.count(chr(10), 0, site) + 1} emits no mic_refused"
        )


def test_transcribed_400_is_not_heard_and_another_failure_is_transcribe_failed() -> None:
    page = Page.app()
    points = [page.body("transcribe")] + [f for f in page.named("dispatch") if f.top_level]
    mapped = [
        f
        for f in points
        if page.first(emits("not_heard"), f) > 0 and page.first(emits("transcribe_failed"), f) > 0
    ]
    assert mapped, "neither transcribe nor dispatch emits both not_heard and transcribe_failed"
    assert any(re.search(r"\b400\b", page.code[f.start : f.end]) for f in mapped), (
        "not_heard is not told by the status 400"
    )


def test_on_no_audio_emits_not_heard_and_not_through_status_0() -> None:
    page = Page.app()
    start, end = page.property_value("onNoAudio")
    voice = page.hubs("show", "message")
    assert page.hits(emits("not_heard"), start, end, voice), "recorder.onNoAudio does not emit not_heard"
    assert not re.search(r"\bstatus\s*:\s*0\b", page.code[start:end]), (
        "recorder.onNoAudio goes through status 0"
    )


# --- the status line ----------------------------------------------------------------------------------------


def test_message_writes_thinking_while_the_request_runs_and_the_voice_label_at_its_end() -> None:
    page = Page.app()
    message = page.body("message")
    thinking = page.first(writes(THINKING), message)
    assert thinking > 0, f"message does not write «{THINKING}»"
    after = [
        at
        for target in (calls("render"), calls("statusOf"))
        for at in page.hits(target, message.start, message.end)
        if at > thinking
    ]
    assert after, f"message does not give the status line back to the voice (render) after «{THINKING}»"
    emit = page.named("emit")
    assert all(not page.hits(writes(THINKING), f.start, f.end) for f in emit), f"emit writes «{THINKING}»"


def test_pressed_stays_as_it_was_without_thinking() -> None:
    page = Page.app()
    pressed = page.body("pressed")
    assert page.first(writes(THINKING), pressed) < 0, f"pressed writes «{THINKING}»"
    assert page.first(calls("pendingText"), pressed) > 0, "pressed no longer calls pendingText"


def test_upload_keeps_sending_without_thinking() -> None:
    page = Page.app()
    upload = page.body("upload")
    assert page.first(writes(SENDING), upload) > 0, f"upload no longer writes «{SENDING}»"
    assert page.first(writes(THINKING), upload) < 0, f"upload writes «{THINKING}»"
