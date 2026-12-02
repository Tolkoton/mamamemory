#!/usr/bin/env python3
"""failures.py — the week's failed runs grouped by the place that made them, and the journal of forecasts (board 421).

    python3 .claude/hooks/failures.py collect  [--date YYYY-MM-DD] [--days 7]       # this project's failed runs, grouped
    python3 .claude/hooks/failures.py metric NAME --from WHEN --to WHEN [--project P]…  # one number, or «—» and exit 3
    python3 .claude/hooks/failures.py forecasts [--date YYYY-MM-DD]                 # the journal and its two checks
    python3 .claude/hooks/failures.py propose  [--date YYYY-MM-DD]                  # «відкотити або переробити» items
    python3 .claude/hooks/failures.py replay --from DAY --to DAY [--project P]…    # the groups week by week, a table

Read-only except `propose`, which writes task proposals through `board.open_item` (keyed: a second run adds nothing).
No model is called. `maintain.py report` prints `collect` and `forecasts` as two sections of the weekly report and calls
`propose`.

WHY. The research behind board 421: once a week read the failed runs, propose ONE change of the harness with a forecast
in numbers («this cause: N a week → after the change at most M») and the command that prints the number; a week later
check the forecast, and roll back a change that did not keep it. Here a fix counted as done when its task closed; only
the morning idle report (`Спостерігати:`) looked at a live number, and only for stalls. The owner, 2026-11-28: «Щось ти
пишеш фікси, а вони не працюють.»

FAILED RUNS (`collect`), in the window, of one project — each a case with the place that made it:
  blocked/       a card that arrived in `tasks/blocked/` not for the product: a gate escalation (`9NN-gate-escalation-…`),
                 the engine's fuse (`Причина питання: fuse`), or a text that names a class of the engine's process and no
                 reason of the owner's (`owner_question.py`). A rule proposal, a product decision, a credential — not a failure;
  overseer       three BLOCKs in a row on one unit (`.claude/state/overseer/verdicts.jsonl`);
  runner         an attempt that ended without a commit (`attempt-end … commit=no` of `.claude/state/board/events.log`),
                 grouped by its flag (`failed`, `limit`, none);
  gate-allow     a `gate-allow:` marker a commit of the window added beside a suppression, by file — in the project's own
                 code (SOURCE_DIRS, not a test): in a project `.claude/` is the engine's code, installed;
  done/          a task that left `tasks/done/` again;
  stall          a stall of the morning idle report (`idle_report.py`: this project's runner and its TUI transcripts), by
                 reason; a wait the owner was told about (`owner-notified`) is the owner's, not a failure;
  repeat         a hook or gate check that blocked 3+ times in a row in one session (`component_metrics.py`).
Groups are ranked by cases (hours break a tie). The three largest are what the maintenance session reads (step 1 of
`/maintain`): one proposal each, with a forecast.

THE FORECAST. A line `Прогноз: <command> <was> → <will be>` — in a task's `report.md` or `task.md` under `tasks/done/`, or
in the journal `.engine/forecasts.md` as `- <task>: Прогноз: …` (for tasks closed before this line existed). <command>
starts with `python3 .claude/` (nothing else is run, and never through a shell) and takes `--from WHEN --to WHEN`, which
the journal appends; it prints the number as the last word of its last line, or `—` and exit 3 when there is too
little data. Its release is the first `v*` tag holding the commit that closed the task (the tag's own date). Two
checks: week 1 = the seven days after the release, week 2 = the seven after that; each is due once its week is over.
A check keeps the forecast when the number is on the far side of <will be> (≤ for a fall, ≥ for a rise), fails it
otherwise, and is «не з'ясовано» when the command printed no number. Both weeks failed → one proposal «відкотити або
переробити» with both numbers (`propose`). Nothing here changes a rule, a hook or an agent (Article 7): the owner does.

METRICS (`metric NAME`), over this project and every project of ~/.config/claude-engine/projects.txt unless --project:
  critic-rounds   the median of journey-critic rounds a draft (board 212; the morning report's «Критики»);
  cap-stops       cards that arrived in blocked/ about a critic's loop or a seal at its cap (board 213);
  tester-share    the share, %, of point-(a) decisions that went to the slice-tester (board 214; `testing.py stats`);
  process-cards   the share, %, of new cards in blocked/ that are about the engine's process (board 419);
  silent-promises turn ends that promised work no wait kept, then ≥ 30 min of silence, in the projects' transcripts
                  (board 322; `turn_promise.silent_promises`; no turn end that long in the window → `—`);
  unreasoned-stops turn ends that stopped for the owner without the line `Причина зупинки:` and were answered by the
                  owner's word, in the projects' transcripts (board 323; `owner_question.reached_owner`);
  coded-stops     the same stops whose question, halt line or reason line names a record's code without words (board 323).
Fewer than MIN_DATA cases in the window → `—`, exit 3.

Standard library only; Python 3.11+.
"""

