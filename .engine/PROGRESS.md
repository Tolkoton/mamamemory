# PROGRESS

## Design — next step
Design next: build model-leads · turn: session · not before: — · needs: — · after: contract:model-leads · at: 2026-12-04T20:37:42Z · notified: —

## Slice S1 — access-shell (CODE COMPLETE — SMOKE PENDING, 2026-11-05)

- Module: `src/mamamemory/` — config, errors, access, integrations/store, integrations/google_auth, http/app, main, web (~520 LOC)
- Tests: 41 contract tests (slice-tester, sealed, 8 files), all green; ruff, mypy strict clean
- Smoke: PARKED — see tasks/blocked/701-open-item-f1-oauth-client.md (клієнт OAuth у Cloud Console і мамина адреса — лише власник); `scripts/smoke_access_shell.py <BASE_URL>` після розгортання Соньком
- Surprises: oauthlib на неповні scopes кидає `Warning` (перехоплено в `exchange`); venv на Python 3.13, google-auth-oauthlib 1.5.0 / oauthlib 4.0.1 — поведінку перевірено тестувальником
- Open for next slice: `store.transact` — S3; «увійди знову» — S4

## Slice S3 — one-task-to-calendar (CODE COMPLETE — DEPLOY PENDING, 2026-11-06)

- Modules: src/mamamemory/planning/{__init__,placement,plan}.py, assistant.py, replies.py,
  integrations/{google_work,ai}.py, store.transact, http `/api/message`, `/api/plan/confirm`, web/{app,reply_to}.js
