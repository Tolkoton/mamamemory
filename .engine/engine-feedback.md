# Feedback for the engine

What the work learned that belongs in the engine's own repository.

## 2026-11-06 — Bypass guard на noqa/type-ignore у запечатаному тесті при зелених тестах відкрив gate esca

Bypass guard на noqa/type-ignore у запечатаному тесті при зелених тестах відкрив gate escalation і заблокував PASS; «так» власника не діяло без runner. Подано як задачу двигуна 310 (gate-trivial-findings-must-not-block).

From: lesson #fc17fc02 (gate, voice-to-text, 2026-11-05).

## 2026-11-06 — Overseer BLOCK лише через відкриту gate escalation на дрібниці стилю — той самий випадок, 

Overseer BLOCK лише через відкриту gate escalation на дрібниці стилю — той самий випадок, задача двигуна 310.

From: lesson #923f6513 (overseer, voice-to-text, 2026-11-06).

## 2026-11-06 — Немає шляху перезапечатати тест після дозволу власника (S1 показує CHANGED) — пункт 4 зада

Немає шляху перезапечатати тест після дозволу власника (S1 показує CHANGED) — пункт 4 задачі двигуна 310.

From: lesson #59a9fa2b (parked, s1-test-store-noqa, 2026-11-05).

## 2026-11-06 — Stop gate рахує червоні контрактні тести, які slice-tester щойно написав до коду (очікуван

Stop gate рахує червоні контрактні тести, які slice-tester щойно написав до коду (очікуваний RED, поки код не реалізовано), як падіння, і після трьох зупинок відкриває gate escalation (903, 904–906 у mamamemory). Ескалація блокує PASS overseer, хоча нічого не зламано. Пропозиція: поки для slice є відкритий testing-запит чи щойно запечатані RED-тести без коду, їхні падіння не рахуються до ескалації.

From: lesson #2ad1e4ad (overseer, open-questions, 2026-11-06).

## 2026-11-06 — Delete guard (delete/untested) спрацював на заміні приватних функцій планування (_show_new

Delete guard (delete/untested) спрацював на заміні приватних функцій планування (_show_new, _parse_task) новими з тією ж поведінкою, яку закривають запечатані тести через публічний API; разом із червоними тестами tester-а це дало три ескалації. Пропозиція: функцію, чию поведінку покривають тести публічних функцій того самого модуля, не вважати непротестованою (або коротка підказка писати pin-тест у test_<модуль>.py).

From: lesson #a1b40aba (overseer, several-tasks, 2026-11-06).

## 2026-11-07 — verify-on-stop fails the turn that ends right after the tester's sealed RED hand-in (contr

verify-on-stop fails the turn that ends right after the tester's sealed RED hand-in (contract tests red against the skeleton by design); the gate could treat sealed RED tests of the active slice before its first GREEN as expected, or the builder should not end a turn between seal and GREEN.

From: lesson #850b30ea (gate, note-to-case, 2026-11-07).

## 2026-11-12 — a BLOCK whose fix lies outside the code paths cannot be re-audited