from __future__ import annotations

import argparse
import json
import re
import shlex
import statistics
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from itertools import pairwise
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import complexity_budget as budget
import component_metrics
import weekly_metrics

sys.path.insert(0, str(HERE.parent / "unattended"))

DAY = 86400
WEEK = 7 * DAY
SECTION = "## Невдалі запуски тижня"
FORECASTS_SECTION = "## Прогнози"
JOURNAL_REL = Path(".engine/forecasts.md")
PROJECTS_FILE = Path.home() / ".config/claude-engine/projects.txt"
FORECAST_LINE = re.compile(r"^[ \t>*-]*(?:(?P<task>\d+-[\w.-]+)\s*:\s*)?Прогноз\s*:\s*(?P<rest>.*?)\s*$", re.MULTILINE)
FORECAST = re.compile(r"^`?(?P<cmd>python3\s+\.claude/[\w./-]+\.py(?:\s+[\w./=:-]+)*)`?\s+"
                      r"(?P<was>-?\d+(?:[.,]\d+)?)\s*%?\s*→\s*(?P<will>-?\d+(?:[.,]\d+)?)\s*%?$")
ALLOWED_COMMAND = re.compile(r"^python3\s+\.claude/[\w./-]+\.py(\s|$)")
NUMBER = re.compile(r"(-?\d+(?:[.,]\d+)?)\s*%?\s*$")
EVENT = re.compile(r"^(?P<ts>\S+Z) attempt-end (?P<task>\S+) (?P<n>\d+) .*?commit=no(?: (?P<flag>\S+))?\s*$")
GATE_ALLOW = re.compile(r"^\+(?!\+\+).*#.*gate-allow:")
REASON_LINE = re.compile(r"^Причина питання:\s*(\w+)", re.MULTILINE)
EXIT_NO_DATA = 3
MIN_DATA = 3
TOP = 3
COMMAND_TIMEOUT_S = 600


@dataclass
class Case:
    place: str
    ref: str
    hours: float = 0.0


@dataclass
class Group:
    place: str
    cases: list[Case] = field(default_factory=list)

    @property
    def hours(self) -> float:
        return sum(c.hours for c in self.cases)


def parse_when(value: str) -> float:
    """A day (`2026-11-30`, its 00:00 UTC) or an ISO time (`2026-11-30T09:02:53Z`) → epoch seconds."""
    text = value.strip().replace("Z", "+00:00")
    when = datetime.fromisoformat(text)
    return (when if when.tzinfo else when.replace(tzinfo=UTC)).timestamp()


def iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def day_end(today: str) -> float:
    return datetime.combine(date.fromisoformat(today), datetime.min.time(), UTC).timestamp() + DAY


def git(root: Path, *args: str) -> str:
    return budget.git(root, *args)


# ------------------------------------------------------------------ the board in git


def blocked_arrivals(root: Path, since: float, until: float) -> list[tuple[float, str, str]]:
    """(time, file name, its text then) of every card that arrived in tasks/blocked/ within the window."""
    out = git(root, "log", "--reverse", "-M", "--format=%x01%H %ct", "--name-status", "--", "tasks/blocked/")   # not --since: it stops
    # at the first older commit, and a commit's date need not grow with the history
    found, sha, when = [], "", 0.0
    for line in out.splitlines():
        if line.startswith("\x01"):
            sha, stamp = line[1:].split()
            when = float(stamp)
            continue
        parts = line.split("\t")
        if len(parts) < 2 or parts[0][:1] not in "ARC" or not parts[-1].startswith("tasks/blocked/") or not parts[-1].endswith(".md"):
            continue
        if since <= when < until:
            found.append((when, Path(parts[-1]).name, git(root, "show", f"{sha}:{parts[-1]}")))
    return found


