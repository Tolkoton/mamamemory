"""Smoke of slice confirm-edit (F6 S4), real model Flash: the edit tool, the name and the time.

«перенеси лікаря на четвер о десятій» → calendar_edit(лікар…, Thursday 10:00);
«перенеси лікаря» → calendar_edit(лікар…, no time);
«перенеси задачу купити ліки на п'ятницю» → tasks_edit(…лік…, Friday);
«видали задачу aSXSA» → tasks_delete; «які в мене задачі?» → tasks_list;
parse_when for an event on «ні, на п'ятницю о десятій» → Friday 10:00. All 6 must pass.
Tools are recording stand-ins: no Google.

    GCP_PROJECT=pocket-lawyer-431614 VERTEX_LOCATION=eu uv run python scripts/smoke_confirm_edit.py
"""

import dataclasses
import os
import sys
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from google import genai
from google.oauth2.credentials import Credentials

from mamamemory import assistant, planning, tools
from mamamemory.access import Session
from mamamemory.config import DEFAULT_MODELS, Config, ModelChoice
from mamamemory.integrations.ai import AI
from mamamemory.integrations.store import InMemoryStore
from mamamemory.replies import Reply
from mamamemory.tools import Tool, ToolContext, ToolResult

CASES: list[tuple[str, str | None, str, str]] = [
    ("перенеси лікаря на четвер о десятій", "calendar_edit", "лікар", "thu10"),
    ("перенеси лікаря", "calendar_edit", "лікар", "none"),
    ("перенеси задачу купити ліки на п'ятницю", "tasks_edit", "лік", "fri"),
    ("видали задачу aSXSA", "tasks_delete", "asxsa", ""),
    ("які в мене задачі?", "tasks_list", "", ""),
]


class Calendar:
    def timezone(self) -> str:
        return "Europe/Berlin"


def _no_google() -> Credentials:
    raise RuntimeError("the smoke signs in to no Google account")


def _recording(tool: Tool) -> Tool:
    def run(context: ToolContext, args: dict[str, Any]) -> ToolResult:
        when = str(args.get("new_start_local") or args.get("new_day") or "")
        said = f"{tool.name}|{str(args.get('title', '')).casefold()}|{when}"
        return ToolResult(Reply(said), said)

    return dataclasses.replace(tool, run=run)


def _nearest(now: datetime, weekday: int) -> date:
    today = now.astimezone(ZoneInfo("Europe/Berlin")).date()
    return today + timedelta(days=(weekday - today.weekday()) % 7)


def _when_ok(kind: str, when: str, now: datetime) -> bool:
    thursday, friday = _nearest(now, 3).isoformat(), _nearest(now, 4).isoformat()
    if kind == "thu10":
        return when.startswith(f"{thursday}T10:00")
    if kind == "fri":
        return when.startswith(friday)
    if kind == "none":
        return when == ""
    return True


def main() -> int:
    client = genai.Client(
        vertexai=True, project=os.environ["GCP_PROJECT"], location=os.environ.get("VERTEX_LOCATION", "eu")
    )
    config = Config(
        gcp_project=os.environ["GCP_PROJECT"], firestore_database="mamamemory", vertex_location="eu",
        tts_endpoint="eu-texttospeech.googleapis.com", region="europe-west3", oauth_client_id="-",
        oauth_client_secret="-", session_key="-", session_max_age_s=1, login_max_age_s=1, base_url="-",
        request_timeout_s=60, call_timeout_s=15,
        models={**DEFAULT_MODELS, "tools": ModelChoice("gemini-3.8-flash", "low")},
    )  # fmt: skip
    ai = AI(lambda: client, config)
    now = datetime.now(UTC)
    session = Session(account_id="smoke", google_credentials=_no_google)
    calendar: Any = Calendar()
    recorded = [_recording(tool) for tool in tools.TOOLS]
    failed = 0
    for text, name, stem, kind in CASES:
        context = ToolContext(
            session,
            text,
            now,
            datetime.now(UTC) + timedelta(seconds=30),
            InMemoryStore(),
            calendar,
            ai,
            config,
        )
        found = ai.run_tools("tools", assistant._tools_system(calendar, now), text, recorded, context)
        got = found.text if found is not None else None
        tool_name, _, rest = (got or "").partition("|")
        title, _, when = rest.partition("|")
        ok = tool_name == name and stem in title and _when_ok(kind, when, now)
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  «{text}» -> {got} (expected {name} {stem!r} {kind})")
    lite = AI(lambda: client, Config(**{**config.__dict__, "models": DEFAULT_MODELS}))
    subject = {"title": "Лікар", "constraints": {"day": None}}
    prompt = planning._when_prompt("ні, на п'ятницю о десятій", subject, now, ZoneInfo("Europe/Berlin"))
    parsed = lite.generate_json("parse_when", prompt, planning.WHEN_SCHEMA)
    start = planning._start_local(parsed.get("start_local")) or ""
    ok = start.startswith(f"{_nearest(now, 4).isoformat()}T10:00")
    failed += not ok
    print(f"{'PASS' if ok else 'FAIL'}  parse_when «ні, на п'ятницю о десятій» -> {parsed}")
    total = len(CASES) + 1
    print("SMOKE PASSED" if failed == 0 else f"SMOKE FAILED: {failed} of {total}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
