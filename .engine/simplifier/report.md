# Simplifier — findings for the owner

Nothing listed here was removed.

## 2026-11-05T20:36:21Z — requirements, before M4

### confirm (0)

### flag_only (0)

## 2026-11-05T20:36:33Z — architecture, before M4

### confirm (0)

### flag_only (1)
- APPLIED BY THE ARCHITECT `F-a81ae2e0` **.engine/architecture/architecture-map.md:226-237** — duplication: The M2 convention 'Запис плану: один процес на план' restates the rule already given in M2's plain-words bullet at lines 54-58; the only new content is the base32hex event id and the events.list recognition. The M3 plan.py bullet adds a third copy. The repeated server allowlist rule at lines 238-239 duplicates lines 71-72 and 398-400.
  - applied to the plan 2026-11-05T20:36:49Z: конвенцію «Запис плану» скорочено до посилань і нових деталей (base32hex, events.list); дубль правила входу замінено посиланням — nothing is asked of the owner
  - evidence: read .engine/architecture/architecture-map.md:54 запис плану веде лише один процес; read .engine/architecture/architecture-map.md:226 Запис плану: один процес на план; read .engine/architecture/architecture-map.md:238 Сервер пропускає лише мамин акаунт
  - test safety none, reversal risk low, protected false, traces to: G1

## 2026-11-05T21:25:00Z — f1-skeleton architecture, before slices

### confirm (0)

### flag_only (0)

## 2026-11-05T21:25:05Z — f1-skeleton requirements, before slices

### confirm (0)

### flag_only (0)

## 2026-11-07T02:00:29Z — F3 plan — requirements

### confirm (0)

### flag_only (0)

## 2026-11-07T02:00:29Z — F3 plan — architecture

### confirm (0)

### flag_only (1)
- APPLIED BY THE ARCHITECT `F-503b525a` **.engine/architecture/feature/f3-cases-intake.md:99-100** — premature_abstraction: The material record carries both `pending_case: <назва>|null` and `closed_question: bool` for one state, whether a «створити справу?» is still open. No slice in the plan reads `closed_question` apart from `pending_case`: `cases.pending` (line 103), «не треба» (S3, line 87) and the move closing the question (S4, line 93) can all work by setting `pending_case` to null. So the bool could go, and two fields would no longer have to agree.
  - applied to the plan 2026-11-07T02:00:44Z: closed_question dropped from the materials schema; an open question is pending_case set, closed is pending_case null — nothing is asked of the owner
  - evidence: read .engine/architecture/feature/f3-cases-intake.md:99 schema lists both pending_case and closed_question; read .engine/architecture/feature/f3-cases-intake.md:122 the S1 to S3 contract names only `pending_case` and `created` as the waiting state that S3 reads through `cases.pending`; grep .engine/architecture/feature/f3-cases-intake.md:100 'closed_question' appears only in this schema line in the repository (board-runner.sh has an unrelated sweep_closed_questions); judgement  I found no reason written for the bool. One possible reason is keeping the proposed name after «не треба», but no slice reads that name. This is a lead for the owner, not proven redundancy.
  - test safety none, reversal risk low, protected false, traces to: none found for closed_question as a separate field; AC3/AC4 need only an open or closed question per material

## 2026-11-11T23:27:03Z — F4 plan — requirements

### confirm (0)

### flag_only (0)

## 2026-11-11T23:27:03Z — F4 plan — architecture

