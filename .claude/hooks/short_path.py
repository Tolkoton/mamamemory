#!/usr/bin/env python3
"""The path by risk: may a fix go the short path — code, a test, the deploy and a check on the deployed revision?

    python3 .claude/hooks/short_path.py check <task-or-record> [--base REV]   # 0 the short path; 1 the full path, naming why

WHY (board 222; docs/tasks/221-right-amount-of-spec.md, part 3). mamamemory 2026-11-27: the owner asked for three
screen fixes — the buttons at the bottom, the field, the male voice. J-1 v3 was sealed the same day; the code came on
2026-12-03, six days later, because the fixes waited for a slice in the feature graph beside slices of dozens of
criteria. «A copyedit and a payment-flow change should not have to follow the same process» (Eisele, O'Reilly).

The short path: the code, a test, the deploy and the check on the deployed revision (board 220) — no new version of
the journey for a seal, no journey-critic round, no slice in the feature graph. The overseer and the Stop gate stay.
The journey gets one line in «Зміни» quoting the owner (`journeys.py note j-N <task>`): the words are the approval
(task board rule 14). It is not /hotfix: no urgency, no debt.

CHECK — the short path holds only when all four are true; any one false names itself and leads to the full path:
  1. the words — the task (or the feedback record) has `Слова власника:` (or `Цитата:`) with a date, the place —
     a file of the project — and the owner's words in «»; the quote is found verbatim, as a whole saying, in that
     file (as `simplest.py check` finds the owner's phrases, board 219);
  2. no risk path — no changed file matches the risk paths `testing.py` decides point (a) by: the default list
     (money, user data, sign-in and rights, migrations, backups) and the project's `TESTING_RISK_PATHS`;
  3. no model behaviour — no changed file matches `MODEL_BEHAVIOR_PATHS` (`.claude/project.env`: the prompts and
     the tools of the model). A change of what the model understands goes as a slice measured on the dataset
     (part 2). In a product with a model (a simplest-version record or a conversation model) an empty key is
     itself a refusal: the script cannot tell a prompt from a screen;
  4. nothing new underneath — no dependency manifest or lock, no migration, no new file of the data schema, no
     file of the public API contract (`openapi*`, `*.proto`, `*.graphql`) changed.
The changed files are those since `--base` (default HEAD): committed after it, staged, unstaged and untracked;
the task board and the engine's records (`tasks/`, `.engine/`) are not the fix. No size in lines: the three fixes
were 724 lines with their tests; a large diff on the short path is a signal for the simplifier, not a refusal.

Exit: 0 the short path; 1 the full path (each failed condition named); 2 usage. Standard library only.
"""

from __future__ import annotations

import argparse
import fnmatch
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import goals  # the project root: one reading of it
import simplest  # the owner's sayings in a file, read the same way (board 219)

EXIT_OK, EXIT_FULL, EXIT_USAGE = 0, 1, 2
WORDS_NAMES = ("Слова власника", "Owner's words", "Цитата", "Quote")
DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
QUOTE = re.compile(r"«([^«»]*\S[^«»]*)»")
NOT_THE_FIX = ("tasks/", ".engine/")
MANIFESTS = ("package.json", "package-lock.json", "npm-shrinkwrap.json", "pnpm-lock.yaml", "yarn.lock", "pyproject.toml",
             "uv.lock", "poetry.lock", "requirements*.txt", "pipfile", "pipfile.lock", "cargo.toml", "cargo.lock", "go.mod",
             "go.sum", "gemfile", "gemfile.lock", "composer.json", "composer.lock", "pubspec.yaml", "pubspec.lock")
MIGRATIONS = ("migrations", "migration*", "migrate*", "alembic")
SCHEMA = ("schema*", "*.sql", "*.prisma", "models", "models.py", "entities")
PUBLIC_API = ("openapi*", "swagger*", "*.proto", "*.graphql", "*.gql")


@dataclass
class Words:
    quote: str
    date: str
    place: str


def normal(text: str) -> str:
    return simplest.normal(text)


def owner_words(root: Path, path: Path) -> tuple[Words | None, str]:
    """The owner's words a task (or a feedback record) rests on, found verbatim in their file; (None, why) otherwise."""
    if not path.is_file():
        return None, f"no task file {path}"
    line = goals.field(goals.COMMENT.sub("", path.read_text(encoding="utf-8")), *WORDS_NAMES).strip()
    if not line:
        return None, "1 the words: no `Слова власника: <date>, <the file where it was said>: «<the owner's words>»`"
    quote, date, source = QUOTE.search(line), DATE.search(line), simplest.source_file(root, re.sub(r"[:;](?=\s|$)", " ", QUOTE.sub("", line)))
    if not quote or not date or not source:
        missing = [w for w, ok in (("the words in «»", quote), ("the date", date), ("a file of the project where it was said", source)) if not ok]
        return None, f"1 the words: `Слова власника:` has no {', no '.join(missing)}"
    said = quote.group(1)
    if normal(said) not in simplest.utterances(source.read_text(encoding="utf-8", errors="replace")):
        return None, (f"1 the words: «{said}» is not found verbatim, as a whole saying, in {source.relative_to(root.resolve())} — "
                      "only the owner's own words approve the short path")
    return Words(said, date.group(0), source.relative_to(root.resolve()).as_posix()), ""


