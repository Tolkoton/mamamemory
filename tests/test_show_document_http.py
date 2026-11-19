"""Contract tests of the slice show-document on the HTTP side (Seam 3, I2, the JSON of `documents`, the press
route, `/documents.js`) and of `integrations.files.Files.get`.

Written by the slice tester from the sealed contract `.engine/slices/show-document.md`, without the code.
The fake `Files` records the `account_id` of every `get`.
"""

import re
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from mamamemory.cases import documents
from tests.show_document_world import (
    DAY_11,
    FAILED_TEXT,
    JPEG,
    NOT_ACTUAL,
    NOT_FOUND_BODY,
    PDF,
    SCHMIDT,
    SECRET,
    SUB_2,
    DocApp,
    ReadStorage,
    make_files,
    question_of,
)
from tests.test_one_task_http import MAMA, SUB
from tests.work_recall_world import NOW

WEB = Path(documents.__file__).resolve().parents[1] / "web"
SECURITY = {
    "cache-control": "private, no-store",
    "x-content-type-options": "nosniff",
}


def _disposition(value: str | None) -> str:
    return (value or "").split(";")[0].strip()


# ------------------------------------------------------------------ Seam 3: GET /api/files/{id}


def test_seam3_own_photo_is_200_with_its_bytes_and_headers() -> None:
    app = DocApp()
    app.put_file(SUB, "p-1", JPEG, "image/jpeg")
    resp = app.client.get("/api/files/p-1")
    assert resp.status_code == 200
    assert resp.content == JPEG
    assert resp.headers["content-type"] == "image/jpeg"
    assert _disposition(resp.headers.get("content-disposition")) == "inline"
    for name, value in SECURITY.items():
        assert resp.headers.get(name) == value, name
    assert app.files.gets == [(SUB, "p-1")]


def test_seam3_own_pdf_has_its_mime_and_text_gets_utf8() -> None:
    app = DocApp()
    app.put_file(SUB, "f-1", PDF, "application/pdf", kind="file")
    app.put_file(SUB, "t-1", "лист".encode(), "text/plain", kind="file")
    pdf = app.client.get("/api/files/f-1")
    assert (pdf.status_code, pdf.content, pdf.headers["content-type"]) == (200, PDF, "application/pdf")
    text = app.client.get("/api/files/t-1")
    assert text.status_code == 200
    assert text.content == "лист".encode()
    assert text.headers["content-type"].replace(" ", "").lower() == "text/plain;charset=utf-8"


def test_seam3_without_a_session_it_is_401() -> None:
    app = DocApp()
    app.put_file(SUB, "p-1", JPEG, "image/jpeg")
    assert app.signed_out.get("/api/files/p-1").status_code == 401
    assert app.files.gets == []


def test_seam3_foreign_missing_note_bare_bad_ids_and_no_files_are_the_same_404() -> None:
    app = DocApp()
    app.put_file(SUB, "p-1", JPEG, "image/jpeg")
    app.put_file(SUB_2, "x-1", PDF, "application/pdf", kind="file")
    app.put_note(SUB, "n-1")
    app.put_file(SUB, "bare", JPEG, "image/jpeg", with_uri=False)
    assert app.client.get("/api/files/p-1").status_code == 200
    bodies = set()
    for material_id in ("x-1", "nope", "n-1", "bare", "a.b", "a" * 65):
        resp = app.client.get(f"/api/files/{material_id}")
        assert resp.status_code == 404, material_id
        assert resp.json() == NOT_FOUND_BODY, material_id
        bodies.add(resp.content)
    assert all(account == SUB for account, _ in app.files.gets)

    unconfigured = DocApp(with_files=False)
    unconfigured.put_file(SUB, "p-1", JPEG, "image/jpeg")
    resp = unconfigured.client.get("/api/files/p-1")
    assert resp.status_code == 404
    assert resp.json() == NOT_FOUND_BODY
    bodies.add(resp.content)
    assert len(bodies) == 1


