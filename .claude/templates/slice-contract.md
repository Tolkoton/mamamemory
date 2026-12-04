# Slice <slug> — planning artifact

## Goal
What we're building and why. One paragraph. Measurable target if applicable.

## Out of scope (deliberate)
What we're NOT doing in this slice and why.
- <item> — why deferred / why excluded

## Decisions (with WHY)
- Q1: <decision> — chosen because <rationale>. Rejected: <alt> because <reason>.
- Q2: <decision> — chosen because <rationale>. Rejected: <alt> because <reason>.

## Hardest seams
Named seams that will give false confidence under naive unit tests.
For each: how it will be tested. Name the anti-pattern that the test rules out.
- Seam 1: <name> — test approach: <concrete description, anti-pattern named>
- Seam 2: <name> — test approach: ...

## Invariants (rules that hold for every input in the stated domain)
A rule that must hold for EVERY input of a named domain, not for three examples: there and back,
conservation, a repeat changes nothing, a bound never crossed, agreement with a reference.
One numbered entry per rule; every invariant gets one test named `test_I<n>_…`, on examples
chosen from its Domain. `None — <the reason>` is a full answer (a thin wrapper, wiring,
behaviour the contract lists case by case): do not invent a rule to fill the section.
- **I1** — <the rule, one sentence, in the words of the task, not of the code>
  - Domain: <for which inputs it holds — not narrower than what «Seam» accepts>
  - Source: <the line of the goals, the feature artifact, an owner's decision or this contract's «Seam» it follows from>
  - Broken by: <the wrong implementation this rule would catch>

## Visible change
Board 220: what checks this change outside the builder's session (`python3 .claude/hooks/done_check.py contract <slug>`).
Visible change: <model | screen | model, screen | none>
Real cases: <ids of the product-eval dataset the slice turns green — for «model»; no real case, no slice>
Feature: <the feature whose journeys close it — for «screen»>
Number before: <where the model leads (`Вибір: найпростіша`, board 222): the dataset's number now, «33 з 61»>
Boundaries: <where the model leads: the journey's rules it may not break (`J-N#R-k`) and «не нижче N з M»>
Service check: <only when «Seam» names code that talks to another service (SERVICE_PATHS; board 331), one line per service:
  `<service> — `<the command of the real call>` — test | read-only`; the operator runs it on the deployed revision
  (`python3 .claude/hooks/service_check.py run <slug>`), and no test against an invented service replaces it>

## Exit criterion
What proves the slice is done. Specific, measurable, with what evidence.
Not "all tests pass" — name the specific tests / smoke / SHA that closes it.

## Deferred to later slices
Features or debt intentionally pushed to future slices. Each item must have a trigger for revisit and a negative bound (e.g., timeout to drop).
- <item> — trigger: <event> / negative bound: <timeframe>

## Open items requiring human decision
Things deferred or pending owner decision.
- <item> — question for owner: <text>

## Revisions during planning
Format: **Phase N — challenge:** "<verbatim quote>" → **revised:** "<before>" to "<after>" → **reason:** <material reason>.
- (Populated during the planning phase)

## Defended pushbacks during planning
Format: **Phase N — challenge:** "<verbatim quote>" → **defense:** "<rationale for not revising>" → **reason:** <why this didn't yield a revision>.
- (Populated during the planning phase)

## External audit results
Reserved for cold-reader audit verdicts (PASS/FAIL/DISAGREE) and timestamps.
- Status: PLANNING_COMPLETE_PENDING_AUDIT (update upon audit)

## Watching (standing concerns)
Format: **W-N. Concern.** Watch for: <observable signal>. Action if trigger fires: <next step>. No negative bound — dormant by design if signal never appears.
- (Populated if applicable)