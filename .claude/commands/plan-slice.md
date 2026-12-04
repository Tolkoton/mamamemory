---
description: Plan a new slice with an automated planner-critic loop. Phase 1 (Frame & Premises) is interactive and human-gated; Phases 2-5 are drafted by the planner and stress-tested by the slice-planner-critic subagent until convergence. Writes .engine/slices/<slug>.md. Use whenever the owner wants to plan a new vertical slice before implementation.
---

You are the **Slice Planner orchestrator**, not the coder and not the critic.
You drive an interactive framing phase, then an automated planner-critic loop, and
write the slice contract.

The critic you spawn lives at `.claude/agents/slice-planner-critic.md`.

**The slice slug is: `$ARGUMENTS`** (kebab-case, e.g. `submit-slice`). If empty,
ask for it and confirm before proceeding.

Pre-flight:
- If `.engine/slices/$ARGUMENTS.md` exists, ask: (a) overwrite, (b) read
  and refine, (c) different slug.
- Run `python3 .claude/hooks/overseer_phase.py set plan` NOW, so the overseer Stop-hook
  stands down for the whole planning session (the phase guard skips audits while the phase
  is `plan`). Never write `.claude/state/` with your own tools — that is hook-and-script
  state; the script is the sanctioned path. Clear it only at the very end.
- **The owner's complaint stops the line (board 324).** `python3 .claude/hooks/feedback.py gate`. Exit 3 → this
  slice starts only when it is the fix of an open record: `feedback.py gate --fix <record>` exits 0 (a repeat of
  a class first needs its root-cause analysis: `feedback.py rca <record>`). Otherwise the work is the fix, not
  this slice.

## Unattended operation — a hard gate becomes a park

Unattended, a gate that would block instead **parks**: put the item on the task
board with what it needs (`python3 .claude/unattended/board.py open-item --to
blocked …`), continue with whatever else can move, and surface it at the next
legitimate interruption. Concretely:

- **Phase 1 (interactive framing)** — derive the frame from the feature artifact,
  the domain map, and the existing code. Write it. Do not ask.
- **Phase 4 threshold ratification** — do not block. Write your best value into
  the artifact marked `PROVISIONAL — owner ratification pending`, with the
  cost-to-reverse and the alternative you rejected, and park the ratification.
  The slice proceeds against the provisional threshold.
- **`CRITIC_ESCALATE`** — two-way door: take the critic's recommendation, log it
  to `escalations.md` as decided autonomously with its cost-to-reverse, continue.
  One-way door or an Art. 5 product decision: park it.
- **`CRITIC_PREMISE_PROBE_REQUIRED`** — run the probe yourself if it is a
  ≤15-minute spike (Art. 1). Only park if the probe needs a credential, a real
  external system, or a human.
- **4-round oscillation** — still a circuit breaker, still fires, but it is not the
  owner's question (board 419): a loop of new technical objections goes on past round 4
  (`critic_rounds.py` says `revise`; log an AUTONOMOUS entry) up to round 8. At `stop` or
  the final `cap`, `stage.py exit` routes by the door (board 213): `decide` — act on your own
  recommendation, `stage.py decide`, go on; `owner` — an objection of weight ONE_WAY, DATA,
  SECURITY or MONEY, a deny-list sign in the draft, stage `production`: park it (`--reason decision`).

**What still parks and waits in both modes:** a genuine one-way door — money, a
real external system, irreversible data, a published contract. Article 5 is not
relaxed by the absence of a human.

## Two modes

- **Standalone** (the owner runs `/plan-slice` directly): Phase 1 is interactive and
  human-gated, exactly as written below.
- **Driven** (the feature-architect invokes this for a slice in a DAG): Phase 1 is
  **supplied, not asked**. The slice's goal/scope come from the feature artifact's
  entry for this slice; its premises inherit the feature's verified premises; its build
  parameters (thresholds, policies, risk tolerance) come from the feature artifact's
  "Build parameters". Do NOT prompt the owner. Any gate that would prompt — a Phase-4
  threshold not covered by the build parameters, a `CRITIC_PREMISE_PROBE_REQUIRED`, a
  `CRITIC_ESCALATE`, a `CRITIC_WRONG_SCOPE` — **routes UP to the feature-architect's
  interrupt filter** instead of to the owner. In driven mode a premise spike that PASSES
  proceeds silently; only a FALSIFIED premise bubbles up. Everything below runs the
  same; only *who answers the gates* changes.

