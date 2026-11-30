#!/usr/bin/env python3
"""Where a slice's critic loop goes when it ends without a PASS: decided by the agent and logged, or the owner's (board 213).

    python3 .claude/hooks/cap_exit.py signs <contract or draft>      # the deny-list signs the script reads in it
    python3 .claude/hooks/cap_exit.py entries [--since ISO] [<escalations.md> …]   # the AUTONOMOUS entries, JSON

Called by stage.py (`route --slug`, `exit`, `decide`, `seal`) and idle_report.py («Вирішено без власника»).

WHY. Since 2026-11-01 fifteen stops at a critic's cap cost 330 hours of waiting, a median of one night; fourteen of the
owner's fifteen answers were «продовжуй, як радиш» and none changed the design (task 213). The owner, 2026-11-28, of
mamamemory: «Він мав би багато з тих рішень приймати сам, а не чекати мене і питати, чи можна пукнути.» So at a cap,
or at a repeat with no new evidence (board 212's `stop`), the route is by the door, not by a counter:
- technical and two-way (a CRITIC_REVISE, a two-way CRITIC_ESCALATE), stage `internal`, no deny-list sign, no open
  objection of high weight → `decide`: the author acts on their own recommendation, appends an AUTONOMOUS entry (the
  objection, the decision, the cost to reverse, how to roll back) and goes on. With no entry there is no seal;
- anything else → `owner`: a product decision, a threshold, a one-way door (Article 5), stage `production` (board 207),
  a contract the script cannot read, an objection of weight ONE_WAY, DATA, SECURITY or MONEY, or a deny-list sign.

THE DENY LIST — read from the contract, not from the critic's words. Facts the script finds in the text, outside the
sections that list what the slice does NOT do («Out of scope», «Deferred», a `Does NOT do:` line, the critic's notes):
- a path: migrations or alembic, `.github/workflows/`, `.env`, secrets or credentials, an auth or permissions module,
  payments or billing, a deploy file (Dockerfile, docker-compose, `deploy/`), a public API schema (openapi, swagger, .proto),
  the engine's own guards (settings.json, protected-path-list.sh, block-dangerous.sh, protect-paths.sh);
- a command in backticks that is ask-gated (park-ask-gated.py's list, the one mirror of settings.json) or hard-denied
  (a push, a reset --hard, git clean -fdx, rm -rf, sudo, curl|sh, docker run / compose up, a migration, publishing);
- a word of the fields: money (payment, billing, invoice, refund, оплата, платіж), data loss (DROP TABLE, TRUNCATE,
  purge, wipe, «видалення даних», backup), security (secret, credential, password, permission, IAM role, firewall,
  SSH), a public contract («public API», «публічний API/контракт», breaking change).
A sign sends the decision to the owner whatever the critic called the objection. The words are a dictionary, not
an understanding of the text: a money or data-loss step worded outside it passes (the documented limit, board 213 —
the critic's weight is then what stands in the way); widen the dictionary when a miss is found, with its test. The list errs toward the owner:
a false sign costs a night, a missed one an irreversible step taken alone.

THE ENTRY. `## <UTC> — AUTONOMOUS — exit-<slug>-<where>` (where `cold` or `phase<n>`), then `- Objection:`,
`- Decision:`, `- Door: two-way`, `- Cost to reverse:`, `- How to roll back:`, `- Why not escalated:` (the script's
reading), `- Status: CLOSED`. Written only by `stage.py decide`, which refuses where the route is `owner`.

Exit: 0; 2 usage.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

HIGH_WEIGHT = ("ONE_WAY", "DATA", "SECURITY", "MONEY")
ESCALATIONS = Path(".engine") / "overseer" / "escalations.md"
# A heading that opens a part of the contract the slice does not do; its text is not read for signs.
SKIPPED_SECTION = re.compile(r"(?i)^#+\s*(out of scope|deferred|critic notes|non[_ -]blocking|appendix|поза межами|відкладен)")
SKIPPED_LINE = re.compile(r"(?i)^\s*[-*]\s*does not do\s*:")
BACKTICK = re.compile(r"`([^`\n]+)`")
PATH_SIGNS = {
    "data": r"(^|/)(migrations?|alembic)(/|$)",
    "gated": r"(^|/)\.github/workflows(/|$)|(^|/)dockerfile$|(^|/)docker-compose[\w.-]*$|(^|/)deploy(/|$)",
    "security": (r"(^|/)\.env(\.\w+)?$|(^|/)secrets?(/|$)|credentials|(^|/)\.ssh(/|$)|(^|/)(auth|permissions?)(/|\.py$|$)"
                 r"|(^|/)settings\.json$|protected-path-list\.sh$|block-dangerous\.sh$|protect-paths\.sh$"),
    "money": r"(^|/)(payments?|billing|invoices?|checkout|stripe)(/|\.\w+$|$)",
    "public": r"(^|/)(openapi|swagger)[\w.-]*$|\.proto$|(^|/)public[-_]api(/|$)",
}
COMMAND_SIGNS = (r"git\s+push|git\s+reset\s+--hard|git\s+clean\s+-\w*f|rm\s+-\w*r\w*f|rm\s+-\w*f\w*r|(^|\s)sudo\s"
                 r"|(curl|wget)\b[^|]*\|\s*(ba)?sh|docker\s+(run|compose\s+up)|manage\.py\s+migrate|alembic\s+(upgrade|downgrade)"
                 r"|(npm|cargo|poetry)\s+publish|twine\s+upload|gh\s+release")
WORD_SIGNS = {
    "money": (r"\b(payments?|billing|invoices?|refunds?)\b|оплат|платіж|платеж|\bcharges?\s+(the\s+|a\s+)?(card|customer|user|account)"
              r"|\b(спис|спиш|поверн|поверт|зня|знім|сплач|сплат|перерах|переказ)\w*\s+(\w+\s+){0,3}(кошт|грош)"),
    "data": (r"\bdrop\s+table\b|\btruncate\b|\bpurge\b|\bwipe\b|видаленн\w*\s+даних|\bbackups?\b|бекап"
             r"|\b(delete|deletes|remove|removes|erase|erases|drop|drops)\s+(all\s+|every\s+)?(the\s+)?(user'?s?\s+|account'?s?\s+)?"
             r"(rows|records|data|accounts|tables?)\b(?!\s+(export|button|field|view|screen|column|link|tab)s?\b)|видал\w*\s+(всі\s+|усі\s+)?(рядк|запис|дан|акаунт)"),
    "security": r"\bsecrets?\b|секрет|\bcredentials?\b|\bpasswords?\b|парол|\bpermissions?\b|\biam\b|roles/|firewall|файрвол|\bssh\b",
    "public": r"public\s+api|публічн\w*\s+(api|контракт)|breaking\s+change",
}
SIGN_NAMES = {"money": "гроші", "data": "видалення чи міграція даних", "security": "безпека й permissions",
              "public": "публічний контракт", "gated": "ask-gated чи hard-denied"}
ENTRY_HEAD = re.compile(r"^## (?P<when>\S+) — AUTONOMOUS — (?P<title>.+)$", re.MULTILINE)


def ask_gated() -> list[re.Pattern[str]]:
    """park-ask-gated.py's ASK_GATED_RE — the mirror of settings.json's ask list; none where the hook is absent."""
    path = Path(__file__).resolve().parent / "park-ask-gated.py"
    spec = importlib.util.spec_from_file_location("park_ask_gated", path)
    if spec is None or spec.loader is None or not path.is_file():
        return []
    module = sys.modules.get("park_ask_gated") or importlib.util.module_from_spec(spec)
    if "park_ask_gated" not in sys.modules:
        sys.modules["park_ask_gated"] = module   # its dataclasses look their module up there
        spec.loader.exec_module(module)
    return list(getattr(module, "ASK_GATED_RE", []))


def readable_text(text: str) -> list[tuple[int, str]]:
    """(line number, line) of the contract outside the sections that say what the slice does not do."""
    kept, skipping, level = [], False, 0
    for number, line in enumerate(text.splitlines(), 1):
        heading = re.match(r"^(#+)\s", line)
        if heading:
            if SKIPPED_SECTION.match(line):
                skipping, level = True, len(heading.group(1))
                continue
            if skipping and len(heading.group(1)) <= level:
                skipping = False
        if not skipping and not SKIPPED_LINE.match(line):
            kept.append((number, line))
    return kept


def signs(text: str) -> list[str]:
    """Every deny-list sign in a contract's text: `<kind> — line N: «<what>»`, one per kind and line."""
    found: list[str] = []
    gated = ask_gated()
    for number, line in readable_text(text):
        seen: set[str] = set()
        for token in BACKTICK.findall(line):
            path = token.strip().split()[0].lower() if token.strip() else ""
            for kind, pattern in PATH_SIGNS.items():
                if kind not in seen and ("/" in path or "." in path) and re.search(pattern, path):
                    seen.add(kind)
                    found.append(f"{SIGN_NAMES[kind]} — line {number}: «{token.strip()}»")
            if "gated" not in seen and (re.search(COMMAND_SIGNS, token) or any(p.search(token) for p in gated)):
                seen.add("gated")
                found.append(f"{SIGN_NAMES['gated']} — line {number}: «{token.strip()}»")
        lowered = line.lower()
        for kind, pattern in WORD_SIGNS.items():
            match = re.search(pattern, lowered)
            if kind not in seen and match:
                seen.add(kind)
                found.append(f"{SIGN_NAMES[kind]} — line {number}: «{match.group(0)}»")
    return found