def question_text(text: str) -> str:
    """The card's question part — what the owner was asked; the whole card when it has no such section."""
    head, sep, rest = text.partition("## Питання до власника")
    return rest if sep and rest.strip() else head


def card_class(name: str, text: str) -> str:
    """'' when the card is the owner's by right (a product decision, a credential, a rule), else the failure's class."""
    import owner_question
    if "rule-proposal" in name:
        return ""
    if "gate-escalation" in name:
        return "ескалація gates"
    reason = REASON_LINE.search(text)
    if reason and reason.group(1) == "fuse":
        return "запобіжник двигуна (три спроби)"
    asked = question_text(text)
    found = owner_question.process_class(asked)
    return f"процес: {found}" if found and not owner_question.owner_reason(asked) else ""


def returned_from_done(root: Path, since: float, until: float) -> list[Case]:
    cases = []
    for task, trail in weekly_metrics.board_events(root).items():
        for (_t, state), (t_next, later) in pairwise(trail):
            if state == "done" and later != "done" and since <= t_next < until:
                cases.append(Case("задача повернулась із done/", f"{task} → {later}/"))
    return cases


# ------------------------------------------------------------------ the sources of one project


def blocked_cases(root: Path, since: float, until: float) -> list[Case]:
    return [Case(f"blocked/: {cls}", name.removesuffix(".md")) for _w, name, text in blocked_arrivals(root, since, until)
            if (cls := card_class(name, text))]


def overseer_runs(root: Path, since: float, until: float) -> list[Case]:
    """One case for every run of three BLOCKs in a row on one unit, the third falling in the window."""
    rows = []
    try:
        lines = (root / ".claude/state/overseer/verdicts.jsonl").read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("unit_key") and row.get("verdict"):
            rows.append(row)
    streak: dict[str, int] = {}
    cases = []
    for row in rows:
        key = str(row["unit_key"])
        streak[key] = streak.get(key, 0) + 1 if row["verdict"] == "BLOCK" else 0
        when = weekly_metrics.epoch(row.get("utc"))
        if streak[key] == 3 and when is not None and since <= when < until:
            cases.append(Case("overseer: три BLOCK поспіль", key.split("|")[1] if key.count("|") >= 2 else key))
    return cases


def runner_cases(root: Path, since: float, until: float) -> list[Case]:
    try:
        lines = (root / ".claude/state/board/events.log").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    cases = []
    for line in lines:
        m = EVENT.match(line)
        if m and since <= parse_when(m.group("ts")) < until:
            cases.append(Case(f"runner: спроба без commit-а ({m.group('flag') or 'без позначки'})", f"{m.group('task')} #{m.group('n')}"))
    return cases


def gate_allow_cases(root: Path, since: float, until: float) -> list[Case]:
    out = git(root, "log", f"--since=@{int(since)}", f"--until=@{int(until)}", "--format=%x01%h", "-p", "-U0", "-G", "gate-allow:")
    env = budget.project_env(root)
    extensions = tuple("." + e for e in (env.get("CODE_EXTENSIONS") or "py").split())
    sources = budget.source_dirs_of(env)   # the project's own code: in a project, .claude/ is the engine's, installed
    cases, sha, path = [], "", ""
    for line in out.splitlines():
        if line.startswith("\x01"):
            sha = line[1:]
        elif line.startswith("+++ b/"):
            path = line[6:]
        elif GATE_ALLOW.match(line) and path.endswith(extensions) and budget.in_source(path, sources) and not budget.is_test(path):
            cases.append(Case(f"gate-allow: `{path}`", sha))
    return cases


def stall_cases(root: Path, since: float, until: float) -> list[Case]:
    try:
        import idle_report
    except ImportError:
        return []
    requests = idle_report.requests_of(Path.home() / "sonko/requests")
    names = [root.name]
    stalls = idle_report.runner_stalls(root, since, until, requests, names)
    stalls += idle_report.tui_stalls(f"tui {root.name}", root, since, until, requests, names, idle_report.MIN_GAP_MIN * 60)
    return [Case(f"простій: {idle_report.REASONS.get(s.reason, s.reason)}", f"{s.who} {iso(s.start)[:16]}", s.hours)
            for s in stalls if s.reason != "owner-notified"]