def test_seam3_a_storage_error_is_502_and_a_log_line_without_detail(
    caplog: pytest.LogCaptureFixture, capsys: pytest.CaptureFixture[str]
) -> None:
    app = DocApp()
    app.put_file(SUB, "p-1", JPEG, "image/jpeg")
    app.files.broken = True
    resp = app.client.get("/api/files/p-1")
    assert resp.status_code == 502
    assert SECRET not in resp.text
    captured = capsys.readouterr()
    logged = caplog.text + captured.out + captured.err
    assert logged.strip(), "no log line was written"
    assert SECRET not in logged


def test_seam3_head_has_the_same_code_and_headers_without_a_body_and_without_files_get() -> None:
    app = DocApp()
    app.put_file(SUB, "p-1", JPEG, "image/jpeg")
    head = app.client.head("/api/files/p-1")
    assert head.status_code == 200
    assert head.content == b""
    assert app.files.gets == []
    get = app.client.get("/api/files/p-1")
    for name in ("content-type", "cache-control", "x-content-type-options"):
        assert head.headers.get(name) == get.headers.get(name), name
    assert _disposition(head.headers.get("content-disposition")) == "inline"
    assert app.client.head("/api/files/nope").status_code == 404
    assert app.signed_out.head("/api/files/p-1").status_code == 401
    assert app.files.gets == [(SUB, "p-1")]


# ------------------------------------------------------------------ Files.get


def test_files_get_reads_the_object_of_the_account_and_material() -> None:
    storage = ReadStorage()
    storage.objects[("test-bucket", "acc-1/p-1")] = JPEG
    storage.objects[("test-bucket", "acc-2/p-1")] = PDF
    files = make_files(storage)
    assert files.get("acc-1", "p-1") == JPEG
    assert files.get("acc-2", "p-1") == PDF


# ------------------------------------------------------------------ POST /api/document/answer and the JSON


def _listed(app: DocApp) -> str:
    """A list of two documents of mama's «пані Шмідт»; returns its question id."""
    world = app.world
    world.put_case("c-1", SCHMIDT)
    app.put_file(SUB, "p-1", JPEG, "image/jpeg")
    app.put_file(SUB, "f-1", PDF, "application/pdf", kind="file")
    world.ai.pick(SCHMIDT)
    return question_of(world.show(SCHMIDT), "document_choose").id


