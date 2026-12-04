#!/usr/bin/env python3
"""The simplest version first: a more complex design of a product with a model in the loop stands only on a number.

    python3 .claude/hooks/simplest.py check [--record PATH]   # the record, and the design against it; exit 1 on any finding

WHY (board 219; `.claude/references/simplest-version.md`). mamamemory's design — a router of 18 intents,
states, about 30 kinds of question — was approved by reading documents; its first real session gave mama
0 of 10. Nothing asked whether the complexity was needed. Now the simplest version (one model, one direct
API call, the whole conversation in the context, tools, a write only after a «так» the code holds) runs
first on 15–20 of the OWNER's phrases, and a complex design is chosen only when it beats it on those
phrases or the simplest version measurably breaks a named line of the goals.

CHECK reads the record (`.engine/architecture/simplest-version.md`, or --record for a feature's own) and
refuses: a `Вибір:` other than `найпростіша` / `складніша`; fewer than 15 phrases; a phrase not found
verbatim, as a whole quote or line, in the file its `Джерело` names, or a source with no date; a «так»/«ні», a time or a price
missing or not a number; for `складніша`, the complex design's columns unfilled, a `виграш` where it
does not have more «так», an `обмеження` naming no standing G, C or D line of the goals; no
`## Команда і вивід` with the command. And the design against the record: a conversation model or a
router key (`CONVERSATION_INTENTS`, `CONVERSATION_REPLY_KINDS`) with no record, or with a record that
chose `найпростіша` — the complexity was added without the number. On a clean record it prints the line
the owner reads: «так» counts, the median time and the mean price of each version, the choice.

Exit: 0 fine; 1 a finding; 2 usage; 4 nothing to check (no record and no conversation model or router
key). Standard library only.
"""

from __future__ import annotations

import argparse
import re
import statistics
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import goals  # the project root and the goals document's lines: one reading of them

RECORD_REL = ".engine/architecture/simplest-version.md"
MODEL_REL = ".engine/architecture/conversation-model.json"
ENV_REL = ".claude/project.env"
ROUTER_KEYS = ("CONVERSATION_INTENTS", "CONVERSATION_REPLY_KINDS")
EXIT_OK, EXIT_FOUND, EXIT_USAGE, EXIT_NONE = 0, 1, 2, 4
MIN_PHRASES = 15
SIMPLE, COMPLEX = "найпростіша", "складніша"
YES, NO = "так", "ні"
DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
LIMIT_LINE = re.compile(r"^[GCD]\d+$")
EMPTY = {"", "—", "-", "–"}
SPEAKER = re.compile(r"^\**[^\W\d_][\w' -]{0,30}?\**:\**\s+(.+)$")   # a speaker's name, a colon, the saying


@dataclass
class Row:
    number: str
    phrase: str
    source: str
    simple: tuple[str, str, str]
    complex: tuple[str, str, str]


@dataclass
class Record:
    choice: str = ""
    basis: str = ""
    rows: list[Row] = field(default_factory=list)
    has_output: bool = False
    table_error: str = ""


# ------------------------------------------------------------------ reading


def header(text: str, name: str) -> str:
    match = re.search(rf"^{name}:\s*(.*)$", text, re.MULTILINE)
    return match.group(1).strip() if match else ""


def cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def parse(text: str) -> Record:
    record = Record(choice=header(text, "Вибір").lower(), basis=header(text, "Підстава"))
    output = re.search(r"^## Команда і вивід\s*$(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    record.has_output = bool(output and re.search(r"^\$ \S", output.group(1), re.MULTILINE))
    lines = [line for line in text.splitlines() if line.strip().startswith("|")]
    head = next((i for i, line in enumerate(lines) if cells(line)[:2] == ["#", "Фраза"]), None)
    if head is None:
        record.table_error = "no table of phrases (a header row starting «| # | Фраза |»)"
        return record
    names = cells(lines[head])
    want = ("Так/ні", "Час, с", "Ціна, $")
    spots = {n: [i for i, c in enumerate(names) if c == n] for n in (*want, "Джерело")}
    if any(len(spots[n]) != 2 for n in want) or len(spots["Джерело"]) != 1:
        record.table_error = "the table's header is not «# | Фраза | Джерело | Найпростіша | Так/ні | Час, с | Ціна, $ | Складніша | Так/ні | Час, с | Ціна, $»"
        return record
    for line in lines[head + 1:]:
        row = cells(line)
        if set("".join(row)) <= set("-: "):
            continue
        row += [""] * (len(names) - len(row))
        record.rows.append(Row(row[0], row[1], row[spots["Джерело"][0]], measured(row, spots, 0), measured(row, spots, 1)))
    return record


def measured(row: list[str], spots: dict[str, list[int]], side: int) -> tuple[str, str, str]:
    """One version's «Так/ні», time and price from a row (side 0 the simplest, 1 the complex)."""
    return row[spots["Так/ні"][side]], row[spots["Час, с"][side]], row[spots["Ціна, $"][side]]


def number(value: str) -> float | None:
    try:
        return float(value.replace(",", ".").lstrip("$").strip())
    except ValueError:
        return None


def normal(text: str) -> str:
    text = text.replace("’", "'").replace("ʼ", "'").replace("`", "'")
    return " ".join(text.strip().strip("«»\"").split()).lower()


def utterances(text: str) -> set[str]:
    """What the source holds as whole sayings: every «…» or "…" quote, every line without its list marker, and
    a sample dialog's line without its speaker («Мама: …», "**Owner:** …").
    A phrase must be one of them — a fragment found inside a longer saying («так» inside «так, друге») is not."""
    found = {normal(q) for q in re.findall(r"«([^«»]+)»|\"([^\"]+)\"", text) for q in q if q}
    lines = [re.sub(r"^\s*(?:[-*>]|\d+[.)])\s*", "", line) for line in text.splitlines()]
    found |= {normal(line) for line in lines}
    found |= {normal(m.group(1)) for line in lines if (m := SPEAKER.match(line))}   # «Мама: що в мене сьогодні?»
    return found - {""}


def source_file(root: Path, cell: str) -> Path | None:
    for token in re.split(r"[,\s]+", cell):
        token = token.strip("`()")
        if "/" not in token and "." not in token.rstrip("."):
            continue
        path = (root / token).resolve()
        if path.is_file() and root.resolve() in path.parents:
            return path
    return None


# ------------------------------------------------------------------ checking


def row_errors(root: Path, row: Row, need_complex: bool) -> list[str]:
    where = f"phrase {row.number} («{row.phrase}»)"
    errors = []
    if not DATE.search(row.source):
        errors.append(f"{where}: the source has no date (YYYY-MM-DD) — when the owner said it")
    path = source_file(root, row.source)
    if path is None:
        errors.append(f"{where}: the source names no file of the project that holds the phrase")
    elif normal(row.phrase) not in utterances(path.read_text(encoding="utf-8", errors="replace")):
        errors.append(f"{where}: not found verbatim in {path.relative_to(root.resolve())} as a whole saying (a «…» quote or a line) — "
                      f"the agent does not write the owner's phrases")
    sides = [("the simplest version", row.simple)] + ([("the complex design", row.complex)] if need_complex else [])
    for label, (verdict, seconds, price) in sides:
        if verdict.lower() not in (YES, NO):
            errors.append(f"{where}: {label}'s «Так/ні» is '{verdict}', not «так» or «ні»")
        for name, value in (("time", seconds), ("price", price)):
            if number(value) is None:
                errors.append(f"{where}: {label}'s {name} is '{value}', not a measured number")
    return errors


def yes_count(rows: list[Row], side: str) -> int:
    return sum(1 for r in rows if getattr(r, side)[0].lower() == YES)


def basis_errors(root: Path, record: Record) -> list[str]:
    basis = record.basis.lower()
    if basis.startswith("виграш"):
        simple, complex_ = yes_count(record.rows, "simple"), yes_count(record.rows, "complex")
        if complex_ <= simple:
            return [f"Підстава: виграш — but the complex design has {complex_} «так» against the simplest version's {simple}: it does not win"]
        return []
    if basis.startswith("обмеження"):
        line = record.basis.split()[1].rstrip(".,:;—") if len(record.basis.split()) > 1 else ""
        text = (root / goals.GOALS_REL).read_text(encoding="utf-8") if (root / goals.GOALS_REL).is_file() else ""
        try:
            standing = {k for k, item in goals.items(text).items() if not item.struck}
        except ValueError:
            standing = set()
        if not LIMIT_LINE.match(line) or line not in standing:
            return [f"Підстава: обмеження — '{line}' is no standing G, C or D line of {goals.GOALS_REL}: the constraint the simplest version breaks is a line of the goals"]
        if not re.search(r"\d", record.basis.split(line, 1)[1]):
            return [f"Підстава: обмеження {line} — no measured number: say what the simplest version measured against the line"]
        return []
    return ["Підстава: for «складніша» it is «виграш» or «обмеження <G/C/D line> — <the measured number>»"]


def record_errors(root: Path, rel: str, text: str) -> list[str]:
    record = parse(text)
    errors = []
    if record.choice not in (SIMPLE, COMPLEX):
        errors.append(f"{rel}: «Вибір:» is '{record.choice}', not «{SIMPLE}» or «{COMPLEX}»")
    if not record.has_output:
        errors.append(f"{rel}: no «## Команда і вивід» with the command («$ …») and its output as it came")
    if record.table_error:
        return errors + [f"{rel}: {record.table_error}"]
    if len(record.rows) < MIN_PHRASES:
        errors.append(f"{rel}: {len(record.rows)} phrase(s) — the owner's {MIN_PHRASES}–20 are needed")
    for row in record.rows:
        errors += [f"{rel}: {e}" for e in row_errors(root, row, record.choice == COMPLEX)]
    if record.choice == COMPLEX:
        errors += [f"{rel}: {e}" for e in basis_errors(root, record)]
    return errors


def side_summary(rows: list[Row], side: str) -> str:
    times = [t for r in rows if (t := number(getattr(r, side)[1])) is not None]
    prices = [p for r in rows if (p := number(getattr(r, side)[2])) is not None]
    median = f"{statistics.median(times):.1f} с" if times else "—"
    mean = f"${statistics.mean(prices):.3f}" if prices else "—"
    return f"{yes_count(rows, side)}/{len(rows)} так, медіана {median}, {mean} на фразу"


def summary(text: str) -> str:
    record = parse(text)
    line = f"{SIMPLE}: {side_summary(record.rows, 'simple')}"
    if record.choice == COMPLEX:
        line += f" · {COMPLEX}: {side_summary(record.rows, 'complex')}"
    return f"{line} · вибір: {record.choice} ({record.basis})"


def load_env(root: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    path = root / ENV_REL
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and not line.lstrip().startswith("#"):
                env[key.strip()] = value.strip().strip("'\"")
    return env


def complexity(root: Path) -> str:
    """What makes the design a complex one: the conversation model or a router key; '' when neither."""
    if (root / MODEL_REL).is_file():
        return MODEL_REL
    env = load_env(root)
    return next((f"{k} in {ENV_REL}" for k in ROUTER_KEYS if env.get(k, "").strip()), "")


def chosen(root: Path, rel: str = RECORD_REL) -> str:
    """The record's choice: «найпростіша», «складніша», or '' (no record)."""
    path = root / rel
    return parse(path.read_text(encoding="utf-8")).choice if path.is_file() else ""


def check(root: Path, rel: str = RECORD_REL) -> tuple[int, list[str]]:
    path = root / rel
    added = complexity(root)
    if not path.is_file():
        if not added:
            return EXIT_NONE, []
        return EXIT_FOUND, [(f"{added} is there and {rel} is not: a router, states or intents are proposed only with the "
                             f"simplest version measured beside them (.claude/references/simplest-version.md)")]
    text = path.read_text(encoding="utf-8")
    errors = record_errors(root, rel, text)
    if added and rel == RECORD_REL and parse(text).choice == SIMPLE:
        errors.append(f"{added} is there and {rel} chose «{SIMPLE}»: the complexity was added without the number that chose it")
    return (EXIT_FOUND if errors else EXIT_OK), errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("check", help="the record, and the design against it")
    one.add_argument("--record", default=RECORD_REL, help=f"the record, relative to the project root (default {RECORD_REL})")
    args = parser.parse_args(argv)
    root = goals.project_root()
    if Path(args.record).is_absolute() or ".." in Path(args.record).parts:
        print("simplest.py: --record is a path inside the project, relative to its root", file=sys.stderr)
        return EXIT_USAGE
    code, errors = check(root, args.record)
    if code == EXIT_NONE:
        print(f"no {args.record}, no conversation model and no router key: nothing to check")
        return code
    for line in errors:
        print(f"SIMPLEST: {line}")
    if code == EXIT_OK:
        print(summary((root / args.record).read_text(encoding="utf-8")))
    else:
        print(f"simplest version: {len(errors)} finding(s)")
    return code


if __name__ == "__main__":
    sys.exit(main())