def repeat_cases(root: Path, since: float, until: float) -> list[Case]:
    found = component_metrics.measure(root, since, until)
    return [Case(f"повторний блок: `{r['component']}`", f"×{r['times']}, сесія {str(r['session'])[:8]}, {r['day']}")
            for r in found.repeats]


SOURCES: tuple[Callable[[Path, float, float], list[Case]], ...] = (
    blocked_cases, overseer_runs, runner_cases, gate_allow_cases, returned_from_done, stall_cases, repeat_cases)


def collect(root: Path, since: float, until: float, sources: tuple[Callable[[Path, float, float], list[Case]], ...] = SOURCES) -> list[Group]:
    """Every failed run of the window, grouped by its place; the largest group first."""
    groups: dict[str, Group] = {}
    for source in sources:
        try:
            cases = source(root, since, until)
        except (OSError, ValueError) as error:
            cases = [Case(f"не прочитано: {source.__name__}", str(error)[:120])]
        for case in cases:
            groups.setdefault(case.place, Group(case.place)).cases.append(case)
    return sorted(groups.values(), key=lambda g: (-len(g.cases), -g.hours, g.place))


def hours_text(value: float) -> str:
    return f"{value:.1f}".replace(".", ",") if value else "—"


def section(groups: list[Group], since: float, until: float) -> list[str]:
    head = [SECTION, "", f"Вікно {iso(since)[:10]} → {iso(until)[:10]} (`python3 .claude/hooks/failures.py collect`)."]
    if not groups:
        return [*head, "За тиждень невдалих запусків немає: пропозицій теж немає.", ""]
    total = sum(len(g.cases) for g in groups)
    lead = (f"Випадків {total} у {len(groups)} групах. Три найбільші читає сесія догляду і на кожну кладе пропозицію "
            "з прогнозом (крок 1 `/maintain`).")
    lines = [*head, lead, "", "| місце | випадків | годин | приклади |", "|---|---|---|---|"]
    for g in groups:
        refs = "; ".join(dict.fromkeys(c.ref for c in g.cases))
        lines.append(f"| {g.place} | {len(g.cases)} | {hours_text(g.hours)} | {refs[:300] + ('…' if len(refs) > 300 else '')} |")
    return [*lines, ""]


# ------------------------------------------------------------------ the metrics


def projects(args_projects: list[Path] | None, root: Path) -> list[Path]:
    if args_projects:
        return [p.expanduser().resolve() for p in args_projects]
    listed = []
    if PROJECTS_FILE.is_file():
        listed = [Path(line.strip()).expanduser() for line in PROJECTS_FILE.read_text(encoding="utf-8").splitlines()
                  if line.strip() and not line.lstrip().startswith("#")]
    return list(dict.fromkeys([root.resolve(), *(p.resolve() for p in listed)]))


def metric_critic_rounds(roots: list[Path], since: float, until: float) -> float | None:
    import idle_report
    counts = [n for r in roots for n in idle_report.critic_rounds(r, since, until).get("journey-critic", {}).values()]
    return float(statistics.median(counts)) if len(counts) >= MIN_DATA else None


def metric_cap_stops(roots: list[Path], since: float, until: float) -> float | None:
    found = [cls for r in roots for _w, name, text in blocked_arrivals(r, since, until) if (cls := card_class(name, text))]
    return float(sum(1 for cls in found if cls in ("процес: critic-loop", "процес: seal")))


def metric_tester_share(roots: list[Path], since: float, until: float) -> float | None:
    import testing
    rows = [row for r in roots for row in testing.point_a_rows(r)
            if (when := weekly_metrics.epoch(row.get("utc"))) is not None and since <= when < until]
    return round(100 * sum(1 for row in rows if row.get("decision") == "tester") / len(rows)) if len(rows) >= MIN_DATA else None


def metric_process_cards(roots: list[Path], since: float, until: float) -> float | None:
    cards = [(name, text) for r in roots for _w, name, text in blocked_arrivals(r, since, until) if "rule-proposal" not in name]
    if len(cards) < MIN_DATA:
        return None
    return round(100 * sum(1 for name, text in cards if card_class(name, text)) / len(cards))


def metric_silent_promises(roots: list[Path], since: float, until: float) -> float | None:
    import turn_promise
    from session_watchdog import transcripts_dir

    counted = [turn_promise.silent_promises(transcripts_dir(r), since, until) for r in roots]
    return float(sum(silent for _ends, silent in counted)) if sum(ends for ends, _silent in counted) else None