def git(root: Path, *args: str) -> list[str]:
    done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=False)
    return [line.strip() for line in done.stdout.splitlines() if line.strip()]


def changed(root: Path, base: str) -> tuple[list[str], set[str]]:
    """(every changed path since `base`, the paths added) — committed, staged, unstaged and untracked."""
    status = git(root, "diff", "--name-status", base) + git(root, "diff", "--cached", "--name-status", base)
    untracked = git(root, "ls-files", "--others", "--exclude-standard")
    paths, added = [*untracked], set(untracked)
    for row in status:
        parts = row.split("\t")
        paths += parts[1:]   # a rename or copy lists its old path too: moving a file out of a risk folder is still touching it
        if parts[0].startswith("A"):
            added.add(parts[-1])
    keep = [p for p in dict.fromkeys(paths) if not p.startswith(NOT_THE_FIX)]
    return keep, {p for p in added if p in keep}


def parts(path: str) -> set[str]:
    low = path.lower()
    return {low, *low.split("/"), *(w for w in re.split(r"[/._-]+", low) if w)}


def hit(path: str, globs: list[str] | tuple[str, ...]) -> str:
    """The first glob matching the path, a folder or file of it, or a word of those; '' when none."""
    found = parts(path)
    return next((g for g in globs if fnmatch.fnmatch(path.lower(), g) or any(fnmatch.fnmatch(p, g) for p in found)), "")


def model_globs(root: Path) -> list[str]:
    raw = simplest.load_env(root).get("MODEL_BEHAVIOR_PATHS", "")
    return [g.strip("'\"").lower() for g in raw.replace(",", " ").split() if g.strip("'\"")]


def has_model(root: Path) -> bool:
    return (root / simplest.RECORD_REL).is_file() or (root / simplest.MODEL_REL).is_file()


def path_errors(root: Path, paths: list[str], added: set[str]) -> list[str]:
    import testing  # the risk paths point (a) is decided by (board 214): one list

    risk, model, errors = testing.risk_globs(simplest.load_env(root)), model_globs(root), []
    if not model and has_model(root):
        errors.append("3 the model: MODEL_BEHAVIOR_PATHS is empty in .claude/project.env, and the product has a model — name its "
                      "prompts and tools first; until then no change can show it leaves them alone")
    for path in paths:
        if hit(path, risk):
            errors.append(f"2 a risk path: {path} matches `{hit(path, risk)}` (money, user data, sign-in and rights — testing.py)")
        if model and hit(path, model):
            errors.append(f"3 the model: {path} matches MODEL_BEHAVIOR_PATHS `{hit(path, model)}` — what the model understands is "
                          "a slice measured on the dataset (board 222, part 2)")
        name = path.lower().rsplit("/", 1)[-1]
        if any(fnmatch.fnmatch(name, g) for g in MANIFESTS):
            errors.append(f"4 nothing new underneath: {path} is a dependency manifest or lock")
        elif hit(path, MIGRATIONS):
            errors.append(f"4 nothing new underneath: {path} is a migration")
        elif path in added and hit(path, SCHEMA):
            errors.append(f"4 nothing new underneath: {path} is a new file of the data schema")
        elif hit(path, PUBLIC_API):
            errors.append(f"4 nothing new underneath: {path} is the public API contract")
    return list(dict.fromkeys(errors))


def check(root: Path, task: Path, base: str) -> tuple[list[str], list[str]]:
    """(why not the short path, the changed paths)."""
    _, problem = owner_words(root, task)
    paths, added = changed(root, base)
    return ([problem] if problem else []) + path_errors(root, paths, added), paths


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("check")
    run.add_argument("task", help="the board task or the feedback record with the owner's words")
    run.add_argument("--base", default="HEAD", help="the revision the fix starts from (default HEAD)")
    args = parser.parse_args(argv)
    root = goals.project_root()
    task = Path(args.task) if Path(args.task).is_absolute() else root / args.task
    if not task.is_file():
        print(f"no such file: {args.task}", file=sys.stderr)
        return EXIT_USAGE
    errors, paths = check(root, task, args.base)
    for error in errors:
        print(f"FULL PATH: {error}")
    if errors:
        print("the full path: the journey, its critic, a slice contract (/plan-slice) — or /owner-feedback for a complaint")
        return EXIT_FULL
    print(f"SHORT PATH: the owner's words found; {len(paths)} changed file(s), none of risk, of the model or new underneath. "
          f"Code, a test, the deploy, the check on the deployed revision (done_check.py); then `journeys.py note j-N {args.task}`")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
