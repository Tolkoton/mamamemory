#!/usr/bin/env python3
"""The project's stage — internal, or in production with users — and the one seal it changes.

    python3 .claude/hooks/stage.py show                              # the stage and where it was read
    python3 .claude/hooks/stage.py route REVISE REVISE               # what the cold-reader's answers so far call for
    python3 .claude/hooks/stage.py route REVISE ESCALATE:PRODUCT_DECISION   # an ESCALATE carries its category
    python3 .claude/hooks/stage.py route --slug <slug> REVISE×6      # at the cold-reader's cap: decide, or the owner's (board 213)
    python3 .claude/hooks/stage.py exit <slug> --key <slug>:phase<n> [--draft <file>]   # a phase loop's stop / cap
    python3 .claude/hooks/stage.py decide <slug> --where cold|phase<n> --objection … --decision … --cost … --rollback …
    python3 .claude/hooks/stage.py seal <slug> REVISE REVISE PASS    # /plan-slice's seal: the seal itself, or the owner's card

WHY (board 207). Board 314 let /plan-slice seal a slice contract itself after a second technical
CRITIC_REVISE of the cold-reader, with no question to the owner. The owner (2026-11-07): that is
right for their internal projects (thinkhow, mamamemory), and wrong for a project in production
with users — there every change that reaches the users is looked over by the owner first. So the
stage is one line the owner writes, and the planner's seal routes by it.

THE LINE. `.claude/project-stage`: the first line that is not empty and not a `#` comment is
`internal` or `production` (`внутрішній` / `продакшен` read the same). No file → `internal`, the
behaviour before this script. Any other value → `production`: a line the owner wrote and the
script cannot read must not make the agent decide more. The file is in GUARDED_PATTERNS of
protected-path-list.sh: an edit tool and a shell write are refused in a Claude Code session, and
the gate blocks a change of it — only the owner writes it, in their own terminal (or their operator).

WHAT GOES TO THE OWNER in production: `.claude/references/project-stage.md`, the one list.

THE COLD-READER (/plan-slice, «Cold-reader final audit»). `route` takes its answers in order,
each PASS, REVISE or ESCALATE:<category> (the critic's `category`, `CRITIC_` prefix optional),
and prints one word and what to do:
    seal     the last answer is PASS — go on to write the contract and seal it with `seal` below
    rerun    the last is a first or second REVISE, or an ESCALATE of a two-way category
             (DESIGN_FORK, SCOPE_AMENDMENT, ADR_RATIFICATION, BLOCKER_CLASSIFICATION) — resolve it
             (for the ESCALATE: the critic's recommendation, an AUTONOMOUS entry in
             .engine/overseer/escalations.md; after a second REVISE that entry too), spawn a NEW
             fresh cold-reader; never OVERSEER_SLICE_AWAITING_OWNER here, in either stage (board 314)
    decide   a sixth objection the agent resolved itself (REVISE or two-way ESCALATE) — the cap — and the door is
             two-way by the facts (cap_exit.py: stage internal, no objection of high weight, no deny-list sign in the
             contract `--slug` names): act on your own recommendation, `stage.py decide`, then seal (board 213; before
             it the cap was a park, and before board 419 a card at the third)
    owner    the last is an ESCALATE the owner decides (proposal 1787): PRODUCT_DECISION, THRESHOLD,
             ONE_WAY (a one-way door of any category — the planner names it so), and a category the
             script cannot read or none at all: attended AskUserQuestion with the critic's options,
             unattended a park — never decided by the agent, in either stage (Article 5). Also the cap when the
             door is not two-way by the facts: production, a high weight, a deny-list sign, no contract named
EXIT (board 213) — a phase loop of /plan-slice that critic_rounds.py ended with `stop` or `cap`: `exit` reads the
loop's open objections (their weights) from critic_rounds.py's ledger and the draft, and prints `decide` or `owner`
the same way. DECIDE writes the AUTONOMOUS entry (`cap_exit.py`, «THE ENTRY») and refuses where the route is `owner`.
`seal` refuses a contract one of whose loops ended without a PASS and has no such entry.

`seal` acts on the same answers once the contract is written: a PASS with nothing before it is
sealed in both stages; a PASS after an objection is sealed by the agent in `internal` and, in
`production`, is not sealed — a card goes to tasks/blocked/ with the owner's question and the
action line `reseal-contract <slug> <sha256>`, whose «так» the runner turns into the seal.

Exit status: 0 the route / the seal or the card was written; 3 the answers do not end in PASS
(`seal`), or the contract is sealed already, or no card could be written; 2 usage.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

STAGE_FILE = Path(".claude") / "project-stage"
INTERNAL, PRODUCTION = "internal", "production"
SPELLINGS = {"internal": INTERNAL, "внутрішній": INTERNAL, "production": PRODUCTION, "продакшен": PRODUCTION}
VERDICTS = ("PASS", "REVISE")
ESCALATE = "ESCALATE"
# The critic's classifier (.claude/agents/slice-planner-critic.md, «Escalation») and the two words the planner adds:
# what the owner decides, and what is a two-way door the agent decides and logs. Anything else is read as the owner's.
OWNER_CATEGORIES = ("PRODUCT_DECISION", "THRESHOLD", "ONE_WAY")
TWO_WAY_CATEGORIES = ("DESIGN_FORK", "SCOPE_AMENDMENT", "ADR_RATIFICATION", "BLOCKER_CLASSIFICATION")
# Board 419: six, not three. mamamemory 1701, 1707 and 1711 parked at the third technical objection, each a new real defect,
# and the owner answered «ще одна свіжа перевірка» every time; critic_rounds.py's slice-cold loop goes to twice its cap too.
MAX_REVISE = 6
EXIT_OK, EXIT_USAGE, EXIT_REFUSED = 0, 2, 3


def project_root() -> Path:
    given = os.environ.get("CLAUDE_PROJECT_DIR", "").strip()
    if given and Path(given).is_dir():
        return Path(given).resolve()
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=False)
    return Path(top.stdout.strip()).resolve() if top.returncode == 0 and top.stdout.strip() else Path.cwd()


def read_stage(root: Path) -> tuple[str, str]:
    """(stage, where it came from). No file or no value line → internal; an unknown value → production."""
    path = root / STAGE_FILE
    if not path.is_file():
        return INTERNAL, f"no {STAGE_FILE.as_posix()}: internal by default"
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if line:
            known = SPELLINGS.get(line.lower())
            if known:
                return known, f"{STAGE_FILE.as_posix()}: {line}"
            return PRODUCTION, f"{STAGE_FILE.as_posix()}: unknown value «{line}», read as production"
    return INTERNAL, f"{STAGE_FILE.as_posix()} has no value line: internal by default"


def category(answer: str) -> str | None:
    """The category of an ESCALATE answer (`ESCALATE:<category>`, "" when none was given); None for PASS / REVISE."""
    head, _, rest = answer.partition(":")
    return rest if head == ESCALATE else None


def owner_decides(answer: str) -> bool:
    """An ESCALATE the owner decides: a product decision, a threshold, a one-way door, or a category not read."""
    found = category(answer)
    return found is not None and found not in TWO_WAY_CATEGORIES


def weight(answer: str) -> str:
    """The weight of a REVISE (`REVISE:<weight>`, critic_rounds.py's HIGH_WEIGHT or `—`); "" for anything else."""
    head, _, rest = answer.partition(":")
    return rest if head == "REVISE" else ""


def at_cap(answers: list[str]) -> bool:
    resolved = [a for a in answers if a.partition(":")[0] == "REVISE" or category(a) in TWO_WAY_CATEGORIES]
    return len(resolved) >= MAX_REVISE


def route(answers: list[str]) -> str:
    """What the cold-reader's answers so far call for: seal, rerun, exit (the cap: `cap_route` decides) or owner."""
    if answers and answers[-1] == "PASS":
        return "seal"
    if answers and owner_decides(answers[-1]):
        return "owner"
    return "exit" if at_cap(answers) else "rerun"


def hooks_module(name: str) -> Any:
    folder = str(Path(__file__).resolve().parent)
    if folder not in sys.path:
        sys.path.insert(0, folder)
    return __import__(name)


def contract_path(root: Path, slug: str, draft: str | None) -> Path:
    path = Path(draft) if draft else Path(".engine") / "slices" / f"{slug}.md"
    return path if path.is_absolute() else root / path


def loop_weights(root: Path, kind: str, key: str) -> tuple[str | None, list[str]]:
    """(the route critic_rounds.py recorded last, the weights of the objections still open) for one loop."""
    rounds = hooks_module("critic_rounds")
    file = rounds.folder(root, kind, key) / "state.json"
    if not file.is_file():
        return None, []
    import json

    state = json.loads(file.read_text(encoding="utf-8"))
    return state.get("route"), [o.get("weight", "") for o in rounds.open_items(state)]


def cap_route(root: Path, slug: str | None, draft: str | None, weights: list[str]) -> tuple[str, list[str]]:
    """decide or owner at a cap (board 213): cap_exit.py's reading of the stage, the weights and the contract."""
    stage, _ = read_stage(root)
    contract = contract_path(root, slug, draft) if slug else None
    word, why = hooks_module("cap_exit").route(stage, contract, weights)
    return str(word), list(why)


def seal_decision(stage: str, answers: list[str]) -> str:
    """For answers that end in PASS: `seal` (the agent seals) or `owner` (a card for the owner)."""
    return "owner" if stage == PRODUCTION and any(a != "PASS" for a in answers) else "seal"


ROUTE_TEXT = {
    "seal": "the cold-reader passed: write the contract, then `stage.py seal <slug> <the answers>`",
    "rerun": ("resolve the BLOCKING objection (an ESCALATE of a two-way category: take the critic's recommendation and "
              "append an AUTONOMOUS entry with its cost-to-reverse to .engine/overseer/escalations.md) and spawn a NEW fresh "
              "cold-reader; after a second REVISE append an AUTONOMOUS entry first. No OVERSEER_SLICE_AWAITING_OWNER here "
              "(board 314)"),
    "decide": ("the loop ended without a PASS and the door is two-way by the facts (board 213): act on your own "
               "recommendation for every open objection, then `stage.py decide <slug> --where <cold|phase<n>> --objection … "
               "--decision … --cost … --rollback …` (the AUTONOMOUS entry — with none there is no seal), and go on: the "
               "next phase, or write the contract and `stage.py seal`. No AskUserQuestion, no card, no "
               "OVERSEER_SLICE_AWAITING_OWNER; a follow-up worth doing goes to `board.py open-item --to proposed`"),
    "owner": ("the owner decides this ESCALATE (a product decision, a threshold, a one-way door, or a category not read; "
              "Article 5) — never the agent: attended, AskUserQuestion with the critic's question, options and "
              "recommendation verbatim, then a NEW fresh cold-reader; unattended, park it — `board.py open-item --to "
              "blocked` with the same, the slice `CONTRACT PARKED — owner decision` in .engine/PROGRESS.md, and take the "
              "next slice the DAG lets start"),
}


def board_module() -> Any:
    """board.py (the one reader of tasks/), or None where the engine was installed without it."""
    folder = Path(__file__).resolve().parent.parent / "unattended"
    if not (folder / "board.py").is_file():
        return None
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))
    import board

    return board