The overseer blocked show-schedule on #1 (the owner's phone-pass card, named by the exit criterion, did not exist). The
fix is a board card (`tasks/blocked/742-…`), not code; the Stop hook then refuses every new unit claim («no code path
changed since») and no PASS can be recorded for the slice. A BLOCK on a non-code check (#1 board card, report, PROGRESS)
could allow a re-claim when the files the BLOCK names changed, not only `SOURCE_DIRS`.

## 2026-11-12 — When a slice's exit criterion names an owner card («прохід власника — картка»), the builde

When a slice's exit criterion names an owner card («прохід власника — картка»), the builder claimed the unit before opening it; the overseer blocked (#1). The Stop hook could check that a card named by the exit criterion exists before taking the claim.

From: lesson #30f9676f (overseer, show-schedule, 2026-11-12).

## 2026-11-12 — A smoke that checks a model reply through one helper (_reordered) can print PASS while the

A smoke that checks a model reply through one helper (_reordered) can print PASS while the production path rejects the same reply on another field (is_answer). A new gate on a model field must also be asserted by every existing smoke of that parse, and the builder must read the model replies in the report, not grep for FAIL.

From: lesson #19a492b9 (overseer, plans-not-questions, 2026-11-12).

## 2026-11-15 — testing.py не читає номери slices з літерою (S3a/S3b)
- Point (b) для confirm-core («S3a confirm-core» у f6-tools.md) отримав `facts.feature: null` і без journeys — фіча
  перенумерована цілими S1–S8. Пропозиція: або читати `S\d+[a-z]?`, або попереджати при розборі DAG.

## 2026-11-19 — testing.py: здача slice-tester з текстом перед JSON не записується
- Двічі (recent-turns 20261119T101112Z-73be52, task-names 20261119T110349Z-936a87): tester закінчив звітом (проза, потім
  ```json …```), SubagentStop не записав здачу — запит лишився pending, 0 hand-ins, без відмови з причиною. Повторна
  відповідь «лише JSON» записується. Пропозиція: `parse_answer` бере останній ```json-блок; або hook відмовляє з
  причиною «лише JSON», щоб tester відповів знову сам.

## 2026-11-19 — verify-on-stop blocks every turn on a sealed test that a pending supersede request (testin

verify-on-stop blocks every turn on a sealed test that a pending supersede request (testing.py request <old> --tester supersede --by <new>) is rewriting: the red is the one the new sealed contract's exit criterion names as superseded. The gate could read the pending supersede request and report that test as 'superseded, rewrite in flight' instead of a failure; today the builder can only wait through repeated blocks (new-request-not-answer, 2026-11-19, tests/test_tools_all.py::test_I2_without_the_flag_…).

From: lesson #aadca760 (gate, new-request-not-answer, 2026-11-19).

## 2026-11-19 — a second `testing.py request` silently replaces the pending one
- `testing.py request sign-out-phrase --tester block` (20261119T161850Z-28273c), then, while that tester was still
  writing, `… --tester journey` (20261119T161936Z-370251): the pending pointer moved to the journey request, and the
  block tester's hand-in was rejected (`rejections: 1` on the journey request) — 17 written tests unrecorded.
- Wish: refuse a new request while another is pending (name it), or keep one pending request per mode.

## 2026-11-19 — `journey_e2e.py operator-run` does not pass `E2E_*` keys of project.env to Playwright
- `operator_run` runs Playwright with `os.environ | {BASE_URL, PLAYWRIGHT_JSON_OUTPUT_NAME, E2E_REVISION}`;
  `load_env(project.env)` is read only for `E2E_CLEANUP_CMD`. e2e.md says «its path in `E2E_STORAGE_STATE`» — a key in
  project.env never reaches the spec; the operator must export it on the command.
- Also: the run has no `playwright install` step, so `@playwright/test` must match a browser revision already cached.
- Wish: export the `E2E_*` keys of project.env into the Playwright step; name the browser-revision premise in e2e.md.

## 2026-11-19 — Deadlock between two engine rules (2026-11-19, f6-tools close): point (b) of eval-switch s

Deadlock between two engine rules (2026-11-19, f6-tools close): point (b) of eval-switch said integration and journey «now»; the block tester's sealed disputed test was red by design (a finding for the builder). The fix slice (read-failure-words) could not start — testing.py request --point a refused while the journey check was not done — so verify-on-stop failed 3 times on the known finding and opened gate escalation 907; the fix's audit then could only BLOCK until the owner (Sonko) closed it, and the unchanged code could not be re-claimed. Wish: a red test the block tester handed in as a finding (failing: [...] in the hand-in) should not count toward a gate escalation while a fix slice for it is planned or the journey check it waits on is pending; or let point (a) of a fix slice start when the only pending check is a journey spec.

From: lesson #194073c3 (overseer, read-failure-words, 2026-11-19).

## 2026-11-19 — journey specs: `context.route` does not see the app's redirect to an outside sign-in
- The J-4 spec stood in for Google with `context.route(/accounts\.google\.com/)`. The app reaches Google by a server
  302; Playwright passes no redirected request to `route`, so the browser went to the real Google and the spec read the
  real page's own requests (`/_/bscframe`, `/generate_204`). 12 tests red on a working sign-in.
- The same run: the spec typed into `getByRole('textbox')`, which a voice-only app never had — the tester works without
  the code, and the journey's «каже чи пише» read as a field.
- Wish for `references/e2e.md` (journey mode): intercept the app's own redirecting route (`route.fetch({maxRedirects: 0})`
  and read `Location`) rather than the outside host; and name how a phrase enters (field or voice) from the journey's S1
  before a spec relies on it.

## 2026-11-21 — board.py open-item: a «Дія runner-а: …» line passed inside --what lands mid-paragraph of «

board.py open-item: a «Дія runner-а: …» line passed inside --what lands mid-paragraph of «Що сталося», so action-done later says «offers no action» and close-item refuses an answered item; the owner's «так» then has no scripted path to done/. Either give open-item an --action argument that writes the action line on its own line, or have action-done find the line anywhere in the card.

From: lesson #a2a53200 (parked, eval-run-contract, 2026-11-20).

## 2026-11-27 — operator_wait.sh exits 2 when .claude/project.env has no OPERATOR_REQUESTS_DIR; engine.py 

operator_wait.sh exits 2 when .claude/project.env has no OPERATOR_REQUESTS_DIR; engine.py install could ask for it (mamamemory 2026-11-27: the first wait failed silently-ish, the second needed the env inline).

From: lesson #7028833a (gate, row-press, 2026-11-27).

## 2026-11-29 — slice-builder: перед «=== UNIT N COMPLETE ===» звіряти кожен рядок Exit criterion контракт

slice-builder: перед «=== UNIT N COMPLETE ===» звіряти кожен рядок Exit criterion контракту (eval-випадки, супершиди, смоук) — mamamemory plan-edit-exits 2026-11-29: BLOCK #1 за забуті випадки evals/.

From: lesson #992a1e9e (overseer, одна, 2026-11-29).

## 2026-11-29 — Before a UNIT claim the slice-builder should walk every 'Seam N' and 'Decision' line of th

Before a UNIT claim the slice-builder should walk every 'Seam N' and 'Decision' line of the sealed contract against the tree (one grep or test each). when-exits Seam 7 (move _normal into matching) was a refactor seam with no contract test, so the sealed tests stayed green and the builder missed it; the overseer caught it as BLOCK #10. Refactor seams without a tester's test are the ones that slip.

From: lesson #2d0f9cdb (overseer, виходи, 2026-11-29).

## 2026-11-29 — delete_guard reads a function moved to another module in the same change as a deletion (re

delete_guard reads a function moved to another module in the same change as a deletion (redraw-all: http._overlaid → schedule.overlaid, schedule._schedule_card folded into agenda_card). The guard says 'moving the code within the same change is not a deletion' but only matches the same file. Suggest matching a moved body (same AST or name) in any file of the diff.

From: lesson #c95e605c (gate, redraw-all, 2026-11-29).

## 2026-12-01 — critic_rounds.py: a second loop cannot record

`parse()` reads earlier objections only by `re.fullmatch(r"R\d+\.\d+", id)`, but in loop 2 the ids are `L2R1.1`; `record` then refuses «the answer gives no state for L2R1.1» on every answer (mamamemory J-2 v5, brief-L2-2). Also: loop 1 of the same draft recorded a REVISE as «pass» when the critic's table had five columns instead of seven (no row parsed → no blocking → pass) — a REVISE marker with zero parsed rows should be refused, not passed.

## 2026-12-03 — Weekly engine statistics (failures/components 2026-12-03) surfaced in project mamamemory's

Weekly engine statistics (failures/components 2026-12-03) surfaced in project mamamemory's lesson queue during task 501; they concern the runner and the board, not this project's code — for the engine repository's own review.

From: lesson #974fb68b (parked, failures-2026-12-03-1, 2026-12-03).

## 2026-12-03 — Weekly engine statistics (failures/components 2026-12-03) surfaced in project mamamemory's

Weekly engine statistics (failures/components 2026-12-03) surfaced in project mamamemory's lesson queue during task 501; they concern the runner and the board, not this project's code — for the engine repository's own review.

From: lesson #2bad1c32 (parked, failures-2026-12-03-2, 2026-12-03).

## 2026-12-03 — Weekly engine statistics (failures/components 2026-12-03) surfaced in project mamamemory's

Weekly engine statistics (failures/components 2026-12-03) surfaced in project mamamemory's lesson queue during task 501; they concern the runner and the board, not this project's code — for the engine repository's own review.

From: lesson #a6bdcdb4 (parked, failures-2026-12-03-3, 2026-12-03).

## 2026-12-03 — Weekly engine statistics (failures/components 2026-12-03) surfaced in project mamamemory's

Weekly engine statistics (failures/components 2026-12-03) surfaced in project mamamemory's lesson queue during task 501; they concern the runner and the board, not this project's code — for the engine repository's own review.

From: lesson #6687089e (parked, components-2026-12, 2026-12-03).

## 2026-12-04 — done_check's done-claim gate fires on ordinary answering turns in an attended owner chat (

done_check's done-claim gate fires on ordinary answering turns in an attended owner chat (idea lists, log readings, «я тут не працюю») while a slice waits for its external check: 10 entries on 2026-12-04 in mamamemory, none claimed work done. It should look only at turns that change code or name a unit, or ignore turns of a session that is not the board runner's.

From: lesson #6a4da654 (gate, model-leads, 2026-12-04).

## 2026-12-05 — The done-claim gate fires on status answers to the owner (server is up, a setting changed,

The done-claim gate fires on status answers to the owner (server is up, a setting changed, nothing running, a stop reason) while a slice waits for its external check: 9 hits on 2026-12-04, none claimed a slice done. It should not treat a plain status sentence with no completion verb about work as a done-claim, or should accept a turn that names no unit and changed no code.

From: lesson #6aece2e2 (gate, розмову, 2026-12-04).

## 2026-12-05 — Overseer flags the same gap again and again in mamamemory: app.js wiring (DOM events, list

Overseer flags the same gap again and again in mamamemory: app.js wiring (DOM events, listener order, render on load) has no committed client-level test — 4 of 5 candidates on 2026-12-05. A shared headless harness for web/app.js (Playwright over page.route, like /tmp/pk/run.cjs) would close the class instead of one gap per fix.

From: lesson #11ac2cbe (parked, test-gap-a-committed-test-of-the-app-js-wiring-static-parse-or-headle-36384a0b, 2026-12-05).
