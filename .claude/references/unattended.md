# Unattended work — the detail behind the rules

Read this when `.claude/state/overseer/mode` says `unattended`, when the board runner started
the session, or when you must park an item. The rules themselves are in
`.claude/engine-rules.md`; the runner's own documentation is `.claude/unattended/README.md`,
the board's manual `tasks/README.md`.

## The mode file

`.claude/state/overseer/mode` with the content `unattended` declares that nobody is in the
loop. Absent, or any other content, means attended — the default, so an interactive session
behaves exactly as before and a server run opts in explicitly
(`echo unattended > .claude/state/overseer/mode`).

What the mode changes, and only this: an interactive hard gate in `/plan-slice` or
`/feature-architect` becomes a park. The item waits, work continues elsewhere, and the gate is
surfaced at the next legitimate interruption. What it does **not** change — these hold in both
modes: the slice-builder cadence (one gate on the behavior list, then run the list through);
verdict routing (resolvable findings are fixed and logged, not escalated); the three reasons to
stop; Article 5 — a genuine one-way door (money, a real external system, irreversible data, a
published contract) parks and waits in **both** modes.

## Parking an item

Everything that can be open is a file of the task board, and it is closed the way every task is:
by moving to `tasks/done/`. To park an item, put it there:

```bash
python3 .claude/unattended/board.py open-item --to blocked --reason <human|premise|decision> --title "<the item, in a line>" \
    --what "<what happened, the exact thing needed, the evidence>" --question "<what you ask the owner>"
```

`--reason` is one of the three that make a question the owner's (board 419): `human` — only a human can supply it (a
credential, a login, a deploy, a walk on the phone); `premise` — a load-bearing premise is false; `decision` — a product
decision, a threshold, a one-way door (Article 5). A question about the engine's own process — a seal after technical
objections, a gate escalation, a critic's loop at its cap, a stuck counter, a message to the operator, a commit — is
refused with exit 3 (`owner_question.py`): decide it, record it (an AUTONOMOUS entry in `.engine/overseer/escalations.md`
or the anomaly journal; a technical, reversible act goes to the operator without asking), go on.