def route(stage: str, contract: Path | None, weights: list[str]) -> tuple[str, list[str]]:
    """("decide", []) or ("owner", why) for a loop that ended without a PASS (board 213)."""
    why: list[str] = []
    if stage != "internal":
        why.append(f"стадія проєкту {stage} (board 207)")
    high = sorted({w for w in weights if w in HIGH_WEIGHT})
    if high:
        why.append("відкрите заперечення ваги " + ", ".join(high))
    if contract is None or not contract.is_file():
        why.append(f"контракт не прочитано ({contract or 'не названо'})")
    else:
        try:
            why += signs(contract.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError) as error:
            why.append(f"контракт не прочитано ({error})")
    return ("owner", why) if why else ("decide", [])


# ------------------------------------------------------------------ the AUTONOMOUS entries


def entry_title(slug: str, where: str) -> str:
    return f"exit-{slug}-{where}"


def write_entry(root: Path, slug: str, where: str, fields: dict[str, str]) -> Path:
    path = root / ESCALATIONS
    path.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines = [f"## {now} — AUTONOMOUS — {entry_title(slug, where)}",
             f"- Objection: {fields['objection']}", f"- Decision: {fields['decision']}", "- Door: two-way",
             f"- Cost to reverse: {fields['cost']}", f"- How to roll back: {fields['rollback']}",
             ("- Why not escalated: stage.py exit (board 213) — technical, two-way, stage internal, no objection of high "
              "weight, no deny-list sign in the contract"), "- Status: CLOSED"]
    before = path.read_text(encoding="utf-8") if path.is_file() else "# Overseer escalations log\n"
    path.write_text(before.rstrip("\n") + "\n\n" + "\n".join(lines) + "\n", encoding="utf-8")
    return path