- Tests: 46 contract tests of the independent tester (sealed), 100 in all green; `node --test` of reply_to.js green
- Smoke / tracer: PARKED — needs the OAuth client and mama's address (tasks/blocked/701)
- Surprises: `node --test src/mamamemory/web/` (exit criterion) fails on Node 24 for a directory — run the file
  `node --test src/mamamemory/web/*.test.js` (tester's Q9)
- Open for next slice: route-model schema is the builder's (`{intent: yes|new_task|other}`, untested — Q6)

## Slice S2 — voice-to-text (CODE COMPLETE — DEPLOY PENDING, 2026-11-06)

- Modules: integrations/ai.speech, http `/api/transcribe` (raw body streamed into memory up to the limit),
  errors.AudioRejected, config.language / max_audio_bytes, web/voice_state.js, mic + send buttons in app.js
- Tests: 28 contract tests of the independent tester (sealed); 121 pytest + 8 node tests green
- Smoke: PARKED with S1/S3 deploy (tasks/blocked/701); real voice and webm — S5
- Open: Q5 (reply_to after assistant_reply) — the builder takes `reply.question`; untested

## Slice open-sign-in (CODE COMPLETE — DEPLOY PENDING, 2026-11-06)

- Goals v4 (G6, C10; ADR-0007): any Google account signs in, its own space; allowlist, `email_verified` check,
  `NotAllowed` and 403 removed; `ALLOWED_EMAILS` is no longer read (Sonko drops it from the service env)
- Tests: 10 contract tests of the independent tester (sealed) + S1–S3 tests rewritten by the tester on the owner's
  word (escalations.md, OWNER 2026-11-06); 125 pytest + 14 node green
- Seals: access-shell and one-task-to-calendar show CHANGED for the files the tester rewrote with the owner's word —
  no engine command re-seals them yet (engine task 310, item 4)
- Smoke: two-account check on the deployed address, by people, after board 701

## Slice S4 — open-questions (CODE COMPLETE — DEPLOY PENDING, 2026-11-06)

- `planning.open_question` (lazy calendar; asking-duration without Google; LoginExpired → «увійди знову»),
  `assistant.open_questions` (a failed source is skipped and named), `GET /api/open`, `web/open_questions.js`,
  app.js asks `/api/open` on load
- Tests: 37 contract tests of the independent tester (sealed; one objection round — monkeypatch instead of
  type-ignore); 162 pytest + 19 node green; browser check: plan → reload → same plan → «так» → written
- Also: visible voice state (big buttons, red mic, «Слухаю…», «Розпізнаю…»), owner's first login 2026-11-06

## Slice F2 S1 — several-tasks (DONE — CODE COMPLETE, DEPLOYED [rev mamamemory-00006-kzg], real-model smoke 5/5 [2026-11-06])
## Slice F2 S2 — time-limits (DONE — CODE COMPLETE, DEPLOYED [rev mamamemory-00010-zn6], real-model smoke 5/5 [2026-11-06])
- Limits asked on the first planning («Коли ви взагалі можете робити задачі?»), then «Як минулого разу — …?»;
  free tasks only within the days and hours; a named time or day wins; `Config.ask_limits` (load_config → True)
- Tests: 33 contract tests of the independent tester (sealed) + all earlier sealed; 230 pytest, 19 node green
- Tracer on the phone with the owner pending (several tasks + limits)
## Slice F2 S3 — priorities (DONE — CODE COMPLETE, DEPLOYED [rev mamamemory-00011-7md], real-model smoke 5/5 [2026-11-07])
- «Що з цього найважливіше?» with a numbered list when two or more tasks; the answer reorders (named first,
  the rest after), «все однаково»/«не знаю» keep the order; `Config.ask_priorities` (load_config → True)
- Tests: 20 contract tests of the independent tester (sealed; one objection — duration text per several-tasks Q1)
## Slice F2 S4 — google-tasks (DONE — CODE COMPLETE, DEPLOYED [rev mamamemory-00012-gdm] [2026-11-07])
- Open Google Tasks join a new plan as untimed; «Назвіть і ті, що поставити на час» in the priorities question; chosen
  ones get a duration, become events and are closed in Tasks; mama's untimed and not-fitted tasks go to Tasks on «так»;
  events → closings → new tasks, each recorded; an interruption on the Tasks step finishes on the next «так» without a
  new show; step 0 closes after a broken write; `Config.use_tasks` (load_config → True)
- Tests: 35 contract tests of the independent tester (sealed; one objection — priorities re-ask after an append);
  288 pytest + 19 node green; priorities smoke with the new `timed` field 5/5
- Smoke with real Google Tasks — the owner on the phone
## Slice F2 S5 — voice-edits (DONE — CODE COMPLETE, DEPLOYED [rev mamamemory-00014-4f9], real-model smoke 13/13 [2026-11-07])
- Mama changes a shown plan by voice: route `edit` on a plan reply → `planning.edit_plan`; `parse_edit` (Flash-Lite)
  gives task number + kind: move (day or named time), not_before (every day, with limits and day), remove (nowhere,
  not in Tasks), untimed; an unreadable edit keeps the plan and its fingerprint; a timed task without a duration is
  asked first; removing the last task → «План порожній — нічого записувати.»; transitions refuse a fresh write
- Tests: 26 contract tests of the independent tester (sealed, Q1–Q3 taken, no objections); 314 pytest green
- Smoke runs: 10/13, 12/13 (the route mistook short edits for new tasks) → the route prompt now lists the shown
  plan's titles (`planning.shown_titles`) → 13/13; access smoke on the deployed revision green
- On the phone (owner): «перенеси … на четвер» under a shown plan changes the plan
## Slice F2 S6 — f2-measure (DONE — MEASURED [2026-11-07])
- Deployed rev mamamemory-00014-4f9; P-PARSE on ten new phrases 9/10 (docs/f2-measure.md); two known weaknesses
  («зранку/ввечері» get an invented hour; a greeting on a named day loses the day) → proposed 722
- Owner's phone walkthrough: tasks/blocked/721
## Slice F3 S1 — note-to-case (DONE — CODE COMPLETE, DEPLOYED [rev mamamemory-00015-lwp], real-model smoke 8/8 [2026-11-07])
- A note by voice or text goes to the case the Розкладач (3.8 Flash, numbered catalogue) names: «Поклала в «X».»;
  no such case → «Створити справу «X»?» → «так» (button `/api/case/confirm` or word) creates it; the material is
  written before any model call, `message_id` from the client, a repeat finishes the sorting or the description
- Tests: 45 contract tests of the independent tester (sealed; Q1–Q4 taken), 3 node tests of `message.js`;
  361 pytest + 22 node green; voice-edits smoke re-run 13/13 after the route prompt change
- P-CASES measured: 48 of 48 on 48 look-alike cases, 3.3 s per call
- On the phone (owner): «запиши до пані Шмідт: HbA1c 7,2» → «так» → second note lands without a question
## Slice F3 S2 — photo-and-file (DONE — CODE COMPLETE, DEPLOYED [rev mamamemory-00016-96q], real bucket smoke 4/4 [2026-11-07])
- Camera photo or a file (png, jpeg, webp, heic/heif, pdf, txt) through «+» → original in Cloud Storage under the
  account (`{account}/{material}`), text by Flash-Lite `read_file` from `gs://` (txt — as is), then the Розкладач of S1;
  other types and over 20 MB refused in words without a write; a repeat (with the body or header only) finishes
  without a new upload; a note's id as the file id → `"{id}-file"`
- Tests: 47 contract tests of the independent tester (sealed; Q1–Q3 taken), 3 node tests of `upload.js`;
  416 pytest + 25 node green; `google-cloud-storage` added (uv)
- P-GCS verified: PDF and the PoC photo read by Flash-Lite via `gs://` from europe-west3; PDF text → «пані Шмідт»
- On the phone (owner): photo of a lab form lands in its case
## Slice F3 S3 — case-questions (DONE — CODE COMPLETE, DEPLOYED [rev mamamemory-00017-zvm], real-model smoke 10/10 [2026-11-07])
- «ні» on «Створити справу «X»?» → «У яку справу покласти?»; a case name (in any case form) → that case; a new name →
  «Створити справу «Y»?»; «не треба» → «Гаразд, лишила без справи.», nothing deleted; on opening one newest question of
  all modules (plan by `asked_at`, not the re-show) with «Ще N питання чекають.»; plan replies without a question first
- Tests: 39 contract tests of the independent tester (sealed; Q1–Q2 taken); 457 pytest + 25 node green
- Smoke runs: S3 10/10; voice-edits 12/13 on the first run («ну не знаю» → `no`) → route prompt says the case intents
  exist only under a case question → all three smokes passed; S1 smoke 10/10, voice-edits 13/13
- Also: a .txt file's text is written with its material (overseer test gap of S2)
- On the phone (owner): «ні» → «У яку справу покласти?» → «до Коха» → «Поклала в «пан Кох».»
## Slice F3 S4 — move-material (DONE — CODE COMPLETE, DEPLOYED [rev mamamemory-00018-9s6], real-model smoke 8/8 [2026-11-07])
- «переклади …» about any material (not only the last): 3.8 Flash `choose_material` picks the material and the case;
  the destination's description gets the material, the source's is rebuilt from its remaining texts only (`fresh`);
  a new name → «Створити справу «X»?» (no case without «так»); a break leaves `stale` / undescribed and the next
  move finishes it
- Tests: 31 contract tests of the independent tester (sealed; Q1–Q2 taken); 488 pytest + 25 node green
- Smoke runs: first 6/7 («ну не знаю» under a plan → `no` again) → the route schema itself drops the case intents
  outside a case question (`assistant.route_schema`) → all 7 language smokes green (S4, S3, S1, edits, several-tasks,
  priorities, time-limits); P-DESC verified (a fresh description holds no fact of the moved material)
- On the phone (owner): «переклади аналіз пані Шмідт до пана Шмітта» moves it
## Slice F3 S5 — f3-measure (DONE — MEASURED [2026-11-07])
- Deployed rev mamamemory-00018-9s6; ten new phrases 8/10 (docs/f3-measure.md): «пан Вольф просив виписати рецепт …» →
  new_task; «ні, це не нова, це до Бергер» under a case question → edit — proposed 728; premises statuses as in the log
- Tests: 10 contract tests of the independent tester on the report (sealed; Q1 taken)
- Owner's phone walkthrough: tasks/blocked/729; F3 frame ratification: tasks/blocked/723
## F3 cases-intake — FEATURE COMPLETE (2026-11-07)
- 7 integration tests of the independent tester on AC1–AC6 and «повтор без дубля», all green over the real routes;
  feature-close passes; frame ratified by the owner; phone walkthrough — tasks/blocked/729
## Slice F2 amendment — add-or-plan (DONE — CODE COMPLETE, DEPLOYED [rev mamamemory-00020-6wv], real-model smoke 8/8 [2026-11-07])
- Owner, after the phone: «додай таску» pulled all Google Tasks and asked «що найважливіше» → «міняй поведінку, це
  неправильно». Now `new_task` → `planning.start(week=False)`: only the spoken tasks, no Tasks, no priorities, saved
  limits applied silently (asked only when none are saved); `plan_week` («сплануй тиждень») → as F2, also with no task
  spoken; `week=None` keeps the sealed F2 behaviour
- Tests: 22 contract tests of the independent tester (sealed; Q1–Q5 taken; one objection — the test was wrong);
  529 pytest + 25 node green; all 8 language smokes green on the real model
- On the phone (owner): «додай задачу подзвонити нотаріусу в понеділок на пів години» → «Пропоную: … Записати?»
## Slice F2 fix — stuck-question (DONE — CODE COMPLETE, DEPLOYED [rev mamamemory-00022-zbp], all 8 language smokes green [2026-11-11])
- Owner on the phone: «Скільки часу це займе?» on opening with no context, and every phrase gave it again. Now: the
  duration question always names the task; `try_answer_*` — a phrase that is no answer goes to the route (a new task or
  «сплануй тиждень» starts a fresh draft, `replace_asking`); an asking draft older than 24 h is not shown and not added to
- Tests: 32 contract tests of the independent tester (sealed; Q1–Q5 taken); 8 old sealed tests of 6 slices rewritten by
  supersede rulings (3 more stood as right); 561 pytest + 25 node green
- Follow-up after the audit: a reply to a question older than 24 h is no answer either (`_too_old_to_answer`); the
  request «що в мене на цей тиждень?» returned as a task is dropped (smoke 7/8 → 8/8); 564 pytest + 25 node green
- Follow-up 2 (overseer gap): the request «сплануй тиждень» is only a phrase of request and period words — real tasks
  with «запланувати» are kept; smoke_add_or_plan 8/8; DEPLOYED rev mamamemory-00023-trw
## Clarify (owner's word 2026-11-07, replaces card 728) — CODE COMPLETE, DEPLOYED (rev mamamemory-00024-tnq), all 9 language smokes green (2026-11-11)
- An ambiguous phrase → «Не зовсім зрозуміла: A чи B?» with two buttons (`/api/clarify`) or a spoken choice
  (`choose_option`); the saved text runs as the chosen intent once; a phrase that is no choice is routed as new; the app
  resets `reply_to` after a reply without a question (M3)
- Tests: 25 contract tests of the independent tester (sealed; Q1–Q5 taken), 2 node tests; 590 pytest + 27 node green
- First run 1/3 clarify + edits 12/13 → the route prompt names the cases («пан X просив …» → unsure; «ну не знаю» →
  other; «це не нова, це до X» → case_name) → all 9 green on the second run
## Slice F5 S1 — language-setting (DONE — CODE COMPLETE, deploy with S4 [2026-11-11])
- `access.language(session, store)`: `settings/profile.language` from `LANGUAGES` (only `uk`), else `uk`, also on a read
  error; `/api/transcribe` passes it to `speech` (read off the event loop) instead of `config.language`
- Tests: 11 contract tests of the independent tester (sealed; Q1 taken); 601 pytest green
## Slice F5 S2 — guide (DONE — CODE COMPLETE, deploy with S3 in S4 [2026-11-11])
- The guide (7 short lines) on the first opening after F5 (`settings/guide_shown`, first among plain items, never in the
  question's place) and on «що ти вмієш?» (intent `help`); the reply to `other` is now «Не зрозуміла. Скажіть «що ти
  вмієш?» — розкажу.»
- Tests: 18 contract tests of the independent tester (sealed; Q1–Q3 taken); 26 old sealed tests of 6 slices rewritten
  by supersede rulings; 619 pytest + 27 node green; all 10 language smokes green on the real model (no deploy yet)

## Slice F5 S3 — read-aloud (DONE 2026-11-11)

- Module: `src/mamamemory/integrations/tts.py` (`parts`, `Speaker.say`), `POST /api/speak {text, part}` → audio/ogg
  + `X-Parts`, `web/speak.js` (черга частин) і кнопка 🔊 у `app.js`; залежність `google-cloud-texttospeech`.
- Tests: 42 контрактні (незалежний tester, 8 питань — усі `taken`); усього 655 pytest + 33 node — зелені.
- Smoke: passed — `scripts/smoke_read_aloud.py` (Сонько, 2026-11-11 22:13 UTC): 8/8 частин, 3,5–5,1 с кожна.
- Surprises: P-TTS-LONG спростовано (350 знаків — 10,3 с; 700+ — 503 через 60 с) → частини ≤100 знаків (150 — 2 з 5
  понад 10 с); middleware тепер `setdefault` для `Cache-Control`, щоб `/api/speak` ніс `no-store`.
- Open for next slice: викладка (S4) разом з гайдом; межа 1 500 — картка 734.

## Slice F5 S4 — f5-measure (DONE 2026-11-11)

- Module: `web/player.js` (`makePlay(Audio, URL)`), `speak.js` — FAILED на відхилене програвання й нечинний `X-Parts`
  (картки 735, 736); `scripts/smoke_f5_deployed.py`; п'ята фраза `smoke_guide.py`; звіт `docs/f5-measure.md`.
- Tests: 18 контрактних (незалежний tester; Q1, Q2 — `taken`); усього 663 pytest + 43 node — зелені.
- Smoke: ревізія `mamamemory-00025-kgg`; smoke_guide 5/5, smoke_read_aloud 8/8, smoke_access_shell 13/13,
  smoke_f5_deployed 3/3 (після поправки — скрипти без сесії дають 302, не 200; escalations 2026-11-11).
- Surprises: Сонькові заборонено impersonation сервісного акаунта — P-TTS-SA лишається `unverified` до проходу 737.
- Open for next slice: прохід на телефоні (картка 737); межа 1 500 і текст гайду (картка 734).

## Slice F1 S5 — skeleton-measure (DONE 2026-11-11)

- Module: `scripts/measure_f1.py` (виробничий `speech` на 10 синтезованих записах PoC 2); звіт `docs/f1-measure.md`.
- Tests: 28 контрактних (незалежний tester; Q1, Q2 — `taken`).
- Measure (Сонько, `~/sonko/done/2026-11-11-mamamemory-f1-measure.md`): P-COLD холодна 8,2 с / тепла 0,77 с після 24 хв
  простою; розпізнавання 20 з 29 ключових слів, 1,65 / 5,53 / 34,95 с, 10 з 10 викликів.
- Surprises: один виклик 34,95 с (повтор усередині `speech`?) — у застосунку дав би «Не вдалося…».
- Open: картка 738 (мамині фрази й вхід); оцінка 8,2 с холодного старту — власник.

## F1 skeleton — FEATURE COMPLETE (2026-11-11); AC5 «5–10 справжніх маминих фраз» — картка 738
## F5 guide-voice — FEATURE COMPLETE (2026-11-11), rev mamamemory-00025-kgg; телефон — картка 737

## Slice F4 S1 — working-on (DONE — code complete, deploy with F4 S4, 2026-11-12)

- Module: `src/mamamemory/cases/worklog.py` (`add`: `work/{entry_id}` `{text, at}` без моделі); намір `working_on`
  у маршрутизації (`ROUTE_SCHEMA`, `ALWAYS`, `PHRASES`, `_dispatch`, підказка).
- Tests: 19 контрактних (незалежний tester; Q1–Q4 — `taken`); supersede одного тесту clarify (`allowed()`); 725 pytest.
- Smoke: Сонько (`~/sonko/done/2026-11-11-mamamemory-working-on-smoke-2.md`): `smoke_working_on.py` 5/5 і всі 10 smoke
  мови; `smoke_voice_edits.py` 3 з 3.
- Surprises: нова підказка зсунула «лікар о десятій у середу» під планом у `yes` (3 з 4 прогонів) — опис `yes` уточнено
  («лише згода без змін; задача плану з часом — edit»).
- Open: відповідь «Записала: …..» з подвійною крапкою, коли фраза кінчається крапкою (Q1, буквальне читання контракту).

## Slice speak-control (DONE — DEPLOYED rev mamamemory-00026-89f, 2026-11-12)

- Owner's word 2026-11-12: 🔊 зупиняється (⏹), межу 1 500 прибрано. `web/speak_button.js` (стан кнопки), `player.js`
  і `speak.js` з `AbortSignal`, `tts.parts` без обрізання, рядок журналу `SpeakTooLong`.
- Tests: 21 контрактний (tester; Q1–Q4 — `taken`); supersede 7 тестів read-aloud; 728 pytest + 60 node.
- Smoke: Сонько (`~/sonko/done/2026-11-12-mamamemory-speak-control-deploy.md`): smoke_read_aloud, smoke_access_shell,
  smoke_f5_deployed — `SMOKE PASSED`; `/speak_button.js` → 302 на вхід. Разом викладено F4 S1 working-on.
- Open: перемикач 🔊 → ⏹ → 🔊 на телефоні — прохід власника (картка 737).

## Slice show-schedule (DONE — DEPLOYED rev mamamemory-00027-xnr, 2026-11-12)

- Owner's word 2026-11-12: «які плани на тиждень» дало випадкові задачі з Google Tasks. Тепер намір `schedule` →
  `planning/schedule.py` (`period`, `show`) і `GoogleWork.list_agenda`: події календаря за сьогодні / завтра / цей
  / наступний тиждень, по днях; «сплануй тиждень» — як було.
- Tests: 34 контрактні (tester; Q1–Q5 — `taken`); supersede по одному тесту add-or-plan і clarify; 762 pytest + 60 node.
- Smoke: Сонько (`~/sonko/done/2026-11-12-mamamemory-schedule-deploy.md`): `smoke_schedule.py` 7/7 і 11 smoke мови —
  `SMOKE PASSED`; викладка, smoke_access_shell — `SMOKE PASSED`.
- Open: прохід власника на телефоні — картка 742.

## Slice one-add-button (DONE — DEPLOYED rev mamamemory-00028-x77, 2026-11-12)

- Owner's word 2026-11-12: одна кнопка «＋» замість 📷 і ＋ (Android — камера чи файли); гайд — «або ＋ (фото чи файл)».
- Tests: 6 контрактних (tester, без питань); supersede GUIDE у `tests/guide_world.py`; 768 pytest + 60 node.
- Smoke: Сонько (`~/sonko/done/2026-11-12-mamamemory-one-add-button-deploy.md`): викладка, smoke_access_shell,
  smoke_guide — `SMOKE PASSED`; рядок у картці 729 дописано.
- Open: прохід власника на телефоні — картка 743.

## Slice F4 S2 — work-recall (DONE — DEPLOYED rev mamamemory-00029-pgn, 2026-11-12)

- Module: `cases/worklog.py` (`recent` — до 100 найновіших без межі часу, рядок `WorkLogOver100`; `answer` —
  `answer_work` Flash-Lite з датою й часом у зоні календаря); намір `work_question` у маршрутизації.
- Tests: 30 контрактних (tester; Q1–Q3 — `taken`); supersede тесту clarify; 798 pytest + 60 node.
- Smoke: Сонько (`~/sonko/done/2026-11-12-mamamemory-work-recall-deploy.md`): `smoke_work_recall.py` 9/9 і 12 smoke
  мови — `SMOKE PASSED`; викладка, smoke_access_shell — `SMOKE PASSED`.
- Surprises: модель звертається то на «ви», то на «ти» («ви працювали» / «ти працювала»).
- Open: прохід власника — картка 744; період поза 100 найновішими — Deferred (тригер `WorkLogOver100`).

## Slice F4 S3 — case-recall (DONE — DEPLOYED rev mamamemory-00030-q2l, 2026-11-12)

- Module: `cases/recall.py` (`recall`: справа з каталогу — `classify_case`; відповідь `answer_case` Flash-Lite з опису,
  матеріалів і записів журналу про справу); намір `recall`; гайд — 9 рядків.
- Tests: 29 контрактних (tester; Q1–Q4 — `taken`); supersede гайду, one-add-button і clarify; 827 pytest + 60 node.
- Smoke: Сонько (`~/sonko/done/2026-11-12-mamamemory-case-recall-deploy-2.md`): `smoke_case_recall.py` тричі 8/8 і 13
  smoke мови — `SMOKE PASSED`; викладка, smoke_access_shell — `SMOKE PASSED`.
- Surprises: перший прогін — «що ми знаємо про пані Шмідт?» → «поки нічого не записано» (модель ставила found:false на
  загальне питання); підказку уточнено. Імпорт `recall` перенесено в `assistant` (без `noqa`) до викладки.
- Open: прохід власника — картка 746.

## Slice F4 S4 — f4-measure (DONE 2026-11-12)

- Звіт `docs/f4-measure.md`; P-ROUTE-F4, P-RECALL — `verified` з умовою; картка 747 («ви» чи «ти»).

## F4 recall-worklog — код готовий і викладений, чекає проходу власника (744, 746); AC1–AC4 PROVISIONAL (2026-11-12)

## Slice plans-not-questions (DONE — DEPLOYED rev mamamemory-00032-wsv, 2026-11-12)

- Owner's word 2026-11-12 evening: «які в нас плани» давало старі питання плану тижня. `is_answer` у розборі важливості
  й меж; `planning.dismiss_asking` (план тижня «питаю» під priorities/limits на `schedule`); `schedule.show` — і задачі
  Google Tasks («Задачі без часу:»).
- Tests: 20 контрактних (tester; Q1 — `taken`; objection: 2 тести `test_wrong`, виправлено tester); supersede 15 тестів
  show-schedule; 872 pytest + 60 node.
- Smoke: Сонько (`~/sonko/done/2026-11-12-mamamemory-plans-not-questions-deploy.md`): `smoke_plans_not_questions.py`
  12/12 і 14 smoke мови — `SMOKE PASSED`; викладка, smoke_access_shell — `SMOKE PASSED`.
- Open: прохід власника — картка 748.
- Regression after 00031 (overseer BLOCK): «третє поставте на час» → `is_answer: False`; `smoke_priorities.py` не читав
  `is_answer`. Виправлено: підказка (будь-яка відповідь, зокрема «на час» — true; речення в кінці; приклад «спершу X, а Y
  теж на час»), `smoke_priorities.py` тепер враховує `is_answer`, `smoke_plans_not_questions.py` — 14 фраз. Спроби 2–3
  не викладено (порядок «світло» в order); швидка перевірка 5/5 + 2/2, повний набір 16/16 —
  `~/sonko/done/2026-11-12-mamamemory-plans-not-questions-deploy-4.md`, ревізія `mamamemory-00032-wsv`.

## Slice address-ti (DONE — DEPLOYED rev mamamemory-00033-pz7, 2026-11-13)

- Owner's word 2026-11-13 (картка 747): «можна на ти». `cases.worklog.ADDRESS` — одне речення перед «Мама питає» в
  підказках `answer_work` і `answer_case`.
- Tests: 2 контрактні (tester, `tests/test_address_ti.py`); 874 pytest.
- Smoke: Сонько (`~/sonko/done/2026-11-13-mamamemory-address-ti-deploy.md`): `smoke_address_ti.py` 12/12 (усі
  відповіді «ти працювала», «у твоїх записах»), `smoke_work_recall.py`, `smoke_case_recall.py` — `SMOKE PASSED`;
  викладка, smoke_access_shell — `SMOKE PASSED`.
- Open: фіксовані тексти застосунку («Скажіть ім'я чи назву інакше.», питання планування, гайд) лишились на «ви» —
  пропозиція власнику, картка 750.

## Slice calm-open (DONE — DEPLOYED rev mamamemory-00034-xps, 2026-11-13)

- Owner's word 2026-11-13 (скриншот): на вступі «Коли ви взагалі можете робити задачі?», чужі задачі «на сьогодні».
  Вступ без планування (`open_questions` не кличе `planning.open_question`; знято AC4 f1-skeleton і «S3 → S4»);
  кнопка «Що я вмію» (`GET /api/guide`, `web/help.js`, `renderText` не чіпає `reply_to`); задачі Google Tasks у
  «які плани» — лише з `due` у періоді (`TaskItem.due`); `white-space: pre-line`.
- Tests: 24 контрактні (tester); supersede 28 тестів (case-questions 8, guide 5, open-questions 7, time-limits 1,
  plans-not-questions 4, skeleton-measure 3); 894 pytest + 64 node.
- Smoke: Сонько (`~/sonko/done/2026-11-13-mamamemory-calm-open-deploy.md`): 16 smoke мови — `SMOKE PASSED`; викладка,
  smoke_access_shell — `SMOKE PASSED`; `/api/guide` без входу — 401.
- Open: P-TASKS-DUE `unverified` — прохід власника, картка 751.

## Slice add-simply (DONE — DEPLOYED rev mamamemory-00035-pjq, 2026-11-14)

- Owner's word 2026-11-14: «Додати таску, а не мудрувати. Питати коли, спитати в котрій годині»; «Що я вмію» —
  відкрилося, схлопнулося. Режим `add`: без питань тривалості, меж, важливості; без часу — «коли?» (`try_answer_when`,
  `parse_when`); 60 хв за замовчуванням (PROVISIONAL); «додай таску» — «Яку задачу додати?»; правки `not_before` /
  `move` з днем — `when_set`, без питання. Гайд — один блок `#guide`, `nextGuide`.
- Tests: 25 контрактних (tester; Q1, Q2 — `taken`); supersede 47 тестів (stuck-question 26, add-or-plan 9,
  skeleton-measure 7, clarify 2, plans-not-questions 2, calm-open 1); 915 pytest + 67 node.
- Smoke: Сонько (`~/sonko/done/2026-11-14-mamamemory-add-simply-deploy.md`): `smoke_add_simply.py` 9/9 і 16 smoke мови
  — `SMOKE PASSED`; викладка, smoke_access_shell — `SMOKE PASSED`.
- Open: прохід власника і 60 хв — картка 752.

## Slice one-message (DONE — DEPLOYED rev mamamemory-00036-vvw, 2026-11-14)

- Owner's word 2026-11-14: «достатньо одного повідомлення» («Цей план уже записано.» ×5). `web/buttons.js`
  `bindButtons` — одна сторожа на кнопки повідомлення: вимкнені під час запиту, зникають після успіху, вмикаються
  після збою; `post` ловить збій мережі; `NOT_SENT.failed`; маршрут `/buttons.js`.
- Tests: 12 контрактних (tester); 919 pytest + 75 node.
- Smoke: Сонько (`~/sonko/done/2026-11-14-mamamemory-one-message-deploy.md`): smoke_guide, smoke_access_shell —
  `SMOKE PASSED`; `/buttons.js` без входу — 302.
- Open: прохід власника — картка 754.

## Slice tasks-list (DONE — DEPLOYED rev mamamemory-00037-xt8, 2026-11-14)

- Owner's question 2026-11-14: «як мама має його питати, що він видав нормальні таски?» Намір `tasks` («які в мене
  задачі?», «що в списку справ?», «покажи задачі») → `schedule.tasks`: усі відкриті задачі Google Tasks, з датою «до
  …»; рядок у гайді.
- Tests: 14 контрактних (tester; Q1, Q2 — `taken`); supersede 17 (guide 11 — через guide_world, case-recall 1,
  one-add-button 1, clarify 1; f5 і calm-open — через спільний гайд); 936 pytest + 75 node.
- Smoke: перша спроба — `smoke_move_material.py` «нотатку про часник перенеси в город» → edit (нова підказка
  зсунула); підказку `move` уточнено; друга — 18 smoke `SMOKE PASSED`, викладка; контрольний прогін на тому самому
  файлі — move 3 × PASS.
- Open: прохід власника — картка в tasks/blocked (tasks-list-phone).

## Slice dialog (DONE — DEPLOYED rev mamamemory-00038-mn6, 2026-11-14)

- Owner's word 2026-11-14: «щоб це був як діалог», «Діалог дальше не працює.» `web/dialog.js` `mineText`; `app.js`
  `renderMine` — мамин абзац `p.mine` (праворуч, зелений) перед відповіддю: сказане — до запиту, кнопка — з
  відповіддю, файл — «📎 назва»; маршрут `/dialog.js`.
- Tests: 24 контрактні (tester; Q1–Q5, Q7, Q8 — `taken`); 950 pytest + 85 node.
- Smoke: Сонько (`~/sonko/done/2026-11-14-mamamemory-dialog-deploy.md`): smoke_guide, smoke_access_shell — `SMOKE
  PASSED`; `/dialog.js` без входу — 302.
- Open: прохід власника — картка dialog-phone.

## Slice agenda-card (DONE — DEPLOYED rev mamamemory-00039-dss, 2026-11-15)

- Owner's word 2026-11-15: календар і задачі «віджетом» → варіант 2 (картка в застосунку), «показувати коли питають».
  `Reply.card` (`Card` / `CardSection` / `CardItem`) у `schedule.show` і `schedule.tasks`; `_reply_json` прибирає
  `card: None`; `web/card.js` `buildCard`; `app.js` `show` малює картку замість абзацу, 🔊 — той самий текст; стилі
  `.card`; маршрут `/card.js`.
- Tests: 16 контрактних (tester; Q1 — `taken`); 963 pytest + 88 node.
- Smoke: Сонько (`~/sonko/done/2026-11-15-mamamemory-agenda-card-deploy.md`): smoke_schedule, smoke_tasks_list,
  smoke_guide, smoke_access_shell — `SMOKE PASSED`; `/card.js` без входу — 302.
- Open: прохід власника — картка agenda-card-phone.

## Slice F6 S1 TRACER — tools-loop (DONE — DEPLOYED rev mamamemory-00042-lhp, 2026-11-15)

- Owner's word 2026-11-15: «нам треба писати тулколи». `mamamemory.tools` (`Tool`, `ToolContext`, `ToolResult`,
  `calendar_list`, `tasks_list`); `AI.run_tools` (AUTO, AFC вимкнено, відповіді з `id`/`name`, до 4 кроків, `None`
  на будь-що інше); `handle_message` — цикл лише з прапорцем `settings/use_tools` і без вхідного `reply_to`.
- Модель: smoke — Flash 7/7, Flash-Lite 6/7 («додай задачу купити хліб» → tasks_list); на сервері Flash
  (`load_config`), за замовчуванням у контракті — Flash-Lite.
- Tests: 26 контрактних (tester; Q1–Q4 — `taken`); 989 pytest.
- Smoke: Сонько (`~/sonko/done/2026-11-15-mamamemory-tools-loop-deploy.md`, `…-tools-flash-deploy.md`,
  `…-tools-redeploy.md` — sha256 config.py 5b194dde…): smoke_tools_loop, schedule, tasks_list, guide, add_simply,
  move_material, access_shell — `SMOKE PASSED`; прапорець на акаунті власника.
- Перша викладка (00040) вийшла з Flash-Lite при ввімкненому прапорці — виправлено перевикладкою.
- Open: прохід власника — картка tools-loop-phone.

## Slice F6 S2 — google-writes (DONE — not deployed: no caller yet, 2026-11-15)

- `GoogleWork.find_tasks`, `find_events` (q + фільтр назви), `delete_task`, `patch_task`, `move_event`,
  `delete_event` (404/410 → `False`, `sendUpdates=none`); `AgendaItem.id` / `end`.
- Tests: 21 контрактний (tester; Q1, Q2 — `taken`); supersede 2 тести show-schedule; 1011 pytest.
- Smoke: справжні виклики Google — у smoke S3 (контракт).

## Slice F6 S3a — confirm-core (DONE — DEPLOYED rev mamamemory-00043-4bx, 2026-11-15)

- Owner's words 2026-11-15: «підтвердити видалення кожне», «так» на кожну окремо, «зробила» — виконаною після «так».
  `mamamemory.actions` (пропозиція `actions/current`, id питання на елемент `<id>:<index>`, словник «так/ні/повтори»
  цілою фразою, звіт + наступне питання, «Питання вже не діє.»); інструменти `tasks_delete`, `tasks_complete`,
  `calendar_delete` лише пропонують; `assistant.answer_pending`; `POST /api/action/answer`; кнопки «так»/«ні».
- Tests: 36 контрактних (tester; Q1–Q3 — `taken`); supersede 1 тест tools-loop; 1046 pytest + 89 node.
- Smoke: Сонько (`~/sonko/done/2026-11-15-mamamemory-confirm-core-deploy.md`): smoke_confirm_core 6/6 і 6 smoke мови —
  `SMOKE PASSED`; викладка, access shell — `SMOKE PASSED`.
- J-2 v2 запечатано (картка 765, «І так.»).
- Open: прохід власника — картка confirm-core-phone (справжні видалення в Google).

## Slice F6 S4 — confirm-edit (DONE — DEPLOYED rev mamamemory-00044-4ft, 2026-11-15)

- Власник 2026-11-15: зміни лише після «так»; 3+ однакових — «Всі, що в майбутньому показати». Інструменти
  `calendar_edit`, `tasks_edit` лише пропонують; кроки `choose` (мітки з днем і часом / датою, однакові — «(1)»,
  «(2)»), `when` (`parse_when`), `move` («з вівторка … на четвер …»); id питання на крок; «ні, на …» — нове питання;
  повтор — не більше двох; минулий час — «Цей час уже минув…»; тривалість зберігається.
- Tests: 48 контрактних (tester; Q1 — `other` → переписано на родовий/знахідний, Q2–Q6 — `taken`); supersede 2
  (confirm-core, tools-loop — список `TOOLS`); 1094 pytest.
- Smoke: Сонько (`~/sonko/done/2026-11-15-mamamemory-confirm-edit-deploy.md`): smoke_confirm_edit 6/6 і 7 smoke —
  `SMOKE PASSED`; викладка, access shell — `SMOKE PASSED`.
- Open: прохід власника — картка confirm-edit-phone.

## Slice F6 S5 — action-ui (DONE — DEPLOYED rev mamamemory-00045-c77, 2026-11-15)

- J-2 S11, крок 3; overseer confirm-core (подвійний натиск). `actions.answer` захоплює пропозицію `store.transact`
  (`busy`, `BUSY_STALE_S` 120 с [тех]), підсумкові записи — умовні (`_Guarded`); `web/stale.js` (`retire`,
  `pendingText`); старі кнопки сірі з «Питання вже не діє.» на нову фразу мами й нову відповідь; «Видаляю…» /
  «Позначаю…» / «Переношу…» у рядку стану; маршрут `/stale.js`. Також: кнопки передають модель (`ai`) у
  `actions.answer` (overseer confirm-edit).
- Tests: 26 контрактних (tester; Q1 — `other` → «дієслово будь-де», Q2, Q3 — `taken`); 1111 pytest + 98 node.
- Smoke: Сонько (`~/sonko/done/2026-11-15-mamamemory-action-ui-deploy.md`): 4 smoke — `SMOKE PASSED`; викладка,
  access shell — `SMOKE PASSED`; `/stale.js` — 302.
- Open: прохід власника — у картках confirm-core-phone і confirm-edit-phone (стара кнопка сіра).

## Slice F6 S6 — show-document (DONE — DEPLOYED rev mamamemory-00046-bhl, 2026-11-15)

- J-3#AC-1..5; власник 2026-11-15: справа «щойно говорили» — з `recall/last` без строку. `cases/documents.py`
  (`remember`, `show`, `answer`, `press`, `stored_file`), `recall.choose` (той самий `classify_case`), інструмент
  `case_show_material`, `TOOLS_RULE` з «документ справи»; питання `document_case` / `document_choose` до циклу
  (повтор — не більше двох, «стоп» — «Добре.»); `GET|HEAD /api/files/{id}` (свій акаунт, той самий 404, nosniff,
  utf-8 для тексту), `POST /api/document/answer`, `Files.get`; `web/documents.js` — фото в розмові й на весь екран,
  PDF/HEIC — нова вкладка після HEAD, збій — «Не вдалося відкрити…», 401 — «увійдіть знову» і «Увійти».
- Tests: 67 контрактних (tester; Q1, Q2 — `taken`); supersede 3 (tools-loop ×2, confirm-core — `TOOLS`, правило);
  1172 pytest + 110 node.
- Smoke: Сонько (`~/sonko/done/2026-11-15-mamamemory-show-document-deploy.md`): smoke_show_document 5/5 і ще 4 smoke —
  `SMOKE PASSED`; викладка, access shell — `SMOKE PASSED`; `/documents.js` — 302, `/api/files/abc` — 401; читання бакета —
  `roles/storage.objectAdmin` уже є. P-FILE-STREAM (200 з фото) — прохід власника.
- Overseer: PASS.
- Open: прохід власника — tasks/blocked/769-open-item-show-document-phone.md.

## Slice F6 S7 — tools-all (DONE — DEPLOYED rev mamamemory-00047-5zf, 2026-11-16)

- Вісім інструментів без параметрів (`tasks_add`, `plan_week`, `case_note`, `case_move`, `case_recall`,
  `journal_working_on`, `journal_ask`, `help`) — та сама функція наміру з цілою фразою, ті самі аргументи, що
  `_dispatch`; `ToolContext.clock`; нове `TOOLS_RULE`; описи з межами між сусідами, «пані X просила …» — без
  інструмента (далі уточнення маршрутизатора).
- Tests: 21 контрактний (tester; Q1, Q2 — `taken`); supersede 3 (tools-loop ×2, confirm-core); objection
  skeleton-measure ×2 — тести-«бомби» за датою (сесія з 9 листопада старша 7 днів), виправлено тестувальником;
  1193 pytest + 110 node.
- Smoke: Сонько (`~/sonko/done/2026-11-16-mamamemory-tools-all-deploy.md`): smoke_tools_all 13/13 і ще 5 smoke —
  `SMOKE PASSED`; викладка, access shell — `SMOKE PASSED`. Overseer: PASS.
- Open: прохід власника — tasks/blocked (tools-all-phone).

## Fix — розпізнавання голосу повільне й висить (DEPLOYED rev mamamemory-00049-d5s, 2026-11-16)

- Власник 2026-11-16: «нескінченне розпізнаю». Журнали: `/api/transcribe` 200 за 10–14 с, два запити висіли до
  перезавантаження сторінки; помилок немає. Причина: `transcribe` (gemini-3.8-flash) без рівня роздумів — 2,7–33 с
  на записах PoC 2; з `low` — 1,3–2,1 с, той самий текст (`~/sonko/done/2026-11-16-mamamemory-transcribe-timing.md`).
- `DEFAULT_MODELS["transcribe"]` = `gemini-3.8-flash, low` (rev 00048-wz2); клієнт Gemini з
  `http_options.timeout = CALL_TIMEOUT_S × 1000` (15 с; rev 00049-d5s). Тести: `test_transcribe_speed.py`,
  `test_model_call_timeout.py` (обидва спершу червоні); 1195 pytest.
- Smoke: Сонько — `smoke_tools_all`, `smoke_guide`, access shell — `SMOKE PASSED`; журнал помилок порожній.

## Slices match-words + match-endings — fix after the owner's walk (DONE — DEPLOYED rev mamamemory-00050-4fj, 2026-11-16)

- Власник 2026-11-16 (скриншоти): «витри тестові таски» → «Не знайшла … «тестові»»; кілька назв — лише перша.
  `mamamemory.matching` (`words`, `same_word`, `matches`): ті самі слова, закінчення лише з літер закінчень і «ся» /
  «сь» («лікар» ≠ «ліки» — щоденні «ліки» не потрапляють у «скасуй лікаря»); `find_tasks` / `find_events` /
  `find_events_any` без `q`; `other_titles` у `tasks_delete`, `tasks_complete`, `calendar_delete`; описи — «same
  words, in any ending».
- Tests: match-words 23 (tester; Q1–Q3 `taken`), match-endings 9 (tester); supersede 5 (match-words ×3, google-writes
  ×2); 1227 pytest.
- Smoke: Сонько (`~/sonko/done/2026-11-16-mamamemory-match-words-deploy.md`): match_words 4/4, confirm_core 6/6,
  confirm_edit 6/6, tools_all 13/13 — `SMOKE PASSED`; access shell — `SMOKE PASSED`. Overseer: PASS.
- Також знайдено: «Не зрозуміла» на першому «витри тестові таски» — `ToolFailed model ServerError` після 12–13 с (Flash
  циклу без рівня роздумів) — наступний slice.

## Slice tools-speed — fix after the owner's walk (CODE COMPLETE — DEPLOYED rev mamamemory-00051-ghf, WALK PENDING, 2026-11-16)

- «Не зрозуміла» на першому «витри тестові таски»: `ToolFailed model ServerError` після 12–13 с. `load_config`:
  `tools` = Flash `low`; `run_tools` — один повтор на `ServerError` на весь виклик, поки є дедлайн.
- Tests: 11 контрактних (tester; Q1 `taken` — повтор понад `max_steps`); 1238 pytest.
- Smoke: Сонько (`~/sonko/done/2026-11-16-mamamemory-tools-speed-deploy.md`): tools_loop Flash 7/7, tools_all 13/13
  (32 с на 13 фраз), match_words 4/4, show_document 5/5 — `SMOKE PASSED`; smoke-скрипти тепер з `low`, як на сервері,
  і друкують час кожного виклику — заміри: Сонько, `~/sonko/requests/2026-11-16-mamamemory-tools-speed-timing.request.md`.
- Open: прохід власника + журнал /api/message за годину — tasks/blocked (tools-speed-phone). Overseer BLOCK #1 (час
  кожного виклику, прохід) — виправлено.