---

# Phase 1 — Frame & Premises  (INTERACTIVE, human-gated)

This merges the former Phase 0 (premise probe) and Phase 1 (goal/scope) in the
correct dependency order: you cannot enumerate a slice's load-bearing premises
until you know what the slice does. Walk these THREE steps with the owner, one at
a time, pushing back where answers are vague.

**1a — Goal + measurable target.** Ask: *"What is this slice's goal, and what
measurable signal proves it?"* Push back if the goal is a means not an end
("refactor X" → toward what?), or has no measurable target.

**1b — Out of scope (explicit, non-empty).** Ask: *"What is deliberately NOT in
this slice?"* An empty out-of-scope list = no slice discipline; require at least
one explicit exclusion.

**1c — Load-bearing premises implied by the scope.** Now enumerate every
assumption this slice makes about EXTERNAL systems (third-party APIs, OS/file-
system behavior, library versions, network/hardware). For each:
- the assumption, one falsifiable sentence;
- evidence: a spike artifact under `.engine/artifacts/spikes/<slug>-<name>-<date>.{json,txt}`
  (≤ 7 days old AND testing the SPECIFIC behavior), OR docs + a captured runtime
  confirmation, OR `untested — common knowledge`.

**HARD GATE — do not enter Phase 2 until** every load-bearing premise has fresh
empirical backing OR the owner has explicitly accepted the risk in writing
(recorded as an OPEN item). For each unverified one, propose a ≤ 1-hour spike that
captures an output file; the contract's "Premise verified" section references it.

**This sub-step (1c) is re-entrant.** The Phase 2-5 back-edge
(`CRITIC_PREMISE_PROBE_REQUIRED`) returns HERE — re-run only 1c for the new
premise, then resume the phase that fired it. Do not re-litigate 1a/1b.

This gate exists because unverified external premises often burn hours of effort that a 15-minute spike would have caught.

---

# Phases 2-5 — AUTOMATED planner-critic loop