def owner_card(root: Path, slug: str, answers: list[str]) -> Path | None:
    """The production card: the question, the action line reseal-contract, an empty answer."""
    board = board_module()
    if board is None:
        return None
    contract = f".engine/slices/{slug}.md"
    question = (f"Slice contract `{contract}` готовий, але не запечатаний: проєкт у стадії production, а cold-reader "
                f"critic-а відповів {' → '.join(answers)}. Перегляньте контракт (і записи AUTONOMOUS у "
                "`.engine/overseer/escalations.md`, якщо вони є). Запечатати його таким, як він є? Варіанти: «так» — "
                "runner запечатає саме цей текст, і slice піде в роботу; інша відповідь — вказівка агентові, що змінити. "
                "Порада: «так», якщо Goal і Exit criterion кажуть те, чого ви хочете.")
    card: Path | None = board.open_item(board.Board(root / "tasks"), "blocked", f"Перегляд slice contract {slug} перед печаткою",
                                        f"Стадія проєкту production (`.claude/project-stage`): печатка контракту після зауважень critic-а — "
                                        f"ваша (board 207, `.claude/references/project-stage.md`). Контракт: `{contract}`.",
                                        question=question, key=f"stage-seal-{slug}", source="stage.py", reason="decision")
    if card is None:
        return None
    text = card.read_text(encoding="utf-8")
    line = board.action_line(root, board.RESEAL_ACTION, slug)
    if line not in text:
        card.write_text(text.replace("\n   Відповідь:\n", f"\n   {line}\n   Відповідь:\n", 1), encoding="utf-8")
    return card