def test_press_route_shows_the_document_and_documents_are_in_json_only_when_set() -> None:
    app = DocApp()
    question_id = _listed(app)
    resp = app.client.post("/api/document/answer", json={"question_id": question_id, "material_id": "p-1"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["text"] == f"{SCHMIDT} · {DAY_11}"
    assert body["documents"] == [
        {"material_id": "p-1", "kind": "photo", "mime": "image/jpeg", "title": SCHMIDT, "date": DAY_11}
    ]
    again = app.client.post("/api/document/answer", json={"question_id": question_id, "material_id": "f-1"})
    assert again.json()["text"] == NOT_ACTUAL
    assert "documents" not in again.json()


def test_press_route_a_crooked_request_is_not_actual() -> None:
    app = DocApp()
    question_id = _listed(app)
    for body in ({}, {"question_id": question_id}, {"question_id": 7, "material_id": None}, ["p-1"]):
        resp = app.client.post("/api/document/answer", json=body)
        assert resp.json()["text"] == NOT_ACTUAL, body
    raw = app.client.post(
        "/api/document/answer", content=b"not json", headers={"Content-Type": "application/json"}
    )
    assert raw.json()["text"] == NOT_ACTUAL
    good = app.client.post("/api/document/answer", json={"question_id": question_id, "material_id": "f-1"})
    assert good.json()["text"] == f"{SCHMIDT} · {DAY_11}"


def test_press_route_a_calendar_failure_is_the_failed_text() -> None:
    app = DocApp()
    question_id = _listed(app)
    app.calendar.down = True
    resp = app.client.post("/api/document/answer", json={"question_id": question_id, "material_id": "p-1"})
    assert resp.status_code == 200
    assert resp.json()["text"] == FAILED_TEXT
    assert resp.json().get("question") is None


def test_press_route_with_an_expired_login_is_401() -> None:
    app = DocApp()
    question_id = _listed(app)
    old = app.signed_in(SUB, MAMA, at=NOW - timedelta(seconds=app.config.session_max_age_s + 3600))
    resp = old.post("/api/document/answer", json={"question_id": question_id, "material_id": "p-1"})
    assert resp.status_code == 401
    fresh = app.client.post("/api/document/answer", json={"question_id": question_id, "material_id": "p-1"})
    assert fresh.json()["text"] == f"{SCHMIDT} · {DAY_11}"


# ------------------------------------------------------------------ /documents.js


def test_documents_js_is_served_like_the_other_scripts() -> None:
    app = DocApp()
    help_js = app.client.get("/help.js")
    script = app.client.get("/documents.js")
    assert help_js.status_code == 200
    assert script.status_code == 200
    assert script.headers.get("content-type") == help_js.headers.get("content-type")
    assert script.content == (WEB / "documents.js").read_bytes()
    signed_out: TestClient = app.signed_out
    assert signed_out.get("/documents.js").status_code == signed_out.get("/help.js").status_code


# ------------------------------------------------------------------ I2


def test_I2_bytes_only_with_a_session_and_only_for_its_own_material_with_an_original() -> None:
    app = DocApp()
    long_id = "A-_z09" + "b" * 58  # 64 characters of the allowed alphabet
    app.put_file(SUB, "p-1", JPEG, "image/jpeg")
    app.put_file(SUB, long_id, PDF, "application/pdf", kind="file")
    app.put_file(SUB_2, "x-1", PDF, "application/pdf", kind="file")
    app.put_file(SUB_2, "p-1", b"the-other-accounts-p-1", "image/png")
    app.put_note(SUB, "n-1")
    app.put_file(SUB, "bare", JPEG, "image/jpeg", with_uri=False)

    assert app.client.get("/api/files/p-1").content == JPEG
    assert app.client.get(f"/api/files/{long_id}").content == PDF
    others = ("x-1", "nope", "n-1", "bare", long_id + "c", "a.b", "a%20b", "ü", "a" * 65)
    first = app.client.get("/api/files/x-1")
    for material_id in others:
        resp = app.client.get(f"/api/files/{material_id}")
        assert resp.status_code == 404, material_id
        assert resp.json() == NOT_FOUND_BODY, material_id
        assert resp.content == first.content, material_id
    assert {account for account, _ in app.files.gets} == {SUB}

    # the other account sees its own p-1, never mama's, and none of mama's ids
    app.files.gets.clear()
    assert app.client_b.get("/api/files/p-1").content == b"the-other-accounts-p-1"
    for material_id in (long_id, "n-1", "bare"):
        resp = app.client_b.get(f"/api/files/{material_id}")
        assert (resp.status_code, resp.content) == (404, first.content), material_id
    assert {account for account, _ in app.files.gets} == {SUB_2}

    # without a session: never bytes
    app.files.gets.clear()
    for material_id in ("p-1", long_id, "x-1", "nope", "n-1"):
        assert app.signed_out.get(f"/api/files/{material_id}").status_code == 401, material_id
    for material_id in ("a.b", "a" * 65):
        resp = app.signed_out.get(f"/api/files/{material_id}")
        assert resp.status_code in (401, 404), material_id
        assert resp.content not in (JPEG, PDF)
    assert app.files.gets == []


# ------------------------------------------------------------------ the page's wiring (app.js)


def test_app_js_builds_documents_with_build_document_of_documents_js() -> None:
    source = (WEB / "app.js").read_text(encoding="utf-8")
    imports = re.findall(r"import\s*\{([^}]*)\}\s*from\s*[\"'](?:/|\./)documents\.js[\"']", source)
    names = {name.strip().split(" as ")[0].strip() for group in imports for name in group.split(",")}
    assert "buildDocument" in names, f"app.js imports {sorted(names)} from documents.js"
    assert re.search(r"buildDocument\s*\(", source), "app.js never calls buildDocument"


def test_app_js_posts_a_press_to_api_document_answer() -> None:
    source = (WEB / "app.js").read_text(encoding="utf-8")
    assert "/api/document/answer" in source
    assert re.search(r"\bquestion_id\b", source) and re.search(r"\bmaterial_id\b", source)
