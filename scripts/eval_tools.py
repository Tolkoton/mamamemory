"""Eval of slice eval-switch (F6 S8), real models: the loop's models and the router on mama's phrases.

For every model of `EVAL_MODELS` (`id[:level]`, comma-separated — the operator names them) and every corpus
row without `reply_to`, the loop runs as on the server: a client with the server's 15 s limit per call (as
`main._genai_client` builds it — importing `main` would build the whole app and need its secrets), the system
prompt of `_with_memory`, every tool recording its call instead of reading Google or Firestore. The router
(the server's model from `load_config`) answers every row, under its plan or case question. RUNS rounds.
Prints `evaluation.report` and every row that went wrong.

    EVAL_MODELS="<id>:low,<id>:low,<id>" RUNS=3 GCP_PROJECT=pocket-lawyer-431614 VERTEX_LOCATION=eu \
        uv run python scripts/eval_tools.py
"""

import dataclasses
import os
import sys
import time
from datetime import UTC, datetime, timedelta
from typing import Any

from google import genai
from google.genai import types
from google.oauth2.credentials import Credentials

from mamamemory import assistant, evaluation, tools
from mamamemory.access import Session
from mamamemory.config import EU_TTS_ENDPOINT, FIRESTORE_DATABASE, Config, ModelChoice, load_config
from mamamemory.evaluation import Case, Run
from mamamemory.integrations.ai import AI
from mamamemory.integrations.store import InMemoryStore
from mamamemory.replies import Question, Reply
from mamamemory.tools import Tool, ToolContext, ToolResult

RUNS = int(os.environ.get("RUNS", "3"))


class Calendar:
    def timezone(self) -> str:
        return "Europe/Berlin"


def _no_google() -> Credentials:
    raise RuntimeError("the eval signs in to no Google account")


def _config() -> Config:
    """`load_config` over the server's regions and timeouts, secrets stubbed: the models as on the server."""
    return load_config(
        {
            "GCP_PROJECT": os.environ["GCP_PROJECT"],
            "VERTEX_LOCATION": os.environ.get("VERTEX_LOCATION", "eu"),
            "FIRESTORE_DATABASE": FIRESTORE_DATABASE, "TTS_ENDPOINT": EU_TTS_ENDPOINT,
            "REGION": "europe-west3",
            "OAUTH_CLIENT_ID": "-", "OAUTH_CLIENT_SECRET": "-", "SESSION_KEY": "-", "SESSION_MAX_AGE_S": "1",
            "LOGIN_MAX_AGE_S": "1", "BASE_URL": "-", "REQUEST_TIMEOUT_S": "60", "CALL_TIMEOUT_S": "15",
        }
    )  # fmt: skip


def _client(config: Config) -> Any:
    """Як `main._genai_client`: межа `call_timeout_s` на виклик (мс)."""
    return genai.Client(
        vertexai=True,
        project=config.gcp_project,
        location=config.vertex_location,
        http_options=types.HttpOptions(timeout=config.call_timeout_s * 1000),
    )


def _choices(spec: str) -> list[ModelChoice]:
    """`id[:level]` через кому → вибори моделі циклу."""
    choices = []
    for item in filter(None, (part.strip() for part in spec.split(","))):
        model, _, level = item.partition(":")
        choices.append(ModelChoice(model, level or None))
    if not choices:
        raise SystemExit("EVAL_MODELS is empty: name the loop's models, id[:level] separated by commas")
    return choices


def _recording(tool: Tool) -> Tool:
    """The same declaration; `run` answers with the tool's name."""

    def run(context: ToolContext, args: dict[str, Any]) -> ToolResult:
        return ToolResult(Reply(tool.name), tool.name)

    return dataclasses.replace(tool, run=run)


def _label(choice: ModelChoice) -> str:
    return f"{choice.model}:{choice.thinking_level}" if choice.thinking_level else choice.model


def _loop(ai: AI, config: Config, case: Case, label: str) -> Run:
    session = Session(account_id="eval", google_credentials=_no_google)
    calendar: Any = Calendar()
    now = datetime.now(UTC)
    store = InMemoryStore()
    deadline = now + timedelta(seconds=config.request_timeout_s - 2 * config.call_timeout_s)
    context = ToolContext(session, case.phrase, now, deadline, store, calendar, ai, config)
    system = assistant._with_memory(session, store, calendar, now)
    started = time.monotonic()
    try:
        found = ai.run_tools("tools", system, case.phrase, [_recording(t) for t in tools.TOOLS], context)
    except Exception:
        found = None
    seconds = time.monotonic() - started
    got = found.text if found is not None else None
    return Run(case, "loop", label, got, seconds, evaluation.timed_out(got, seconds, config.call_timeout_s))


def _reply_to(case: Case) -> Question | None:
    if case.reply_to == "plan":
        return Question("plan", "eval-plan", "eval-fingerprint")
    if case.reply_to == "case":
        return Question("case", "eval-case", None)
    return None


def _route(ai: AI, config: Config, case: Case, label: str) -> Run:
    reply_to = _reply_to(case)
    prompt = assistant._route_prompt(case.phrase, reply_to, list(case.titles) or None, case.asked or None)
    started = time.monotonic()
    try:
        got = ai.generate_json("route", prompt, assistant.route_schema(reply_to)).get("intent")
    except Exception:
        got = None
    seconds = time.monotonic() - started
    intent = got if isinstance(got, str) else None
    return Run(
        case, "route", label, intent, seconds, evaluation.timed_out(intent, seconds, config.call_timeout_s)
    )


def main() -> int:
    base = _config()
    client = _client(base)
    choices = _choices(os.environ.get("EVAL_MODELS", ""))
    router = AI(lambda: client, base)
    runs: list[Run] = []
    for round_ in range(1, RUNS + 1):
        for choice in choices:
            config = dataclasses.replace(base, models={**base.models, "tools": choice})
            ai = AI(lambda: client, config)
            runs += [
                _loop(ai, config, case, _label(choice)) for case in evaluation.CORPUS if case.reply_to is None
            ]
        runs += [_route(router, base, case, _label(base.models["route"])) for case in evaluation.CORPUS]
        print(f"round {round_} of {RUNS} done", flush=True)
    print(evaluation.report(evaluation.scores(runs)))
    for run in runs:
        expected = run.case.tool if run.kind == "loop" else run.case.intent
        if run.got != expected or run.timed_out or (run.kind == "route" and expected is None):
            print(
                f"  {run.kind} {run.model} «{run.case.phrase}» -> {run.got} "
                f"(expected {expected}) {run.seconds:.1f}s"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