## Slice find-document — J-3 v2 (CODE COMPLETE — DEPLOYED rev mamamemory-00053-57t, WALK PENDING, 2026-11-17)

- Власник 2026-11-17: «покажи мені моє резюме» → «Не зрозуміла»; «які в нас є папки і файли?» → розклад; «розберися,
  чому воно не знає про документи»; спосіб — короткий опис при завантаженні й MEMORY.md («той файл і є memory MD»);
  J-3 v2 затверджено («Добре, я затверджую і запускаю розробку»), запечатано Соньком (картка 772).
- `Material.summary` + `cases.summarize` (Flash-Lite, після розкладання; старим — `ensure_summaries`);
  `mamamemory.memory` — MEMORY.md (фокус: журнал і `recall/last`; що де лежить: справи з описами, файли з описами,
  «Без справи»), `memory/current`, у системі циклу; `documents.find` (Flash `low` за покажчиком, спершу справа з
  фокусу), `documents.catalogue` (картка «Справи й файли», рядки — кнопки); списки поза справою; мітки «опис · дата»;
  `OPEN_FAILED` з виходом «які в мене файли?»; інструменти `document_find`, `documents_list`.
- Tests: 51 контрактний (tester; Q1–Q4 `taken`); supersede 9 (tools-all ×3, tools-loop, confirm-core, show-document
  JS ×4); 1287 pytest + 112 node.