def _owner_stops(roots: list[Path], since: float, until: float) -> list[str] | None:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "unattended"))
    import owner_question
    from session_watchdog import transcripts_dir

    dirs = [transcripts_dir(r) for r in roots]
    if not any(d.is_dir() for d in dirs):
        return None
    return [text for d in dirs for text in owner_question.reached_owner(d, since, until)]


def metric_unreasoned_stops(roots: list[Path], since: float, until: float) -> float | None:
    import owner_question
    stops = _owner_stops(roots, since, until)
    return None if stops is None else float(sum(1 for text in stops if not owner_question.REASON_TAG.search(text)))


def metric_coded_stops(roots: list[Path], since: float, until: float) -> float | None:
    import owner_question
    stops = _owner_stops(roots, since, until)
    return None if stops is None else float(sum(1 for text in stops if owner_question.bare_codes(owner_question._closing(text))))


METRICS: dict[str, Callable[[list[Path], float, float], float | None]] = {
    "critic-rounds": metric_critic_rounds, "cap-stops": metric_cap_stops,
    "tester-share": metric_tester_share, "process-cards": metric_process_cards,
    "silent-promises": metric_silent_promises, "unreasoned-stops": metric_unreasoned_stops,
    "coded-stops": metric_coded_stops,
}


def number_text(value: float | None) -> str:
    return "—" if value is None else f"{value:g}"


# ------------------------------------------------------------------ the journal of forecasts


@dataclass
class Forecast:
    task: str
    command: str
    was: float
    will: float
    source: str

    def kept(self, value: float) -> bool:
        return value <= self.will if self.will <= self.was else value >= self.will


def as_number(text: str) -> float:
    return float(text.replace(",", "."))


def forecast_lines(root: Path) -> list[tuple[str, str, str]]:
    """(task, the text after «Прогноз:», source) of every forecast line: tasks/done/*/{report,task}.md, then the journal."""
    found = []
    for path in sorted((root / "tasks/done").glob("*/*.md")):
        if path.name in ("report.md", "task.md"):
            found += [(path.parent.name, m.group("rest"), str(path.relative_to(root)))
                      for m in FORECAST_LINE.finditer(path.read_text(encoding="utf-8", errors="replace"))]
    journal = root / JOURNAL_REL
    found += [(m.group("task"), m.group("rest"), str(JOURNAL_REL))
              for m in FORECAST_LINE.finditer(journal.read_text(encoding="utf-8") if journal.is_file() else "") if m.group("task")]
    return found


def forecasts(root: Path) -> tuple[list[Forecast], list[tuple[str, str, str]]]:
    """(the forecasts, one per (task, command); the lines not in the form `<command> <was> → <will be>` — never run)."""
    found: dict[tuple[str, str], Forecast] = {}
    unreadable = []
    for task, rest, source in forecast_lines(root):
        m = FORECAST.match(rest)
        if not m:
            unreadable.append((task, rest, source))
            continue
        f = Forecast(task, " ".join(m.group("cmd").split()), as_number(m.group("was")), as_number(m.group("will")), source)
        found.setdefault((f.task, f.command), f)
    return list(found.values()), unreadable


def release_of(root: Path, task: str) -> tuple[str, float] | None:
    """(tag, its date) of the first `v*` tag holding the commit that put the task into done/; None — not released yet."""
    commit = git(root, "log", "-1", "--format=%H", "--diff-filter=A", "--", f"tasks/done/{task}").strip() \
        or git(root, "log", "-1", "--format=%H", "--", f"tasks/done/{task}").strip()
    if not commit:
        return None
    tags = [t for t in git(root, "tag", "--contains", commit, "--sort=creatordate").splitlines() if t.startswith("v")]
    if not tags:
        return None
    stamp = git(root, "for-each-ref", "--format=%(creatordate:unix)", f"refs/tags/{tags[0]}").strip()
    return (tags[0], float(stamp)) if stamp.isdigit() else None


