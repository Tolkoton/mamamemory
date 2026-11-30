---
description: Regular care of a project. Writes the owner's report `.engine/maintain/<date>.md` — outdated and vulnerable dependencies (read-only, with the project's own commands), complexity against the previous report, hot places, what is left in the snapshot "as it was", the open debts of urgent fixes, the lesson queue, task proposals — and ends with the question «Оновити ці N залежностей?» listing patches and minor versions. Updates nothing itself: on the owner's «так» the board runner updates them one at a time, each checked and committed or rolled back. A major version is always a separate task. Removes and tidies nothing, except the memory clean-up when it is due (over 14 days). Usually started by the weekly board task the runner places itself.
---

You are running **/maintain**: the regular care of the project. `$ARGUMENTS` is empty or the path
of the board task that asks for it. Speak the owner's language; the report is written in
Ukrainian by the script.

Maintenance **looks and reports**. Apart from the memory clean-up when it is due (step 2), it does
not remove, tidy, rename or update anything: what is
worth work becomes a task proposal in the report, and the one thing that may follow at once — a
handful of small dependency updates — is done by the board runner on the owner's word, not by
you. Updating the versions of packages is the owner's act, and you never run it. (Adding a package the code
needs is the builder's own call — board 302 — and not this command's business either.)

## 1. The report

```bash
python3 .claude/hooks/maintain.py report
```

It writes `.engine/maintain/<date>.md` and prints its path. Everything in it is measured, not
judged:

- **Dependencies.** What is outdated and by how much — patch, minor, major — and what has known
  vulnerabilities. The script runs the project's own commands, `DEPS_OUTDATED_CMD` and
  `DEPS_AUDIT_CMD` from `.claude/project.env`, exactly as written. Empty — the step is not
  there, and the report says so; do not guess a command and do not install a tool to get one.
  Both must only read. If one of them plainly changes something (an `install`, an `upgrade`, a
  `fix`), do not run the report: that is a question for the owner (step 5).
- **Complexity against the previous report** — the totals `simplifier.py nightly` records:
  code size, functions over the limits, dead code, duplication, unused dependencies.
- **Hot places** — files that change often and hold a function over the complexity limit.
- **The snapshot "as it was"** — how many old failures and findings are left, how many went.
- **The open debts of urgent fixes**, the overdue ones marked.
- **The lesson queue**, and whether the memory is due a clean-up.
- **«Цифри тижня»** (board 506) — the last seven days: tasks closed and the share closed without
  rework, dollars and the owner's minutes a closed task, todo → done and the wait in `blocked/`,
  reverts and urgent fixes, the owner's interventions; lines of code, tests and `.engine/` records
  against the week's start, the full suite's time against the previous report. The same numbers
  for any window: `python3 .claude/hooks/weekly_metrics.py week --date <day>`. Report them as
  they are; the share of green gates is left out on purpose.
- **«Компоненти за 30 днів»** (board 507) — in the first report of a month only: every hook, gate
  check and engine agent with its runs, hours, dollars, what it caught (an artifact changed after
  its block or finding, not only an explanation) and the price of one catch; the list of what
  caught nothing in 30 days; the repeated blocks (one hook or check 3+ times in a row in one
  session) with their message. Switch nothing off and remove nothing (Article 7). When the report
  has a candidate or a repeat, put them to the owner as ONE item:
  `python3 .claude/unattended/board.py open-item --to proposed --title "Лічильник компонентів: кандидати <місяць>" --what "<the text component_metrics.py proposal prints>" --do "Власник вирішує по кожному: лишити, полегшити, вилучити; для повтору — новий текст повідомлення, що каже, що зробити."`.
  The perimeter (block-dangerous.sh, protected paths, permissions) is in the table and never a
  candidate. Any window: `python3 .claude/hooks/component_metrics.py table --from <day> --to <day>`.
- **«Невдалі запуски тижня»** (board 421) — the week's failed runs of this project grouped by the place
  that made them: cards in `blocked/` not for the product (gate escalations, the fuse, process
  questions), three overseer BLOCKs in a row, runner attempts without a commit, `gate-allow`
  markers added, tasks that left `done/`, stalls of the morning idle report (not the ones the owner
  was told of), repeated blocks. Largest first; `python3 .claude/hooks/failures.py collect`. A week
  without one says so in one line, and then there is nothing to propose. Otherwise read the **three
  largest groups** — open the cases they name — and put ONE item on each into `tasks/proposed/`:
  `python3 .claude/unattended/board.py open-item --to proposed --key failures-<date>-<n> --title "…"
  --what "<the group, its cases, the cause you read in them>" --do "<what to change>" --forecast
  "<command> <was> → <will be>"` — the number this cause has a week now, the number after the change,
  and a command (`python3 .claude/…py`, taking `--from`/`--to`, printing one number, `—` and exit 3
  when the data is too thin) that prints it; `failures.py metric` has four. A forecast the journal
  cannot read is refused. The item carries it as a line `Прогноз: …`, and so does the task the owner makes of it.
  The means, in this order: a deterministic check whose message says how to fix it → a script → the
  text of a rule, only when nothing else can. You change nothing yourself — not a rule, not a hook,
  not an agent (Article 7): the owner puts the item into work.