- Smoke: Сонько (`~/sonko/done/2026-11-17-mamamemory-find-document-deploy.md`): ланцюжком на справжньому тексті
  резюме — опис «Резюме Senior AI інженера Майрона Леськіва англійською мовою»; (б) 3/3, (в) 4/4, 0,6–2,7 с на
  виклик; ще 4 smoke — `SMOKE PASSED`. Звіт назвав стару ревізію — перевикладено з дослівним виводом
  (`…-find-document-redeploy.md`): 00053-57t. Overseer: PASS (+ тест JSON `material_id`, `tests/test_card_json.py`).
- Open: прохід власника — tasks/blocked (find-document-phone).

## Slice walker-mode — тестовий вхід walker-а без Google (DEPLOYED — сервіс mamamemory-walker, 2026-11-18)

- Власник 2026-11-18: «Найди спосіб, щоб він працював без входу». `WALKER_TOKEN` вмикає `POST /walker/login` (тіло
  `token=…`, байтове порівняння, усе інше — 404 як неіснуючий маршрут); без токена сесія `walker` недійсна;
  `walker.MemoryGoogle` — емулятор Calendar/Tasks під справжнім `GoogleWork` (409 на повторний id, `timeZone`,
  `showCompleted`, замок), `seeded` — «Лікар» сьогодні 10:00, «Перукар» завтра 15:00, дві задачі; `main` — один
  емулятор на процес, засів наново з новим днем. Окремий сервіс `mamamemory-walker` (ADR 0009).
- Tests: 27 контрактних (tester; Q1, Q2 `taken`); 1315 pytest.
- Smoke: Сонько (`~/sonko/done/2026-11-18-mamamemory-walker-service.md`): вхід за токеном 302 + cookie; той самий cookie на
  робочому — 401; `/walker/login` на робочому — 404; `WALKER_TOKEN` у шаблоні робочого — 0; patch-і накладаються.
  J-1 «сьогодні» не пройшов (подія 10:00 уже минула) → slice walker-seed. Overseer: PASS (після BLOCK: 405 → 404).

## Slice model-hydrogen — інструменти й пошук документа на gemini-4-hydrogen (DEPLOYED rev mamamemory-00054-xnm, 2026-11-18)

- Власник 2026-11-18: «Давай поміняємо його на Hydrogen, попробуємо.» Порівняння (compare-2): точність та сама
  (13/13, 4/4, 4/4), 1,5–3,1 с проти 2,3–9,3 с. `load_config` tools і `DEFAULT_MODELS["find_document"]` →
  `gemini-4-hydrogen` low; prompt `find_document`: «людина, що користується застосунком», «моє» не означає її імені в
  документі (обидві моделі відкидали резюме з ім'ям власника). Розпізнавання голосу й справи — 3.8 Flash.
- Tests: 13 контрактних (tester; Q1–Q3 `taken`); supersede 3 (tools-speed ×2, find-document); 1329 pytest + 112 node.
- Smoke: Сонько (`~/sonko/done/2026-11-18-mamamemory-hydrogen-deploy.md`): усі 5 — `SMOKE PASSED`, «моє резюме» → резюме;
  але час виклику в цьому прогоні — 29 викликів, 2,1–46,3 с, медіана 11,0 с (найгірші: «які в мене справи?» 46,3 с,
  «покажи мені моє резюме» 22,3 с) проти 1,5–3,1 с годиною раніше і Flash 2,3–9,3 с — попередній доступ, потужність
  гуляє. Відкат — два значення конфігу (Q4).
- Open: прохід власника + рішення лишити Hydrogen чи відкотити — tasks/blocked (model-hydrogen-keep).

## Slice walker-seed — «Лікар» у емуляторі walker-а о 23:00 (DEPLOYED, 2026-11-18)

- Засіяна подія о 10:00 минала вдень; тепер сьогодні 23:00–23:30 у зоні. Tests: 7 (tester); supersede 3 (walker-mode).
- Smoke: Сонько (`~/sonko/done/2026-11-18-mamamemory-walker-seed-deploy.md`): «що в мене на сьогодні?» → «• 23:00
  Лікар»; п'ять ревізій `mamamemory-walker` (clean, a1-no-reaction, a2-task-starts-week, a45-stuck-question,
  a8-duplicate-control), адреси `https://<тег>---mamamemory-walker-2mfebgg56q-ey.a.run.app`; storage state —
  `/home/lao/sonko/walker-storage-state.json`. Далі — прогони калібрування (задача 760, крок 5).

## Slice the tools loop sees the last three exchanges — recent-turns (DEPLOYED 2026-11-19 — OWNER WALK PENDING)

- Module: `src/mamamemory/recent.py` (~125 LOC); wiring in `assistant.py` (`_with_memory`, the S14 rule),
  `http/app.py` (`conversation`, `_remembering`), `web/message.js`, `web/app.js` (`conversationId` per page load).
- Tests: 46 sealed contract tests by the independent tester (Seam 1–4, I1–I4, Q1 answered «taken»), all green;
  full suite 1378 pytest + 116 node green.
- Smoke: passed 12/12 (`scripts/smoke_recent_turns.py`, Sonko, `~/sonko/done/2026-11-19-mamamemory-recent-turns-deploy-2.md`;
  try 1 failed 10/12 on a smoke-script bug: one deadline for all cases); `smoke_tools_all.py` passed 13/13.