def entries(text: str) -> list[dict[str, Any]]:
    """Every AUTONOMOUS entry: {when, title, fields: {Decision: …, Cost to reverse: …, …}}."""
    heads = list(ENTRY_HEAD.finditer(text))
    found = []
    for head in heads:
        end = text.find("\n## ", head.end())
        body = text[head.end(): end if end != -1 else len(text)]
        fields = {m.group(1): m.group(2).strip() for m in re.finditer(r"^- ([^:\n]+):\s*(.*)$", body, re.MULTILINE)}
        found.append({"when": head.group("when"), "title": head.group("title").strip(), "fields": fields, "body": body})
    return found


LOOSE = {"decision": r"^- (?:Decision|Рішення|What|Що)\s*:\s*(.+)$", "cost": r"(?:Cost[ -]to[ -]reverse|Ціна відкату)\s*:\s*([^\n]+)",
         "rollback": r"(?:How to roll back|Як відкотити)\s*:\s*([^\n]+)"}


def summary(entry: dict[str, Any]) -> dict[str, str]:
    """{decision, cost, rollback} of an entry in any of the formats the projects wrote — "—" where it says nothing."""
    body = entry.get("body", "")
    found = {}
    for name, pattern in LOOSE.items():
        match = re.search(pattern, body, re.MULTILINE)
        found[name] = match.group(1).strip() if match else ""
    if not found["decision"]:
        first = re.search(r"^- (?:[^:\n]{1,40}:\s*)?(.+)$", body, re.MULTILINE)
        found["decision"] = first.group(1).strip() if first else ""
    return {k: v or "—" for k, v in found.items()}


def has_entry(root: Path, slug: str, where: str) -> bool:
    path = root / ESCALATIONS
    if not path.is_file():
        return False
    wanted = entry_title(slug, where)
    return any(e["title"] == wanted and e["fields"].get("Decision") and e["fields"].get("Cost to reverse")
               and e["fields"].get("How to roll back") for e in entries(path.read_text(encoding="utf-8")))


def parse_when(value: str) -> float | None:
    try:
        when = datetime.fromisoformat(value)   # a bare date (the projects write `## 2026-11-27 — …`) is UTC
        return (when if when.tzinfo else when.replace(tzinfo=UTC)).timestamp()
    except ValueError:
        return None


def entries_between(path: Path, start: float, end: float) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    found = []
    for e in entries(path.read_text(encoding="utf-8", errors="replace")):
        when = parse_when(e["when"])
        if when is not None and start <= when < end:
            found.append(e)
    return found


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    s = sub.add_parser("signs")
    s.add_argument("contract", type=Path)
    e = sub.add_parser("entries")
    e.add_argument("--since", default="1970-01-01T00:00:00Z")
    e.add_argument("files", nargs="*", type=Path)
    args = parser.parse_args(argv)
    if args.command == "signs":
        if not args.contract.is_file():
            print(f"no such contract: {args.contract}", file=sys.stderr)
            return 2
        print("\n".join(signs(args.contract.read_text(encoding="utf-8"))) or "(no sign)")
        return 0
    start = parse_when(args.since)
    if start is None:
        print(f"cap_exit: not a time: {args.since}", file=sys.stderr)
        return 2
    files = args.files or [ESCALATIONS]
    print(json.dumps([dict(e, file=str(f)) for f in files for e in entries_between(f, start, float("inf"))],
                     ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