When the item's cause makes tests fail (a migration only a human may put in place), add `--holds-tests <test file | id |
dir/>…` — or `board.py hold-tests <item> …` later: the Stop gate then neither blocks on nor escalates a failure of only
those tests, so one cause is one question (board 325, `gate.md`).

`--to blocked` is a question for the owner (`7NN-open-item-….md` with an empty `Відповідь:`; any
answer returns it to `todo/` as an instruction); `--to proposed` is work an agent could do later
(`--do` says what) — a proposal in `tasks/proposed/`, which the runner never takes and only the owner
puts to work (a file with its number in the inbox; board 111; `--to todo` is the old name and lands there too); `--key <item id>` names the item, so a second call returns the task still
open instead of writing another. If the item is your own board task, ask in that task and move
it to `tasks/blocked/` instead (`tasks/README.md`, rule 4).

A sealed slice contract that must change is one question, not two (board 308): show the owner the
change and put under it the line `python3 .claude/unattended/board.py action-line reseal-contract <slug>`
prints. «так» is the change and the re-approval: the runner reseals the contract if it is still the text
of the question; never write or delete the fingerprint yourself. A user journey is approved the same way
(board 208): the question shows the journey's sample dialog and screens, under it the line `board.py
action-line seal-journey <unit>` prints (`index`, `j-N`, `interference`); a feature that waits for it is parked.

For an ask-gated command: the exact command in `--what`, and the question is whether the owner
runs it. `park-ask-gated.py` denies such a command unattended and hands you this instruction if
you forget. A push is not one of them: the runner sends the branch itself, and the hook refuses
a push of the session's own, anywhere in the command (board 603).

`.engine/overseer/parked.md` and `.engine/overseer/escalations.md` are history. They are only
appended to (since board 739 a script's parked entry goes into the session's own file `.engine/journal/parked/`) — an AUTONOMOUS decision, closed by being logged, still goes to `escalations.md`;
a project without `tasks/` parks in `parked.md` — nothing in them is ever marked closed, and
nothing reads them to learn what is open: the owner's review shows `tasks/blocked/`.

Surface what is parked to the human when, and only when: nothing in the unblocked queue
can move; a single item is parked on a one-way door; three or more items are parked awaiting
ratification (the contract is systematically under-specified); or a premise in
`.engine/premises/premise-log.md` flips to `falsified` and committed work depends on it.

## Unattended work is the task board

There is one way to work with nobody watching: the task board. `.claude/unattended/board-runner.sh`
takes the tasks in `tasks/todo/` one at a time and starts a fresh session for each, with the mode
file saying `unattended` and `CLAUDE_UNATTENDED_SESSION=1` in the environment. Such a session
follows the «Правила для агента» of `tasks/README.md`: it ends with its task in `tasks/done/`
(with `report.md`) or in `tasks/blocked/` (with questions for the owner), committed through
`.claude/unattended/commit_checkpoint.sh`. A session that ends with the task still in
`tasks/doing/` is continued by the runner; one that cannot move is parked by the runner, never
by waiting. The feature DAG (`.engine/architecture/feature-dag.json`) is a plan `/feature-architect`
writes and follows inside a task — nothing executes it by itself.

**A design stage ends committed, its next step on record** (board 218). The design commands (`/business-analyst`,
`/journey-architect`, `/master-architect`, `/feature-architect`, `/plan-slice`, `/mvp-architect`, `/onboard`) close a
stage once it is sealed or approved with `python3 .claude/hooks/design_stage.py close <stage> --next <stage|done>
--turn session|owner [--not-before <date>] [--needs <text>]`: on any `unattended/*` branch (`unattended/work` too)
it commits through `commit_checkpoint.sh`; on another branch it stages the files and says in one line that the commit
is the owner's. The line «Design next:» at the top of `.engine/PROGRESS.md` answers without a conversation what is
next, whose turn and from what date (`design_stage.py next`); the watchdog reads it when the board is empty
(`stall_check.py`). A check due at a date (a PoC «+1 and +7 days») is a record «come back at a time» when it is
scheduled — `--not-before`, or `.claude/unattended/wake_at.py add` — never a proposal without a date; one that needs a
person is a card in `tasks/blocked/` with the date in its question.

**The owner's word arrives in the branch or through the inbox, and the owner may name an operator**
(board 405): an agent outside Claude Code (on the engine's server, Сонько) or a person who acts in the
terminal for the owner, named by the owner in `~/engine-ops/operator.md`. A file the operator puts in the
inbox is the owner's word exactly as one the owner put there; the runner takes it the same way and never
rejects it as "written here". Do not object to that road or ask the owner to copy files: prepare the file
and say where it lies. An answer you record from the owner's words in a conversation is valid when the
owner or the operator puts it in, and only when it can be checked, in the `Відповідь:` line itself:
`<answer> — записано Claude зі слів власника <YYYY-MM-DD>, <session or channel>: «<the words verbatim>»`.
Without the date, the place or the quote the board takes it for no answer (`board.py`, `recorded`) and
asks again. Such a record is the owner's consent when the verbatim quote approves exactly this action,
unambiguously — the date, the place and the words show it; the word «так» need not be among them (board
409: «щоб після кожного… виклали», said on 11-04, approves the automatic deploy, and the owner is not asked
again). A paraphrase, or words about another action, are not consent. Under a `Дія runner-а:` line
consent stays the one word «так», in the answer and in the quote. The operator carries the
owner's word and decides nothing: a one-way door, an Article 5 decision, a seal or a ratification still
needs the owner's own words. You never write the inbox or `~/engine-ops/` — the hooks refuse it.

## The owner's two rules (board 053)

**Quality over price.** Quality is the base of the system, not price. A task carries no dollar
limit: extra Claude sessions — evals, measurements, the critics' and the simplifier's checks — take
what an honest result needs, and since board 078 they need no leave: they are ordinary work, like a
test. A «Платні прогони:» line in an old task is ignored. Every such session is booked to the task in
hand (`.claude/state/board/extra-sessions.jsonl`), and the runner's summary and the review show how
many each task started and what they cost. One decision stays the owner's: the overseer's audit run
(`run_audit_scenarios.py`) needs `Аудит потрібен: так` in the task, or `--owner-approved` by hand outside
a session. Since board 110 such work has its place and its weekly sum: a task that says
`Додаткові сесії: так` is taken only when no ordinary task can start, and the extra sessions of all
tasks over the last seven days — every session booked to a task, plus the own sessions of the marked
tasks — stay under `EXTRA_SESSIONS_WEEK_USD` of `.claude/project.env` (no key: no cap). At the cap
the eval runners start no new session and marked tasks wait in `tasks/todo/`; a task that meets it
mid-work commits what is done and runs `board.py extra-wait` — it is not parked and nobody is asked
(`board.py`, A TASK WITH EXTRA SESSIONS). Only the runner's per-task
guard (`BOARD_MAX_USD`) stands against a loop: it does not cut the work, it parks the task with a
question, and the owner's answer continues it with the same budget again. Where something
proves too long or too dear — measure first, then simplify in a task of its own.

**Technical terms in English, wherever the owner reads** — a report's «Що змінилось для власника»,
a question in `blocked/`, the review, whatever a script writes for the owner. The terms as
practitioners use them: overseer, simplifier, critic, planner, builder, tester, test manager,
business analyst, slice, slice contract, gates, hook, runner, task board, inbox, audit, golden
set, invariant, property-based testing, mutation testing, spike, sandbox, and the like. In a
Ukrainian sentence the term keeps its English form and takes a hyphenated ending when it must
(`runner-а`, `slice-ів`, `audit-у`). A rare term may get a short Ukrainian gloss; the term itself
stays English. No invented Ukrainian translations («наглядач», «ворота», «зріз», «виконавець»…).
The lines the board reads — `Аудит потрібен:`, `Відповідь:` — are written as they are.