- **«Прогнози»** (board 421) — the journal: every `Прогноз:` line of a task in `tasks/done/` (and
  the older ones in `.engine/forecasts.md`), its release (the first `v*` tag holding the task) and
  two checks, a week and two weeks after it: kept, not kept, or «не з'ясовано» (too little data).
  Both weeks not kept → the report has already put «відкотити або переробити» with both numbers
  into `tasks/proposed/` (`failures.py propose`, keyed: never twice). A `Прогноз:` line not in the
  form `<command> <was> → <will be>` is listed and never run.
- **Task proposals** — everything above that is worth work, one line each.

Read the report. Add proposals of your own under «Пропозиції задач» only where a number in the
report supports them, and say which. Do not act on any of them: a sharp growth of complexity is
a reason to *propose* calling the simplifier, a finding of dead code is a proposal, an overdue
debt is a proposal. The owner turns a proposal into a task.

## 2. The memory clean-up, when it is due

The report's line «прибирання пам'яті: час — …» (and the printed `MEMORY CLEAN-UP DUE`) means it is
due: over 14 days since the last one, or over 30 candidates in the lesson queue. Then this maintenance
does it — not a proposal (board 420): the reminder at session start is only the fallback for a week
the maintenance did not run.

1. Triage the whole queue: `python3 .claude/hooks/lesson_queue.py list`, and `resolve` each candidate
   by its rules — a lesson that looks like a rule goes `--to rule` (the owner decides; never `promote`).
2. Prune `.engine/overseer/MEMORY.md` by its citation-or-prune rule and Pass 3 of
   `.claude/skills/self-learning-orchestrator/triggers/periodic-maintenance.md`: an entry citing fewer
   than two ledger entries (in `ledger.md` or `.engine/journal/ledger/`), an entry whose code is gone,
   an entry already said by a rule or a doc — goes; two entries saying one thing become one.
3. `.engine/rules.md` is the owner's (Article 7): do not edit it. A rule that never bites becomes a
   task proposal with the evidence.
4. `python3 .claude/hooks/lesson_queue.py cleanup-done`, and in `report.md`: what went and why, what stayed.

## 3. The updates the owner may approve

When something may be updated, the script also writes `.engine/maintain/updates.json`: the
patches and minor versions, nothing else. The class is computed from the two version numbers —
the first number differs: major; a `0.x` whose second number differs: major too; a version that
is not plain numbers: unknown. **A major or an unknown version never enters the list**: each is a
task proposal of its own, because there somebody has to read what was broken on purpose. Do not
edit `updates.json` by hand — not to add one, not to drop one.

## 4. The question that ends the maintenance

```bash
python3 .claude/hooks/maintain.py question
```

It prints the question «Оновити ці N залежностей?» with the list, the action line
`Дія runner-а: update-deps <sha256 of updates.json>` and an empty `Відповідь:`. Exit 3 and
nothing printed — there is nothing to update, and no question.

- **On the board:** write the printed text into the task under «Питання до власника» exactly as
  printed, stage the report and `updates.json`, commit them
  (`.claude/unattended/commit_checkpoint.sh`), move the task to `tasks/blocked/` and commit that.
  Leave `Відповідь:` empty and never run `owner_action.py` yourself — it refuses inside a
  session, and the answer is not yours to give.
- **In a session with the owner:** show the list and say that the update is the runner's act:
  the owner answers on the board, or runs the update in their own terminal.

What the owner's «так» sets off, without you: the runner checks that the list is still the one
the owner saw (another sha256 — nothing is updated, and you are asked to put the question
again), that the checks are green before anything is touched, then updates the patches as one
group and every minor version alone. After each: the full gate — lint, types, the full tests,
no worse than the snapshot — and a commit of its own. An update that broke something is rolled
back and written, with the output, to `.engine/maintain/update-result.md`. Any answer other than
the one word «так» is an instruction for you.

## 5. Closing the task

- **Nothing to update:** the task ends with the report — `report.md` in `tasks/done/NNN-…/`
  carries its main points for the owner and the task proposals.
- **The task came back after the action** (the action line is replaced by the runner's note):
  read `.engine/maintain/update-result.md`, check what it says against `git log`, and put it
  into `report.md` — what was updated (with the commits), what was rolled back and the output
  that shows why. Each rolled-back update becomes a task proposal. Do not try the update again
  and do not fix what broke: that is the proposed task.
- **Something only the owner can settle** (a command that does not look read-only, a report the
  script could not write): a question in the task, `tasks/blocked/`.

## What /maintain never does

- It does not install, add, remove or update a package, and does not run `DEPS_UPDATE_CMD`.
- It does not update a major version — not even on «так»: the list cannot hold one.
- It does not delete code, tidy, reformat or rename, and does not start the simplifier's
  removals: its findings go their usual way (`.claude/references/simplifier.md`).
- It does not touch `.engine/baseline.json` or `.engine/debt.md`: it reads them. The lesson queue and
  `.engine/overseer/MEMORY.md` it changes only in the clean-up of step 2, and only when it is due.
- It does not set its own schedule: the weekly task is the runner's (`board.py maintain-task`).
