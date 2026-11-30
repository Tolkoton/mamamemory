#!/usr/bin/env python3
"""The critic's rounds on one draft: all objections in one round, then only what is open and what changed (board 212).

    python3 .claude/hooks/critic_rounds.py open   <kind> <draft> [--key K]          # before a critic: round N, the brief
    python3 .claude/hooks/critic_rounds.py record <kind> <draft> [--key K] --answer <file|->   # after it: the route
    python3 .claude/hooks/critic_rounds.py show   <kind> <draft> [--key K]          # the ledger, JSON

WHY. The owner, 2026-11-29, engine session engine-27, asked for the slow places found in the analysis to become
engine tasks; this is item 1, «Новий протокол критика». Measured over the November transcripts: 710 critic rounds,
78 % REVISE; journey-critic a median of 14.5 rounds a draft, at most 63 (upwork J-1: 43 REVISE in a row). Three rules
made the circle: one BLOCKING objection a round (critic-core), every round a fresh critic reading everything anew with
no list of what was said, and a cap that counts rounds only in /plan-slice and /feature-architect. This script holds
the protocol so that an agent does not have to: it counts the rounds, keeps the objections and their state, hands the
next fresh critic the list and the diff — never the author's reasoning, for there is no input for it — and decides
what an answer leaves blocking.

KINDS and their caps (rounds on one draft before the loop ends with the open items): journey 3, master 3, feature 2
(the owner's rule in feature-architect.md), slice 4 (per phase of /plan-slice, `--key <slug>:phase<n>`), slice-cold 3
(the cold-reader, stage.py's MAX_REVISE), mvp 2 (mvp-critic.md, «Round cap, hard»). The key defaults to the draft path.

OPEN prints `round N of CAP` and the path of the brief, `.claude/state/critic/<id>/brief-L<loop>-<N>.md`: round 1 says so and
nothing else; a later round lists every objection of the earlier rounds with its state — OPEN or CLOSED — in the
critics' own words (quote, evidence, fix), and the unified diff of the draft since the last round. The critic gets the
draft and the brief, nothing more. Called again before an answer is recorded, it gives the same round. After the loop
ended: a draft that passed opens a new loop only when its text changed since; one that stopped or hit the cap only with
`--owner-word «…»`, the owner's answer verbatim (recorded).

THE ANSWER (critic-core.md §4). A table row of an objection: `| id | move/lens | BLOCKING or NOTE | weight | exact
draft quote | evidence | the fix |`, weight one of ONE_WAY, DATA, SECURITY, MONEY or `—`. A row of a prior objection:
`| R<round>.<n> | CLOSED or OPEN | evidence |` — every objection OPEN before this round needs one. RECORD decides:
- a BLOCKING row stays blocking only with evidence: `path:line «text»` whose text is on that line of that file (±2
  lines; `…` splits fragments), `cmd: <command> → <output>`, or `test: <a test name> fails`; anything else becomes a NOTE;
- from round 2, a new BLOCKING stays blocking only when its quote or its evidence text is in the lines the diff added,
  or its weight is high (ONE_WAY, DATA, SECURITY, MONEY); otherwise a NOTE;
- a prior objection OPEN again with no new evidence (`same`, empty, or the evidence it had) — or a new BLOCKING with
  the quote and evidence of an earlier one — ends the loop: `stop`;
- then: no blocking left → `pass`; this was the last round the cap allows → `cap`; else `revise` with ALL of them.
  Board 419: in a slice's loop (`slice`, `slice-cold`) the cap is passed while every blocking objection is new and of no
  high weight, up to twice the cap — `revise`, and the planner logs an AUTONOMOUS entry; then `cap`.
The verdict marker other than PASS/REVISE (ESCALATE, WRONG_SCOPE, PREMISE_PROBE_REQUIRED, OWNER, POC_REQUIRED, RATIFY) → `other <marker>`:
the command's own rule for it. Every route is printed as its word on the first line, then the objections it concerns.

Exit: 0 a route or a brief; 2 usage or an answer that cannot be read (a prior OPEN objection without its state — ask
the critic again, the round stays open); 3 refused (the loop is over).
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

CAPS = {"journey": 3, "master": 3, "feature": 2, "slice": 4, "slice-cold": 3, "mvp": 2}
HIGH_WEIGHT = ("ONE_WAY", "DATA", "SECURITY", "MONEY")
EXTENDED, CEILING = ("slice", "slice-cold"), 2   # board 419: past_cap
OTHER_MARKERS = ("ESCALATE", "WRONG_SCOPE", "PREMISE_PROBE_REQUIRED", "OWNER", "POC_REQUIRED", "RATIFY")
EXIT_OK, EXIT_USAGE, EXIT_REFUSED = 0, 2, 3
FINISHED = ("pass", "stop", "cap")
QUOTE = re.compile(r"[«\"“](?P<text>[^»\"”]+)[»\"”]")
PLACE = re.compile(r"(?:(?P<path>[\w./~-]+\.\w+)|(?<![\w/]))[:](?P<line>\d+)")
EVIDENCE_START = re.compile(r"(?i)(cmd:|test:|[\w./~-]+\.\w+:\d+)")
SAME = {"", "same", "—", "-", "те саме", "same evidence"}
State = dict[str, Any]


def project_root() -> Path:
    given = os.environ.get("CLAUDE_PROJECT_DIR", "").strip()
    if given and Path(given).is_dir():
        return Path(given).resolve()
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=False)
    return Path(top.stdout.strip()).resolve() if top.returncode == 0 and top.stdout.strip() else Path.cwd()


def norm(text: str) -> str:
    flat = " ".join(text.replace("`", "").replace("*", "").split())
    return re.sub(r"\s*\|\s*", "|", flat).strip(" «»\"“”'").lower()   # a table row's `|` spaced or not


def fragments(text: str) -> list[str]:
    return [f for f in (norm(part) for part in re.split(r"…|\.\.\.", text)) if f]


def contains(haystack: str, text: str) -> bool:
    hay = norm(haystack)
    found = fragments(text)
    return bool(found) and all(f in hay for f in found)


# ------------------------------------------------------------------ the ledger


def folder(root: Path, kind: str, key: str) -> Path:
    digest = hashlib.sha256(f"{kind}\0{key}".encode()).hexdigest()[:16]
    return root / ".claude/state/critic" / digest


def load(where: Path, kind: str, key: str, draft: str) -> State:
    file = where / "state.json"
    if file.is_file():
        found: State = json.loads(file.read_text(encoding="utf-8"))
        return found
    return {"kind": kind, "key": key, "draft": draft, "loop": 1, "round": 0, "recorded": True, "route": None,
            "last": None, "objections": [], "history": []}


def save(where: Path, state: State) -> None:
    where.mkdir(parents=True, exist_ok=True)
    tmp = where / "state.json.tmp"
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(where / "state.json")


def draft_text(root: Path, draft: str) -> str:
    path = Path(draft) if Path(draft).is_absolute() else root / draft
    return path.read_text(encoding="utf-8", errors="replace")


def open_items(state: State) -> list[dict[str, Any]]:
    return [o for o in state["objections"] if o["state"] == "OPEN"]


# ------------------------------------------------------------------ open


def brief(state: State, diff: str) -> str:
    out = [f"# Critic brief — {state['kind']}, round {state['round']} of {CAPS[state['kind']]}", "",
           f"Draft: `{state['draft']}`.", ""]
    if state["round"] == 1 and state["loop"] == 1:
        out += ["Round 1: no earlier round. Give EVERY blocking objection in this one answer (critic-core.md §1).", ""]
        return "\n".join(out)
    out += ["A later round (critic-core.md §1, «Later rounds»): for every OPEN objection below, a row",
            "`| R<round>.<n> | CLOSED or OPEN | evidence |` — OPEN only with new evidence, or `same`. A NEW blocking",
            "objection only in the text the diff changed, or of high weight (ONE_WAY, DATA, SECURITY, MONEY), always",
            "with evidence. These are the critics' own words; the author's reasoning is not here, by design.", "",
            "## Objections so far", "",
            "| id | state | quote | evidence | fix |", "|---|---|---|---|---|"]
    for o in state["objections"]:
        out.append(f"| {o['id']} | {o['state']} | {o['quote']} | {o['evidence']} | {o['fix']} |")
    out += ["", "## The draft's change since the last round", "", "```diff", diff.rstrip() or "(no change)", "```", ""]
    return "\n".join(out)


def round_name(state: State, what: str) -> str:
    return f"{what}-L{state['loop']}-{state['round']}"


def announce(where: Path, state: State) -> None:
    print(f"round {state['round']} of {CAPS[state['kind']]}")
    print(f"brief: {where / (round_name(state, 'brief') + '.md')}")


def cmd_open(root: Path, kind: str, draft: str, key: str, owner_word: str | None) -> int:
    where = folder(root, kind, key)
    state = load(where, kind, key, draft)
    try:
        text = draft_text(root, draft)
    except OSError as error:
        print(f"critic_rounds: cannot read the draft: {error}", file=sys.stderr)
        return EXIT_USAGE
    if not state["recorded"]:   # asked again before an answer: the same round
        announce(where, state)
        return EXIT_OK
    before = (where / state["last"]).read_text(encoding="utf-8") if state.get("last") else ""
    if state["route"] in FINISHED:
        if state["route"] == "pass" and text == before:
            print("critic_rounds: the draft passed and has not changed since — nothing to review", file=sys.stderr)
            return EXIT_REFUSED
        if state["route"] != "pass" and not owner_word:
            print(f"critic_rounds: the loop ended ({state['route']}); its open items wait for the owner. A new loop "
                  "only with --owner-word «the owner's answer, verbatim»", file=sys.stderr)
            return EXIT_REFUSED
        state["history"].append({"loop": state["loop"], "rounds": state["round"], "route": state["route"],
                                 "owner_word": owner_word, "at": time.time()})
        state.update(loop=state["loop"] + 1, round=0, route=None)
    state["round"] += 1
    state["recorded"] = False
    diff = "".join(difflib.unified_diff(before.splitlines(True), text.splitlines(True), "before", "now")) if before else ""
    where.mkdir(parents=True, exist_ok=True)
    state["last"] = round_name(state, "snapshot") + ".txt"
    (where / state["last"]).write_text(text, encoding="utf-8")
    (where / (round_name(state, "diff") + ".txt")).write_text(diff, encoding="utf-8")
    (where / (round_name(state, "brief") + ".md")).write_text(brief(state, diff), encoding="utf-8")
    save(where, state)
    announce(where, state)
    return EXIT_OK


# ------------------------------------------------------------------ record


def cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def clean(cell: str) -> str:
    return cell.replace("*", "").replace("`", "").strip()


def parse(answer: str) -> tuple[list[dict[str, str]], dict[str, str], str | None]:
    """(new objections, {prior id: 'CLOSED'|'OPEN' + evidence}, the verdict marker)."""
    new, prior = [], {}
    for line in answer.splitlines():
        if not line.lstrip().startswith("|"):
            continue
        row = cells(line.replace("\\|", "\0"))
        row = [c.replace("\0", "|") for c in row]
        if len(row) >= 7 and clean(row[2]).upper() in ("BLOCKING", "NOTE", "NON_BLOCKING_NOTE"):
            # a quote or an evidence may itself hold `|` (a quoted table row): the evidence starts at the first cell
            # after the quote that has an evidence's form; the fix is the last cell
            starts = [i for i in range(5, len(row) - 1) if EVIDENCE_START.match(clean(row[i]))]
            at = starts[0] if starts else 5
            new.append({"local": clean(row[0]), "lens": row[1], "class": clean(row[2]).upper(),
                        "weight": clean(row[3]).upper(), "quote": " | ".join(row[4:at]),
                        "evidence": " | ".join(row[at:-1]), "fix": row[-1]})
        elif len(row) >= 3 and re.fullmatch(r"R\d+\.\d+", clean(row[0])) and clean(row[1]).upper() in ("CLOSED", "OPEN"):
            prior[clean(row[0])] = clean(row[1]).upper() + "\0" + row[2]
    marker = None
    for m in re.finditer(r"\b(?:[A-Z]+_)?CRITIC_(" + "|".join(("PASS", "REVISE", *OTHER_MARKERS)) + r")\b", answer):
        marker = m.group(1)
    return new, prior, marker


def evidence_ok(root: Path, draft: str, evidence: str) -> bool:
    text = evidence.strip()
    low = clean(text).lower()
    if low.startswith("cmd:") and re.search(r"(→|->)\s*\S", text):
        return True
    if re.match(r"test:\s*[\w./:\[\]-]*test[\w./:\[\]-]*\s+fail", low):   # a named test, then «fails»
        return True
    # every quote goes with the nearest place before it; a bare `:N` is a line of the path named before it
    places: list[tuple[int, Path, int]] = []
    last: Path | None = None
    for m in PLACE.finditer(text):
        if m.group("path"):
            last = Path(m.group("path")).expanduser()
            last = last if last.is_absolute() else root / last
        if last is not None:
            places.append((m.start(), last, int(m.group("line"))))
    for quote in QUOTE.finditer(text):
        before = [p for p in places if p[0] < quote.start()]
        if not before or not before[-1][1].is_file():
            continue
        _, path, at = before[-1]
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        if contains("\n".join(lines[max(0, at - 3):at + 2]), quote.group("text")):
            return True
    return False


def added_lines(diff: str) -> str:
    return "\n".join(line[1:] for line in diff.splitlines() if line.startswith("+") and not line.startswith("+++"))


def is_new_evidence(old: str, given: str) -> bool:
    return norm(given) not in SAME and norm(given) != norm(old)


def past_cap(kind: str, n: int, blocking: list[dict[str, Any]]) -> bool:
    """Board 419: a slice's loop at its cap goes on while every blocking objection is new (a repeat is `stop` already) and of
    no high weight — up to CEILING times the cap. thinkhow 314 and 315 and mamamemory 1701, 1707 and 1711 stopped at the cap
    with a card, every round having found a new, real technical defect; the owner answered «продовжити» / «ще одна свіжа
    перевірка» each time. Not for the feature, journey, master or mvp loop: their caps are the owner's rule or a product level."""
    return (kind in EXTENDED and n < CAPS[kind] * CEILING
            and all(o.get("weight") not in HIGH_WEIGHT for o in blocking))