def missing_entries(root: Path, slug: str, answers: list[str]) -> list[str]:
    """The loops of this slice that ended without a PASS and have no AUTONOMOUS entry (board 213)."""
    cap_exit = hooks_module("cap_exit")
    missing = []
    if route(answers) == "exit" and not cap_exit.has_entry(root, slug, "cold"):
        missing.append("cold")
    for n in range(1, 7):
        ended, _ = loop_weights(root, "slice", f"{slug}:phase{n}")
        if ended in ("stop", "cap") and not cap_exit.has_entry(root, slug, f"phase{n}"):
            missing.append(f"phase{n}")
    return missing


def seal(root: Path, slug: str, answers: list[str]) -> int:
    word = route(answers)
    if word == "exit":
        word, why = cap_route(root, slug, None, [weight(a) for a in answers])
        if word == "owner":
            print("REFUSED: the cold-reader's loop ended at its cap and the decision is the owner's (board 213):\n- "
                  + "\n- ".join(why), file=sys.stderr)
            return EXIT_REFUSED
    internal = read_stage(root)[0] == INTERNAL   # in production a loop without a PASS went to the owner, not to an entry
    missing = missing_entries(root, slug, answers) if internal and word in ("seal", "decide") else []
    if missing:
        print(f"REFUSED: no AUTONOMOUS entry for the loop(s) {', '.join(missing)} that ended without a PASS — "
              f"`stage.py decide {slug} --where <loop> …` first (board 213: with no entry there is no seal)", file=sys.stderr)
        return EXIT_REFUSED
    if word not in ("seal", "decide"):
        print(f"REFUSED: the cold-reader's answers {' '.join(answers) or '(none)'} do not end in PASS — "
              f"{ROUTE_TEXT[route(answers)]}", file=sys.stderr)
        return EXIT_REFUSED
    contract = root / ".engine" / "slices" / f"{slug}.md"
    if not contract.is_file():
        print(f"no such contract: {contract}", file=sys.stderr)
        return EXIT_USAGE
    stage, source = read_stage(root)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import contract_fingerprint

    if word == "decide" or seal_decision(stage, answers) == "seal":
        return contract_fingerprint.seal(root, contract.resolve())
    unsettled = contract_fingerprint.acceptance_errors(root, contract.resolve())
    if unsettled:  # board 412: the owner is not asked to seal over criteria nobody ratified
        print("REFUSED: the acceptance criteria are not the owner's (board 412):\n- " + "\n- ".join(unsettled), file=sys.stderr)
        return EXIT_REFUSED
    card = owner_card(root, slug, answers)
    if card is None:
        print(f"REFUSED: stage production ({source}) and no card could be written in tasks/blocked/; "
              "the contract stays unsealed", file=sys.stderr)
        return EXIT_REFUSED
    print(f"NOT SEALED — stage production ({source}): the owner looks the contract over first. "
          f"Card: {card.relative_to(root)}. Mark the slice `CONTRACT PARKED — owner review` in .engine/PROGRESS.md "
          "and take the next slice the DAG lets start.")
    return EXIT_OK