def run_command(root: Path, command: str, since: float, until: float) -> tuple[float | None, str]:
    """(the number, '' or why there is none). Only `python3 .claude/…py` is run, never through a shell."""
    if not ALLOWED_COMMAND.match(command):
        return None, "команда не `python3 .claude/…`: не запускаю"
    argv = [*shlex.split(command), "--from", iso(since), "--to", iso(until)]
    try:
        done = subprocess.run(argv, cwd=root, capture_output=True, text=True, check=False, timeout=COMMAND_TIMEOUT_S)
    except (OSError, subprocess.SubprocessError) as error:
        return None, f"не запустилась: {error}"
    last = (done.stdout.strip().splitlines() or [""])[-1]
    m = NUMBER.search(last)
    if done.returncode == EXIT_NO_DATA or (done.returncode == 0 and not m):
        return None, "мало даних"
    if done.returncode != 0 or m is None:
        return None, f"exit {done.returncode}: {(done.stderr.strip().splitlines() or [''])[-1][:160]}"
    return as_number(m.group(1)), ""


@dataclass
class Check:
    week: int
    value: float | None
    why: str
    kept: bool | None

    def text(self) -> str:
        if self.kept is None:
            return f"тиждень {self.week}: не з'ясовано ({self.why})"
        return f"тиждень {self.week}: {number_text(self.value)} — {'справдився' if self.kept else 'не справдився'}"


Runner = Callable[[Path, str, float, float], tuple[float | None, str]]


def checks(root: Path, f: Forecast, released: float, now: float, run: Runner = run_command) -> list[Check]:
    """The checks whose week is over: week 1 = the seven days after the release, week 2 = the seven after that."""
    out = []
    for week in (1, 2):
        start, end = released + (week - 1) * WEEK, released + week * WEEK
        if end > now:
            break
        value, why = run(root, f.command, start, end)
        out.append(Check(week, value, why, None if value is None else f.kept(value)))
    return out


@dataclass
class Entry:
    forecast: Forecast
    release: tuple[str, float] | None
    checks: list[Check]

    @property
    def failed_twice(self) -> bool:
        return len(self.checks) == 2 and all(c.kept is False for c in self.checks)


Unreadable = list[tuple[str, str, str]]


def journal(root: Path, now: float, run: Runner = run_command) -> tuple[list[Entry], Unreadable]:
    entries = []
    found, unreadable = forecasts(root)
    for f in found:
        release = release_of(root, f.task)
        entries.append(Entry(f, release, checks(root, f, release[1], now, run) if release else []))
    return entries, unreadable


def unreadable_lines(unreadable: Unreadable) -> list[str]:
    if not unreadable:
        return []
    return ["", ("Рядки `Прогноз:` не у формі `<команда> <було> → <стане>` — перевірити їх неможливо, і команду з них журнал "
                 "не запускає. Переписати кожен у цій формі, з командою, що друкує одне число, — пропозиція:"),
            *[f"- {task} (`{source}`): {rest[:200]}{'…' if len(rest) > 200 else ''}" for task, rest, source in unreadable]]


def last_verdict(e: Entry) -> bool | None:
    """Kept or not by the latest check that printed a number; None — no such check yet."""
    return next((c.kept for c in reversed(e.checks) if c.kept is not None), None)


def forecasts_section(entries: list[Entry], unreadable: Unreadable | None = None) -> list[str]:
    lines = [FORECASTS_SECTION, "", ("Журнал прогнозів (`python3 .claude/hooks/failures.py forecasts`): рядки `Прогноз:` задач "
             f"у `tasks/done/` і `{JOURNAL_REL}`. Перевірка — через тиждень і через два після релізу, що ніс задачу.")]
    if not entries:
        return [*lines, "", "Прогнозів у журналі немає.", *unreadable_lines(unreadable or []), ""]
    lines += ["", "| задача | команда | було → стане | реліз | перевірки |", "|---|---|---|---|---|"]
    for e in entries:
        f = e.forecast
        release = f"{e.release[0]} ({iso(e.release[1])[:10]})" if e.release else "ще не в релізі"
        done = "; ".join(c.text() for c in e.checks) or ("чекає першого тижня" if e.release else "—")
        lines.append(f"| {f.task} | `{f.command}` | {f.was:g} → {f.will:g} | {release} | {done} |")
    failed = [e for e in entries if e.failed_twice]
    judged = [kept for e in entries if (kept := last_verdict(e)) is not None]
    lines += ["", f"Справдилось (за останньою перевіркою з числом): {sum(judged)} з {len(judged)}."]
    lines += [f"Не справдився двічі: {len(failed)}" + (" — пропозиція «відкотити або переробити» на кожен." if failed else ".")]
    return [*lines, *unreadable_lines(unreadable or []), ""]