### confirm (1)
- APPLIED BY THE ARCHITECT `F-e5e6a020` **.engine/architecture/feature/f4-recall-worklog.md:103-108** — verbose_output: The 'Critic notes (appendix)' section can go. It states the same decision three times over: Build parameters lines 29-32 already say there is no record-to-case link and why, lines 33-35 already carry both must-fixes (the intents in ALWAYS/PHRASES/_dispatch and the guide lines), and escalations.md:267-274 already holds the full rationale and closes the decision. Removing it changes no slice, contract or criterion; it only takes out the author's narration of a failed edit.
  - applied to the plan 2026-11-11T23:27:13Z: прибрано розділ Critic notes з плану F4; рішення лишилось у Build parameters і escalations 2026-11-11 — nothing is asked of the owner
  - evidence: read .engine/architecture/feature/f4-recall-worklog.md:29 Build parameters already record the deviation (no link to the case, instrumental case, routing cannot see the catalog, critic's decision, P1) and cite escalations 2026-11-11; read .engine/architecture/feature/f4-recall-worklog.md:33 The must-fix intents (ROUTE_SCHEMA, ALWAYS, PHRASES, _dispatch, routing hint, for clarify) and the guide lines for S1/S3 are already a build parameter; read .engine/overseer/escalations.md:267 The AUTONOMOUS entry repeats the appendix almost word for word, including 'моя правка не застосувалась', and is CLOSED. The escalation log is the place this decision is recorded.; read .claude/commands/feature-architect.md:186 The feature artifact template has no Critic notes section. The appendix is outside the format the slices read.; judgement  Chesterton check: the appendix exists to record why the case_id seam was dropped. That reason lives both in the Build parameters and in the escalation entry, so nothing is lost. The signals given (S-f8fe5b4f, S-b4ba60e6) are about pyproject.toml, which is outside this scope, and are not used here.
  - test safety none, reversal risk low, protected false, traces to: none found (not a template section; the decision traces to escalations 2026-11-11, which already carries it)

### flag_only (0)

## 2026-11-15T11:43:35Z — code, nightly 2026-11-15

### confirm (1)
- `F-c4d6a784` **src/mamamemory/planning/__init__.py:30** — dead_code: The module constant TASK_ID = "t1" is never read anywhere in src, tests or scripts, and the literal "t1" appears nowhere else in src. Removing it changes nothing. It looks like a leftover from the one-task F1 draft, which the module docstring says is now a list.
  - evidence: signal S-cca419b5 vulture: unused variable 'TASK_ID' (60% confidence); grep src/mamamemory/planning/__init__.py:30 'TASK_ID' appears only at its definition across the repository, apart from the maintenance report tasks/done/403-maintain-2026-11-15/report.md:17,36, which already recommends removing it; read src/mamamemory/planning/__init__.py:1-6 the docstring says the F1 single task is now a list of one; no comment explains why the constant should stay
  - test safety characterization_exists, reversal risk low, protected false, traces to: none found

### flag_only (0)

## 2026-11-15T12:53:04Z — f6-tools requirements

### confirm (1)
- `F-cee3c980` **.engine/journeys/J-2-zminyty-chy-vydalyty.md:64-79** — invented_requirement: The right-hand screen in the owner picture shows a batch confirmation («Знайшла 3: … Видалити всі ці 3?» with a single так/ні). No owner statement asks for this, and it contradicts the journey's own decision: one question per match (S6, deviation 1b, AC-6, the Зміни line «кілька — «так» на кожну окремо», and f6-tools.md:13 and :24 «Кілька — по одній»). If that panel were dropped or redrawn as «Видалити «aSXSA» (1 з 3)?», the behaviour the journey and F6 specify would stay the same, and no builder or tester could read a batch-delete screen from it.
  - evidence: read .engine/journeys/J-2-zminyty-chy-vydalyty.md:73 picture panel: «Видалити всі ці 3?» with one pair of так/ні buttons; read .engine/journeys/J-2-zminyty-chy-vydalyty.md:24 S6: «по одній — «Видалити «aSXSA» (1 з 3)?» … після відповіді — наступна»; read .engine/journeys/J-2-zminyty-chy-vydalyty.md:59 AC-6: an «(1 з 3)» question for each match; only those answered «так» are deleted; read .engine/journeys/J-2-zminyty-chy-vydalyty.md:123 owner decision v1: «кілька — «так» на кожну окремо»; read .engine/architecture/feature/f6-tools.md:24 build parameter quoting the owner: «підтвердити видалення кожне». Кілька — по одній; grep .engine/journeys/J-2-zminyty-chy-vydalyty.md:73 «Видалити всі ці» appears nowhere else in the repository; nothing else asks for a batch confirmation; judgement  The panel looks like a leftover from before the owner's per-item decision. The journey is owner-sealed, so changing it is the owner's act.
  - test safety none, reversal risk low, protected false, traces to: none found for the batch confirmation; the owner decision (J-2 Зміни v1, f6-tools.md:24) asks for the opposite

### flag_only (0)

## 2026-11-15T12:53:04Z — f6-tools architecture

### confirm (0)

### flag_only (0)

## 2026-11-18T10:02:55Z — code, nightly 2026-11-18

### confirm (0)

### flag_only (2)
- `F-705b9b74` **src/mamamemory/planning/__init__.py:30** — dead_code: The module constant TASK_ID = "t1" is never read anywhere in code, tests or configuration. Removing it changes no behaviour.
  - evidence: signal S-cca419b5 vulture: unused variable 'TASK_ID' (60% confidence); grep src/mamamemory/planning/__init__.py:30 outside the board reports, 'TASK_ID' appears only at its definition: no use in src, tests or the web JS; read src/mamamemory/planning/__init__.py:30 a bare constant with no comment giving a reason. The neighbouring constants are separate names; grep tasks/done/404-cleanup-2026-11-15/report.md:40 the previous cleanup already proposed removing it (F-c4d6a784, confirm). It is still on disk
  - test safety none, reversal risk low, protected false, traces to: none found
  - validator: confirm -> flag_only: logic with no test protecting it is flagged, not acted on
- `F-91cfce8b` **src/mamamemory/cases/documents.py:26** — dead_code: The Python constant LOGIN_AGAIN is never read. The 'log in again' text is shown by the web client from its own constant in src/mamamemory/web/documents.js:6 (used at line 83 and tested by documents_contract.test.js), so removing the Python copy changes nothing.
  - evidence: signal S-97c1e857 vulture: unused variable 'LOGIN_AGAIN' (60% confidence); grep src/mamamemory/cases/documents.py:26 no Python file in src or tests reads 'LOGIN_AGAIN'. The only other uses are the JS constant and its JS contract test; read src/mamamemory/web/documents.js:6 the JS client defines the same string itself and renders it at line 83. It does not take it from the server; read src/mamamemory/cases/documents.py:22-34 no comment marks it as a mirror of the JS text or as part of a contract
  - test safety none, reversal risk low, protected false, traces to: none found
  - validator: confirm -> flag_only: logic with no test protecting it is flagged, not acted on

## 2026-11-19T12:04:34Z — f7-sign-in architecture

### confirm (0)

### flag_only (1)
- APPLIED BY THE ARCHITECT `F-8ece8478` **.engine/architecture/feature/f7-sign-in.md:111-112** — speculative_slice: The 'again with account chooser' flag that S1 (the tracer bullet) is told to carry in the mm_login cookie has nothing in S1 that sets it, because `/auth/login?again=1` only arrives in S3 (line 131). Its one reader is the S4 page reached by cancelling after a sign-out, a path no J-4 acceptance criterion names. S1 delivers AC-2, AC-3, AC-4, AC-5 and AC-9 the same without it, so the flag can move to S3 or be dropped there (for example, the S4 button links `/auth/login?again=1` itself).
  - applied to the plan 2026-11-19T12:04:42Z: Прапорець «знову з вибором акаунта» перенесено з S1 у S3 (sign-out), де з'являється /auth/login?again=1. — nothing is asked of the owner
  - evidence: read .engine/architecture/feature/f7-sign-in.md:111 S1 contract: the flag rides in mm_login; read .engine/architecture/feature/f7-sign-in.md:131 `/auth/login?again=1` is in S3; judgement  move or simplify, not delete
  - test safety none, reversal risk medium, protected false, traces to: J-4#AC-6 covers only the first «Увійти» after sign-out

## 2026-11-19T12:06:00Z — f7-sign-in requirements (J-4)

### confirm (0)

### flag_only (0)

## 2026-11-20T14:56:49Z — f8-eval architecture

### confirm (0)

### flag_only (0)

### rejected by the validator (2)
- finding 0: target '/tmp/claude-1001/-home-lao-projects-mamamemory/0c0bbdb4-e3dd-523c-9056-26aac7f1f7a1/scratchpad/f8/f8-eval.md:117-118' is not a file of this repository (path[:line] or path::symbol); evidence cites '/tmp/claude-1001/-home-lao-projects-mamamemory/0c0bbdb4-e3dd-523c-9056-26aac7f1f7a1/scratchpad/f8/f8-eval.md:117', which does not exist; evidence cites '/tmp/claude-1001/-home-lao-projects-mamamemory/0c0bbdb4-e3dd-523c-9056-26aac7f1f7a1/scratchpad/f8/f8-eval.md:41', which does not exist
- finding 1: target '/tmp/claude-1001/-home-lao-projects-mamamemory/0c0bbdb4-e3dd-523c-9056-26aac7f1f7a1/scratchpad/f8/f8-eval.md:105-106' is not a file of this repository (path[:line] or path::symbol); evidence cites '/tmp/claude-1001/-home-lao-projects-mamamemory/0c0bbdb4-e3dd-523c-9056-26aac7f1f7a1/scratchpad/f8/f8-eval.md:105', which does not exist; evidence cites '/tmp/claude-1001/-home-lao-projects-mamamemory/0c0bbdb4-e3dd-523c-9056-26aac7f1f7a1/scratchpad/f8/f8-eval.md:128', which does not exist; evidence cites '/tmp/claude-1001/-home-lao-projects-mamamemory/0c0bbdb4-e3dd-523c-9056-26aac7f1f7a1/scratchpad/f8/f8-eval.md:138', which does not exist; evidence cites '/tmp/claude-1001/-home-lao-projects-mamamemory/0c0bbdb4-e3dd-523c-9056-26aac7f1f7a1/scratchpad/f8/f8-eval.md:74', which does not exist

## 2026-11-25T22:48:56Z — f9-buttons architecture lens

### confirm (0)

### flag_only (0)

## 2026-11-25T22:49:23Z — f9-buttons requirements lens

### confirm (0)

### flag_only (0)

## 2026-11-26T16:59:49Z — code, nightly 2026-11-26

### confirm (1)
- `F-3141290d` **src/mamamemory/errors.py:12** — dead_code: The class OAuthStateMismatch is never raised, caught or imported anywhere. The callback in http/app.py:720 only passes the string "OAuthStateMismatch" as a log kind, so deleting the class changes nothing.
  - evidence: signal S-289b292c vulture: unused class 'OAuthStateMismatch'; grep src/mamamemory/http/app.py:720 the only use in src or tests is the string literal kind passed to _sign_in_failed. No raise, except or import of the class; read .engine/slices/sign-in-pages.md:70 the sealed contract removed the OAuthStateMismatch → 400 handler because nothing raises it any more, so the reason for the class is gone
  - test safety characterization_exists, reversal risk low, protected false, traces to: none found (the access-shell list of errors at .engine/slices/access-shell.md:73 was replaced by sign-in-pages)

### flag_only (3)
- `F-a9892b0a` **src/mamamemory/planning/__init__.py:32** — dead_code: The module constant TASK_ID = "t1" is defined and never read in src, tests or scripts. Removing it changes no behaviour.
  - evidence: signal S-cca419b5 vulture: unused variable 'TASK_ID'; grep src/mamamemory/planning/__init__.py:32 across the repository, TASK_ID appears in code only at its definition. Everything else is engine reports that flagged it before
  - test safety none, reversal risk low, protected false, traces to: none found
  - validator: confirm -> flag_only: logic with no test protecting it is flagged, not acted on
- `F-66f6d33f` **src/mamamemory/cases/documents.py:26** — dead_code: The Python constant LOGIN_AGAIN is never read. The 'log in again' text is shown by src/mamamemory/web/documents.js:6 from its own copy, so the Python copy is a second source of the same text. The sealed show-document contract names it in this module, so the owner has to decide.
  - evidence: signal S-97c1e857 vulture: unused variable 'LOGIN_AGAIN'; grep src/mamamemory/web/documents.js:83 the only reader of the text is the JS client's own constant. No Python file reads documents.LOGIN_AGAIN; read .engine/slices/show-document.md:40 the sealed contract lists LOGIN_AGAIN among the constants of mamamemory.cases.documents
  - test safety none, reversal risk low, protected false, traces to: .engine/slices/show-document.md:40 (J-3 S9)
- `F-85c1d340` **src/mamamemory/integrations/google_auth.py:37** — dead_code: Claims.email_verified is filled at line 77 and no code reads it any more, because the owner had the email_verified check removed on 2026-11-06. The field could go together with the test fixtures that build it, but it is data coming in from Google's sign-in and many tests construct Claims with it.
  - evidence: signal S-244418ab vulture: unused variable 'email_verified'; grep src/mamamemory/integrations/google_auth.py:77 the only src use is the constructor argument. Tests pass it (e.g. tests/test_auth_callback.py:500 asserts Claims equality including it); read .engine/overseer/escalations.md:117 the owner approved removing the email_verified check. The record does not say whether the field should stay
  - test safety characterization_exists, reversal risk medium, protected false, traces to: .engine/slices/open-sign-in.md:38 (Q1: identity is sub, not email)

## 2026-11-27T20:33:23Z — f10 plan — requirements and architecture lens

### confirm (1)
- APPLIED BY THE ARCHITECT `F-8a452326` **.engine/architecture/feature/f10-add-proposal.md:96** — duplication: S4 still delivers the week-card redraw and line 18 files AC-14 under S4, though the AUTONOMOUS decision moved it to S7.
  - applied to the plan 2026-11-27T20:33:32Z: removed the redraw clause from S4 and AC-14 (and AC-12) from the S4/S1 groups; both live in S7 only — nothing is asked of the owner
  - evidence: read .engine/architecture/feature/f10-add-proposal.md:96 S4 delivers the redraw, AC list without AC-14; read .engine/architecture/feature/f10-add-proposal.md:146 AUTONOMOUS: redraw goes to S7
  - test safety none, reversal risk low, protected false, traces to: J-5#AC-14 → S7

### flag_only (0)

## 2026-12-03T15:57:07Z — code, nightly 2026-12-03

### confirm (2)
- `F-6e7ab74e` **src/mamamemory/planning/__init__.py:74** — dead_code: The constant PLAN_YES is never read: the plan-edit-more contract replaced it with the YES_WORDS/YES_CORE rule (lines 90-91), so removing it leaves the consent check unchanged.
  - evidence: signal S-3484b63b vulture: unused variable 'PLAN_YES' (60% confidence); grep src/mamamemory/planning/__init__.py:74 in src and tests, 'PLAN_YES' appears only at its definition. The other hits are the slice documents; read .engine/slices/plan-edit-more.md:58-62 the contract defines plan_yes(text) over YES_WORDS/YES_CORE and calls PLAN_YES from S1 'a subset of this rule'. It replaced PLAN_YES and gave it no further job; read tests/test_plan_edit_exits.py:112-118 the test still checks the yes words by what the user sees, not through the constant
  - test safety characterization_exists, reversal risk low, protected false, traces to: none found (superseded by plan-edit-more YES_WORDS/YES_CORE)
- `F-9e73c56a` **src/mamamemory/errors.py:12** — dead_code: Nothing raises, catches or imports the exception class OAuthStateMismatch. The state check in the callback (src/mamamemory/http/app.py:973-974) compares the strings directly and passes only the literal journal kind "OAuthStateMismatch", so that check stays exactly as it is without the class.
  - evidence: signal S-289b292c vulture: unused class 'OAuthStateMismatch' (60% confidence); read src/mamamemory/http/app.py:32-37 app.py imports AudioRejected, LoginExpired, MissingScopes and NotSignedIn from errors, not OAuthStateMismatch; read src/mamamemory/http/app.py:973-974 the security check is the inline comparison of state, which logs the string kind 'OAuthStateMismatch'; read tests/test_error_log.py:84-97 the tests check the 200 failed page and the journal kind string, and neither needs the class
  - test safety characterization_exists, reversal risk low, protected false, traces to: none found (the sign-in-pages slice replaced raising it with an inline answer)

### flag_only (2)
- `F-a9892b0a` **src/mamamemory/planning/__init__.py:32** — dead_code: The module constant TASK_ID = "t1" is defined and never read in src, tests or scripts. Removing it changes no behaviour.
  - evidence: signal S-cca419b5 vulture: unused variable 'TASK_ID' (60% confidence); grep src/mamamemory/planning/__init__.py:32 across the repository, 'TASK_ID' appears in code only at its definition. All other hits are engine reports that flagged it earlier (tasks 403-407)
  - test safety none, reversal risk low, protected false, traces to: none found
- `F-37222528` **src/mamamemory/cases/documents.py:26** — dead_code: Python code never reads the constant LOGIN_AGAIN. The text the user sees comes from LOGIN_AGAIN in src/mamamemory/web/documents.js:6, so the Python copy can go and nothing changes.
  - evidence: signal S-97c1e857 vulture: unused variable 'LOGIN_AGAIN' (60% confidence); grep src/mamamemory/cases/documents.py:26 no Python file reads LOGIN_AGAIN. Its other uses are web/documents.js:6,83 and its JS contract test
  - test safety characterization_exists, reversal risk low, protected false, traces to: none found

## 2026-12-04T12:20:37Z — code, nightly 2026-12-04

### confirm (1)
- `F-46e9cda6` **src/mamamemory/errors.py:12** — dead_code: Nothing raises, catches or imports the exception class OAuthStateMismatch, so it can go with no change in behaviour. The callback at src/mamamemory/http/app.py:974 only passes the string "OAuthStateMismatch" as the journal kind, and that string stays.
  - evidence: signal S-289b292c vulture: unused class 'OAuthStateMismatch'; grep src/mamamemory/http/app.py:974 the only use in src is the string literal passed to _sign_in_failed; read src/mamamemory/errors.py:12 docstring only, no fields; grep tests/test_error_log.py:97 the tests check the journal kind string, never the class
  - test safety characterization_exists, reversal risk low, protected false, traces to: none found: .engine/slices/sign-in-pages.md:70 removed the handler that used it

### flag_only (3)
- `F-00e9f8ad` **src/mamamemory/planning/__init__.py:32** — dead_code: The module constant TASK_ID = "t1" is defined and never read in src, tests or scripts, so removing it changes no behaviour.
  - evidence: signal S-cca419b5 vulture: unused variable 'TASK_ID'; grep src/mamamemory/planning/__init__.py:32 the only occurrence outside engine reports is the definition
  - test safety none, reversal risk low, protected false, traces to: none found
- `F-0c54b348` **src/mamamemory/planning/__init__.py:74** — dead_code: Nothing reads the constant PLAN_YES. The YES_WORDS/YES_CORE rule at lines 90-91 replaced it, so removing it leaves behaviour unchanged. The sealed contract .engine/slices/plan-edit-exits.md:102 still names it, so the owner has to agree.
  - evidence: signal S-3484b63b vulture: unused variable 'PLAN_YES'; grep src/mamamemory/planning/__init__.py:74 the only occurrence in src and tests is the definition; grep .engine/slices/plan-edit-more.md:62 the later contract makes PLAN_YES a subset of the YES rule
  - test safety none, reversal risk low, protected false, traces to: .engine/slices/plan-edit-exits.md:102 (superseded by .engine/slices/plan-edit-more.md:62)
  - validator: confirm -> flag_only: logic with no test protecting it is flagged, not acted on
- `F-11cf4b0b` **src/mamamemory/cases/documents.py:26** — dead_code: Python code never reads the constant LOGIN_AGAIN. The text the user sees comes from src/mamamemory/web/documents.js:6, and the JS contract test has its own copy, so the Python constant can go.
  - evidence: signal S-97c1e857 vulture: unused variable 'LOGIN_AGAIN'; grep src/mamamemory/web/documents.js:83 the JS constant is the one rendered; grep src/mamamemory/cases/documents.py:26 only the definition in Python
  - test safety characterization_exists, reversal risk low, protected false, traces to: .engine/slices/show-document.md:40 names the text, which the JS client implements
