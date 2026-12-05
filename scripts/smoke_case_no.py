"""Smoke of .engine/feedback/011-folder-question-no-exit.md (feedback/011, task 201, J-3 v3 S12–S13)
on a deployed revision (walker, Google emulator).

    WALKER_TOKEN=... SHA7=<sha7> uv run python scripts/smoke_case_no.py \
        https://<tag>---mamamemory-walker-....run.app | tee .engine/artifacts/smoke/case-no-<date>.txt

1. The page's `/message.js` has `caseButtons` and `/api/case/answer` (the «ні» button is served).
2. ＋ with a PDF «Garantieschein Powerbank <token>» → «Створити справу «…»?», `question.kind == "case"`.
3. The press «ні» (`POST /api/case/answer`) → «Гаразд, лишила без справи.», no question.
4. `GET /api/open` (the app opened again) → no reply asks about this file.
5. The second press «ні» → «Це питання вже не актуальне.» (nothing changes twice).
`SMOKE PASSED <SHA7>` and exit 0 only when every check passes.
"""

import os
import sys
import uuid
from typing import Any

import httpx
from smoke_photo_and_file import pdf  # the sibling script: sys.path[0] is scripts/

LEFT = "Гаразд, лишила без справи."
NOT_ACTUAL = "Це питання вже не актуальне."


def main(base: str) -> int:
    client = httpx.Client(base_url=base, follow_redirects=False, timeout=90)
    if client.post("/walker/login", data={"token": os.environ["WALKER_TOKEN"]}).status_code != 302:
        raise SystemExit("walker login failed")
    failures: list[str] = []

    def check(ok: bool, what: str) -> None:
        print(("PASS " if ok else "FAIL ") + what)
        if not ok:
            failures.append(what)

    script = client.get("/message.js").text
    check("caseButtons" in script and "/api/case/answer" in script, "1. /message.js serves the «ні» button")
    token = uuid.uuid4().hex[:6]
    material_id = uuid.uuid4().hex
    body = pdf(f"Garantieschein Powerbank Anker {token}")
    asked: dict[str, Any] = (
        client.post(
            "/api/upload",
            content=body,
            headers={"content-type": "application/pdf", "x-material-id": material_id},
        )
        .raise_for_status()
        .json()
    )
    print(f"[＋ PDF] → {asked.get('text')!r} question={asked.get('question')}")
    question = asked.get("question") or {}
    check(
        str(asked.get("text", "")).startswith("Створити справу «") and question.get("kind") == "case",
        "2. «Створити справу «…»?» after ＋",
    )
    answer = (
        client.post("/api/case/answer", json={"material_id": question.get("id", material_id), "answer": "ні"})
        .raise_for_status()
        .json()
    )
    print(f"[ні] → {answer.get('text')!r} question={answer.get('question')}")
    check(
        answer.get("text") == LEFT and not answer.get("question"),
        "3. «ні» leaves it without a case, no question",
    )
    opened = client.get("/api/open").raise_for_status().json()
    waiting = [
        r for r in opened.get("replies", []) if (r.get("question") or {}).get("id") == question.get("id")
    ]
    check(not waiting, "4. reopening the app asks nothing about this file")
    again = client.post(
        "/api/case/answer", json={"material_id": question.get("id", material_id), "answer": "ні"}
    ).json()
    check(again.get("text") == NOT_ACTUAL, "5. a second «ні» is not actual")
    sha = os.environ.get("SHA7", "?")
    print(f"SMOKE PASSED {sha}" if not failures else f"SMOKE FAILED {sha}: {len(failures)}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