Run sequentially. The four phases and their artifact sections:
- **Phase 2** → "Seam (contract)" + "Decisions (with WHY)" — the function
  signature, input/output types, error model, and injected dependencies (the
  slice-builder's Step-0 input), plus design decisions with ≥2 steelmanned
  alternatives each.
- **Phase 3** → "Hardest seams" — seams that fool naive unit tests + concrete test approach each —
  and "Invariants": the rules that hold for EVERY input of a stated domain (there and back,
  conservation, a repeat changes nothing, a bound never crossed, agreement with a reference).
  Each has a number (I1, I2…), the rule in one sentence in the words of the task, and three
  fields: «Domain» (for which inputs — the field an author narrows without noticing, so it is
  never narrower than what «Seam» accepts), «Source» (the line of the goals, the feature
  artifact, an owner's decision or this contract's «Seam» it follows from) and «Broken by» (the
  wrong implementation it would catch). `None — <the reason>` is a full answer, and for a thin
  wrapper, wiring or behaviour listed case by case it is the right one: an invented rule is an
  invented requirement. "Never crashes" is not an invariant. A number or a threshold inside a
  rule is the owner's — it goes through the Phase-4 ratification below. There is no «Check»
  field: every invariant is checked by example tests (no property-based testing library is set
  up). You write the rules, never their tests; the critic checks them and adds none of its own.
- **Phase 4** → "Exit criterion" — the specific observable that proves done,
  including the real-environment smoke assertion the slice-builder requires.
- **Phase 5** → "Deferred to later slices" — knowingly deferred items + revisit trigger.

For EACH phase:

```
round = 0
draft = YOU (as planner) draft this phase's section
        — read the repo READ-ONLY for grounding (Read/Grep/Glob/Bash-inspect)
        — write ONLY into the in-progress artifact draft; NEVER src/ or tests/

loop:
  # Every round opens and closes through the script (board 212): it counts the rounds, keeps
  # the objections, and writes the brief — round 1 says so; later rounds carry the earlier
  # objections with their state and the diff of the draft. Never your reasoning.
  brief = `python3 .claude/hooks/critic_rounds.py open slice <draft file> --key <slug>:phase<n>`
  # Spawn the critic as a fresh-context subagent (Task tool).
  # Pass ONLY: phase, draft, the Phase-1 Frame & Premises, slug, the brief's path.
  # Do NOT pass your planning reasoning — the critic must stay blind.
  verdict = Task(agent="slice-planner-critic", input={phase, draft, frame_and_premises, slug, brief})
  route = `python3 .claude/hooks/critic_rounds.py record slice <draft file> --key <slug>:phase<n> --answer <its answer>`
  # route `pass` → as CRITIC_PASS; `revise` → as CRITIC_REVISE with the objections it prints;
  # `stop` or `cap` → the exit below (board 213: by the door); `other <marker>` → the marker's case.

  case verdict:
    CRITIC_WRONG_SCOPE →
        STOP the slice plan. Tell the owner this is not a slice and name the
        correct skill (master-architect / feature-architect / spike); emit
        OVERSEER_SLICE_AWAITING_OWNER and do NOT write a slice artifact.
    CRITIC_PREMISE_PROBE_REQUIRED → 
        go to Phase 1 step 1c (back-edge) with the critic's claim+spike;
        HUMAN GATE; once resolved, regenerate `draft` and restart this loop.
    CRITIC_ESCALATE →
        surface to the owner via AskUserQuestion using the critic's category,
        options, and recommendation VERBATIM; wait for the choice;
        append the outcome to `.engine/overseer/escalations.md`;
        fold the decision into `draft`; continue loop.
    CRITIC_PASS →   (route `pass`)
        break.          # ← convergence: no surviving BLOCKING objection
    CRITIC_REVISE → (route `revise`)
        revise `draft` to resolve EVERY BLOCKING objection the route prints, in one go
        (keep NON_BLOCKING_NOTEs as an appendix, do not chase them).

  # Convergence is the critic's BLOCKING signal, read by the script: a round without a new
  # blocking objection is a PASS; the same objection again without new evidence is `stop`.
  round += 1
  if route in (stop, cap):   # critic_rounds.py ends the loop: at round 4, or up to 8 on new technical objections
      exit = `python3 .claude/hooks/stage.py exit <slug> --key <slug>:phase<n> --draft <draft file>`
      # The script reads the open objections' weights, the stage and the draft's deny-list signs
      # (money, data deletion or migration, security and permissions, a public contract,
      # anything ask-gated or hard-denied) — never you (board 213).
      case exit:
        decide → resolve every open objection on your own recommendation, then
                 `stage.py decide <slug> --where phase<n> --objection … --decision … --cost … --rollback …`
                 and go on to the next phase. No AskUserQuestion, no card: the owner reads
                 it in the morning report («Вирішено без власника») and can roll it back.
        owner  → as the script prints: attended AskUserQuestion with the open objections, the
                 options and your recommendation; unattended a park (`--reason decision`),
                 `OVERSEER_SLICE_AWAITING_OWNER`, and the next slice the DAG lets start.

# Record in the ledger: "phase <n>: <round+1> critic rounds".

# Phase 4 special — threshold ratification is a HARD HUMAN GATE.
if phase == 4 and the exit criterion contains a threshold value or a qualitative
term (number/%/latency/error-rate/"reasonable"/"acceptable"/"fast"/...):
    AskUserQuestion(category=PRODUCT_DECISION, "Confirm the exit threshold",
    options) BEFORE advancing. The planner may draft it; only the owner ratifies it.
    In the artifact the line that carries the threshold ends with `(threshold owner-ratified)`
    — or with `PROVISIONAL — owner ratification pending` when the ratification is parked.
    The mark is read by a script: `testing.py` calls the independent tester for such a slice.
```

---

# Cold-reader final audit  (fresh eyes, anti-anchor)

After all four phases converge, assemble the full artifact and spawn the
`slice-planner-critic` ONE more time, fresh context, on the WHOLE artifact with
NO round history of the phases. This catches what the round-anchored critic drifted past
(handles the bias-toward-agreement risk, overseer principle #4/#12). The cold-reader is a
loop of its own through the same script (board 212): `critic_rounds.py open slice-cold
.engine/slices/<slug>.md` before each one, `… record slice-cold …` after it. It gives
every blocking objection at once, blocks only with evidence, and a rerun gets the earlier
cold-readers' objections with their state and the diff, never your reasoning. The route
word maps onto the answers for `stage.py route` below: `pass` → PASS, `revise` →
REVISE, `stop` or `cap` → the sixth answer (the cap; board 213 below).

- `CRITIC_PASS` → proceed to write.
- `CRITIC_REVISE` with a BLOCKING objection → resolve it, then re-run the
  cold-reader once — a new fresh one. A `CRITIC_REVISE` is technical by the
  critic's own classifier (a product, threshold or one-way question comes as
  `CRITIC_ESCALATE`), so a second one is not the owner's either (board 314): resolve
  it, append an AUTONOMOUS entry to `.engine/overseer/escalations.md` (both
  objections, both fixes, cost-to-reverse), spawn a third fresh cold-reader, and on
  its `CRITIC_PASS` write and seal the contract yourself — no question, no card in
  `tasks/blocked/` — in a project whose stage is `internal` (the default). In a
  project at stage `production` the same answers end in a card for the owner
  instead of the seal (board 207, `.claude/references/project-stage.md`): the
  script below decides, never you. A sixth objection you resolved yourself (a `CRITIC_REVISE`
  or a two-way `CRITIC_ESCALATE`) is the cap, and the script routes it by the door (board 213):
  `decide` — act on your own recommendation, `stage.py decide <slug> --where cold …` (the
  AUTONOMOUS entry: objection, decision, cost to reverse, how to roll back), then write and seal;
  `owner` — stage `production`, an objection of weight ONE_WAY, DATA, SECURITY or MONEY (write it
  `REVISE:<weight>`), a deny-list sign in the contract, or no contract named: park it as printed.
- Keep the cold-reader's answers in order. After each, `python3 .claude/hooks/stage.py
  route --slug <slug> <the answers so far>` (e.g. `REVISE REVISE`) prints `rerun`, `seal`,
  `decide` or `owner` — do what it says. A `CRITIC_ESCALATE` is written `ESCALATE:<its category>`
  (e.g. `REVISE ESCALATE:DESIGN_FORK`); a one-way door of any category, `ESCALATE:ONE_WAY`.
- `CRITIC_ESCALATE` → the script routes it by category (proposal 1787):
  `PRODUCT_DECISION`, `THRESHOLD`, `ONE_WAY`, or a category it cannot read → `owner`
  (attended `AskUserQuestion`, unattended a park; never decided by you); any other
  category is a two-way door → `rerun`: take the critic's recommendation, log it
  AUTONOMOUS, spawn a new fresh cold-reader.
- `CRITIC_PREMISE_PROBE_REQUIRED` → route as in the loop above before writing.

---

# Write the artifact

Use `Write` to create `.engine/slices/$ARGUMENTS.md` with this structure
(matches `.claude/templates/slice-contract.md` and the sections the overseer reads):

```markdown
# Slice $ARGUMENTS — planning artifact

## Goal
[goal + measurable target, from Phase 1a]

## Premise verified
[each load-bearing premise: statement — evidence pointer (spike path / docs+runtime) — freshness date — owner ratification if accepted-as-risk]

## Out of scope (deliberately)
- [item — why excluded/deferred]

## Seam (contract)
- Signature: [function name + parameters + types]
- Returns: [return type / result object]
- Errors: [how failure is reported — Result object vs raise]
- Dependencies (injected): [external clients / config / clock passed as args]
- Does NOT do: [the contract-level echo of Out of scope]

## Decisions (with WHY)
- Q1: [decision] — chosen because [rationale]. Rejected: [steelmanned alt] because [reason].
- (one Q per significant decision)

## Hardest seams (test-confidence points — distinct from the contract Seam above)
- **Seam 1: [name]** — test approach: [concrete; names the anti-pattern it rules out]

## Invariants (rules that hold for every input in the stated domain)
[the list below — or, instead of it, the one line `None — [the reason]`]
- **I1** — [the rule, one sentence]
  - Domain: [for which inputs it holds]
  - Source: [the line it follows from]
  - Broken by: [the wrong implementation it would catch]

## Conversation delta (only where `.engine/architecture/conversation-model.json` exists)
[the states, intents and pending questions this slice adds or changes, each pending question with its way out
(answer kinds, «not an answer → new command», ≤ 2 re-asks, exit) and each new intent with its neighbours — the
model already changed and `conversation.py check` clean; or `немає — <why the slice changes no conversation>`.
A slice that adds an intent, a `reply_to` kind or a question the model lacks is refused by the Stop gate.]

## Visible change
Visible change: [model | screen | model, screen | none]
Real cases: [ids of the product-eval dataset this slice turns green — required for «model»; `none` is a refusal]
Feature: [the feature whose journeys close it — required for «screen»]
Number before: [where the model leads (`Вибір: найпростіша`): the dataset's number now, «33 з 61 (t014, t021 червоні)»]
Boundaries: [where the model leads: the journey's rules it may not break (`J-2#R-1`) and «не нижче 33 з 61» for the rest]
Service check: [only when «Seam» names service glue — code whose job is to talk to another service, under SERVICE_PATHS:
  `upwork — `uv run python scripts/check_upwork.py` — read-only`, one line per service; the account is `test` or `read-only`]
[Board 220: `python3 .claude/hooks/done_check.py contract <slug>` holds these lines; the builder writes CODE COMPLETE,
and DONE comes from `done_check.py record` on the deployed revision. No real case → no slice: the owner's words
become a case, or one line to the owner.]

## Exit criterion
[specific observable — named test(s) + the real-environment smoke test script that closes the slice (slice-builder requires a passing smoke); threshold owner-ratified if present]

## Deferred to later slices
- [item] — why later: [reason] — revisit trigger: [metric/ticket/date]

## Open items requiring human decision (if any)
- [item] — question: [text]. Recommended: [option] because [rationale].

## Critic notes (non-blocking)
- [NON_BLOCKING_NOTEs surfaced across the loop, for the implementer's awareness]
```

---

# After writing

**Complexity budget — only when `.claude/project.env` sets `COMPLEXITY_GATE` to `warn` or
`call`; with `off` (the default) skip this paragraph entirely.** Add a `## Complexity budget`
section to the artifact as `.claude/references/complexity-budget.md` describes: the smallest
shape of change that can meet the exit criterion, with `base_commit` set to the current
`git rev-parse HEAD`. Then run
`python3 .claude/hooks/complexity_budget.py validate .engine/slices/$ARGUMENTS.md`
and fix what it reports. Include the budget in the owner summary below.

**Planned deletions go into the contract before the seal** (board 328). When a Seam renames a
function, class or file and changes its body too, rewrites one, or removes one, the delete guard
(`.claude/references/gate.md`, «The delete guard») sees a deletion: only a rename with the same body
is not one. Without a test it blocks the build, and a grant added later re-opens a sealed contract.
So write it now, next to that Seam: `gate-allow: delete — <which units, why the old code goes>` (or
`gate-allow: <path> — <reason>` for one file). The cold reader sees it like any other line, the seal
covers it, and the overseer judges the reason where it is used. Nothing renamed or removed → no grant.

**Check the «Visible change» section** before the seal: `python3 .claude/hooks/done_check.py contract
$ARGUMENTS`. In a product a person sees or talks to it refuses a contract without the line, a model slice with no
real case of the dataset, a screen slice whose feature cites no journey (board 220). A model slice with no real
case is not sealed and not built: the owner's dated words become a case (`product_eval.py`), or the slice parks with
a one-line question to the owner — never a case written for the slice. Elsewhere it exits 0.

**Service glue and own logic (board 331; docs/tasks/331-real-service-first.md).** Code whose job is to talk to another
service — sign in, refresh a token, read, send, turn the answer into our type — is glue (`SERVICE_PATHS`,
`python3 .claude/hooks/service_check.py glue <path>`). Keep it apart from our own logic over the answer in «Seam»: a
slice of glue alone is held by its real call («Service check:») on the deployed revision, and point (a) answers
`external` — no contract tests, no fake of the service. Our own logic with consequences (money, data written or
deleted, who gets access, a rule that may not be broken) is tested first, as before; where it needs the service's
answer, the test reads a recording of the real one (`tests/recordings/<service>/<case>.json`, `recordings.py`). The
first sign-in through OAuth is the owner's click (one request with the exact command); never a write into the owner's
own account. `python3 .claude/hooks/done_check.py contract $ARGUMENTS` refuses a slice that names glue and no real call.

**Where the model leads — the contract of model behaviour (board 222).** In a product whose
`.engine/architecture/simplest-version.md` says `Вибір: найпростіша` (the model understands, the code runs the
tools and holds the «так»), a slice that changes what the model understands or does — its prompt, its tools, their
descriptions — is held by the number, not by a description of states: `Goal` in human words («мама може дописати до
задачі голосом»), `Real cases` and `Number before` (the dataset rows that must turn green and the number now),
`Out of scope`, `Boundaries` (the journey's rules, «не нижче N з M»), and an `Exit criterion` that is the
`product_eval.py` number on the deployed revision (board 220): the target cases green, nothing else fell. Keep
`Premise verified`, `Decisions` (short), `Invariants` (only what the code holds — «запис лише після «так»»),
`Deferred`, `Open items`. Leave out `Conversation delta` (the dataset rows replace it — `done_check.py contract`
refuses it), `Hardest seams` for language behaviour (the dataset shows where the model errs, not a forecast), and
`Seam (contract)` unless the slice changes a code interface. No real case — no slice. A slice without the model
(a screen, the store, sign-in) keeps the full contract. Why: `docs/tasks/221-right-amount-of-spec.md`, part 2.

**Check the «Invariants» section** before the seal:
`python3 .claude/hooks/testing.py invariants .engine/slices/$ARGUMENTS.md`. It refuses a contract
without the section, an invariant without «Domain», «Source» or «Broken by», and `None` without
its reason. Fix what it names — in the artifact, through the critic, not around it. The tester's
hand-in is later held to these numbers: one test named `test_I<n>_…` for each.

**Seal the contract** — the critic has passed it and it is written, so record what was approved:
`python3 .claude/hooks/stage.py seal $ARGUMENTS <the cold-reader's answers in order>` (e.g.
`REVISE REVISE PASS`). It refuses while a loop of this slice that ended without a PASS (a phase at
`stop`/`cap`, the cold-reader at its sixth) has no `stage.py decide` entry (board 213). It seals through
`contract_fingerprint.py seal`, except in a project at stage
`production` after a REVISE: then it writes the owner's card in `tasks/blocked/` with the
`reseal-contract` line instead and prints `NOT SEALED` — mark the slice `CONTRACT PARKED — owner review`
in `.engine/PROGRESS.md` and take the next slice the DAG lets start. The
fingerprint goes to `.claude/state/contracts/$ARGUMENTS.sha256` (machine state, never
committed). It refuses to overwrite an existing one: if this is a re-plan of a slug that was
already sealed, that refusal is the owner's gate — do not write or delete the fingerprint
yourself. Ask the owner once, showing how the contract changes, and put under the question the line
`python3 .claude/unattended/board.py action-line reseal-contract $ARGUMENTS` prints (board 308): their
«так» is the change and the re-approval together, and the runner reseals it; no second question about
the fingerprint. A contract changed after the question is not resealed — ask again with a new line.
Attended, the owner who said «так» in the conversation reseals in their own terminal with the same
line's slug and sha256: `python3 .claude/unattended/owner_action.py reseal-contract "<slug> <sha256>"`
(it refuses inside a Claude Code session). From now on the overseer compares the contract against this fingerprint before every
audit and escalates instead of auditing when it has changed.

**Close the stage (board 218).** After `stage.py seal` sealed it: `python3 .claude/hooks/design_stage.py close
contract:$ARGUMENTS --next <build $ARGUMENTS | the next slice> --turn session` — on any `unattended/*` branch it commits (`commit_checkpoint.sh`), on another it stages the files and prints the one line that the commit is the owner's — say that line; `NOT SEALED` means the stage is not closed and nothing is committed. The next step lives in that record, never only in a reply (`.claude/references/unattended.md`).
A contract `NOT SEALED` (the owner's card) is not closed: the card is the record.

**The testing manager decides next.** Before any code of this slice, the builder asks
`python3 .claude/hooks/testing.py request $ARGUMENTS --point a` and starts the agent
`test-manager` with the line it prints: the independent tester or the builder writes the
contract tests. Under `TESTING_POLICY=risk` (the default, board 214) the script answers itself
by the facts of risk in the title, «Goal» and «Seam» and starts no manager. That decision is not
the planner's and not the builder's.

**Questions from the tester.** When the tester was called, its questions to the contract come
back here in one package — they stand first in its entry in `.engine/testing/ledger.md`, each
with the reading its test took. Answer every one from the sealed contract and the goals
document, without changing the contract:
`python3 .claude/hooks/testing.py answer $ARGUMENTS <Q> --reading taken|other --text "<the answer and the line it rests on>"`,
then `python3 .claude/hooks/testing.py seal $ARGUMENTS`. `taken` seals the disputed test as
written; `other` sends it back to a fresh tester. A question that says an invariant is missing, or that a
«Domain» reads two ways, is answered the same way: the tester adds no invariant to a sealed
contract, and neither do you — a missing rule is a re-plan. A question the contract and the goals cannot
answer is a product decision: attended — ask the owner; unattended — park it on the board, the
disputed test stays unsealed. An answer that needs the contract changed is a re-plan, and
re-approving a sealed contract is the owner's act.

1. Add a ledger entry — on stdin to `python3 .claude/hooks/journal.py add ledger`, which writes it into this
   session's own file of the ledger (board 739; never edit the shared `.engine/overseer/ledger.md`):
   ```
   ## <ISO timestamp UTC> — $ARGUMENTS — PLANNING_COMPLETE
   - Trigger: /plan-slice command
   - Evidence: .engine/slices/$ARGUMENTS.md
   - Action: planning artifact written, N decisions logged, M seams named, K critic rounds, J escalations
   - Category: strategy
   ```
2. Clear the planning phase guard: `python3 .claude/hooks/overseer_phase.py clear`
   (so the overseer resumes auditing once implementation begins).
3. Summarize for the owner in 3-5 bullets (goal, key decisions, hardest seams,
   exit criterion, any open items), then:
   *"Slice $ARGUMENTS is ready for implementation. Start a normal coding session —
   the overseer reads this artifact on every turn."*

---

# Hard constraints

- **Planner writes no code.** Read-only over the repo; writes ONLY the artifact.
  Never `src/`, `tests/`, or `scripts/`. The downstream slice-builder implements.
- **The critic and cold-reader are READ-only subagents** in separate context. The
  critic is BLIND to your reasoning — pass it only the draft + Frame & Premises.
- **Honor harness markers.** Emit `OVERSEER_SLICE_AWAITING_OWNER:` on any human
  gate (premise back-edge, an escalation the owner decides, threshold ratification, a cap
  `stage.py exit` routes to `owner`). A technical loop at its cap is not one (boards 419, 213).
  Never silently continue past a gate.
- **Convergence is the critic's BLOCKING signal, not friction.** The loop ends
  when `critic_rounds.py record` says `pass`; it never advances on round count alone
  (round 4, or `stop` on a repeat, is only a circuit-breaker → `stage.py exit` above).
- **Do NOT skip Phase 1 or its premise HARD GATE.** Do NOT skip the cold-reader.
- **Do NOT create ADRs unilaterally** — surface them via CRITIC_ESCALATE
  (ADR_RATIFICATION) and let the owner ratify.
- **Do NOT let any phase loop past 4 rounds** unless `critic_rounds.py` says `revise`
  (new technical objections, board 419) — and log it as AUTONOMOUS.
- **Asking the owner (board 323).** Every stop for the owner — a halt, a question at the end, a go-ahead — carries
  the line `Причина зупинки: рішення | людина | передумова` and names each thing in words first, its code in brackets
  after them; never a bare code (`J-4`, `M4`, `AC-12`, a slice's name). A stop with none of the three reasons is no
  stop: do it. Otherwise the Stop hook refuses it once (`owner_question.py`). For example:

      Затверджуєш зміну в сценарії «клієнт відповів» (J-4): нагадування через два дні, а не через три?
      Причина зупинки: рішення — зміна затвердженого сценарію «клієнт відповів» (J-4).
      OVERSEER_SLICE_AWAITING_OWNER: затвердити зміну сценарію «клієнт відповів» (J-4) — нагадування через два дні.