def rollback_text(e: Entry) -> tuple[str, str, str, str]:
    """(key, title, what, do) of the proposal for a forecast both weeks failed."""
    f = e.forecast
    numbers = "; ".join(c.text() for c in e.checks)
    what = (f"Задача {f.task} обіцяла: `{f.command}` {f.was:g} → {f.will:g} (джерело: `{f.source}`). Реліз "
            f"{e.release[0] if e.release else '?'}. Обидва тижні після релізу прогноз не справдився: {numbers}.")
    do = ("Власник вирішує: відкотити зміну задачі або переробити її. Для переробки — нова пропозиція з новим прогнозом "
          "і командою, що його друкує; без власника нічого не відкочувати (Article 7).")
    return f"forecast-{f.task}", f"Відкотити або переробити {f.task}: прогноз не справдився двічі", what, do


def propose(root: Path, entries: list[Entry]) -> list[Path]:
    """Put a «відкотити або переробити» item into tasks/proposed/ for every forecast both weeks failed; keyed by the task, so
    an item already on the board is not written again."""
    if not (root / "tasks").is_dir():
        return []
    import board
    b = board.Board(root / "tasks")
    written = []
    for e in entries:
        if e.failed_twice:
            key, title, what, do = rollback_text(e)
            path = board.open_item(b, "proposed", title, what, do=do, key=key, source="failures.py propose")
            if path is not None:
                written.append(path)
    return written


# ------------------------------------------------------------------ replay


def replay(roots: list[Path], since: float, until: float, collector: Callable[[Path, float, float], list[Group]] = collect) -> str:
    """The groups of every project week by week: a markdown table, the largest groups of the whole span first."""
    weeks = []
    start = since
    while start < until:
        weeks.append((start, min(start + WEEK, until)))
        start += WEEK
    rows: dict[tuple[str, str], list[int]] = {}
    for root in roots:
        for i, (a, b) in enumerate(weeks):
            for g in collector(root, a, b):
                rows.setdefault((root.name, g.place), [0] * len(weeks))[i] = len(g.cases)
    head = "| проєкт | місце | " + " | ".join(iso(a)[5:10] for a, _ in weeks) + " | усього |"
    lines = [head, "|" + "---|" * (len(weeks) + 3)]
    for (name, place), counts in sorted(rows.items(), key=lambda kv: (kv[0][0], -sum(kv[1]))):
        lines.append(f"| {name} | {place} | " + " | ".join(str(n) for n in counts) + f" | {sum(counts)} |")
    return "\n".join(lines) if rows else "Невдалих запусків за весь час немає."


# ------------------------------------------------------------------ the command line


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    today = datetime.now(UTC).strftime("%Y-%m-%d")
    p = sub.add_parser("collect")
    p.add_argument("--date", default=today)
    p.add_argument("--days", type=int, default=7)
    p = sub.add_parser("metric")
    p.add_argument("name", choices=sorted(METRICS))
    p.add_argument("--from", dest="since", required=True)
    p.add_argument("--to", dest="until", required=True)
    p.add_argument("--project", type=Path, action="append")
    for name in ("forecasts", "propose"):
        sub.add_parser(name).add_argument("--date", default=None)
    p = sub.add_parser("replay")
    p.add_argument("--from", dest="since", required=True)
    p.add_argument("--to", dest="until", required=True)
    p.add_argument("--project", type=Path, action="append")
    args = parser.parse_args(argv)
    root = budget.project_root()
    if args.command == "collect":
        until = day_end(args.date)
        print("\n".join(section(collect(root, until - args.days * DAY, until), until - args.days * DAY, until)))
        return 0
    if args.command == "metric":
        value = METRICS[args.name](projects(args.project, root), parse_when(args.since), parse_when(args.until))
        print(number_text(value))
        return 0 if value is not None else EXIT_NO_DATA
    if args.command == "replay":
        print(replay(projects(args.project, root), parse_when(args.since), parse_when(args.until)))
        return 0
    now = day_end(args.date) if args.date else datetime.now(UTC).timestamp()
    if args.command == "forecasts":
        print("\n".join(forecasts_section(*journal(root, now))))
        return 0
    for path in propose(root, journal(root, now)[0]):
        print(f"failures: {path.relative_to(root)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