def answers_of(words: list[str]) -> list[str] | None:
    answers = [w.upper().removeprefix("CRITIC_").replace("-", "_") for w in words]
    return answers if all(a in VERDICTS or category(a) is not None or weight(a) for a in answers) else None


CAP_OWNER_TEXT = ("the owner decides (Article 5, board 213) — never the agent: attended, AskUserQuestion with the open "
                  "objections, the options and your recommendation; unattended, park it — `board.py open-item --to blocked "
                  "--reason decision` with the same and the line `Причина зупинки: рішення — <the reasons above>`, the slice "
                  "`CONTRACT PARKED — owner decision` in .engine/PROGRESS.md — and take the next slice the DAG lets start. "
                  "In production after a technical loop the question is the seal itself: «Запечатати таким, як він є?»")


def print_cap(word: str, why: list[str]) -> int:
    if word == "owner":
        print("owner: the loop ended without a PASS and the door is not two-way by the facts (board 213):\n- "
              + "\n- ".join(why) + "\n" + CAP_OWNER_TEXT)
    else:
        print(f"decide: {ROUTE_TEXT['decide']}")
    return EXIT_OK


def cmd_exit(root: Path, argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="stage.py exit")
    parser.add_argument("slug")
    parser.add_argument("--key", required=True, help="the critic_rounds.py key of the loop, e.g. <slug>:phase2")
    parser.add_argument("--kind", default="slice", choices=("slice", "slice-cold"))
    parser.add_argument("--draft", help="the draft the loop read (default .engine/slices/<slug>.md)")
    args = parser.parse_args(argv)
    ended, weights = loop_weights(root, args.kind, args.key)
    if ended not in ("stop", "cap"):
        print(f"REFUSED: critic_rounds.py has no loop {args.kind} {args.key} that ended in stop or cap "
              f"(last route: {ended or 'none'})", file=sys.stderr)
        return EXIT_REFUSED
    return print_cap(*cap_route(root, args.slug, args.draft, weights))