def cmd_record(root: Path, kind: str, draft: str, key: str, answer: str) -> int:
    where = folder(root, kind, key)
    state = load(where, kind, key, draft)
    if state["recorded"]:
        print("critic_rounds: no open round — `open` first", file=sys.stderr)
        return EXIT_USAGE
    new, prior, marker = parse(answer)
    missing = [o["id"] for o in open_items(state) if o["id"] not in prior]
    if missing:
        print(f"critic_rounds: the answer gives no state for {', '.join(missing)} — ask a fresh critic again with the "
              "same brief; the round stays open", file=sys.stderr)
        return EXIT_USAGE
    n = state["round"]
    diff = (where / (round_name(state, "diff") + ".txt")).read_text(encoding="utf-8")
    changed = added_lines(diff) if n > 1 or state["loop"] > 1 else None   # round 1 of the first loop: all is new
    repeats, blocking, notes = [], [], []
    for o in state["objections"]:
        if o["id"] not in prior:
            continue
        verdict, _, evidence = prior[o["id"]].partition("\0")
        if verdict == "CLOSED":
            o["state"] = "CLOSED"
        elif is_new_evidence(o["evidence"], evidence) and evidence_ok(root, draft, evidence):
            o["evidence"] = evidence
            blocking.append(o)
        else:
            repeats.append(o)
    seen = {(norm(o["quote"]), norm(o["evidence"])) for o in state["objections"]}
    for i, row in enumerate(new, 1):
        item = {"id": f"R{n}.{i}" if state["loop"] == 1 else f"L{state['loop']}R{n}.{i}", "round": n,
                "quote": row["quote"], "evidence": row["evidence"], "fix": row["fix"], "weight": row["weight"],
                "state": "NOTE", "why_note": ""}
        if row["class"] != "BLOCKING":
            item["why_note"] = "the critic's note"
        elif (norm(row["quote"]), norm(row["evidence"])) in seen:
            item["state"], item["why_note"] = "OPEN", "a repeat of an earlier objection with no new evidence"
            repeats.append(item)
        elif not evidence_ok(root, draft, row["evidence"]):
            item["why_note"] = "blocking without evidence (a quoted line, a command and its output, a failing test)"
        elif changed is not None and row["weight"] not in HIGH_WEIGHT and not (
                contains(changed, row["quote"]) or any(contains(changed, q.group("text")) for q in QUOTE.finditer(row["evidence"]))):
            item["why_note"] = "new in a later round, outside the changed text and not of high weight"
        else:
            item["state"] = "OPEN"
            blocking.append(item)
        if item["state"] == "NOTE":
            notes.append(item)
        state["objections"].append(item)
    if repeats:
        route = "stop"
    elif marker in OTHER_MARKERS:
        route = f"other {marker}"
    elif not blocking:
        route = "pass"
    elif n >= CAPS[kind] and not past_cap(kind, n, blocking):
        route = "cap"
    else:
        route = "revise"
    # `other`: the command's own rule answers the marker; the round is spent and the loop goes on
    state.update(recorded=True, route=None if route.startswith("other") else route)
    save(where, state)
    print(route)
    shown = repeats if route == "stop" else blocking if route in ("revise", "cap") else []
    for o in shown:
        print(f"- {o['id']}: {o['quote']} — evidence: {o['evidence']} — fix: {o['fix']}")
    if route in ("stop", "cap"):
        print(f"the loop is over after {n} round(s); the open items: "
              + ", ".join(o["id"] for o in open_items(state)) + " — they go on as the command says (board 213)")
    for o in notes:
        print(f"note {o['id']} ({o['why_note']}): {o['quote']}")
    return EXIT_OK


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=("open", "record", "show"))
    parser.add_argument("kind", choices=sorted(CAPS))
    parser.add_argument("draft")
    parser.add_argument("--key")
    parser.add_argument("--answer", help="the critic's answer: a file, or - for stdin")
    parser.add_argument("--owner-word", help="a new loop after stop or cap: the owner's answer, verbatim")
    args = parser.parse_args(argv)
    root = project_root()
    key = args.key or args.draft
    if args.action == "open":
        return cmd_open(root, args.kind, args.draft, key, args.owner_word)
    if args.action == "show":
        print(json.dumps(load(folder(root, args.kind, key), args.kind, key, args.draft), ensure_ascii=False, indent=1))
        return EXIT_OK
    if not args.answer:
        parser.error("record needs --answer")
    text = sys.stdin.read() if args.answer == "-" else Path(args.answer).read_text(encoding="utf-8")
    return cmd_record(root, args.kind, args.draft, key, text)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