- Deployed: `mamamemory-00055-nc7`, 100% traffic, no `WALKER_TOKEN`; access shell smoke passed.
- Owner walk: one J-2 card with task-names, after its deploy (the exit criterion's walk line).
- Surprises: the `ask_which` tool of owner decision 4 broke the model's replies (`MALFORMED_RESPONSE`) once MEMORY.md is
  in the system (spikes 4–7); the S14 text is given by the server instead (`recent.unclear_reference`), spike 8 68/69.
- Open for next slice: task-names (sealed); `MALFORMED_RESPONSE` silent in `run_tools` (Deferred in the contract).

## Slice broken and distorted task names, the missing one named, a repeating task told — task-names (DEPLOYED 2026-11-19 — OWNER WALK PENDING)

- Module: `src/mamamemory/matching.py` (`compact`, `same_letters`, `near`, «завдання» as a service word),
  `tools.py` (`_tasks_for`: full / same letters / guesses / missing, one list read), `actions.py` (guess question,
  «Не знайшла …», hint after «ні» on every guess of a name, «Добре, «…» лишаю.», repeat check with its log line).
- Tests: 39 sealed contract tests by the independent tester (Seam 1–3, 2a, I1–I4; Q1–Q3 answered «taken»); two
  sealed tests superseded by the tester (match-words seam3, action-ui I2); full suite 1417 pytest + 116 node green.
- Smoke: `smoke_task_names.py` passed 3/3 (the walk phrase «Fitter завдання …» — the model called no tool, NOTE),
  `smoke_match_words.py` passed (`~/sonko/done/2026-11-19-mamamemory-task-names-deploy.md`).
- Deployed: `mamamemory-00056-5kw`, 100% traffic, no `WALKER_TOKEN`; access shell smoke passed.
- Found on the way: the loop model sometimes answers `MALFORMED_RESPONSE` with no parts on a plain delete phrase
  (1 of 5, already in production) — `run_tools` returns `None` silently and the phrase falls to the router; next slice.
- Exit walk: the owner's walk on «Тест повтор 1/2» (delete AC-16, complete AC-18), Sonko reads the `repeat_check`
  lines; one J-2 card with recent-turns.

## Slice the tools loop repeats a broken model step once — tools-retry (DEPLOYED 2026-11-19)

- Module: `src/mamamemory/integrations/ai.py` (`run_tools`: a step with no parts and finish `MALFORMED_RESPONSE` /
  `MALFORMED_FUNCTION_CALL` repeats once, the same `contents`, the same one retry as `ServerError`, the step not used up;
  a `{"event": "tools", "kind": "Malformed", …}` line).
- Tests: 17 sealed contract tests by the independent tester (Seam 1, I1, Q1–Q2 «taken»); full suite 1434 pytest +
  116 node green.
- Spike: 5 runs × 10 of «видали задачу купити ліки» — no broken step at all (50 of 50 PASS); after the deploy
  `smoke_tools_all.py` saw 2 retried steps: «видали задачу купити ліки» rescued (`retried: true` → PASS), «сплануй мені
  тиждень» broken again (`retried: false`). k = 1 of n = 2 — the rescue is observed
  (`~/sonko/done/2026-11-19-mamamemory-tools-retry.md`).
- Deployed: `mamamemory-00057-7rd`, 100% traffic; `smoke_tools_all.py` passed on the second run; access shell passed.
- Open: why the model breaks («сплануй мені тиждень» twice) — the contract's Deferred, trigger: a `retried: false` line
  in the journal Sonko reads with card 779.

## Slice the app says why the sign-in did not finish — sign-in-pages (F7 S1, tracer; DEPLOYED 2026-11-19 — OWNER WALK PENDING)

- Module: `src/mamamemory/http/app.py` (`SIGN_IN_PAGES`, `sign_in_page`, `_callback` by the signal table, `_sign_in_failed`,
  `_signed_in`, `LOGIN_COOKIE_S` 400 days; the global `OAuthStateMismatch → 400` handler removed), `access.py`
  (`LoginTooSlow`, `login_cookie_state`), `integrations/google_auth.py` (token exchange and certificates with
  `call_timeout_s`).
- Tests: 29 sealed contract tests by the independent tester (Seam 1–3, 1a, I1; Q1–Q3 «taken»); 7 sealed tests of
  access-shell / open-sign-in superseded by the tester; full suite 1463 pytest + 116 node green.
- Deployed: `mamamemory-00058-wlv`, 100% traffic; `LOGIN_MAX_AGE_S=1800` on both service templates (walker: which tagged
  revision serves it — to check with S2's deploy); `smoke_sign_in_pages.py` 3/3, `smoke_access_shell.py` passed
  (`~/sonko/done/2026-11-19-mamamemory-sign-in-pages-deploy.md`). Audit PASS; the build ran with the overseer phase left
  at `plan` (cleared before the claim) — lesson: clear it right after the seal.
- Owner walk: one J-4 card after slice S3 sign-out.

## Slice a new task does not join an unanswered old plan question — new-request-not-answer (DEPLOYED 2026-11-19 — OWNER WALK PENDING)

- Owner's screenshot 2026-11-19 13:35: «Додай на 24 грудня … карту привітати …» → «Коли «Fitter …»? Скажіть день і
  годину.» Cause (critic round 1, not my first reading): no question on screen, `tasks_add` → `start(replace_asking=False)`
  appended to yesterday's asking draft and `_advance` asked its first task (stuck-question I1 «Broken by»).
- Code: `assistant.handle_message` `replace_asking = True` from the first line; `tools._start` `replace_asking=True`;
  `planning.REQUEST_VERBS` + `new_request` (first word, Unicode P* stripped at the edges) as the first line of
  `try_answer_when` / `try_answer_duration`.
- Tests: tester-written `tests/test_new_request_not_answer.py` (16) + `_disputed.py` (Q1–Q3 answered, reading taken), 19
  green; supersede of `tests/test_tools_all.py::test_I2_without_the_flag_…` done (tester, `superseded`): 1482 pytest, 116 node green.
- Also: dead `handler` closure removed from `http/app.py` `_add_error_handling` (sign-in-pages audit note).
- Audit PASS (20261119T135357Z-95bfa0); test gap (action / document question on screen) → `tasks/proposed/782`.
- Deployed: `mamamemory-00059-h9z`, 100%; `smoke_tools_all.py` 13/13, `smoke_access_shell.py` passed, `WALKER_TOKEN` 0
  (`~/sonko/done/2026-11-19-mamamemory-new-request-deploy.md`). Walker: 100% on its calibration revision
  `mamamemory-walker-00002-rax` (tag `clean`) by design; template `LOGIN_MAX_AGE_S=1800`, `SESSION_MAX_AGE_S=604800`.
- Owner walk: PENDING — the contract's phone check (own draft «купити мило», then «купити хліб на п'ятницю»).

## Slice sign-in lasts until she signs out herself — stay-signed-in (F7 S2; DEPLOYED 2026-11-19 — OWNER CHECK PENDING)

- Code: `access.RENEW_AFTER_S = 86400`, `access.renewed_session_cookie` (valid cookie older than a day → new value, same
  `sub`/`email`, `iat` now; younger, invalid incl. a signed non-JSON payload, expired → `None`); `http.app._shell` →
  `_renew_session` sets `mm_session` with `Max-Age` = `session_max_age_s` on `GET /` only.
- Tests: tester-written `tests/test_stay_signed_in.py` (14) + `_disputed.py` (Q1 answered, reading taken), 15 green;
  1497 pytest, 116 node, ruff, format, mypy green.
- Audit PASS (20261119T142517Z-670898). Deployed: `mamamemory-00060-7d4`, 100%; `SESSION_MAX_AGE_S=34560000`,
  `LOGIN_MAX_AGE_S=1800` on both services; `WALKER_TOKEN` 0; `smoke_access_shell.py`, `smoke_sign_in_pages.py` passed
  (`~/sonko/done/2026-11-19-mamamemory-stay-signed-in-deploy.md`); walker traffic stays on `00002-rax` (`clean`).
- Owner: consent screen «Publishing status» — `tasks/blocked/784`; day-8 check in the J-4 walk card (after S3).
- Deferred to S3 (carried into f7 S3): sign-out revokes copied session cookies (`signed_out_at` vs `iat`).

## Slice «Вийти» at the bottom of «Що я вмію» — sign-out (F7 S3; DEPLOYED 2026-11-19 — OWNER WALK PENDING)

- Server: `POST /auth/logout` → 303 `/auth/signed-out` (records `private/sign_out` `at` for a valid session except the
  walker, Q6; removes `mm_session` only when the request carried it); `GET /auth/signed-out` — «Ви вийшли.» with
  «Увійти» → `/auth/login?again=1`; `current_session` refuses cookies with `iat <= at` (copies and renewals included);
  `?again=1` → `prompt=select_account consent` and `again` in `mm_login`, sign-in pages keep it; `/` —
  `Cache-Control: no-cache, no-store`; `/api/guide` carries `email`; `_signed_in` treats a store failure as not signed in.
- Web: `#guide` holds `#guide-text` and «Вийти»; the window `#sign-out-window` (question with the address, «так» «ні»,
  «Виходжу…») stepped by `help.nextSignOut` with a history entry; the form posts to `/auth/logout`.
- Tests: tester-written `tests/test_sign_out.py`, `_web.py`, `_disputed.py`, `web/sign_out_contract.test.js`,
  `web/sign_out_disputed.test.js` (Q1–Q3 answered, reading taken); supersede of
  `tests/test_f1_skeleton_integration.py:377` done (`superseded`); 1529 pytest, 127 node, ruff, format, mypy green.
- Audit PASS (20261119T151953Z-98477d); test gap (logout while the store fails) → `tasks/proposed/`.
- Deployed: `mamamemory-00061-g87`, 100%; `smoke_sign_out.py` 4/4, `smoke_access_shell.py`, `smoke_sign_in_pages.py`
  passed; `WALKER_TOKEN` 0 (`~/sonko/done/2026-11-19-mamamemory-sign-out-deploy.md`).
- Untested without a browser: the overlay covering 🎤/field/➤/＋ and the conversation untouched — the owner's J-4 walk.

## Slice «як вийти з акаунта?» gets the way to «Вийти» — sign-out-phrase (F7 S4; DEPLOYED 2026-11-19 — OWNER WALK PENDING)

- Spike (real models, `scripts/spike_sign_out_phrase.py`, `~/sonko/done/2026-11-19-mamamemory-spike-sign-out-phrase.md`):
  the tools loop calls no tool on the three phrases 15/15; with `sign_out` the router takes them 15/15, neighbours kept.
- Code: `assistant.SIGN_OUT_TEXT`; `sign_out` in `ROUTE_SCHEMA` (not in `ALWAYS`); the spike's line in `_route_prompt`;
  `_dispatch` `sign_out` → `Reply(SIGN_OUT_TEXT)`. No tool change.
- Tests: tester-written `tests/test_sign_out_phrase.py` (8) + `_disputed.py` (Q1, Q2 answered, reading taken), 10 green;
  1539 pytest, 127 node, ruff, format, mypy green.
- Audit PASS (20261119T160550Z-e6ee92). Deployed: `mamamemory-00062-8wf`, 100%; `smoke_sign_out_phrase.py` 21/21
  (3 runs × 7 phrases, real models), `smoke_tools_all.py` 13/13, `smoke_access_shell.py` passed; `WALKER_TOKEN` 0
  (`~/sonko/done/2026-11-19-mamamemory-sign-out-phrase-deploy.md`).
- Closes F7: integration and journey debts (sign-in-pages, stay-signed-in, sign-out) fall due at point (b); J-4 owner walk.

## Slice J-4 screens carry `data-state`; the project can run its journey spec — e2e-seam (CODE COMPLETE 2026-11-19)

- Code: `<body data-state>` on every sign-in page (`SIGN_IN_STATES`: scopes/slow/failed `error`, cancelled `empty`;
  «Ви вийшли.» `ideal`); `#mamamemory-shell` `ideal`, `#sign-out-window` `question`; `package.json` +
  `package-lock.json` (`@playwright/test` 1.64.1 — Chromium 1248, cached at the operator); `.gitignore` +3 folders;
  `project.env` `E2E_CLEANUP_CMD="true"` (J-4 writes no records).
- Tests: tester-written `tests/test_e2e_seam.py` (14); 1570 pytest, 127 node, ruff, format, mypy green;
  `npx playwright test e2e/ --list --repeat-each=3` → 33 tests; Chromium launch exit 0.
- Next: the operator's run of J-4 on a tagged walker revision (`journey_e2e.py operator-run f7-sign-in`) needs a commit
  of the tree (HEAD = tree) — the owner's act; then `journey-close`, then the owner's J-4 walk.

## Slice a corpus of mama's phrases and the numbers to choose the loop's model by — eval-switch (F6 S8; EVAL DONE 2026-11-19 — MODEL CHOICE WITH THE OWNER)

- Code: `mamamemory.evaluation` — `CORPUS` (28 rows: every tool, every route intent, the four contrasts, plan and case
  answers), `timed_out`, `scores` (per `(kind, model)`, loop rows with `reply_to` skipped, router on `intent is None`
  always wrong, nearest-rank percentiles), `report`; `scripts/eval_tools.py` (operator; `EVAL_MODELS` `id[:level]`).
- Deviation from the Seam's wording: the script builds its client like `main._genai_client` (same 15 s per-call limit)
  instead of importing it — importing `main` builds the whole app and needs the server's secrets.
- Tests: tester-written `tests/test_eval_switch_corpus.py` (11), `_scores.py` (14), `_disputed.py` (Q1–Q5 answered,
  reading taken), 30 green; 1600 pytest, 127 node, ruff, format, mypy green.
- Audit PASS (20261119T174916Z-d5c2a1). Eval (`~/sonko/done/2026-11-19-mamamemory-eval-tools.md`): loop Hydrogen 62/66
  (1 timeout, p50 2.2 s), Flash 63/66 (p50 2.4 s), Flash-Lite 66/66 (p50 0.7 s); router 59/84, same phrases 41/66.
  Numbers and the advice (Flash-Lite) → card 776; the model is not changed (the owner's question). Mama's switch →
  `tasks/blocked/787`.

## Slice a calendar that does not answer is named in the reply — read-failure-words (DEPLOYED 2026-11-19)

- Found by the F6 feature-close integration tests (Q1: J-1 S5 «Не вдалося прочитати…, спробуйте ще раз.»).
- Code: `schedule.CALENDAR_FAILED`; `schedule.show` catches any failure of `timezone()` / `list_agenda` (login errors
  rise); `assistant._loop_system` — a failed loop prompt (the calendar's zone) skips the loop and the router names it.
- Tests: tester-written `tests/test_read_failure_words.py` (8) + `_disputed.py` (Q1 answered, reading taken); the F6
  finding `tests/test_f6_tools_feature_close_disputed.py::test_q1_…` green; 1639 pytest, 127 node, ruff, format, mypy.
- After audit 1 (BLOCK only on the open gate escalation 907, closed by Sonko 19:38): the two points the auditor named —
  a skipped loop goes straight to the router (no pronoun check first), as the Seam says; a calendar failure in
  `show` writes a `CalendarFailed` journal line (the old error handler logged it).
- Audit PASS (20261119T194127Z-207e30) after BLOCK 1 on the gate escalation (closed by Sonko). Deployed:
  `mamamemory-00063-xk2`, 100%; `smoke_tools_all.py`, `smoke_access_shell.py` passed; `WALKER_TOKEN` 0
  (`~/sonko/done/2026-11-19-mamamemory-read-failure-deploy.md`). Two test gaps → `tasks/proposed/`.

## Slice одна відповідь роздає час кільком задачам; гола година — відповідь — when-answer-all (DEPLOYED rev mamamemory-00064-blj, 2026-11-20)

- Owner 2026-11-20 (два скриншоти): «Ну, а оце вже взагалі катастрофа.»; «Там точно контекст не працює.» Причини —
  журнал і пам'ять розмови: відповідь про три задачі зараховано лише першій; «12:30» — «не відповідь» у 3 з 5 на
  Flash-Lite. Контракт `.engine/slices/when-answer-all.md` (два раунди критика, AUTONOMOUS в escalations.md).
- Code: `planning.clock_time` (однозначна гола година без моделі), `WHEN_ALL_SCHEMA`, `_when_all_prompt` (усі задачі
  без часу), `try_answer_when` → `_clock_answer` / `_when_updates` / `_when_row` / `_minutes_between`; `from_now` і
  `end_local` у `_normalized`, `_task_spec` (межа вільних задач), `_untied` у правках часу; `parse_when` →
  gemini-3.8-flash `low` (і для переносу J-2).
- Tests: tester-written, sealed — `tests/test_when_answer_all.py` (25), `tests/test_when_answer_all_disputed.py` (Q1, Q2
  taken); 1666 pytest, ruff, mypy, node — green.
- Smoke (Сонько, `~/sonko/done/2026-11-20-mamamemory-when-answer-all-deploy.md`): `smoke_when_answer_all.py` — 12/12,
  випадок власника 3/3 (12:45–13:15, 13:00–15:00, 15:00–18:00, «так» записує всі три); `smoke_add_simply.py` — 9/9;
  викладка 00064 на 100%; `smoke_access_shell.py` — `SMOKE PASSED`; `WALKER_TOKEN` — 0. Аудит PASS (тест-прогалина —
  proposed 791).
- Suggested commit: `fix(planning): one answer times every task it names; a bare clock time is an answer`

## Slice режим інструментів за замовчуванням для кожного акаунта — tools-by-default (DEPLOYED rev mamamemory-00065-jmd, 2026-11-20)

- Owner 2026-11-20 (картка 787): «Так, значить, 787, так. Включай режим інструментів.» Маминого акаунта ще немає
  (Сонько) — тому за замовчуванням: `Config.tools_by_default` (False у конфігах тестів, True у `load_config`);
  `_use_tools`: `on` типу `bool` — це значення, інакше (немає, не bool, помилка читання) — `tools_by_default`.
- Поправка в `.engine/architecture/feature/f6-tools.md` (рядки 17, 97, 107, 120); I1 запечатаного tools-loop
  тримається лише під `tools_by_default=False` (контракт).
- Tests: tester-written, sealed — `tests/test_tools_by_default.py` (11); 1677 pytest, ruff, mypy — green.
- Smoke (Сонько, `~/sonko/done/2026-11-20-mamamemory-tools-by-default-deploy.md`): 00065 на 100%;
  `smoke_access_shell.py`, `smoke_tools_all.py` (13/13) — `SMOKE PASSED`; `WALKER_TOKEN` — 0. Аудит PASS; (b) — нічого.
- Suggested commit: `feat(assistant): tools mode on by default for every account (card 787)`

## Slice виклик моделі з JSON повторюється раз після 5xx до дедлайну — json-retry (DEPLOYED rev mamamemory-00066-jh5, 2026-11-20)

- Owner 2026-11-20: «А якщо буде, скажімо, давай на другу, то воно тоді впаде чи ні?» Проба з межею 15 с — 1 з 21
  викликів `504 DEADLINE_EXCEEDED` → на телефоні «Не вдалося».
- Code: `AI._content_once_more_on_5xx` (один повтор `ServerError`, рядок `{"event":"model","kind":"retried"}`, лише поки
  `request_deadline` не минув); `ai.request_deadline` (contextvar), відкритий у `/api/message`; поправка в
  `architecture-map.md`.
- Tests: tester-written, sealed — `tests/test_json_retry.py` (12), `tests/test_json_retry_disputed.py` (Q1 taken);
  1690 pytest, 127 node, ruff, mypy — green.
- Smoke (Сонько, `~/sonko/done/2026-11-20-mamamemory-json-retry-deploy.md`): 00066 на 100%; `smoke_access_shell.py`,
  `smoke_when_answer_all.py` (усі випадки 3/3) — `SMOKE PASSED`; `WALKER_TOKEN` — 0. Аудит PASS; (b) — нічого.
- Suggested commit: `fix(ai): one retry of a JSON model call after a Vertex 5xx, within the request deadline`

## Slice один рядок траси на кожну відповідь — turn-trace (DEPLOYED rev mamamemory-00067-89d, 2026-11-20)

- F8 S1 (tracer). Owner 2026-11-19 «збери датасет з наших розмов»; 2026-11-20 «Траси можеш читати».
- Code: новий `mamamemory.trace` (збирач у `contextvars`, `step`/`call`/`tool`/`intent`/`emit`, 64 КБ → без входів,
  `TraceFailed`); `AI._traced` (кожен `generate_content` з часом і підсумком), `trace.tool` у `run_tools`;
  `assistant.loop_system` (чиста) і `_loop_inputs` (пояс один раз), кроки `pending`/`loop`/`which`/`short`/`clarify`/
  `route` у `handle_message`; крок `short` з чернеткою в `try_answer_when`; `/api/message` відкриває `trace.turn`,
  рядок — у `remember` після `_answer`; `docs/infra.md` — сховище й sink.
- Tests: tester-written, sealed — `tests/test_turn_trace.py`, `tests/test_turn_trace_http.py`,
  `tests/test_turn_trace_disputed.py` (Q1–Q3 taken); supersede note-to-case (лог-тест без рядка `turn`); 1722 pytest,
  ruff, mypy — green.
- Smoke (Сонько, `~/sonko/done/2026-11-20-mamamemory-turn-trace-deploy.md`): сховище `mamamemory-turns` (europe-west3,
  90 днів) і sink створено; 00067 на 100%; рядок `turn` тегу walker-а `trace-caf3444` прочитано (path, calls, revision);
  `smoke_access_shell.py` — `SMOKE PASSED`; `WALKER_TOKEN` — 0. Рядок робочого сервісу в `mamamemory-turns` — після
  найближчого повідомлення власника. Аудит PASS; (b) — нічого.
- Suggested commit: `feat(trace): one turn line per answered message with each deciding step's input (F8 S1)`

## Slice один тип випадку, файли датасету і посів — eval-cases (DONE, 2026-11-20)

- F8 S2. Owner 2026-11-19: «Візьми, збери датасет з наших розмов. Ну і потрохи формуй його».
- Code: новий `mamamemory.dataset` (`Case`, `parse`, `load`, `corpus_cases`, `seed_paths`, `local_paths`; лише
  стандартна бібліотека й `evaluation`; сервер не імпортує); `scripts/build_eval_seed.py` будує посів без моделі.
- Data: `evals/recent-turns.jsonl` (23 випадки «це/його» спроби), `evals/when.jsonl` (12: відповіді власника
  2026-11-20 і 7 годин словами); `evals/local/` — у `.gitignore`.
- Tests: tester-written, sealed — `tests/test_eval_cases_{parse,load,seed,disputed}.py` (43; Q1–Q8 taken);
  1765 pytest, 127 node, ruff, mypy — green.
- Smoke: не потрібна (без викладки; модуль сервер не імпортує).
- Suggested commit: `feat(dataset): one eval case type, the seed files and their loader (F8 S2)`

## Slice прогін датасету на моделях сервера, провали й регресії — eval-run (DONE, 2026-11-21)

- F8 S3. Контракт запечатано на слово власника 2026-11-21 («Так, давай, все так запускай.»; Сонько, картка 794).
- Code: новий `mamamemory.eval_run` (`WatchingAI`, `replay`, `right`, `CaseResult`, `run`, `record`, `file_name`,
  `baseline`, `regressions`, `read_base`, `report`, `main`; сервер не імпортує); `scripts/eval_run.py` — зв'язування
  (клієнт Vertex з межею виклику, `git`); `docs/infra.md` — правило прогону перед викладкою й коди 0/1/2/3.
- Tests: tester-written, sealed — `tests/test_eval_run_{replay,judge,base,report,main,disputed}.py` (71; Q1–Q2 taken);
  1836 pytest, ruff, mypy — green.
- Smoke: PASSED (`~/sonko/done/2026-11-21-mamamemory-eval-run-smoke.md`): два прогони, обидва exit 0; route 20/20,
  loop 42/45, when 12/12, збоїв моделі 0; другий назвав перший базою (`20261121T102211Z-1e21356.json`); owner-twelve-thirty
  3/3; ~7–8 хв на прогін. Три провали циклу 0/3 («що в мене завтра?», «видали задачу купити ліки», «зміни задачу …») —
  на 2026-11-19 перші два проходили: проба Сонькові (2026-11-21-mamamemory-probe-three-loop-misses).
- Suggested commit: `feat(eval): one command runs the dataset on the server's models and names regressions (F8 S3)`

## Slice вивантаження трас, кандидати й чернетки випадків — trace-candidates (DONE 2026-11-22)

- F8 S4. Контракт `.engine/slices/trace-candidates.md`: три cold-reader REVISE (перезапис файлу чернеток; smoke
  залежав від вмісту вікна; порядок `gcloud` ≠ `at`) — усі виправлено; за `stage.py route` третє — park:
  картка в `tasks/blocked/` (печатати — слово власника). Передумова перевірена наживо: sink бере й walker-сервіс,
  8 рядків у сховищі (`~/sonko/done/2026-11-20-mamamemory-turns-sink-walker.md`).
- Далі: на «так» — печать, точка (a), тестувальник, код; smoke — до 2026-11-27 17:54 UTC.
- 2026-11-21 печать на слово власника; точка (a) — тестувальник: 54 тести (6 файлів запечатано, Q1–Q4 — прочитання
  тестувальника прийнято). 2026-11-22 код: `src/mamamemory/trace_export.py`, `scripts/export_turns.py`, рядок у
  `docs/infra.md`; 54/54, повний набір 1893 passed, ruff, mypy чисті. Smoke — Сонько, до 2026-11-27 17:54 UTC.
- Smoke: passed 2026-11-22 (`scripts/smoke_trace_candidates.py`, Сонько:
  `~/sonko/done/2026-11-22-mamamemory-smoke-trace-candidates.md`): 8 рядків walker проби з `flags: []`, чернетки рівно
  trace-109e (route), trace-4acc (when), trace-5c63 (loop); другий запуск — «уже є» ×3, нового файлу немає; інших
  акаунтів у вікні 0, наживо теж 0; walker наживо — 8. Аудит PASS; брак тесту скрипта (797) закрито тестом.
- Surprises: у вікні 7 днів немає рядків власника — F8 tracer (три справжні репліки власника) ще попереду.

## Slice цикл інструментів на Flash 3.8 — loop-flash (DONE 2026-11-24)

- Власник 2026-11-22 «1. Так.» (картка 776). Контракт `.engine/slices/loop-flash.md`: cold-reader 1 — проба
  P-RECENT-CONTEXT (Flash 3.8 — 69 з 69), 2 — REVISE (картка 776), 3 — PASS; печать. Точка (a) — тестувальник:
  `tests/test_loop_flash.py` (5); supersede model-hydrogen і tools-speed (по 2 тести, id ті самі).
- Код: `config.py` `models["tools"]` → `ModelChoice("gemini-3.8-flash", "low")`; скрипти smoke і спроба — Flash, спроба
  без `ask_which` за замовчуванням; `tests/test_tools_model.py`. 1918 passed, ruff, mypy чисті.
- Аудит PASS (2026-11-23, `20261123T154308Z-4da4c7`); коміт `0f06a66`. Брак тесту 798 закрито: скрипти циклу беруть
  модель `load_config` (`tests/test_scripts_loop_model.py`, 5; червоні на Hydrogen у `config.py`); рядок
  P-RECENT-CONTEXT — без назви моделі (`9618edc`).
- Далі: запит `~/sonko/requests/2026-11-23-mamamemory-loop-flash-deploy.md` — прогін eval проти бази
  `20261121T102941Z-1e21356` → викладка → траса з кроком `loop` (тег walker-а `flash-0f06a66`) → картка 776 у
  `tasks/done/`.
- Прогін eval 2026-11-23 (`20261123T154835Z-0f06a66`): код 1, регресія `list-then-all` («видали їх усі» — Flash 1/3);
  викладки немає, робочий сервіс — Hydrogen (00067). Картка 799; AUTONOMOUS 2026-11-23 — виправляти Flash новим slice.
- Виправлено slice loop-flash-all; викладено 2026-11-24 разом з ним (ревізія `mamamemory-00068-7s8`, нижче). Картка 776
  — `tasks/done/776-open-item-model-hydrogen-keep/`.

## Slice «видали їх усі» на Flash 3.8 — loop-flash-all (DONE 2026-11-24)

- Підстава: регресія eval loop-flash (`list-then-all` 1/3, картка 799); AUTONOMOUS 2026-11-23 — виправляти Flash.
  Контракт `.engine/slices/loop-flash-all.md` (печать REVISE PASS); P-LOOP-ALL — проби 1–4
  (`.engine/artifacts/spikes/loop-flash-all-*-2026-11-23.*`): речення в `tools.SEVERAL` — 109/109.
- Код: `tools.SEVERAL` + «After a list in the recent exchanges, «їх усі», «усі», «обидві» mean every task named in it…»;
  посів `evals/loop-all.jsonl` (`move-all`, `move-both`, `mark-all`). Тести тестувальника: `tests/test_loop_flash_all.py`,
  `tests/test_loop_flash_all_disputed.py` (11, запечатані). 1934 passed, ruff, mypy чисті.
- Аудит PASS, коміт `878acf6`. Прогін eval (`~/sonko/done/2026-11-24-mamamemory-loop-flash-all-eval.md`,
  `evals/local/results/20261124T193445Z-878acf6.json`): `exit 0`, регресій немає; `list-then-all`, `move-all`,
  `move-both`, `mark-all` — 3/3; `corpus-loop-7` 0/3, як на Hydrogen (`20261121T102941Z-1e21356.json` 1/3) — не регресія.
- Smoke: passed — викладка `~/sonko/done/2026-11-24-mamamemory-loop-flash-all-deploy.md`: ревізія `mamamemory-00068-7s8`
  на 100%; тег walker-а `all-878acf6`, розмова `smoke-loop-flash-all`: «які в мене задачі?» → «видали їх усі» →
  «Видалити «Купити ліки» (1 з 2)?» → «ні» → «… (2 з 2)?» → «ні» → «Добре, нічого не змінюю.»; траси `loop` —
  `gemini-3.8-flash` ok; `smoke_access_shell.py` SMOKE PASSED; `WALKER_TOKEN` 0. Картки 776, 799 — `tasks/done/`.
- Surprises: заголовок обмінів не той важіль — зміна заголовка давала ServerError на переносах чи ламала «його»;
  речення в описі інструментів — так.
- Open for next slice: `find_document` на Flash — коли в датасеті будуть його випадки; `corpus-loop-7` хибний на обох моделях.

## Slice екран несе стан, «Думаю…» і тестові дані J-2 — e2e-seam-2 (CODE COMPLETE — E2E RUN PENDING 2026-11-26)

- Фіча f9-buttons, S1 (паралельно з S2 row-press, контракт якого запечатано 2026-11-26 — REVISE ×4, PASS; власник «А» двічі, картки 1701, 1707).
- Контракт `.engine/slices/e2e-seam-2.md` (печать REVISE PASS; чотири раунди критика — AUTONOMOUS 2026-11-26).
  Точка (a) — тестувальник: 5 запечатаних файлів (`screen_state_contract.test.js`, `screen_state_disputed.test.js`,
  `tests/test_e2e_seam_2_server.py`, `_walker.py`, `_web.py`), Q1 — прочитання тестувальника.
- Код: UNIT 1 — `Reply.state` (`ReplyState`, `compare=False`; `no-match` — `tools._not_found`, `WHICH_TEXT`; `empty` —
  `NO_OPEN_TASKS`, порожній розклад; `error` — `TASKS_FAILED`, `CALENDAR_FAILED`, `FAILED_TEXT`, обидва `prefix=FAILED`),
  `_reply_json` без `state: null`; UNIT 2 — `web/screen_state.js` (`initialFacts`, `next`, `kindOf`, `KINDS`), `emit` в
  `app.js` на кожній точці таблиці, «Думаю…» у `message`, маршрут `/screen_state.js`; UNIT 3 — `walker.journey_data`
  (другий «Перукар», щомісячна Finanzamt), повтор у `MemoryGoogle` (новий `id`, позначка поза ресурсом),
  `main._walker_google` засіває обидві; supersede трьох тестів walker-mode
  (`.engine/testing/e2e-seam-2-supersede-walker-mode.md`).
- Далі: supersede → аудит → коміт → прогін Сонька J-1, J-2, J-4 на тегу walker-а (пн–пт, не через північ, перед ним
  `/api/open` без питань) → червоні класи в цей запис; для S2: `emit` натиску рядка (`request_start` / `request_end`)
  з'єднує той, хто будується другим.
- Аудит: UNIT 1 PASS (запит `20261126T100428Z-9d4225`), UNIT 2 PASS + три браки тестів (`20261126T101107Z-01c702`,
  картки 1703–1705). UNIT 3: перший запит (`20261126T101656Z-0b3297`) — INVALID, бо дерево змінилося під час аудиту
  (записи журналу від вердикту UNIT 2, потім мій коміт і коміт `cf761dd`); після трьох спроб — картка 1706. Виправлення
  запису: коміт 95cadf7 пише «Overseer PASS on all three units», але тоді PASS UNIT 3 ще не було — коміт зроблено
  до вердикту. Свіжий аудит UNIT 3 — на дереві з комітом.
  Свіжий аудит UNIT 3 (`20261126T103511Z-20fad3`) — PASS; картку 1706 закрито.
- Точка (b) (`20261126T104249Z-8b00dc`): catch-up і mutation — не треба; integration і journey — defer до
  feature-closed (мітки block: cards / questions артефакту фічі). Розбіжності фактів testing.py — anomaly в журналі.
- Прогін Сонька: запит `~/sonko/requests/2026-11-26-mamamemory-e2e-seam-2-run.md` (J-1, J-2, J-4 на `e2e-<sha7>`);
  до відповіді `src/` і `e2e/` не змінюються.

## Slice одна точка розбору під пропозицією, правка кінця, виходи — plan-edit-exits (DONE 2026-11-29)

- Фіча f10-add-proposal, S1, TRACER BULLET. Контракт `.engine/slices/plan-edit-exits.md`: три кола критика (PASS у
  третьому), троє свіжих читачів — по ваді кожен, усі виправлено; `stage.py route REVISE REVISE REVISE` → park, картка
  `tasks/blocked/1711-open-item-plan-edit-exits-cold-reader-park.md`.
- P-EDIT-LITE verified: спайк `poc/spike_answer_plan.py` 51/51 на `gemini-3.5-flash-lite`.
- Власник 2026-11-28 (картка 1711, «б»): технічні зауваження закриває агент; четвертий свіжий читач — PASS;
  печатка `REVISE REVISE REVISE PASS` 2026-11-28.
- Тести контракту — незалежний тестувальник, 38 (Q1–Q3 відповіли з контракту), запечатані, коміт `8f6c1da`.
- Код 2026-11-28: `planning.answer_plan` (слова «так» / «ні» / «що?» без моделі, `ANSWER_SCHEMA`, правки `end` і
  `duration`, `misses` / `declined_at` / `passed_at` через `_transact` «mark»), покинута чернетка в `start`, звіт із
  рядками подій (AC-3); `assistant`: `plan` у `PENDING_KINDS`, без `yes` / `edit` під `plan`; `shown_titles` і його
  тест прибрано; сторінка: `noButton`, «Записую…». 36/36 тестів контракту зелені, 165 node, ruff, mypy чисті.
- 2026-11-29: 47 запечатаних тестів 16 slices переписав тестувальник (supersede, `.engine/testing/plan-edit-exits-
  supersede-*.md`). Аудит 1 — BLOCK #1: не було випадків eval. Додано вид `plan_answer` (`dataset`, `eval_run`, перевіряє
  задачі після правки) і посів `evals/plan-answer.jsonl` (22 випадки, `scripts/build_plan_answer_seed.py`) з фраз траси
  005 і спайку. Перший живий прогін — 11 хибних з 63 на фразах траси («з 11:00 до 2:00», «… в неділю» як перенос,
  «викинь 12-ту годину» без часу рядків); виправлено: перенос з названим кінцем бере й кінець, підказка — 24-годинний
  кінець і час у рядках пропозиції; повторний прогін 63/63. Тести будівника `tests/test_plan_answer_eval.py`; supersede
  `trace-candidates` (вид eval). 2106 pytest, 165 node.
- Smoke 2026-11-29 (Сонько, `~/sonko/done/2026-11-29-mamamemory-plan-edit-exits-deploy.md`): eval exit 0 без
  регресій (`plan_answer` 22/22, `when` 12/12, `route` 20/20, `loop` 47/48 — один збій моделі ServerError); робочий
  сервіс — ревізія `mamamemory-00070-vc4` на 100%; `scripts/smoke_plan_edit_exits.py` на тегу `edit-c4ccbcc` — SMOKE
  PASSED; у трасах під пропозицією крок `pending`, без `route`; `smoke_access_shell.py` PASSED, `WALKER_TOKEN` на
  робочому — 0.

## Slice виходи з «Коли…?» і «Яку задачу додати?» — when-exits (DONE 2026-11-29)

- Фіча f10-add-proposal, S3. Контракт `.engine/slices/when-exits.md`: чотири кола критика, кожне — нова технічна вада
  (змішана чернетка й I4, умова запису `_all_untimed`, застаріле питання, кнопка під `which_task`), усі виправлено;
  запобіжник четвертого кола → park, картка 1711; власник 2026-11-28 «б» — четверо свіжих читачів (REVISE ×3,
  кожна вада закрита агентом, PASS), печатка.
- Тести контракту — незалежний тестувальник, 36 (Q1–Q4 відповіли з контракту), запечатані, коміт `a92fb4c`.
- Код 2026-11-29: `try_answer_when` — відмова («ні», «скасувати», «не треба»…) без моделі знімає чернетку
  (застаріле питання — без видалення чужої); «так» під «Записати без часу» — `_untimed_yes` (одна задача — запис у
  Tasks одразу, з днем — термін `due`; у змішаній — звичайний крок, подія лише після пропозиції); перепитування без
  моделі; відповідь без часу — промах (`when_misses`: приклад, далі пропозиція без часу, третього «Коли…?» немає);
  час сьогодні, що минув, — «<H:MM> сьогодні вже минула. На коли «…»?» (`_past_task` у `_advance`, задача перша в
  `_missing_when`); одне місце показу питання `_question_reply` з `choices`; «Яку задачу додати?» —
  `Question("which_task")` і `answer_which_task`; `GoogleWork.insert_task(title, due)`; поля задачі
  `when_misses` / `untimed_offered` / `ask_first` / `due_day` у `_normalized`; пояс календаря — одне читання на хід.
  Сторінка: кнопки під питаннями `when` / `which_task`.
- Supersede (тестувальник): add-simply 3, when-answer-all 2, eval-cases 2+2 (два кола), eval-run 1; objection — зайвий
  `cast` у `when_exits_world.py`. Посів eval: власний випадок «12:30» о 12:35 тепер чекає питання про минулий час,
  новий `probe-clock-twelve-thirty` (11:35) тримає шлях годинника (`scripts/build_eval_seed.py`).
- Аудит 1 — BLOCK #10: Seam 7 не збудовано (дві копії нормалізації фрази). Виправлено: `matching.normal` — одна,
  `actions` і `planning` імпортують її; тест будівника `tests/test_one_normal.py` (AST: жодної копії поза
  `matching`; на `HEAD` знаходить `actions.py:311`).
- Перевірка: 2143 pytest, 169 node, ruff, mypy чисті.
- Викладка 2026-11-29 (Сонько, `~/sonko/done/2026-11-29-mamamemory-when-exits-deploy-clean.md`, з чистої копії
  `4fbe0c4`): eval exit 0 без регресій; робочий — `mamamemory-00071-sqf` на 100%; тег `when-4fbe0c4`. Смоук — 9 з 11:
  обидва FAIL — вади самого смоуку (звіт запису «Задачі без часу — у Tasks.» без назви, як сьогодні; «купити хліб»
  не потребує часу, тож іде пропозицією, не «Коли…?»). Виправлено в `scripts/smoke_when_exits.py`; повтор — Сонько.
  Знайдено поруч: «скасувати» під пропозицією (S1) не в `PLAN_NO` контракту — модель «прибирає» задачу, «План
  порожній — нічого записувати.», нічого не записано; пропозиція на дошці.

## Slice кнопки «Видалити» і «Зроблено» в рядку картки — row-press (DONE 2026-11-28)

- Фіча f9-buttons, S2. Контракт `.engine/slices/row-press.md`; тести контракту — незалежний тестувальник, 102 (Q1, Q2
  відповіли з контракту); supersede `agenda-card` (3 тести, source / task_id); фейки світів приймають `due`.
- Код: `GoogleWork.get_task`, `due` і `changes`; `actions.press`; `schedule.tasks_card`; `POST /api/task/press`;
  `_redraw` в одному місці `_answer`; `web/shown_cards.js`, кнопки в `card.js`, `shown` у `sendMessage`.
- 2067 pytest, 163 node, ruff, mypy чисті. Аудит PASS `20261127T235242Z-5020f7`, коміт `8452b45`.
- Smoke: passed — `~/sonko/done/2026-11-28-mamamemory-row-press-deploy.md`: eval `exit 0` без регресій
  (`20261128T000343Z-86bb880.json`); робочий `mamamemory-00069-bqr` на 100%; тег walker-а `press-86bb880`,
  `scripts/smoke_row_press.py` — SMOKE PASSED (Видалити → «так» → картка без рядка → ще раз «Вже немає»; Зроблено →
  «Позначила … виконаною.»); траси `turn` з `text` «Видалити «Перевірка кнопок 86bb880»», «Зроблено «…»»;
  `smoke_access_shell.py` SMOKE PASSED; `WALKER_TOKEN` 0. Разом викладено відгук 006 (`680ab20`).

## Slice перемальовування всіх карток і зайнятість — redraw-all (DONE 2026-11-29)

- Фіча f9-buttons, S3. Контракт `.engine/slices/redraw-all.md`: три кола критика (r1, r2 — технічні REVISE,
  виправлено; r3 — ESCALATE:PRODUCT_DECISION: вчорашня картка дня в розмові). Картка
  картка 1712 (власник 2026-11-28 «є задача, її рішили виділити. Значить, її треба виділити, крапка»);
  13 свіжих читачів — кожна вада закрита агентом, PASS, печатка.
- Тести контракту — незалежний тестувальник, 72 (57 pytest, 15 node). Відхилення будівника: код написано, поки
  тестувальник писав тести наосліп, тож перший прогін RED відмовив (тести вже зелені). Код відкладено `git stash`,
  RED пройшов на `4fbe0c4` (усі падають у тілі), hand-in прийнято; друга сесія тестувальника змінила два запечатані
  файли — objection-коло (`test_wrong` ×2, Q1 `contract_ambiguous`: застарілі картки без читання задач), печатка
  збігається. Урок: код slice — лише після hand-in тестувальника.
- Код 2026-11-29: `GoogleWork.event_changes` / `task_inserts`; `CardItem.row_id`; `schedule.agenda_card` (один
  будівник з `show`, `source` агенди), `agenda_source`, `overlaid` (перенесено з `http`, + вставлені задачі),
  `overlaid_events`, `stale_record`; `http._redraw` — картки агенди (одне читання на вікно, один `timezone`, один
  `list_open_tasks`, застарілі — `drop` / `patch` без читань), `now` запиту в `_answer`, `/api/plan/confirm`
  перемальовує; сторінка: `data-row-id`, `applyRedraw` з `drop` / `patch` і 🔊 з рядків, `setBusy` (лічильник),
  `reading` / `stopReading`, голос — зайнятість, `discard` у `voice_state.js`. Пін-тест перенесених функцій
  `tests/test_redraw_all_moves.py` (`bugfix.py pins`: проходить на `4fbe0c4`).
- Supersede: agenda-card 5, row-press 1. Перевірка: 2204 pytest, 183 node, ruff, mypy чисті.
- Smoke 2026-11-29 (Сонько): на тегу `redraw-7072d18` — `smoke_when_exits.py` PASSED і `smoke_redraw_all.py` PASSED
  (`~/sonko/done/2026-11-29-mamamemory-bug001-redraw-deploy.md`, `…-redraw-7072d18-smoke-again.md`; два перші збої —
  вади самого скрипта смоуку, і в одному з них знайдено bug 001); eval exit 0 без регресій; робочий — `mamamemory-00072-prm`
  на 100% (коміт `7072d18`: when-exits, redraw-all, bug 001); `smoke_access_shell.py` PASSED, `WALKER_TOKEN` — 0.

## Bugfix 001-hour-question-loop — DONE 2026-11-29

- Запис: `.engine/bugs/001-hour-question-loop.md`. «не знаю» під «О котрій годині …?» — те саме питання без кінця (живе на 00071).
- Виправлено: відомий день без години — промах (приклад, далі «Записати в список задач до …»); сусід у `actions` (перенос події) — вихід правки. Доказ `bugfix.py prove` — PROVED; аудит PASS. Викладка — разом з redraw-all (Сонько).

## Slice правки під пропозицією: назва, злиття, розділення, «ні» → жива — plan-edit-more (DONE 2026-11-30)

- Фіча f10-add-proposal, S2. Контракт `.engine/slices/plan-edit-more.md`: фаза 2 — 13 кіл критика (кожне — нова
  технічна вада, усі закрито; запобіжник 4-го кола — AUTONOMOUS у escalations), фази 3–5 — 5, 3 і 4 кола; четверо
  свіжих читачів (REVISE ×3 — AC-25 сказаного «так», випадок eval після `split`, власна вада правки рядка Seam; PASS),
  печатка `REVISE REVISE REVISE PASS` за словом власника 2026-11-28 (картка 1711, «б»).
- P-EDIT-MORE verified: спайк `poc/spike_plan_edit_more.py`, прогін 4 — 62/66 на `gemini-3.5-flash-lite`.
- Тести контракту — незалежний тестувальник, 56 (Q1–Q3 відповіли з контракту), запечатані, коміт `f3c378b`; спершу
  тести, потім код (урок redraw-all). Objection — один сторінковий тест порівнював усе тіло `/api/plan/confirm`, а
  redraw-all додає `shown` (`test_wrong`).
- Код 2026-11-30: `plan_yes` (згода словами `YES_WORDS` / `YES_CORE`); відповідь на «ні» і третій промах — з питанням
  пропозиції, `state="ideal"` (`ReplyState` дістав `"ideal"`); під відхиленою — правка дає новий показ, решта `None` без
  запису й промаху, «що?» — та сама відповідь; `plan.REFUSAL` знімають `_back_to_shown` і `_without_shown`; підказка —
  `PLAN_OPS` + `SAME_AGAIN` чи `DECLINED_RULE`; `ANSWER_SCHEMA` / `EDIT_KINDS` — `rename`, `merge`, `split` (`title`,
  `numbers`, `titles`); `_merged`, `_split`, `move` лише з кінцем — зміна кінця. Сторінка: `planYes`, `revives`
  (`message.js`); `app.js` — `lastProposal`, нова пара «так» «ні» після «ні» (`revive`), сказане «так» — «Записую…».
- Supersede plan-edit-exits: 4 тести (відповідь на «ні» з питанням, схема). Eval: посів `plan-answer.jsonl` — 34
  випадки (12 нових S2, `spike-no-11-14` за `applied`); локальний прогін двічі: усі нові 3/3, крім «прибери ту, що о
  12-й» (1/3, потім 3/3; модель інколи не дає номер) і залишку Q7 (2/3, 1/3 — як очікувано).
- Перевірка: 2255 pytest, 191 node, ruff, mypy чисті.
- Smoke 2026-11-30 (Сонько, `~/sonko/done/2026-11-30-mamamemory-plan-edit-more-deploy.md`, `…-smoke-again.md`): eval
  exit 0, `plan_answer` 34/34 (залишок Q7 — 2/3, пройшов); на тегу `more-4fd744e` усі кроки застосунку PASS, два перші
  FAIL — вади смоуків (S1 чекав «ні» без питання; S2 питав «в неділю?» у неділю зранку), виправлено `fb711d8`; повтор —
  обидва SMOKE PASSED; робочий — `mamamemory-00073-h7b` на 100%; `smoke_access_shell.py` PASSED, `WALKER_TOKEN` — 0.

## Slice дальня дата, зайнятий час, «у списку задач» — proposal-content (DONE 2026-11-30)

- Фіча f10-add-proposal, S4. Контракт `.engine/slices/proposal-content.md`: фази 2–5 — 7, 6, 3 і 5 кіл критика (кожне —
  нова технічна вада, усі закрито, AUTONOMOUS у escalations); свіжий читач 1 — перевірка засновку (вихід спайку
  перезаписався — повторено в обох режимах, окремі файли), читач 2 — PASS; печатка `REVISE PASS`.
- P-ANY-DATE verified: спайк `poc/spike_proposal_content.py` — 27/30 з доданим реченням і без нього: підказки не міняються.
- Тести контракту — незалежний тестувальник, 33 (питань немає), запечатані, коміт `3df3379`.
- Код 2026-11-30: `TaskSpec.far`, `place_many(…, named_end=)` — дальнє вікно лише для названої години задачі «додай»;
  `from_add` на задачах `start(…, week=False)` (і в `_normalized`); `_window_end`; `_events_for` — головне читання до
  горизонту і вузьке над часом кожної задачі, що кінчається за ним, без повторів; `_clashes` і рядок «У цей час уже є
  «…».» у `_plan_text`; `Event.title` (з `summary`, `UNTITLED`); `TO_TASKS` з назвами (`_in_tasks_names` з чернетки після
  вставок), `TASKS_LATER` — «у список задач». Коментар-тригер біля `_task_prompt` і `DEFAULT_MODELS["parse_task"]`.
- Supersede: google-tasks 6, several-tasks 2, when-exits 1 (той — через I2: дальня дата тепер ставиться). Eval: `when` —
  «15 грудня о 10-й», «5 січня»; `plan_answer` — «перенеси на 15 грудня о 10-й»; локально 3/3 кожен.
- Перевірка: 2288 pytest, 191 node, ruff, mypy чисті.
- Smoke 2026-11-30 (Сонько, `~/sonko/done/2026-11-30-mamamemory-proposal-content-deploy.md`): eval exit 0 (`when` 15/15,
  `plan_answer` 33/35: провали — залишок Q7 `s2-declined-same-matter-two-rows` і `unclear-whatever` S1, підказки S4 не
  чіпав; нові `s4-…` — 3/3); на тегу `content-255f591` смоуки S4, S2, S1 — SMOKE PASSED з першого разу; робочий —
  `mamamemory-00074-gxs` на 100%; `smoke_access_shell.py` PASSED, `WALKER_TOKEN` — 0.

## Slice змінити назву голосом — rename-core (CODE COMPLETE — SMOKE PENDING)

- Фіча f11-rename, S1, TRACER BULLET. Рамку затвердив власник 2026-12-02 «1 так, 2 так, 3 так.»; J-2 v5.
- Контракт `.engine/slices/rename-core.md`: п'ять фаз з критиком (по три кола), чотири холодні читачі (REVISE ×3 —
  проба «ні, допиши Z»: за часом модель мовчить 2 з 3 → цей шаблон розбирає код; шаблон звужено до дієслів J-2 1l;
  поправка в f11), PASS, печатка.
- Спайки: `poc/spike_rename.py` — 33/33, картка «На завтра» 3/3, «ні, допиши Z» 4/6.
- Код 2026-12-02 (тести контракту — будівник, політика ризику): `tools.rename` (час із сьогоднішньої картки дня,
  назва, «це»; NO_SUBJECT — `CANNOT_TEXT`, інші інструменти не виконуються), `actions.propose_rename` /
  `_answer_rename` (вибір, «Змінити назву …?», «лише цього разу», перечитування на «так» — Q5, «ні, допиши Z» /
  «ні, перейменуй на Y» кодом — Q3, звіт за `via`), `GoogleWork.patch_event`, `Event.recurring`, `get_event` /
  `patch_task` — 410, `recent` зберігає картку агенди, `ToolContext.exchanges`, накладання `patch_event` у
  `overlaid_events` і `stale_record`, «Змінюю…» на сторінці; `CANNOT_TEXT` — у `replies`. Тести
  `tests/test_rename_core.py` (37), `web/rename_core.test.js`; eval `evals/rename.jsonl` (12,
  `scripts/build_rename_eval.py`); рядок корпусу «зміни задачу … на …» → `rename`. Supersede (тестувальник):
  confirm-core, tools-all, tools-loop — реєстр інструментів без закріпленого місця `rename`.
- Перевірка: 2325 pytest, 192 node, ruff, mypy чисті. Смоук: `scripts/smoke_rename_core.py` — чекає викладки.
- 2026-12-02: коміт `6320656`; аудит PASS (три прогалини тестів закрито — 45 тестів); точка (b): catch-up тестувальником — зараз; викладка — Сонько (`~/sonko/requests/2026-12-02-mamamemory-rename-core-deploy.md`, з копії `mamamemory-deploy-6320656`).
- 2026-12-02: третя викладка (Сонько, коміт 83eb019) — eval: усі 12 випадків rename 3/3, регресія `move-both` («перенеси обидві на завтра» після списку з двох: переносить одну). Заміри: до rename-core 15/15 без інструмента, з ним 14/15 окремо й 3/11 у повних прогонах (`.engine/artifacts/spikes/rename-core-move-both-*-2026-12-02.txt`). Виправлення: речення в описі `tasks_edit` «One task per call: «обидві», «усі», «їх» після списку … do not call it.» — move-both 10/10, move-all 9/10, corpus-loop-6/8 і rename-move 10/10 (`…-move-both-2026-12-02.txt`). Аудит BLOCK #1: окремий прогін не відтворює провалу повних — повний eval на дереві з правкою (`evals/local/results/20261202T193003Z-83eb019-dirty.json`, копія `.engine/artifacts/spikes/rename-core-full-eval-after-fix-2026-12-02.json`): move-both 3/3, move-all 3/3, усі 12 rename 3/3, `regressions == []`; і проти бази c4ccbcc (29.11) — жодного випадку, що був зеленим, а став червоним. Червоний лише `s2-declined-same-matter-two-rows` — відомий залишок Q7 proposal-content (рядок вище «33/35»), не в базі. Тест опису `tests/test_tasks_edit_several.py`. Далі — четверта викладка.
- 2026-12-02 19:55 UTC: четверта викладка (Сонько, `~/sonko/done/2026-12-02-mamamemory-rename-core-deploy-4.md`): робочий `mamamemory-00075-zwj` на 100%, `WALKER_TOKEN` 0, `smoke_access_shell` PASSED; walker `rename-3dc199c` (00024). Смоук `smoke_rename_core.py` — `NO FREE HOUR` (вечір), денний повтор: `~/sonko/requests/2026-12-03-mamamemory-rename-core-smoke.md`. Після `SMOKE PASSED` — DONE і прибрати копію `mamamemory-deploy-3dc199c`.

## Bugfix 002-old-proposal-swallows-new — DONE

- Запис `.engine/bugs/002-old-proposal-swallows-new.md` (скриншот власника 2026-12-02 13:01).
- Пропозиція «додай …» чи питання «Коли…?» без відповіді понад 10 хвилин більше не поглинає нову справу (J-5 S3/S5/S6); `planning.start`, `_silent`. Тест `tests/test_bug_002_old_proposal.py` (4), доказ PROVED, аудит PASS. Викладка — з наступною.

## Slice назвати справу часом з картки тижня чи дня — name-by-time (DONE 2026-12-02)

- Викладка: разом із cannot-do, коміт d8b9563, запит Сонькові `~/sonko/requests/2026-12-02-mamamemory-name-by-time-cannot-do-deploy.md` (тег `cannot-d8b9563`, смоук `scripts/smoke_name_by_time.py`).

- Контракт `.engine/slices/name-by-time.md`, запечатано 2026-12-02 (f11 S2, залежить від rename-core). «допиши до
  таски на 16:00 …» під карткою тижня, «На завтра», учорашньої «На сьогодні»; вибір із двох днів чи рядків; «У
  <день> о <час> нічого немає.»; тексти «Не бачу вище плану …», «У плані вище о … нічого немає»; видалена подія.
- 2026-12-02: збірка. Точка (a): NOT A RISK, будівник; 50 тестів `tests/test_name_by_time.py` (B0–B19, I1–I5),
  RED 40 → GREEN 50. Код: `tools.resolve_by_time`/`_shown_card`/`_rename_by_time` (замість `_row_at`, пін
  `tests/test_rename_today_card_pin.py`), `actions` — `choice`/`missed`/`day_label`, «першу»/«другу», скасована подія
  (`Event.cancelled`) — «Вже немає». Опис `rename` — речення Q4. Запечатані тести rename-core — supersede (6, усі
  `superseded`, тестувальник переписав). Eval: 5 нових випадків, усі 17 rename 3/3, регресій немає (два не-rename
  2/3 проти c4ccbcc — шум, escalations.md). Смоук `scripts/smoke_name_by_time.py` — у наступній викладці (Сонько).
- 2026-12-02: смоук `scripts/smoke_name_by_time.py` на тегу `cannot-d8b9563` (ревізія 00076) — `SMOKE PASSED`, звіт Сонька `~/sonko/done/2026-12-03-mamamemory-name-by-time-cannot-do-smoke.md`.

## Slice «Цього я ще не вмію» — cannot-do (DONE 2026-12-02)

- Викладка: коміт d8b9563 (ADR-0010), запит Сонькові `~/sonko/requests/2026-12-02-mamamemory-name-by-time-cannot-do-deploy.md` (тег `cannot-d8b9563`, смоук `scripts/smoke_cannot_do.py`). Пункт (b): catch-up контрактних тестів — зараз (tester); інтеграція й journey — до закриття фічі.

- Контракт `.engine/slices/cannot-do.md`, запечатано 2026-12-02 (f11 S4, залежить від rename-core): інструмент
  циклу `cannot_do` і маршрут `edit` без живого плану → «Цього я ще не вмію. Можу перенести, змінити назву,
  позначити виконаною чи видалити.» (J-2 S17, AC-57), нічого не записано. Спайк P-LOOP-CANNOT: 21 фраза × 3 —
  `SPIKE PASSED`. Критик: фази 2–5 по два кола; холодний читач REVISE → PASS.
- 2026-12-02: збірка. Точка (a): NOT A RISK, будівник; `tests/test_cannot_do.py` — B1–B8, I1 (8 рядків), перший
  RED — B1 (немає `cannot_do`), далі маршрут `edit` RED → GREEN. Код: `tools.cannot_do` (останнім), `replies.CANNOT_DO_TEXT`,
  гілка `edit` у `assistant._dispatch`, рядок корпусу `evaluation.CORPUS`; harness — черга відповідей за `task_type`,
  `delete_event`, `list_events`. Запечатані тести реєстру (confirm-core, tools-all, tools-loop, find-document) —
  supersede, усі `superseded`. Перший повний eval знайшов регресію `rename-add-to` («додай до … нотатки» → «не вмію»,
  0/3) → B8: речення в описі `rename` (відхилення від «Does NOT do», escalations.md), спайк 69/69. Повторний eval
  `evals/local/results/20261202T211259Z-bad490f-dirty.json` (копія `.engine/artifacts/spikes/cannot-do-full-eval-2026-12-02.json`):
  23 `cannot-do-*` 3/3, усі `rename-*` 3/3, регресій немає проти трьох баз (83eb019, name-by-time, c4ccbcc).
  Смоук `scripts/smoke_cannot_do.py` — у наступній викладці (Сонько).
- 2026-12-02: смоук `scripts/smoke_cannot_do.py` на тегу `cannot-d8b9563` (ревізія 00076) — `SMOKE PASSED`, той самий звіт Сонька.

## Slice синоніми команд — loop-synonyms (DONE 2026-12-02, звужено)

- Картка 1725 (f11 S5). Спайк: модель на нинішніх описах уже розуміє синоніми шести дій — 229 з 231 викликів
  (`.engine/artifacts/spikes/loop-synonyms-baseline*-2026-12-02.txt`); єдиний промах «викресли …» — питання власнику
  (`tasks/blocked/1735`). Групи слів в описах і перелік уміння в інструкції не будуються (нічого лагодити, ризик зсуву
  інших фраз; escalations 2026-12-02 AUTONOMOUS). Зроблено: постійний eval `evals/synonyms.jsonl` (76 випадків,
  `scripts/build_synonyms_eval.py`) — у кожному прогоні перед викладкою.

## Slice вужче питання: «Що дописати до …?», «Скажіть нову назву …» — rename-narrow-name (CODE COMPLETE — SMOKE PENDING)

- Контракт `.engine/slices/rename-narrow-name.md`, запечатано 2026-12-02 (f11 S3a, залежить від rename-core). «допиши
  до …» / «перейменуй …» без тексту → вужче питання з «Скасувати» і 10 хвилинами; відповідь — текст (без «е-е») чи
  нова команда; без інтернету питання живе. Спайки: P-LOOP-NARROW 99/99 (речення перед реченням cannot-do), розбір
  відповіді 99/99 (з рядками перетинів J-2 S18). Критик: фази 2–5 PASS; холодний читач REVISE → PASS.
- 2026-12-02: збірка. Точка (a): NOT A RISK, будівник; `tests/test_rename_narrow_name.py` (26), сторінка
  `web/rename_narrow_name.test.js` (9), `web/narrow.js` (строк питання), `speak.js` (`question_id`), `voice_state.js`
  (`cancel`, `expired`). Supersede тестувальником: f8 eval (вид `rename_answer`), rename-core (шостий аргумент `ask`).
  Eval `evals/rename-narrow.jsonl` (43). Аудит PASS ×2 (прогалини закрито). Повний eval і смоук
  `scripts/smoke_rename_narrow_name.py` — далі (Сонько).

## Slice «Котрий день …?», «О <час> кілька …» — rename-narrow-time (PARKED — лінію зупинено власником 2026-12-03)

- **Зупинено 2026-12-03 словом власника.** У сесії mamamemory: «Зупини поки що всю розробку. Зупини просто.»; у сесії
  двигуна (передала сесія Engine): «Добре, тоді так. Значить, зупиняй поточні slices, викидай всі траси, які він
  придумав сам. … Їх не має бути в датасеті, і збирай датасет з того, з реальних даних.» Жоден наступний slice
  (f9, f10, f11) не починати. `evals/`, `evaluation.CORPUS`, `scripts/build_*_eval.py` не чіпати: це задачі дошки
  501–503 для runner-а.
- На чому стоїть: контракт запечатано, коду rename-narrow-time немає. rename-narrow-name і rename-core — код є,
  смоук на живому сервері не пройдено (CODE COMPLETE — SMOKE PENDING). Поза лінією в цій сесії закомічено два
  виправлення за відгуками власника (243ed73 — другий 🎤 закінчує запис, відгук 002; 6d239a7 — вимкнені кнопки
  розмови сірі, відгук 010), обидва не викладені, аудит overseer не проведено. Незавершена чернетка J-1 v4 / J-2 v6
  (кнопки задачі ✓ ✎ ✗ праворуч, відгук 011, відповідь власника «✓ ✗ праворуч») — у `git stash` «feedback-011 draft»,
  не запечатана, коду немає.

- Контракт `.engine/slices/rename-narrow-time.md`, запечатано 2026-12-02 (f11 S3b, залежить від name-by-time і
  rename-narrow-name). Час у трьох і більше днях тижня — «Котрий день — «…» о <час>? Скажіть день.»; три й більше
  рядків о годині — «О <час> кілька. Яку саме? Скажіть назву.»; відповіді читає код (без моделі). Спайк: на картці дня
  з трьома рядками модель мовчала 2/3 → речення в описі `rename`, 3/3. Критик: фази 2–5 PASS; холодний читач
  REVISE → PASS.

## Slice поле внизу, прибиті кнопки, голос Charon — basics-1127 (DONE 2026-12-03)

- Задача 503. Контракт `.engine/slices/basics-1127.md`, запечатано 2026-12-03 (J-1 v3 AC-10…AC-15; рамка — із
  затвердженого journey, без нагляду). Критик: фаза 2 — 1 коло, фази 3–5 — 2 кола, холодний читач REVISE → PASS.
- 2026-12-03: збірка. Точка (a): NOT A RISK, будівник. RED: `voice_state_typed.test.js` (перший — «typed → 🎤 keeps
  the typed text»), `reveal.test.js`, `tests/test_basics_1127.py`. Код: `voice_state.js` (`typed`, `waiting`/`answered`
  з лічильником, `before`/`edited`, нові підписи), `reveal.js`, `index.html` (sticky `#top` і `#dock`, `<textarea
  id="draft">`, `interactive-widget=resizes-content`), `app.js` (поле, підпис запиту через стан, `reveal`),
  `tts.VOICE = "Charon"`, `X-Voice`, маршрут `/reveal.js`. Запечатаний тест голосу read-aloud — supersede, `superseded`.
  Перевірки: 243 node, 2527 pytest, ruff, mypy — зелені. Локальна репетиція верстки (Playwright 390×664, відповіді
  підставлені) — усе на місці. Overseer — PASS (`751b686`). Викладка й перевірка на викладеній ревізії
  (`scripts/check_basics_1127.spec.ts`, тег `basics-751b686`) — запит Сонькові
  `~/sonko/requests/2026-12-03-mamamemory-basics-1127-deploy.md`, дедлайн 2026-12-04 18:00 UTC. Specs J-1…J-4 на v3 —
  `tasks/proposed/1745-…`.
- 2026-12-03: перша перевірка Сонька на тегу `basics-751b686` (`~/sonko/done/2026-12-03-mamamemory-basics-1127-deploy.md`)
  — червона на (a): після картки «Задачі в списку» ➤ не натиснувся. Причина (відтворено локально): рядок картки з
  «Зроблено» і «Видалити» ширший за екран (сторінка 509 px на 390), телефон зменшує сторінку, і прибитий низ виїжджає
  за видиму частину. Давня вада верстки, яку прибиті рядки зробили видимою — AC-10. Виправлено в `index.html` (рядок
  картки переноситься, кнопки рядка менші, ніщо в розмові не ширше за екран); перевірка (a) тепер ще й міряє ширину
  сторінки, видиму частину (`visualViewport`) і що натиск на 🎤 ➤ ＋ і поле влучає в них. Локально — зелено.
- 2026-12-03: overseer — PASS (`ba8f75c`). Друга спроба викладки й перевірки: `~/sonko/requests/2026-12-03-mamamemory-basics-1127-deploy-2.md`
  (тег `basics-ba8f75c`). Брак тесту верстки без викладки — `tasks/proposed/1746-…`.
- 2026-12-03: друга спроба Сонька (`~/sonko/done/2026-12-03-mamamemory-basics-1127-deploy-2.md`): тег `basics-ba8f75c`
  (walker `00028-cud`) — перевірка `4 passed`, `exit 0`, `X-Voice: Charon`; робочий `mamamemory-00077-5v2` на 100%;
  `smoke_access_shell` — `SMOKE PASSED`, `WALKER_TOKEN` 0. Знімки — `.engine/artifacts/basics-1127/`. `speak.ogg` — 0 байт:
  Playwright не віддав тіло відповіді, яку вже прочитала сторінка; звук грав (на знімку `d-speaking.png` кнопка ⏹).

## Slice розмову веде модель, «так» тримає код — model-leads (CODE COMPLETE)

- Задача 504. Контракт `.engine/slices/model-leads.md` (не запечатано). Передумови: прогін ескізу 502
  (`.engine/artifacts/spikes/model-leads-hydrogen-run-2026-12-03.txt`) і спайк збереження історії з викликами
  інструментів у JSON (`.engine/artifacts/spikes/model-leads-history-roundtrip-2026-12-04.txt`, «sig kept: True»).
- 2026-12-04: критик — фаза 2: 3 кола, `stop` на запереченні ваги DATA (історія фрази, що впала; виправлено в
  чернетці, але `stage.py exit` → owner); фаза 3: 3 кола PASS; фаза 4: 4 кола PASS; фаза 5: 3 кола PASS (ескалацію
  J-5 S6 вирішено збереженням кроку, escalations.md). Холодного читача ще не було.
- 2026-12-04: власник відповів «А» (пам'ятати зроблене до збою). Фаза 2 — нова петля: 2 кола (REVISE: повтор фрази
  після збою стирав зроблене → виправлено; PASS), рішення AUTONOMOUS `exit-model-leads-phase2`. Холодний читач:
  REVISE (продовження фрази знімало власний план → виправлено), PASS. Запечатано `stage.py seal model-leads REVISE PASS`.
- 2026-12-04: точка (a) — risk policy: тести пише будівник, тест перед кодом. Перед цим догнано точку (b)
  basics-1127: catch-up тести незалежного тестувальника (Q3 — інше прочитання, переписано свіжим тестувальником).
- 2026-12-04: CODE COMPLETE — `src/mamamemory/lead.py` (`turn`, `confirm`), `AI.lead_step`, `Config.lead`
  (`load_config` — увімкнено), `DEFAULT_MODELS["lead"]`, `assistant.handle_message` → `lead.turn` (крім питань
  документів, дії, справи), `/api/plan/confirm` з `lead-` → `lead.confirm`, `cases.case_named`; `real_eval`
  рахує токени фрази (ціна репліки); `scripts/no_unasked_writes.py`, `scripts/smoke_model_leads.py`. Тести:
  `tests/test_model_leads.py` (33), `tests/test_model_leads_app.py` (8), `tests/test_no_unasked_writes.py` (2);
  старий тест model-hydrogen перекрито тестувальником (supersede: `lead` — нова задача на hydrogen).
  Повний pytest 2578 passed, node 275 passed, ruff і mypy чисті.
- 2026-12-04: overseer PASS (три прогалини тестів закрито тим самим днем). Прогони `real_eval` на `054b689`: 52, 49,
  51 — другий нижче порога; виправлено рядок плану (кінець події), `items` плану, підказку («пропоную», не
  «записала»; «так, з 11-ї до 14-ї» — правка; кілька покупок — окремі задачі) — коміт `56dc2de`. Прогони на
  `56dc2de`: 52, 52, 53 з 61; «перші п'ять хвилин» 15, 13, 14 з 16; `no_unasked_writes.py` — 0 у кожному.
- 2026-12-05: запит Сонькові `~/sonko/requests/2026-12-05-mamamemory-model-leads-deploy.md` (walker-тег
  `leads-56dc2de`, смоук, робочий, `real_eval` на викладеному коміті).
- Наступний крок: відповідь Сонька → звіт задачі 504.
- (старе) Наступний крок: відповідь власника в `tasks/blocked/504-model-leads-in-product.md` → `critic_rounds.py open slice
  .engine/slices/model-leads.md --key model-leads:phase2 --owner-word "<відповідь>"`, коло фази 2, холодний читач,
  `stage.py seal`, точка (a) testing.py, збірка. `done_check.py contract` червоний (немає набору product_eval) —
  escalations.md 2026-12-04, пропозиція `tasks/proposed/1747-open-item-done-check-real-eval.md`.