def cmd_decide(root: Path, argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="stage.py decide")
    parser.add_argument("slug")
    parser.add_argument("--where", required=True, help="cold, or phase<n>")
    parser.add_argument("--draft")
    for field in ("objection", "decision", "cost", "rollback"):
        parser.add_argument(f"--{field}", required=True)
    args = parser.parse_args(argv)
    if args.where != "cold" and not (args.where.startswith("phase") and args.where[5:].isdigit()):
        print("stage.py decide: --where is cold or phase<n>", file=sys.stderr)
        return EXIT_USAGE
    if args.where == "cold":
        weights = loop_weights(root, "slice-cold", args.draft or f".engine/slices/{args.slug}.md")[1]
    else:
        weights = loop_weights(root, "slice", f"{args.slug}:{args.where}")[1]
    word, why = cap_route(root, args.slug, args.draft, weights)
    if word == "owner":
        print("REFUSED: not the agent's decision (board 213):\n- " + "\n- ".join(why), file=sys.stderr)
        return EXIT_REFUSED
    if any(not getattr(args, f).strip() for f in ("objection", "decision", "cost", "rollback")):
        print("REFUSED: every field of the entry is needed (objection, decision, cost, rollback)", file=sys.stderr)
        return EXIT_REFUSED
    path = hooks_module("cap_exit").write_entry(root, args.slug, args.where, {
        "objection": args.objection, "decision": args.decision, "cost": args.cost, "rollback": args.rollback})
    print(f"AUTONOMOUS entry exit-{args.slug}-{args.where} appended to {path.relative_to(root)}")
    return EXIT_OK


def main(argv: list[str]) -> int:
    root = project_root()
    if argv[:1] == ["show"] and len(argv) == 1:
        stage, source = read_stage(root)
        print(f"{stage}  ({source})")
        return EXIT_OK
    if argv[:1] == ["route"]:
        rest, slug, draft = argv[1:], None, None
        while rest[:1] in (["--slug"], ["--draft"]) and len(rest) >= 2:
            slug, draft = (rest[1], draft) if rest[0] == "--slug" else (slug, rest[1])
            rest = rest[2:]
        if (answers := answers_of(rest)) is not None:
            verdict = route(answers)
            if verdict == "exit":
                weights = [weight(a) for a in answers]
                if slug:
                    weights += loop_weights(root, "slice-cold", draft or f".engine/slices/{slug}.md")[1]
                return print_cap(*cap_route(root, slug, draft, weights))
            print(f"{verdict}: {ROUTE_TEXT[verdict]}")
            return EXIT_OK
    if argv[:1] == ["exit"]:
        return cmd_exit(root, argv[1:])
    if argv[:1] == ["decide"]:
        return cmd_decide(root, argv[1:])
    if argv[:1] == ["seal"] and len(argv) >= 3 and (answers := answers_of(argv[2:])) is not None:
        return seal(root, argv[1], answers)
    print((__doc__ or "").split("\n\n")[0], file=sys.stderr)
    return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
