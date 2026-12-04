#!/usr/bin/env python3
"""«DONE» for a change a person sees is written by a check on the deployed revision, never by the builder.

    python3 .claude/hooks/done_check.py contract <slug>                  # the contract names what checks it: 0 / 1 a finding
    python3 .claude/hooks/done_check.py record <slug> [--revision REV]   # the external check record of a revision: 0 PASS, 1 FAIL, 4 not run yet
    python3 .claude/hooks/done_check.py open                             # the failed checks: the next work of their line
    python3 .claude/hooks/done_check.py claims [--message-file F] FILE…  # the gate's check of «DONE» words: 0 / 1 a finding

WHY (board 220). In mamamemory `.engine/PROGRESS.md` had dozens of «DONE — DEPLOYED … WALK PENDING» cards,
2700 green tests against a stand-in model and 107 overseer runs, and the owner's first action in the app did not
work: «100 раз ми робили якісь правки, я казав, зроби правки, вони не робились». The overseer and the critics read
what the builder reads — the code, its tests, its records; nobody looked at the deployed product. A judge that sees
only the session's records misses about half of the stalled cycles (Park, Choi, 2026: «out-of-band evaluation with
real-world access is a structural requirement»). So the builder writes `CODE COMPLETE`; `DONE` takes a record.

THE CONTRACT (`.engine/slices/<slug>.md`, section «Visible change» of `.claude/templates/slice-contract.md`):

    Visible change: model | screen | model, screen | none      (Ukrainian: «Видима зміна: модель | екран | ні»)
    Real cases: t001, t007     — the dataset's cases (product_eval.py, board 508) the slice turns green; for «model»
    Feature: <feature>         — whose journeys (journey_e2e.py) close it; for «screen»

THE MODEL LEADS (board 222; docs/tasks/221-right-amount-of-spec.md, part 2). Where the simplest version was chosen
(`Вибір: найпростіша`, board 219), a slice of model behaviour is held by the number, not by a description of states:
its contract also names `Number before: <N> з <M>` (the dataset's number now, `product_eval.py number`) and
`Boundaries:` (the journey's rules it may not break, `J-N#R-k`, and «не нижче N з M»), and it has no `Conversation
delta` section — its rows of the dataset replace it. 16 such contracts of mamamemory averaged 244 lines, the rest 108.

`contract` (run by /plan-slice before sealing and by the slice-planner-critic, which blocks on 1): in a product a
person sees or talks to (a journey, a conversation model or a product-eval dataset exists) the line is required; a
model slice must name real cases that are in the dataset and pass `product_eval.py check` — none, and the slice is
not built (the owner's words become a case, or a one-line question to the owner); a screen slice names a feature
whose acceptance cites a journey. Elsewhere — the engine itself, a library — there is nothing to name: exit 0.

THE RECORD (`record`, `.engine/done/<slug>/<rev12>.json`). Written by this script from what the external checks left,
never from the builder's words, for one revision (default HEAD):
  * model — the last `product_eval.py run` of the revision that ran outside a Claude Code session (`in_session`
    false: the runner, the operator; the builder's own run is not an external check): every real case of the
    contract passed (pass^k), and nothing that passed in the run before got worse;
  * screen — the feature's journeys closed on the revision: a `journey_close` row of `.engine/testing/ledger.md` with
    its sha (`testing.py journey-close`, on the operator's run `journey_e2e.py operator-run`), or the e2e results of
    the revision that `journey_e2e.close` passes; results that it refuses are a FAIL;
  * service — a slice whose contract names a real call («Service check:», board 331): the last `service_check.py run`
    of the revision made outside a Claude Code session, every service answering exit 0. This kind needs no product a
    person sees: code that only talks to another service is done when the service answered, not when the tests
    against an invented one are green.
A check that has not run yet is no record (exit 4, what to ask the operator). A FAIL is a record: its lines are the
input of the next turn — `open` lists it, `slice_queue.py` offers its fix before any new slice, and the halt is
refused while it is open. It is never a card «walk it on the phone»: the owner's walk is for what only a person can
judge, one card per deploy (`owner_walk.py`), and it does not replace this record.

THE CLAIMS (`claims`, and the Stop gate on every turn through `claim_errors`). In a product a person sees or talks
to, a line of `.engine/PROGRESS.md`, of a task's `report.md` or of the turn's last message that says «DONE»,
«готово» or «працює» (not «NOT DONE», not «не працює») and names a slice whose contract declares a visible change
(or that slice's feature) must name the revision (`rev <sha>`), and a PASS record of that slice must exist for that
revision. A claim that names no slice at all is refused while a visible slice has no PASS record yet («Готово, правки
зроблено» seldom names one). Missing — the gate refuses with what is missing. A line that names only a slice whose
contract says `none` (internal code, documents) is left alone.

Exit: 0 fine; 1 a finding or a FAIL; 2 usage; 4 nothing recorded yet. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import goals  # the project root: one reading of it

JsonObj = dict[str, Any]

CONTRACTS_REL = ".engine/slices"
RECORDS_REL = ".engine/done"
LEDGER_REL = ".engine/testing/ledger.md"
FEATURES_REL = ".engine/architecture/feature"
MODEL_REL = ".engine/architecture/conversation-model.json"
JOURNEYS_REL = ".engine/journeys"
PROGRESS_REL = ".engine/PROGRESS.md"
EXIT_OK, EXIT_FOUND, EXIT_USAGE, EXIT_NONE = 0, 1, 2, 4

MODEL, SCREEN, SERVICE = "model", "screen", "service"
KINDS = {"model": MODEL, "модель": MODEL, "screen": SCREEN, "екран": SCREEN}
NONE_WORDS = {"none", "ні", "немає", "no"}
FIELD = r"^[ \t]*[-*]?[ \t]*(?:\*\*)?(?:{names})(?:\*\*)?[ \t]*:[ \t]*(?:\*\*)?[ \t]*(.*)$"
VISIBLE_RE = re.compile(FIELD.format(names="Visible change|Видима зміна"), re.MULTILINE | re.IGNORECASE)
CASES_RE = re.compile(FIELD.format(names="Real cases|Справжні випадки"), re.MULTILINE | re.IGNORECASE)
BEFORE_RE = re.compile(FIELD.format(names="Number before|Число до"), re.MULTILINE | re.IGNORECASE)
BOUNDS_RE = re.compile(FIELD.format(names="Boundaries|Межі"), re.MULTILINE | re.IGNORECASE)
N_OF_M = re.compile(r"\b(\d+)\s*(?:з|of|/)\s*(\d+)\b")
DELTA_RE = re.compile(r"^#{2,4}\s*Conversation delta\b", re.MULTILINE | re.IGNORECASE)
FEATURE_RE = re.compile(FIELD.format(names="Feature|Функція"), re.MULTILINE | re.IGNORECASE)
LEDGER_ROW = re.compile(r"^<!-- row: (.*) -->$", re.MULTILINE)
SHA_RE = re.compile(r"^[0-9a-f]{7,40}$")
REV_IN_LINE = re.compile(r"(?:\brev(?:ision)?|ревізі[яїю])[\s:#]*([0-9a-f]{7,40})\b", re.IGNORECASE)
# «DONE» in capitals (a path `tasks/done/` is not a claim), «готово/готова/готовий», «працює/працюють»; a negation before it is not a claim.
CLAIM_RE = re.compile(r"(?<![\w-])(?:DONE|[Гг]отов(?:о|а|ий|і)|[Пп]рацю(?:є|ють))(?![\w-])")
NEGATED_RE = re.compile(r"(?:\bNOT|\bне|\bНе|\bnot)[\s-]+$")


# ------------------------------------------------------------------ reading


def read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def field(regex: re.Pattern[str], text: str) -> str | None:
    match = regex.search(text)
    return match.group(1).strip().strip("`*").strip() if match else None


def kinds_of(text: str) -> set[str] | None:
    """The visible kinds a contract declares: {model, screen}, set() for none, None when the line is absent."""
    raw = field(VISIBLE_RE, text)
    if raw is None:
        return None
    words = [w for w in re.split(r"[\s,;/+|]+", raw.lower()) if w]
    if not words or words[0] in NONE_WORDS:
        return set()
    return {KINDS[w] for w in words if w in KINDS}


def ids_of(raw: str | None) -> list[str]:
    if not raw or raw.lower().split()[0].strip(".—-") in NONE_WORDS:
        return []
    return [w.strip("`") for w in re.split(r"[\s,;]+", raw) if w.strip("`").strip()]


def contract_path(root: Path, slug: str) -> Path:
    return root / CONTRACTS_REL / f"{slug}.md"


def checked_kinds(text: str) -> set[str]:
    """What checks a slice from outside: its visible kinds, and `service` when it names a real call (board 331)."""
    import service_check

    return (kinds_of(text) or set()) | ({SERVICE} if service_check.checks_of(text) else set())


def visible_slices(root: Path) -> dict[str, tuple[set[str], str]]:
    """slug -> (its externally checked kinds, its feature) for every contract that declares a visible change or a real call."""
    found: dict[str, tuple[set[str], str]] = {}
    folder = root / CONTRACTS_REL
    for path in sorted(folder.glob("*.md")) if folder.is_dir() else []:
        text = read(path)
        kinds = checked_kinds(text)
        if kinds:
            found[path.stem] = (kinds, (field(FEATURE_RE, text) or "").split()[0] if field(FEATURE_RE, text) else "")
    return found


def is_product(root: Path) -> bool:
    """A product a person sees or talks to: a journey, a conversation model or a product-eval dataset."""
    if (root / MODEL_REL).is_file() or any((root / JOURNEYS_REL).glob("J-*.md")):
        return True
    return bool(product_eval().dataset_path(root).is_file())


def product_eval() -> Any:
    import product_eval as module

    return module


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=False).stdout.strip()


def same_revision(a: str, b: str) -> bool:
    return bool(a and b) and (a.startswith(b) or b.startswith(a))


# ------------------------------------------------------------------ contract


def contract_errors(root: Path, slug: str) -> list[str]:
    path = contract_path(root, slug)
    text = read(path)
    kinds = kinds_of(text)
    if kinds is None:
        return [f"{slug}: no «Visible change:» line — model | screen | none (.claude/templates/slice-contract.md)"]
    errors: list[str] = []
    if MODEL in kinds:
        errors += _case_errors(root, slug, ids_of(field(CASES_RE, text)))
        errors += _model_leads_errors(root, slug, text)
    if SCREEN in kinds:
        errors += _feature_errors(root, slug, field(FEATURE_RE, text))
    return errors


def _case_errors(root: Path, slug: str, wanted: list[str]) -> list[str]:
    if not wanted:
        return [(f"{slug}: a slice of model behaviour names no real case («Real cases:») — no real case, no slice: the owner's "
                 "words become a case of the dataset, or ask the owner one line (product_eval.py; board 220)")]
    module = product_eval()
    cases, problem = module.load_dataset(module.dataset_path(root))
    if problem or cases is None:
        return [f"{slug}: the real cases {', '.join(wanted)} cannot be read: {problem or 'no dataset ' + str(module.dataset_path(root))}"]
    ids = {str(c.get("id")) for c in cases}
    _, findings = module.all_errors(root)
    errors = [f"{slug}: case {cid} is not in the dataset — a real case comes from a trace or the owner's words" for cid in wanted if cid not in ids]
    errors += [f"{slug}: case {cid} fails product_eval.py check — {f}" for cid in wanted for f in findings if f.startswith(f"{cid}:")]
    return errors


def _model_leads_errors(root: Path, slug: str, text: str) -> list[str]:
    """A model slice where the model leads: the number before, the boundaries, no conversation delta (board 222)."""
    import simplest

    if simplest.chosen(root) != "найпростіша":
        return []
    errors = []
    if not N_OF_M.search(field(BEFORE_RE, text) or ""):
        errors.append(f"{slug}: no «Number before: <N> з <M>» — the dataset's number now (product_eval.py number); the slice is "
                      "judged by it on the deployed revision")
    bounds = field(BOUNDS_RE, text) or ""
    if not bounds or bounds.lower().split()[0].strip(".—-") in NONE_WORDS:
        errors.append(f"{slug}: no «Boundaries:» — the journey's rules it may not break (`J-N#R-k`) and «не нижче N з M» for the rest")
    if DELTA_RE.search(text):
        errors.append(f"{slug}: a «Conversation delta» section — where the model leads, the slice's rows of the dataset replace it")
    return errors


def _feature_errors(root: Path, slug: str, raw: str | None) -> list[str]:
    feature = (raw or "").split()[0] if raw else ""
    if not feature:
        return [f"{slug}: a slice of the screen names no feature («Feature:») whose journeys close it (journey_e2e.py)"]
    import journey_e2e

    cited = journey_e2e.feature_journeys(root, feature)
    if cited is None:
        return [f"{slug}: no feature artifact {FEATURES_REL}/{feature}.md"]
    if not cited:
        return [f"{slug}: the feature {feature} cites no journey (`J-N#AC-k`) — nothing on the screen would check it"]
    return []


def cmd_contract(root: Path, slug: str) -> int:
    if not contract_path(root, slug).is_file():
        print(f"no contract {CONTRACTS_REL}/{slug}.md")
        return EXIT_USAGE
    import service_check

    service = service_check.contract_errors(root, slug)
    if not is_product(root):
        for message in service:
            print(f"FINDING {message}")
        if not service:
            print("not a product a person sees or talks to (no journey, conversation model or product-eval dataset): nothing to name"
                  + (" but its real call, named" if service_check.checks_of(read(contract_path(root, slug))) else ""))
        return EXIT_FOUND if service else EXIT_OK
    errors = contract_errors(root, slug) + service
    for message in errors:
        print(f"FINDING {message}")
    if not errors:
        kinds = kinds_of(read(contract_path(root, slug))) or set()
        print(f"{slug}: visible change {', '.join(sorted(kinds)) or 'none'} — named what checks it")
    return EXIT_FOUND if errors else EXIT_OK


# ------------------------------------------------------------------ record


def model_check(root: Path, revision: str, wanted: list[str]) -> tuple[str | None, JsonObj]:
    """(None when no external run of the revision, else 'PASS' | 'FAIL'), what was seen."""
    runs = [r for r in product_eval().run_records(root) if same_revision(revision, str(r.get("revision") or ""))]
    outside = [r for r in runs if r.get("in_session") is False]
    if not outside:
        why = (f"{len(runs)} run(s) of rev {revision[:12]} were made inside a Claude Code session — not an external check"
               if runs else f"no `product_eval.py run` of rev {revision[:12]}")
        return None, {"missing": [why + " — the runner or the operator runs it on the deployed revision"]}
    last = outside[-1]
    passed = set(last.get("passed_ids") or [])
    failed = {str(f.get("id")): f for f in last.get("failed") or [] if isinstance(f, dict)}
    broken = [f"{cid} failed ({', '.join(failed[cid].get('broken') or [])})" if cid in failed else f"{cid} not in the run"
              for cid in wanted if cid not in passed]
    broken += [f"{cid} passed in the run before, fails now" for cid in last.get("worse") or []]
    seen = {"run": last.get("file"), "cases": wanted, "number": f"{last.get('passed')}/{last.get('cases')} (pass^{last.get('k')})"}
    return ("FAIL" if broken else "PASS"), seen | ({"broken": broken} if broken else {})


def closed_on(root: Path, feature: str, revision: str) -> bool:
    for raw in LEDGER_ROW.findall(read(root / LEDGER_REL)):
        try:
            row = json.loads(raw)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("type") == "journey_close" and row.get("feature") == feature \
                and same_revision(revision, str(row.get("sha") or "")):
            return True
    return False


def screen_check(root: Path, revision: str, feature: str) -> tuple[str | None, JsonObj]:
    if closed_on(root, feature, revision):
        return "PASS", {"feature": feature, "journey_close": f"{LEDGER_REL} on rev {revision[:12]}"}
    results = [p for p in (root / ".engine/e2e").glob("*") if p.is_dir() and same_revision(revision, p.name)]
    if not results:
        return None, {"missing": [(f"no journeys of {feature} run on rev {revision[:12]} — the operator's run "
                                   f"(`journey_e2e.py request {feature} …`, .claude/references/e2e.md)")]}
    import journey_e2e

    code, text, _ = journey_e2e.close(root, feature)
    if code == 0:
        return "PASS", {"feature": feature, "journey_close": text.splitlines()[0]}
    return "FAIL", {"feature": feature, "broken": [line[2:] for line in text.splitlines() if line.startswith("- ")] or [text]}


def record(root: Path, slug: str, revision: str) -> tuple[int, str]:
    text = read(contract_path(root, slug))
    if not text:
        return EXIT_USAGE, f"no contract {CONTRACTS_REL}/{slug}.md"
    kinds = checked_kinds(text)
    if not kinds:
        return EXIT_USAGE, f"{slug}: the contract declares no visible change and no real call — nothing for an external check to record"
    parts: dict[str, JsonObj] = {}
    verdicts: list[str | None] = []
    if MODEL in kinds:
        verdict, parts[MODEL] = model_check(root, revision, ids_of(field(CASES_RE, text)))
        verdicts.append(verdict)
    if SCREEN in kinds:
        verdict, parts[SCREEN] = screen_check(root, revision, (field(FEATURE_RE, text) or "").split()[0] if field(FEATURE_RE, text) else "")
        verdicts.append(verdict)
    if SERVICE in kinds:
        import service_check

        verdict, parts[SERVICE] = service_check.check(root, slug, revision)
        verdicts.append(verdict)
    if "FAIL" not in verdicts and None in verdicts:
        missing = [m for p in parts.values() for m in p.get("missing", [])]
        return EXIT_NONE, f"{slug} on rev {revision[:12]}: not checked yet — no record:\n- " + "\n- ".join(missing)
    result = "FAIL" if "FAIL" in verdicts else "PASS"
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    entry = {"slug": slug, "revision": revision, "time": now, "verdict": result, "kinds": sorted(kinds), **parts}
    out = root / RECORDS_REL / slug / f"{revision[:12]}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(entry, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    rel = out.relative_to(root).as_posix()
    if result == "PASS":
        said = "; ".join(f"{k}: {p.get('number') or p.get('journey_close') or p.get('services')}" for k, p in parts.items())
        return EXIT_OK, f"PASS {slug} rev {revision[:12]} — {said} ({rel}). The card may now say «DONE (rev {revision[:12]})»."
    broken = [b for p in parts.values() for b in p.get("broken", []) + p.get("missing", [])]
    return EXIT_FOUND, (f"FAIL {slug} rev {revision[:12]} ({rel}) — the next work of this line, not a card for the owner:\n- "
                        + "\n- ".join(broken))


def records(root: Path) -> list[JsonObj]:
    out = []
    for path in sorted((root / RECORDS_REL).glob("*/*.json")):
        try:
            entry = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(entry, dict) and entry.get("slug") and entry.get("revision"):
            out.append(entry | {"file": path.relative_to(root).as_posix()})
    return sorted(out, key=lambda e: str(e.get("time")))


def open_failures(root: Path) -> list[JsonObj]:
    """The slices whose last external check is a FAIL: the next work of their line."""
    last: dict[str, JsonObj] = {}
    for entry in records(root):
        last[str(entry["slug"])] = entry
    return [e for e in last.values() if e.get("verdict") == "FAIL"]


# ------------------------------------------------------------------ claims


def _names(line: str, name: str) -> bool:
    return bool(name) and re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", line) is not None


def _claims(line: str) -> bool:
    return any(not NEGATED_RE.search(line[:m.start()]) for m in CLAIM_RE.finditer(line))


def claim_errors(root: Path, lines: list[tuple[str, str]]) -> list[str]:
    """`lines` — (where, text) of the turn's new lines and message. A claim of DONE about a visible slice needs its record;
    a claim that names no slice at all, while a visible slice has no PASS record yet, is refused too — «Готово, правки
    зроблено» after a stretch of coding is the claim board 220 is about, and it seldom names a slice."""
    if not lines:
        return []
    visible = visible_slices(root)
    if not is_product(root):   # nobody sees it: only a slice that names a real call needs its record (board 331)
        visible = {s: v for s, v in visible.items() if SERVICE in v[0]}
    if not visible:
        return []
    passed = {(str(e["slug"]), str(e["revision"])) for e in records(root) if e.get("verdict") == "PASS"}
    known = {p.stem for p in (root / CONTRACTS_REL).glob("*.md")}
    waiting = sorted(s for s in visible if not any(slug == s for slug, _ in passed))
    errors: list[str] = []
    for where, text in lines:
        if _claims(text):
            errors += _line_errors(where, text, visible, passed, known, waiting)
    return errors


def _line_errors(where: str, text: str, visible: dict[str, tuple[set[str], str]], passed: set[tuple[str, str]],
                 known: set[str], waiting: list[str]) -> list[str]:
    quote = text.strip()[:160]
    named = sorted(s for s, (_, feature) in visible.items() if _names(text, s) or _names(text, feature))
    if not named:
        if waiting and not any(_names(text, slug) for slug in known):
            return [(f"{where}: «{quote}» claims done and names no slice, while {', '.join(waiting)} wait for their external "
                     "check — name the slice and its revision («DONE (rev <sha>)», after `done_check.py record`), or write "
                     "CODE COMPLETE")]
        return []
    revisions = REV_IN_LINE.findall(text)
    if not revisions:
        return [(f"{where}: «{quote}» claims done for {', '.join(named)} and names no revision — the builder writes "
                 "CODE COMPLETE; DONE is «DONE (rev <sha>)» after `done_check.py record <slug>` passed on that revision")]
    return [f"{where}: «{quote}» — no PASS record of the external check for {slug} on rev "
            f"{', '.join(r[:12] for r in revisions)} ({RECORDS_REL}/{slug}/; `done_check.py record {slug} --revision <rev>`)"
            for slug in named if not any(s == slug and same_revision(rev, r) for rev in revisions for s, r in passed)]


def cmd_claims(root: Path, files: list[str], message_file: str | None) -> int:
    lines = [(f"{rel}:{n}", line) for rel in files for n, line in enumerate(read(root / rel).splitlines(), 1)]
    if message_file:
        lines += [("the message", line) for line in read(Path(message_file)).splitlines()]
    errors = claim_errors(root, lines)
    for message in errors:
        print(f"FINDING {message}")
    if not errors:
        print("no claim of DONE about a visible change lacks its external check")
    return EXIT_FOUND if errors else EXIT_OK


# ------------------------------------------------------------------ main


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("contract").add_argument("slug")
    rec = sub.add_parser("record")
    rec.add_argument("slug")
    rec.add_argument("--revision", default=None, help="the deployed revision (default: HEAD)")
    sub.add_parser("open")
    claims = sub.add_parser("claims")
    claims.add_argument("files", nargs="*")
    claims.add_argument("--message-file", default=None)
    args = parser.parse_args(argv)
    root = goals.project_root()
    if args.command == "contract":
        return cmd_contract(root, args.slug)
    if args.command == "claims":
        return cmd_claims(root, args.files, args.message_file)
    if args.command == "open":
        found = open_failures(root)
        for entry in found:
            print(f"FAIL {entry['slug']} rev {str(entry['revision'])[:12]} ({entry['file']}) — fix it before any new slice")
        if not found:
            print("no failed external check is open")
        return EXIT_FOUND if found else EXIT_OK
    revision = args.revision or git(root, "rev-parse", "HEAD")
    if not revision:
        print("no revision: pass --revision")
        return EXIT_USAGE
    full = git(root, "rev-parse", "--verify", "--quiet", f"{revision}^{{commit}}") or revision
    code, text = record(root, args.slug, full)
    print(text)
    return code


if __name__ == "__main__":
    sys.exit(main())
