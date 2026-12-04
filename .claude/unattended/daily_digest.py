#!/usr/bin/env python3
"""The daily digest: what each project did in a day, its numbers and its red flags — short (board 509).

    python3 .claude/unattended/daily_digest.py                          # today's → ~/engine-ops/daily/<date>.md
    python3 .claude/unattended/daily_digest.py --date 2026-11-20 --print
    python3 .claude/unattended/daily_digest.py --history 2026-11-06:2026-12-03 --project mamamemory

Read-only: it reads git, the task board's history, transcripts (the cost and the hours of work), the runner's
journal and the morning idle report's stalls, the operator's answers, the external-check records (board 220), the
owner's complaints (324) and the yardstick's runs (508), and writes one file. Run by the operator's cron once a
day after the morning idle report (docs/session-watchdog.md, «The daily digest»).

WHY. The owner, 2026-12-03, engine session engine-a7: «Фактично статистичний розбір, щоб я раз в день міг взяти і
почитати, що було зроблено на кожному проєкті. І я би швидше ловив якісь такі дикі косяки. Але недовго. Тобто,
короткий підсумок. Раз в день згенерити.» In mamamemory six weeks of green tests and closed slices went by while the
first real action failed; the owner learned it 27 days after his first complaint, from an analysis made by hand.

THE DAY is the 24 hours that end at 06:00 UTC of --date. The projects: ~/.config/claude-engine/projects.txt and the
engine. On top — the red flags of every project, or «Тривожних знаків немає». Then each project in at most
`lines_per_project` lines (a project where nothing happened — one line); a longer list is cut by the script.

FACTS, NOT THE BUILDER'S WORDS. Done: tasks that arrived in `done/` (their card's title — the owner's or the
engine's words, never the report) and the day's commits (the engine's own `board:`/`journal:` aside); deployed:
the operator's answers to a deploy request of the project (`~/sonko/done/<date>-<project>-…deploy….md`), cancelled
when the answer's head says so (`deploy_cancelled`), and the project's own deploy journal (`deploy_journal`:
`<time> deployed|failed <sha> <tasks…>`, as thinkhow's auto_deploy.py writes — its first failure of a commit is a
cancelled deploy); checked on the deployed revision: a PASS record of
`.engine/done/` (220) in the day. The text is formed by the script, no model. A number the script does not have is
«ще не міряється».

RED FLAGS — rules the script counts; every threshold in `daily_digest.json` beside it (overridden by
~/.config/claude-engine/daily-digest.json or --settings):
  - work went on `no_visible_days` days in a row in a product (journeys, a conversation model, a dataset, or a
    model SDK imported by its code) and nothing visible was deployed or checked;
  - an owner's complaint open over `complaint_overdue_hours`, or a class repeated;
  - the yardstick's number fell; or a product with a model has none `meter_missing_days` days after its first deploy
    (or after the yardstick, `product_eval.py`, arrived in the project, whichever is later);
  - in the day something was called done (`DONE`, «готово», «працює» added to PROGRESS or a report) about a visible
    change — the line, or the task report it is in, names a slice whose contract declares one (board 220's rule) —
    and no record of a check on the deployed revision appeared;
  - `cancelled_deploys` or more deploys cancelled in the day;
  - the day's cost `cost_spike_ratio` times the median of the week's paying days, and no task closed;
  - more than `fix_share` of the day's units (closed tasks, else feat/fix commits) are fixes of what was «done»;
  - a session or runner stood over `no_reason_hours` «без причини» (one number of idle_report's, not its table);
  - the disk (board 329): over `disk_inodes_share` of its files (inodes) in use, or over `disk_inodes_day_growth`
    more than yesterday's digest recorded — the line «Файли на диску» of the previous day's file. On 2026-12-03 the
    engine's suites added 32 121 entries to /tmp, 3.5 million files, and the server ran out of inodes.

NOT INSTALLED IS NOT BAD (board 510). On 2026-12-04 five of the seven flags were the same in three projects that stood
on engine v0.18.0, where neither the external check (220) nor the yardstick (508) existed: the flags said «no check»
where there was nothing to record one with. Now the flags that lean on them light only from the day their file
(`.claude/hooks/done_check.py`, `.claude/hooks/product_eval.py`) arrived in the project's git; before it, the
project's block has one calm line «зовнішня перевірка й мірило ще не встановлені (двигун vX)» (the version from the
project's `engine: update to vX` commits). A standing flag (the same complaints overdue, no number, no visible work)
lit the day before too is one line «без змін N днів»; a day's event (a claim, a stall, a cost spike) is told in full.
«Чекає на власника» counts only cards still in `blocked/`: one deleted or renumbered there no longer waits.

--history FROM:TO prints, for each day, the red flags alone and at the end the first day a flag appeared.
Exit 0 — written or printed; 2 — a usage error.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from itertools import pairwise
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ENGINE / ".claude/hooks"))
import done_check  # the external-check records and the claims of DONE (board 220)
import feedback  # the owner's complaints (board 324)
import idle_report  # the stalls «без причини» and the operator's requests (board 505)
import product_eval  # the yardstick's runs (board 508)
import test_ratio  # lines of tests per line of code, how the services are checked (board 331)
import weekly_metrics  # the board's history and the cost of the sessions (board 506)

SETTINGS = HERE / "daily_digest.json"
USER_SETTINGS = Path.home() / ".config/claude-engine/daily-digest.json"
DAY_S = 86400
WEEK = 7
NOT_MEASURED = "ще не міряється"
NO_FLAGS = "Тривожних знаків немає."
CLAIM_FILES = re.compile(r"^(?:\.engine/PROGRESS\.md|tasks/.*report\.md)$")
TITLE = re.compile(r"^#\s*(?:\d+\s*[—–-]\s*)?(.+?)\s*$", re.MULTILINE)


# ------------------------------------------------------------------ settings


def load_settings(extra: Path | None = None) -> dict[str, Any]:
    out: dict[str, Any] = json.loads(SETTINGS.read_text(encoding="utf-8"))
    for path in (USER_SETTINGS, extra):
        if path is not None and path.is_file():
            out.update(json.loads(path.read_text(encoding="utf-8")))
    return out


# ------------------------------------------------------------------ what a project holds, read once


@dataclass
class Deploy:
    name: str
    when: float
    ok: bool
    what: str


@dataclass
class Commit:
    when: float
    subject: str
    claims: int = 0          # lines claiming done about a visible change added to PROGRESS or a report
    claimed: list[tuple[str, str]] = field(default_factory=list)  # (path, line) of every line claiming done


@dataclass
class Project:
    name: str
    root: Path
    visible: bool = False                                         # a product a person sees or talks to
    model: bool = False                                           # a product with a model in the loop
    commits: list[Commit] = field(default_factory=list)
    board: dict[str, list[tuple[float, str]]] = field(default_factory=dict)
    titles: dict[str, str] = field(default_factory=dict)
    deploys: list[Deploy] = field(default_factory=list)
    checks: list[tuple[float, str]] = field(default_factory=list)  # (time, verdict) of .engine/done/ records
    meter: list[tuple[float, int, int]] = field(default_factory=list)  # (time, passed, cases) of the yardstick
    complaints: list[tuple[float | None, float | None, str, bool]] = field(default_factory=list)  # opened, closed, stem, repeat
    stamps: list[tuple[float, float]] = field(default_factory=list)  # (time, dollars) of every priced message
    stalls: dict[float, list[tuple[str, float]]] = field(default_factory=dict)  # day end -> (who, hours) «без причини»
    checks_since: float | None = 0.0    # when the external check (220) arrived in the project; None — not yet
    meter_since: float | None = 0.0     # when the yardstick (508) arrived; None — not yet
    engine_refs: list[tuple[float, str]] = field(default_factory=list)  # (time, the engine's version installed)
    tests: str = ""                      # the line of test_ratio.py, as the tree stands now (board 331); "" — no code

    def has_checks(self, when: float) -> bool:
        return self.checks_since is not None and self.checks_since <= when

    def has_meter(self, when: float) -> bool:
        return self.meter_since is not None and self.meter_since <= when

    def engine_at(self, when: float) -> str:
        return next((ref for t, ref in reversed(self.engine_refs) if t <= when), "")


def git(root: Path, *args: str) -> str:
    try:
        return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=False,
                              timeout=120).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def read_commits(root: Path, since: float, until: float) -> list[Commit]:
    """Every commit of any branch in the span, with the claims of done its PROGRESS/report lines add."""
    out = git(root, "log", "--all", "--no-merges", f"--since=@{int(since)}", f"--until=@{int(until)}",
              "--format=%x01%H%x09%ct%x09%s", "-p", "--unified=0", "--", ".engine/PROGRESS.md", "tasks/")
    found: dict[str, Commit] = {}
    current: Commit | None = None
    path = ""
    for line in out.splitlines():
        if line.startswith("\x01"):
            sha, when, subject = (line[1:].split("\t", 2) + ["", ""])[:3]
            current = found.setdefault(sha, Commit(float(when or 0), subject))
        elif line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else ""
        elif current is not None and line.startswith("+") and CLAIM_FILES.match(path) and done_check._claims(line[1:]):
            current.claimed.append((path, line[1:]))
    plain = git(root, "log", "--all", "--no-merges", f"--since=@{int(since)}", f"--until=@{int(until)}",
                "--format=%H%x09%ct%x09%s")
    for line in plain.splitlines():
        sha, when, subject = (line.split("\t", 2) + ["", ""])[:3]
        if sha and sha not in found:
            found[sha] = Commit(float(when or 0), subject)
    return sorted(found.values(), key=lambda c: c.when)


def visible_claim(root: Path, visible: dict[str, tuple[set[str], str]], path: str, line: str,
                  reports: dict[str, str]) -> bool:
    """Board 510, the rule of 220: a claim counts only about a visible change — the line, or the task report it is
    in, names a slice whose contract declares one (or that slice's feature). «Покласти три файли схеми бази» does not."""
    names = {n for slug, (_, feature) in visible.items() for n in (slug, feature) if n}
    if any(done_check._names(line, n) for n in names):
        return True
    if not path.startswith("tasks/"):
        return False
    if path not in reports:
        reports[path] = done_check.read(root / path)
    return any(done_check._names(reports[path], n) for n in names)


def installed_at(root: Path, rel: str) -> float | None:
    """When the engine's file `rel` first arrived in the project's git (any branch); on disk but never committed —
    since always; absent — None (the mechanism is not installed)."""
    times = [float(t) for t in git(root, "log", "--all", "--diff-filter=A", "--format=%ct", "--", rel).split()]
    if times:
        return min(times)
    return 0.0 if (root / rel).is_file() else None


ENGINE_REF = re.compile(r"\bv\d+\.\d+\.\d+\b")


def engine_refs(root: Path) -> list[tuple[float, str]]:
    """(time, version) of every engine update the project committed (`engine: update to vX`), oldest first."""
    out = []
    for line in git(root, "log", "--all", "--format=%ct%x09%s", "--", ".claude/engine-lock.json").splitlines():
        when, _, subject = line.partition("\t")
        found = ENGINE_REF.search(subject)
        if found and when:
            out.append((float(when), found[0]))
    return sorted(out)


def task_title(root: Path, task: str) -> str:
    for path in (root / "tasks/done" / task / "task.md", root / "tasks/done" / f"{task}.md",
                 *(root / "tasks" / s / f"{task}.md" for s in ("blocked", "doing", "todo"))):
        if path.is_file():
            found = TITLE.search(path.read_text(encoding="utf-8", errors="replace"))
            if found:
                return found[1]
    return slug_words(task)


def slug_words(task: str) -> str:
    """A card without a `# N — title` heading: its name in words, never the bare slug (rule 323)."""
    words = re.sub(r"^\d+-", "", task).replace("-", " ").strip()
    return words or task


def read_deploys(name: str, requests: list[idle_report.Request], done: Path, names: list[str],
                 settings: dict[str, Any]) -> list[Deploy]:
    deploy, cancelled = re.compile(settings["deploy_name"]), re.compile(settings["deploy_cancelled"])
    found = []
    for r in requests:
        if r.answered is None or idle_report.project_of(r.name, names) != name or not deploy.search(r.name):
            continue
        try:
            text = (done / f"{r.name}.md").read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        head = "\n".join(text.splitlines()[: int(settings["deploy_head_lines"])])
        heading = TITLE.search(text)
        what = re.sub(rf"^(?:Звіт(?: виконання)?:\s*)?{re.escape(name)}\s*[:—–-]*\s*", "", heading[1] if heading else r.name)
        found.append(Deploy(r.name, r.answered, not cancelled.search(head), what))
    return found


JOURNAL_LINE = re.compile(r"^(?P<ts>\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) (?P<event>deployed|failed) (?P<sha>[0-9a-f]{7,40})\b(?P<rest>.*)$")
TASK_NAME = re.compile(r"\b\d{3,4}-[\w-]+")


def read_journal(path: Path, titles: dict[str, str]) -> list[Deploy]:
    """A project's own deploy journal (`<time> deployed|failed <sha> <tasks…>`, as thinkhow's auto_deploy.py writes):
    every `deployed` line, and the first `failed` of each commit (cron retries the same failure every few minutes)."""
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    found, failed = [], set()
    for line in lines:
        m = JOURNAL_LINE.match(line.strip())
        if not m or (m["event"] == "failed" and m["sha"] in failed):
            continue
        failed |= {m["sha"]} if m["event"] == "failed" else set()
        tasks = [titles.get(n, n) for n in TASK_NAME.findall(m["rest"]) if not weekly_metrics.MACHINE_CARD.search(n)]
        what = "; ".join(tasks) or m["sha"]
        found.append(Deploy(f"{path.name} {m['sha']}", weekly_metrics.epoch(m["ts"]) or 0.0, m["event"] == "deployed", what))
    return found


def read_complaints(root: Path) -> list[tuple[float | None, float | None, str, bool]]:
    """(opened — the owner's words; closed — the date of its «Перевірено:» line, None while open; stem; a repeat)."""
    out = []
    for c in feedback.complaints(root):
        closed = None
        if c.closed:
            text = c.path.read_text(encoding="utf-8", errors="replace")
            when = feedback._when(feedback.field(text, "Перевірено", "Checked"))
            closed = when.timestamp() if when else 0.0
        out.append((c.when.timestamp() if c.when else None, closed, c.stem, bool(c.repeat_of)))
    return out


def uses_model(root: Path, settings: dict[str, Any]) -> bool:
    if (root / done_check.MODEL_REL).is_file() or product_eval.dataset_path(root).is_file():
        return True
    sdk = re.compile(settings["model_sdk"], re.MULTILINE)
    sources = (root / "src",) if (root / "src").is_dir() else ()
    for folder in sources:
        for path in folder.rglob("*.py"):
            try:
                if sdk.search(path.read_text(encoding="utf-8", errors="replace")):
                    return True
            except OSError:
                continue
    return False


def load(root: Path, since: float, until: float, ctx: Context) -> Project:
    """Everything of one project that the days of [since, until) need, each source read once."""
    p = Project(root.name if root != ctx.engine else "engine", root)
    p.model = uses_model(root, ctx.settings)
    p.visible = p.model or done_check.is_product(root)
    p.checks_since = installed_at(root, ".claude/hooks/done_check.py")
    p.meter_since = installed_at(root, ".claude/hooks/product_eval.py")
    p.engine_refs = engine_refs(root)
    p.commits = read_commits(root, since - WEEK * DAY_S, until)
    visible = done_check.visible_slices(root)
    reports: dict[str, str] = {}
    for c in p.commits:
        c.claims = len([1 for path, line in c.claimed if visible_claim(root, visible, path, line, reports)])
    p.board = weekly_metrics.board_events(root, removed=True)
    p.titles = {task: task_title(root, task) for task in p.board}
    p.deploys = read_deploys(root.name, ctx.requests, ctx.done, ctx.names, ctx.settings)
    journal = Path(str(ctx.settings["deploy_journal"]).format(project=root.name)).expanduser()
    p.deploys = sorted(p.deploys + read_journal(journal, p.titles), key=lambda dep: dep.when)
    p.checks = [(t, str(e.get("verdict"))) for e in done_check.records(root)
                if (t := weekly_metrics.epoch(e.get("time"))) is not None]
    p.meter = [(t, int(r.get("passed") or 0), int(r.get("cases") or 0)) for r in product_eval.run_records(root)
               if (t := weekly_metrics.epoch(r.get("time"))) is not None and r.get("cases")]
    p.complaints = read_complaints(root)
    measured = test_ratio.number(root)
    p.tests = test_ratio.number_line(measured) if measured["code"] else ""
    for s in weekly_metrics.sessions(root, since - WEEK * DAY_S, until, ctx.prices):
        p.stamps += s.stamps
    p.stamps.sort()
    src = idle_report.Sources([(w, r) for w, r in ctx.sources.sessions if r.resolve() == root.resolve()],
                              [r for r in ctx.sources.runners if r.resolve() == root.resolve()],
                              ctx.requests, ctx.names)
    end = since + DAY_S
    while end <= until:
        p.stalls[end] = [(s.who, s.hours) for s in idle_report.collect(src, end - DAY_S, end, ctx.min_gap)
                         if s.reason == "no-reason"]
        end += DAY_S
    return p


@dataclass
class Context:
    settings: dict[str, Any]
    engine: Path
    sources: idle_report.Sources
    requests: list[idle_report.Request]
    done: Path
    names: list[str]
    prices: dict[str, Any]
    min_gap: float = idle_report.MIN_GAP_MIN * 60


# ------------------------------------------------------------------ one day of one project


@dataclass
class Day:
    start: float
    end: float
    done: list[str] = field(default_factory=list)        # closed tasks' titles, else the day's feat/fix subjects
    commits: int = 0
    closed: int = 0
    fixes: int = 0
    units: int = 0
    deployed: list[str] = field(default_factory=list)
    cancelled: list[str] = field(default_factory=list)
    checked: int = 0
    claims: int = 0
    usd: float = 0.0
    work_h: float = 0.0
    idle_h: float = 0.0
    worst_stall: tuple[str, float] | None = None
    complaints_open: int = 0
    complaint_oldest_h: float | None = None
    overdue: list[str] = field(default_factory=list)
    repeats: list[str] = field(default_factory=list)
    meter: tuple[int, int] | None = None
    meter_before: tuple[int, int] | None = None
    blocked: int = 0
    blocked_oldest: tuple[str, float] | None = None

    @property
    def busy(self) -> bool:
        return bool(self.commits or self.closed or self.deployed or self.cancelled or self.usd >= 0.5)


def work_hours(stamps: list[tuple[float, float]], start: float, end: float, gap_s: float) -> float:
    """Hours between consecutive model messages no more than `gap_s` apart: the time an agent was at work."""
    times = [t for t, _ in stamps if start <= t < end]
    return sum(b - a for a, b in pairwise(times) if b - a <= gap_s) / 3600


def state_at(trail: list[tuple[float, str]], when: float) -> tuple[str, float] | None:
    past = [(t, s) for t, s in trail if t <= when]
    if not past:
        return None
    since = past[-1][0]
    for t, s in reversed(past):
        if s != past[-1][1]:
            break
        since = t
    return past[-1][1], since


def day_of(p: Project, start: float, end: float, s: dict[str, Any]) -> Day:
    d = Day(start, end)
    fix, feat, house = (re.compile(s[k]) for k in ("fix_words", "feature_commit", "housekeeping_commit"))
    commits = [c for c in p.commits if start <= c.when < end]
    work = [c for c in commits if not house.search(c.subject)]
    d.commits = len(work)
    d.claims = sum(c.claims for c in commits if p.has_checks(c.when))
    closed = [task for task, trail in p.board.items() if not weekly_metrics.MACHINE_CARD.search(task)
              and any(st == "done" and start <= t < end for t, st in trail)]
    d.closed = len(closed)
    titles = [p.titles.get(task, task) for task in closed]
    if closed:
        d.units, d.fixes = len(closed), sum(1 for title in titles if fix.search(title))
        d.done = titles
    else:
        fixes = [c.subject for c in work if fix.search(c.subject)]
        feats = [c.subject for c in work if feat.search(c.subject)]
        d.units, d.fixes = len(fixes) + len(feats), len(fixes)
        d.done = [re.sub(r"^\w+(\([^)]*\))?!?:\s*", "", x) for x in feats + fixes]
    for dep in p.deploys:
        if start <= dep.when < end:
            (d.deployed if dep.ok else d.cancelled).append(dep.what)
    d.checked = sum(1 for t, verdict in p.checks if start <= t < end and verdict == "PASS")
    d.usd = sum(c for t, c in p.stamps if start <= t < end)
    d.work_h = work_hours(p.stamps, start, end, float(s["work_gap_min"]) * 60)
    stalls = p.stalls.get(end, [])
    d.idle_h = sum(h for _, h in stalls)
    per_who: dict[str, float] = {}
    for who, h in stalls:
        per_who[who] = per_who.get(who, 0.0) + h
    d.worst_stall = max(per_who.items(), key=lambda kv: kv[1]) if per_who else None
    for opened, closed_at, stem, repeat in p.complaints:
        if opened is None or opened > end or (closed_at is not None and closed_at <= end):
            continue
        age = (end - opened) / 3600
        d.complaints_open += 1
        d.complaint_oldest_h = max(d.complaint_oldest_h or 0.0, age)
        if age > float(s["complaint_overdue_hours"]):
            d.overdue.append(stem)
        if repeat:
            d.repeats.append(stem)
    now = [(a, b) for t, a, b in p.meter if t < end]
    before = [(a, b) for t, a, b in p.meter if t < start]
    d.meter = now[-1] if now else None
    d.meter_before = before[-1] if before else None
    for task, trail in p.board.items():
        state = state_at(trail, end)
        if state and state[0] == "blocked":
            d.blocked += 1
            if d.blocked_oldest is None or state[1] < d.blocked_oldest[1]:
                d.blocked_oldest = (task, state[1])
    return d


# ------------------------------------------------------------------ red flags


def ratio(pair: tuple[int, int]) -> float:
    return pair[0] / pair[1] if pair[1] else 0.0


def plural(n: int, one: str, few: str, many: str) -> str:
    """«1 раз», «2 рази», «5 разів», «21 раз», «11 разів» (board 510: «1 раз(и)» is not a person's language)."""
    last, tens = abs(n) % 10, abs(n) % 100
    word = one if last == 1 and tens != 11 else few if 2 <= last <= 4 and not 12 <= tens <= 14 else many
    return f"{n} {word}"


@dataclass
class Flag:
    text: str
    key: tuple[Any, ...] | None = None   # a standing state (the same on the next day means «unchanged»); None — a day's event
    short: str = ""                      # the state in a few words, for «без змін N днів»

    def __str__(self) -> str:
        return self.text


def flags(p: Project, days: list[Day], s: dict[str, Any]) -> list[Flag]:
    """The red flags of the last of `days` (oldest first; the others are the week before it), one sentence each."""
    d, name, out = days[-1], p.name, []
    run = int(s["no_visible_days"])
    last = days[-run:]
    if p.visible and len(last) == run and all(x.busy and not x.deployed and not x.checked for x in last):
        out.append(Flag(f"{name}: {plural(run, 'день', 'дні', 'днів')} поспіль ішла робота "
                        f"({sum(x.commits for x in last)} commit-ів, ${sum(x.usd for x in last):.0f}), а нічого видимого "
                        "не викладено й не перевірено.", ("no-visible",),
                        "іде робота, а нічого видимого не викладено й не перевірено"))
    if d.overdue:
        many = plural(len(d.overdue), "скарга", "скарги", "скарг")
        out.append(Flag(f"{name}: {many} власника {'відкрита' if len(d.overdue) == 1 else 'відкриті'} довше "
                        f"{s['complaint_overdue_hours']} год (найстарша — {d.complaint_oldest_h:.0f} год).",
                        ("overdue", tuple(sorted(d.overdue))), f"{many} власника довше {s['complaint_overdue_hours']} год"))
    if d.repeats:
        out.append(Flag(f"{name}: клас скарги власника повторився — {len(d.repeats)} відкритих повторів "
                        f"({', '.join(d.repeats[:3])}).", ("repeat", tuple(sorted(d.repeats))),
                        f"відкриті повтори класу скарги ({', '.join(d.repeats[:3])})"))
    if d.meter and d.meter_before and ratio(d.meter) < ratio(d.meter_before):
        out.append(Flag(f"{name}: число мірила впало — {d.meter[0]} з {d.meter[1]}, було {d.meter_before[0]} з "
                        f"{d.meter_before[1]}."))
    first = min((dep.when for dep in p.deploys if dep.ok), default=None)
    if p.model and p.has_meter(d.end) and d.meter is None and first is not None:
        since = max(first, p.meter_since or 0.0)
        if d.end - since >= int(s["meter_missing_days"]) * DAY_S:
            what = "після першої викладки" if since == first else "відколи мірило встановлено"
            out.append(Flag(f"{name}: продукт із моделлю, а числа мірила немає — {(d.end - since) / DAY_S:.0f}-й день "
                            f"{what}.", ("no-meter",), "продукт із моделлю, а числа мірила немає"))
    if p.visible and d.claims and not d.checked:
        out.append(Flag(f"{name}: за добу {plural(d.claims, 'раз', 'рази', 'разів')} написано «готово/DONE» про видиму "
                        "зміну, а перевірки на викладеній версії — жодної."))
    if len(d.cancelled) >= int(s["cancelled_deploys"]):
        out.append(Flag(f"{name}: за добу скасовано {len(d.cancelled)} з {len(d.cancelled) + len(d.deployed)} викладок."))
    paying = [x.usd for x in days[:-1] if x.usd > 0]
    median = statistics.median(paying) if paying else 0.0
    if (median and d.usd >= float(s["cost_spike_ratio"]) * median and d.usd >= float(s["cost_spike_min_usd"])
            and not d.closed):
        out.append(Flag(f"{name}: витрати доби ${d.usd:.0f} — у {d.usd / median:.1f} раза більше за медіану тижня "
                        f"(${median:.0f}), а закритих задач — нуль."))
    if d.units >= int(s["fix_min_units"]) and d.fixes / d.units > float(s["fix_share"]):
        what = "закритих задач" if d.closed else "commit-ів feat/fix"
        out.append(Flag(f"{name}: {d.fixes} з {d.units} {what} доби — виправлення того, що вже було «готове»."))
    if d.worst_stall and d.worst_stall[1] > float(s["no_reason_hours"]):
        out.append(Flag(f"{name}: {d.worst_stall[0]} стояв {d.worst_stall[1]:.1f} год без причини (ранковий звіт простоїв)."))
    return out


def unchanged(p: Project, today: list[Flag], before: list[list[Flag]]) -> list[str]:
    """Board 510: a standing flag lit yesterday too is one line «без змін N днів», not a new alarm; `before` — the
    flags of the days before, nearest first. N reaching the days looked at is «щонайменше N»."""
    out = []
    for f in today:
        streak = 1
        while f.key is not None and streak <= len(before) and any(g.key == f.key for g in before[streak - 1]):
            streak += 1
        if streak == 1:
            out.append(f.text)
        else:
            least = "щонайменше " if streak > len(before) else ""
            out.append(f"{p.name}: {f.short} — без змін {least}{plural(streak, 'день', 'дні', 'днів')}.")
    return out


# ------------------------------------------------------------------ the text


def cut(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def listed(items: list[str], room: int = 3) -> str:
    shown = [f"«{cut(x, 60)}»" for x in items[:room]]
    return ", ".join(shown) + (f" і ще {len(items) - room}" if len(items) > room else "")


def waiting_line(d: Day, p: Project) -> str:
    if not d.blocked or d.blocked_oldest is None:
        return "Чекає на власника: нічого."
    task, since = d.blocked_oldest
    return (f"Чекає на власника: {d.blocked}; найстарше — «{cut(p.titles.get(task, task), 70)}», "
            f"{(d.end - since) / DAY_S:.0f} дн.")


def not_installed(p: Project, when: float) -> str:
    """Board 510: the calm line of a project whose engine has no external check (220) or yardstick (508) yet — the flags
    that lean on them stay silent there, instead of lighting the same alarm in every project."""
    checks, meter = not p.has_checks(when), p.model and not p.has_meter(when)
    what = ("зовнішня перевірка й мірило ще не встановлені" if checks and meter
            else "зовнішня перевірка ще не встановлена" if checks else "мірило ще не встановлене")
    ref = p.engine_at(when)
    return f"{what} (двигун {ref})" if ref else what


def project_lines(p: Project, d: Day, s: dict[str, Any]) -> list[str]:
    width = int(s["line_chars"])
    if not d.busy:
        rest = "" if not d.blocked else " " + waiting_line(d, p)
        return [cut(f"**{p.name}** — за добу нічого не було.{rest}", width)]
    told = (f"Зроблено (каже виконавець: код готовий): {listed(d.done)}" if d.done
            else f"Зроблено: {d.commits} commit-ів без опису функції")
    if p.visible and not p.has_checks(d.end):
        checked = not_installed(p, d.end)
    else:
        checked = (f"перевірено на викладеній версії: {d.checked}" if d.checked
                   else "перевірено на викладеній версії: 0" if p.visible else "")
    deployed = (f"Викладено: {len(d.deployed)} — що користувач побачить нового: {listed(d.deployed, 2)}"
                if d.deployed else "Викладено: нічого")
    if d.cancelled:
        deployed += f"; скасовано {len(d.cancelled)}"
    idle = f"{d.idle_h:.1f} год" if p.stalls else NOT_MEASURED
    numbers = (f"Цифри: закрито задач {d.closed}, commit-ів {d.commits}; роботи {d.work_h:.1f} год, простою {idle}; "
               f"витрати ${d.usd:.0f}; викладки вдалі {len(d.deployed)}, скасовані {len(d.cancelled)}.")
    if d.complaints_open:
        complaints = (f"Скарги власника: відкрито {d.complaints_open}, найстарша {d.complaint_oldest_h:.0f} год, "
                      f"повторів {len(d.repeats)}")
    else:
        complaints = "Скарги власника: відкритих немає"
    if d.meter:
        was = f" (було {d.meter_before[0]} з {d.meter_before[1]})" if d.meter_before and d.meter_before != d.meter else ""
        meter = f"мірило: {d.meter[0]} з {d.meter[1]}{was}"
    elif not p.has_meter(d.end):
        meter = "мірило: ще не встановлене"
    else:
        meter = f"мірило: {NOT_MEASURED}"
    lines = [f"**{p.name}**",
             f"- {checked[:1].upper() + checked[1:]}. {told}." if checked else f"- {told}.",
             f"- {deployed}.",
             f"- {numbers}",
             f"- {complaints}; {meter}.",
             f"- {waiting_line(d, p)}"]
    if p.tests:
        lines.append(f"- Зараз: {p.tests}.")
    return [cut(line, width) for line in lines][: int(s["lines_per_project"])]


# ------------------------------------------------------------------ the disk (board 329)


@dataclass
class Disk:
    used: int                # files (inodes) in use
    total: int
    before: int | None       # in use, as yesterday's digest recorded it


DISK_LINE = re.compile(r"^Файли на диску \(inodes\): (\d+) з (\d+)", re.MULTILINE)


def disk_of(path: str, given: str | None, previous: Path) -> Disk | None:
    """The files in use on the disk of `path` (or `given`, USED:TOTAL), and yesterday's number from its digest."""
    try:
        if given:
            used, _, total = given.partition(":")
            disk = Disk(int(used), int(total), None)
        else:
            st = os.statvfs(path)
            disk = Disk(st.f_files - st.f_ffree, st.f_files, None)
    except (OSError, ValueError):
        return None
    try:
        found = DISK_LINE.search(previous.read_text(encoding="utf-8"))
        disk.before = int(found[1]) if found else None
    except OSError:
        pass
    return disk if disk.total > 0 else None


def disk_line(disk: Disk | None) -> str:
    if disk is None:
        return f"Файли на диску (inodes): {NOT_MEASURED}."
    grown = NOT_MEASURED if disk.before is None else f"{disk.used - disk.before:+d}"
    return f"Файли на диску (inodes): {disk.used} з {disk.total} ({100 * disk.used / disk.total:.0f} %); за добу: {grown}."


def disk_flags(disk: Disk | None, s: dict[str, Any]) -> list[str]:
    if disk is None:
        return []
    out, share = [], disk.used / disk.total
    if share > float(s["disk_inodes_share"]):
        out.append(f"Диск: зайнято {100 * share:.0f} % файлів (inodes), {disk.used} з {disk.total} — понад "
                   f"{100 * float(s['disk_inodes_share']):.0f} %. Хто їх створює: `du --inodes -x / | sort -n | tail`.")
    if disk.before is not None and disk.used - disk.before > int(s["disk_inodes_day_growth"]):
        out.append(f"Диск: за добу додалось {disk.used - disk.before} файлів (inodes) — понад {s['disk_inodes_day_growth']}.")
    return out


def render(day: datetime, digest: list[tuple[Project, Day, list[str]]], s: dict[str, Any], disk: Disk | None = None) -> str:
    start = day - timedelta(days=1)
    lines = [f"# Підсумок доби — {day:%Y-%m-%d}", "",
             (f"Доба {start:%d.%m} 06:00 → {day:%d.%m} 06:00 UTC. Лише факти: git, дошка, викладки оператора, записи "
              "перевірок і скарг; текст складає скрипт, без моделі."), "", "## Тривожні знаки", ""]
    every = disk_flags(disk, s) + [f for _, _, fs in digest for f in fs]
    lines += [f"- {f}" for f in every] or [NO_FLAGS]
    lines += ["", "## Проєкти", ""]
    for p, d, _ in digest:
        lines += [*project_lines(p, d, s), ""]
    lines += ["## Сервер", "", disk_line(disk)]
    return "\n".join(lines).rstrip() + "\n"


# ------------------------------------------------------------------ entry


def six_utc(day: datetime) -> datetime:
    return day.replace(hour=6, minute=0, second=0, microsecond=0, tzinfo=UTC)


def context(args: argparse.Namespace, settings: dict[str, Any]) -> tuple[Context, list[Path]]:
    engine = args.engine.resolve()
    roots = list(dict.fromkeys(p.resolve() for p in [*idle_report.projects_of(args.projects), engine]))
    sessions, seen = [], set()
    for who, path in [*idle_report.watches(idle_report.crontab_text(args.crontab), []), ("engine", engine)]:
        if path.resolve() not in seen:
            seen.add(path.resolve())
            sessions.append((who, path))
    names = sorted({p.name for p in roots} | {p.name for _, p in sessions} | {"engine"}, key=len, reverse=True)
    requests = idle_report.requests_of(args.operator_dir)
    src = idle_report.Sources(sessions, roots, requests, names)
    ctx = Context(settings, engine, src, requests, args.operator_dir.parent / "done", names, weekly_metrics.load_prices())
    if args.project:
        roots = [r for r in roots if r.name in args.project or (r == engine and "engine" in args.project)]
    return ctx, roots


def digest_of(projects: list[Project], end: float, s: dict[str, Any]) -> list[tuple[Project, Day, list[str]]]:
    """Each project's day and its flags; a standing flag also lit on the days before is told as unchanged (510)."""
    out = []
    for p in projects:
        days = [day_of(p, e - DAY_S, e, s) for e in (end - k * DAY_S for k in range(2 * WEEK, -1, -1))]
        lit = [flags(p, days[i - WEEK: i + 1], s) for i in range(len(days) - 1, WEEK - 1, -1)]   # today first
        out.append((p, days[-1], unchanged(p, lit[0], lit[1:])))
    return out


def parse_args(argv: list[str]) -> argparse.Namespace:
    home = Path.home()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--date", help="the morning the day ends, YYYY-MM-DD (default: today, UTC)")
    parser.add_argument("--history", metavar="FROM:TO", help="the red flags of every day FROM..TO, and the first one")
    parser.add_argument("--project", action="append", default=[], help="only this project (its folder's name, or engine)")
    parser.add_argument("--projects", type=Path, default=home / ".config/claude-engine/projects.txt")
    parser.add_argument("--engine", type=Path, default=ENGINE)
    parser.add_argument("--operator-dir", type=Path, default=home / "sonko/requests")
    parser.add_argument("--crontab", type=Path, help="the watchdog's line from this file, not `crontab -l`")
    parser.add_argument("--settings", type=Path, help="a JSON file whose keys override daily_digest.json")
    parser.add_argument("--now", type=float, help="the current time, epoch seconds (tests)")
    parser.add_argument("--inodes", metavar="USED:TOTAL", help="the disk's files in use and in all, not measured (tests)")
    parser.add_argument("--out", type=Path, help="default: ~/engine-ops/daily/<date>.md")
    parser.add_argument("--print", action="store_true", help="print instead of writing")
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    now = args.now if args.now is not None else time.time()
    try:
        settings = load_settings(args.settings)
        if args.history:
            first, _, last = args.history.partition(":")
            days = [six_utc(datetime.strptime(first, "%Y-%m-%d")), six_utc(datetime.strptime(last or first, "%Y-%m-%d"))]
        else:
            day = six_utc(datetime.strptime(args.date, "%Y-%m-%d")) if args.date else six_utc(datetime.fromtimestamp(now, UTC))
            days = [day, day]
    except (ValueError, OSError) as error:
        print(f"daily_digest: {error}", file=sys.stderr)
        return 2
    ctx, roots = context(args, settings)
    since, until = days[0].timestamp() - DAY_S, days[1].timestamp()
    projects = [load(root, since - 2 * WEEK * DAY_S, until, ctx) for root in roots]
    if args.history:
        return history(projects, days[0], days[1], settings)
    out = args.out or Path.home() / "engine-ops/daily" / f"{days[1]:%Y-%m-%d}.md"
    disk = disk_of(str(settings.get("disk_path", "/")), args.inodes, out.parent / f"{days[1] - timedelta(days=1):%Y-%m-%d}.md")
    text = render(days[1], digest_of(projects, until, settings), settings, disk)
    if args.print:
        print(text, end="")
        return 0
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"daily_digest: wrote {out}")
    return 0


def history(projects: list[Project], first: datetime, last: datetime, s: dict[str, Any]) -> int:
    seen: dict[str, tuple[str, str]] = {}
    day = first
    while day <= last:
        for p, _, fs in digest_of(projects, day.timestamp(), s):
            print(f"{day:%Y-%m-%d} " + (" | ".join(fs) if fs else f"{p.name}: —"))
            if fs and p.name not in seen:
                seen[p.name] = (f"{day:%Y-%m-%d}", fs[0])
        day += timedelta(days=1)
    for name, (when, what) in seen.items():
        print(f"FIRST {name} {when}: {what}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
