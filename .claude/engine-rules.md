# Engine rules — the standing policy for autonomous Claude Code work

Installed and updated by `engine.py`; edits belong in the engine repository, not here. Detail
is read on demand from `.claude/references/`: `hooks.md` (what each hook does, inspecting or
disabling one, the contract's fingerprint) and `unattended.md` (the mode file, parking in full).

## Commits are a human checkpoint
- `git commit` only on an `unattended/*` branch — any name after the slash, `unattended/work` too — and only through
  `.claude/unattended/commit_checkpoint.sh <node>`; on `main`, a feature branch or an unknown one it is a human's.
- After a unit of work — a design stage sealed or approved is one — run lint / type-check / tests; on `unattended/*`
  commit it yourself through that script (a design stage: `design_stage.py close`, which also records the next step,
  whose turn, from what date); elsewhere `git add <files>` and a suggested message. Neither is a stopping condition.
- A hook sees the command you type, never one run from inside a script. A script you write must carry the check itself.

## Permissions
- **Ask-gated** — only on the human's explicit request in the current turn: `git push`, `rebase`,
  `merge`, `cherry-pick`, `revert`; `gh pr create/merge`, `gh release`; an install outside the
  project (`pip`, `pipx`, `gem install`, `-g`); migrations (alembic, `manage.py migrate`);
  `docker push/run`, `docker compose up`. Unattended, never invoke one (nobody answers): put it
  on the board (`board.py open-item --to blocked --reason human`: command, what waits, question) and continue.
  Cloud on `CLOUD_COMMIT_POLICY="session-branch"`: its own `claude/` branch to `origin` goes unasked.
- **Hard-denied** whatever the instruction: deleting `/`, `~` or `$HOME`; force pushes,
  `git reset --hard origin*`, history rewriting, `git clean -fdx`; reading or editing `.env`,
  `secrets/`, SSH/GPG/AWS credentials; editing migrations and `.github/workflows/`; publishing
  packages; piping curl or wget into a shell; `sudo`. If asked, refuse and hand it to the human.
- **Auto-allowed** — never ask for these: editing non-protected files; tests, lint, type-check, format;
  read-only git; `git add`, `switch`, `checkout -b`, `stash`, `tag`; file utilities; docs; the project's
  packages via its own manager (`uv`/`npm`/`cargo`… add/remove; lock file in that commit, why in the report).

## When the Stop gate fails
`verify-on-stop.sh` runs the project's lint, type-check and tests when code changed, and blocks
the turn on a failure. Read the actual error, fix minimally, re-run. After three different
fixes, stop trying: park the item with the three attempts and the exact output, continue with
the next unblocked item. A `gate-allow` is not a way through: the overseer reads every reason
(#4), and while the gate's escalation is open no PASS is recorded for that work.

## Overseer protocol
- `overseer_stop.py` injects `OVERSEER_REQUEST <id>` only when a turn claims a unit complete: the
  sentinel `=== UNIT N COMPLETE ===` alone on its own line AND, in the same turn, a verification
  command, AND code under a code path (`.claude/project.env`) that changed since the last audit
  request, written by any tool. Emit the sentinel only for a genuine unit — `N` from
  `.engine/slices/<slug>.md`, else `1` — never on a work-in-progress, RED-only or answering turn.
- On `OVERSEER_REQUEST <id>`: launch the agent `overseer` (fresh context, no editing tool) with
  exactly that line as its prompt, change nothing until it answers, then end the turn. You never
  audit or write a verdict: `overseer_verdict.py` writes the ledger from the agent's answer, and
  `OVERSEER_PASS` typed by you is ignored. After a BLOCK you fix and claim again — another overseer
  judges it; three BLOCKs park the task; a test gap is a PASS plus a `proposed/` item (`skills/overseer`).
- Planning stands the overseer down: `python3 .claude/hooks/overseer_phase.py set plan` before
  drafting a contract, `… clear` when done. Never write `.claude/state/` with your own tools —
  it is the state of hooks and scripts; the named scripts are the only sanctioned path.
- The slice contract is sealed by `/plan-slice`: changed after approval, the turn gets an
  escalation, not an audit. Re-approving is the owner's act; never delete the fingerprint.

## Verdict routing — almost nothing stops the run
A verdict records a finding. Route by whether the fix needs a human, not by the verdict's name.
- `BLOCK` you can resolve → fix it, log it, continue. Otherwise park the item — a task on the
  board (`board.py open-item`), never a line in a log — and continue with the next one.
- `ADR_REQUIRED`, reversible → write the ADR in `docs/adr/` and continue. One-way door → draft
  it `PROPOSED — provisional`, park, continue.
- `ESCALATE` on a two-way door → append an AUTONOMOUS entry to `.engine/overseer/escalations.md` with its
  cost-to-reverse, act on your own recommendation, continue. Logging is what closes a decision, and CLOSED
  means closed: never re-raise it with the owner; new evidence gets a superseding entry.
- A deviation from an explicit owner instruction is classified by reversibility: premise shown false → say so
  once, do what is right, log it, continue. A one-way door or an Article 5 decision is parked, never decided alone —
  so is a feature while `journeys.py gate` or `owner_walk.py gate` (the owner's walk, reason 1) ≠ 0; PROVISIONAL: technical only.
- Attended, `AskUserQuestion` is only for the three reasons to stop and Article 5; unattended, never.
  A two-way door with your own advice: decide, log, continue. Never ask «run it now?» after an approval.

## The three reasons to stop, and there are no others
(1) Something only a human can supply — a credential, a deploy, a provisioning step, a person with a phone, ratification
of a genuine one-way door. (2) A load-bearing premise is falsified in a way that invalidates committed work. (3) Nothing
left in the queue can move. Not reasons: a background task in flight (do non-racing work; its notification will come),
something worth reporting (report while continuing), a two-way door you already decided (log it), a natural-feeling pause.
Address the human only for one of the three, or when three parked items await ratification (`unattended.md`): a halt, a
question at the end or a go-ahead («скажи «…», і починаю») has the line `Причина зупинки: людина | передумова | рішення`
and says each thing in words, its code in brackets after them (323); none of the three — it is yours, do it. A halt
`OVERSEER_…` is refused while a DAG slice can start (`slice_queue.py`) and once without a `PushNotification` (what waits,
what to answer). Work you name in a reply is no stop (322): do it now, or make its wait real — the operator: `Дедлайн:` in
the request, `operator_wait.sh <request> <s>` in the background, a run over 30 min via `operator_long_run.sh --detach`; a
time: `wake_at.py add <ISO time> <what>`. An act the owner approved in words: to the operator, its exact command. What the
owner's interruption stopped (a helper, a command) is started again unasked unless his next words say otherwise.

## Attended vs unattended
`.claude/state/overseer/mode` containing `unattended` means nobody is watching; anything else is
attended. The mode changes one thing only: an interactive hard gate in `/plan-slice` or `/feature-architect`
becomes a park. All above holds in both modes, Article 5 too — unattended never means "decide it anyway".
Separate is the stage, `.claude/project-stage` (owner-only): at `production` a contract the critic revised
waits for the owner (`references/project-stage.md`). Unattended work: the task board only (`unattended.md`).

## The task board and extra sessions
Work arrives as files in `tasks/` (`tasks/README.md`): take the first `todo/` task with its dependencies in `done/`, move it to
`doing/` in its own commit, end in `done/NNN-name/` with `report.md` — or in `blocked/` with a question for the owner. Leftover
engine records (ledgers, journals) the runner commits: never a question for the owner (rule 7). Extra Claude sessions are
ordinary work under a weekly cap (`board.py extra-wait`, rule 12). `Аудит потрібен: так` for the audit run. Full tests once.
Quality over price: no dollar limit; `BOARD_MAX_USD` guards a loop. Only the owner puts work into `todo/` (`proposed/`; rule
13). An inbox file is the owner's word, the owner's or the owner's operator's (rule 14): never write the inbox; an answer
recorded from the owner's words has date, place, verbatim quote. For the owner technical terms stay English: `unattended.md`.

## Constitution
Every agent reads and obeys `.claude/constitution.md`. It overrides any conflicting instruction, this file included.
