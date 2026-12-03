# Slice basics-1127 — planning artifact

Task: `tasks/doing/503-basics-from-1127.md`. Journey: `.engine/journeys/J-1-shcho-v-mene.md` v3, approved by the owner
2026-11-27 («J-1 так, Б, 30»; voice — «Голос та Харона.»). Feedback records `.engine/feedback/001-mic-pinned.md`,
`002-mic-second-press.md`, `003-male-voice.md`, `004-keyboard-edit.md`. Mode: unattended — the frame below is
derived from the approved journey and the task, not asked.

## Goal

The conversation page becomes usable on a phone the way the owner asked on 2026-11-27: the text field and 🎤 ➤ ＋
stay at the bottom of the screen however long the conversation is (AC-10); the recognised phrase lands in that field,
can be corrected from the keyboard and is sent by ➤, and a phrase can be typed instead of said (AC-13, AC-14, AC-15);
a second 🎤 ends the recording (AC-11 — the state rule is already in `voice_state.js`, here it is shown and deployed);
🔊 reads in the male voice the owner chose, Charon (AC-12).

Measurable: on the deployed walker revision, in Chromium with a phone screen (390×844), a check script
(`scripts/check_basics_1127.spec.ts`, Exit criterion) passes all four of its checks and leaves one screenshot each.

## Premise verified

- P1. Gemini-TTS (`gemini-2.5-flash-tts`, `eu-texttospeech.googleapis.com`, `uk-UA`) synthesises Ukrainian in the
  voice `Charon` — `.engine/artifacts/spikes/male-voice-samples-2026-11-27.json` (Charon: 7.03 s, 48096 bytes, no
  error) and `poc/out/male-voices/Charon.mp3`, `poc/spike_male_voices.py`, 2026-11-27 (6 days old). The spike asked
  for MP3; the app asks for OGG Opus with `Kore` today on the same endpoint and model — the encoding does not depend on
  the voice name. Fresh enough; no new spike.
- P2. `position: sticky` (top and bottom) keeps an element inside the viewport while the document scrolls, in
  Chromium and Safari — untested here — common knowledge (CSS Positioned Layout 3, supported everywhere since 2019);
  checked on the deployed revision by the exit script in Chromium at 390×844 (I1 there).
- P3. The phone keyboard lifts the bottom row above itself (J-1 S1) — on Android Chrome ≥ 108 only with
  `interactive-widget=resizes-content` in the viewport meta (Chrome docs «Viewport resize behavior», 2022); iOS Safari
  scrolls the focused field into view on its own. Untested on the mother's phone — headless Chromium has no on-screen
  keyboard, so it cannot be checked by a script. Accepted as risk and named for the owner's walk (Deferred, D3); the
  slice adds the meta value, which changes nothing on a desktop browser.

## Out of scope (deliberately)

- AC-17 (30 s limit on «Розпізнаю…», «Не вдалося розпізнати…») — a timer and a new message; not in task 503's list.
- AC-20 (offline: «Не надіслано» on her phrase, text back in the field) — not in task 503's list.
- AC-21 (🎤 while 🔊 reads stops the reading; 🔊 grey while recording) — not in task 503's list.
- AC-22 wiring for the buttons «так», «ні», menus (only the row buttons and «Скасувати» already tell the voice state;
  the state rule that keeps typed or corrected text is in this slice, see Seam 1) — not in task 503's list.
- The journey specs `e2e/J-1…J-4.spec.ts` (the journey tester's, written against J-1 v1/v2): they hold the old hints
  «Слухаю… Натисніть ➤, коли закінчите.» and «Перевірте текст і натисніть ➤ ще раз.», which J-1 v3 already replaced.
  Rewriting them to v3 is the journey tester's mode `journey`, not this slice (Deferred, D1).
- Anything on the server's understanding of phrases, prompts or tools (task 503 «Чого не робити»).
- ＋ (adding a document) — unchanged.
- J-1 S6 («Увійти», field and buttons grey) — the field is live there as 🎤 and ➤ are today; not in task 503's list.
- Why one slice and not three: task 503 bundles the four items for one deploy and one check on the phone; Seam C
  (the voice) is a few lines and shares the deploy and the exit script. Six production files.

## Seam (contract)

Three seams; the builder's Step-0 input.

**Seam A — `src/mamamemory/web/voice_state.js` (pure, no DOM).**
- Signature: `initial(replyTo = null) → state`; `on(state, event) → {state, actions}`; `statusOf(state) →
  {label, recording, canSend, canMic}`.
- State: `{phase: "silence"|"recording"|"transcribing"|"ready", draft: string, replyTo, before?: string,
  edited?: boolean, waiting?: string|null}`. `before` — the field's text when the recording started (or as typed
  during the recording); `edited` — the field in `ready` is not exactly «`before` + the recognised text» (changed from
  the keyboard after or during recognition); `waiting` — the label of a request in flight («Думаю…», «Записую…»),
  `null` when none; `inflight?: number` — how many requests are in flight (`upload` and `message` can overlap), so
  the first `answered` does not make ➤ live while another request runs. A state without them (older tests build `{phase, draft, replyTo}` by hand) reads them as `""`,
  `false`, `null`.
- New event `{type: "typed", text}` — the field's whole text after a keyboard change; in every phase it becomes
  `draft`; in `ready` it sets `edited`; in `recording` it also becomes `before`.
- New events `{type: "waiting", label}` (a request to the server started; `app.js` sends it where it sets
  «Думаю…»/«Записую…» today) — `inflight + 1`, `waiting = label`; `{type: "answered"}` (it ended) — `inflight − 1`
  (never below 0), `waiting = null` when it reaches 0; no actions.
- Changed events:
  - `mic` in `silence` → `recording`, `before = draft` (typed text stays, nothing shown changes), `start_recording`.
  - `mic` in `ready`: not edited → `draft = before` (only the just-recognised text is dropped), `show_draft(before)`,
    `recording`, `start_recording`; edited → `before = draft`, text stays, `recording`, `start_recording`.
  - `mic` in `recording` → as `send` (AC-11, unchanged). `mic` in `transcribing` → nothing (unchanged).
  - `send` in `silence` with non-blank `draft` and no `waiting` → `send_message(draft.trim(), replyTo)`, `draft = ""`
    (AC-15). With blank `draft`, or while `waiting` → nothing (J-1 S1/S2: ➤ grey during «Думаю…»).
  - `send` in `ready` without `waiting` → `send_message(draft.trim(), replyTo)` if non-blank, else nothing;
    `draft = ""`, `silence`. While `waiting` → nothing.
  - `transcribed` ok, non-blank text `t` → `ready`, `draft = join(join(before, t), rest)` where `rest` is what was
    typed during «Розпізнаю…» (`draft` minus its `before` prefix; when the prefix itself was edited,
    `draft = join(draft, t)`) — J-1 S8; `edited = false` only when nothing was typed during «Розпізнаю…» (`draft`
    still equals `before`), else `edited = true`, so a later 🎤 / `discard` / `cancel` keeps all of it (I1);
    `show_draft(draft)`. `join(a, b)` trims the whitespace at the seam and puts one space between two non-empty
    texts.
  - `transcribed` failed or blank → `silence`, `draft` stays as it is in the field (typed text is never lost),
    `show_error` on a failure (unchanged), no `show_draft`.
  - `recording_failed` → `silence`, `draft` stays, `show_error` (unchanged otherwise).
  - `discard` in `ready`: not edited → `draft = before`, `show_draft(before)`; edited → text stays, no action;
    `silence` either way.
  - `cancel`: `recording` → `silence`, `draft = before`, `stop_recording`; `transcribing` → `silence`, draft stays;
    `ready` → as `discard`.
- `statusOf`: `recording` → «Слухаю… Натисніть 🎤 чи ➤, коли закінчите.», recording, canSend, canMic;
  `transcribing` → «Розпізнаю…», neither button; otherwise, while `waiting` → that label, canSend false, canMic true
  (J-1 S2: typing and 🎤 still work); `ready` not edited → «Перевірте текст, виправте, якщо треба. ➤ — надіслати,
  🎤 — сказати знову.» (J-1 S14; 🎤 here drops only the recognised words, so «сказати знову» is true); any other
  non-blank `draft` (silence, or ready edited) → «➤ — надіслати, 🎤 — дописати голосом.»; blank `draft` → «».
  `canSend` = non-blank draft, phase silence/ready, no `waiting`; `canMic` = phase ≠ transcribing.
- Errors: none thrown; unknown events → same state, no actions (unchanged).
- Does NOT do: DOM, timers, offline marking, 🔊.

**Seam B — `src/mamamemory/web/index.html` + `app.js` (wiring) + new pure `src/mamamemory/web/reveal.js`.**
- `index.html`: a sticky top bar (`<header>`: «Мамина пам'ять», «Що я вмію»); `#guide`, `#conversation` in the flow;
  a sticky bottom dock (`<footer id="dock">`: `#status`, `<textarea id="draft" placeholder="Напишіть або натисніть
  🎤" rows="2">`, `.controls` 🎤 ➤ ＋). Viewport meta gets `interactive-widget=resizes-content`.
- `app.js`: every place that today writes «Думаю…» or a `pendingText(...)` into `#status` before a request
  (`message`, `pressed`, `pressRow`, `upload`) dispatches `{type: "waiting", label}` instead, and `{type: "answered"}`
  when the request ends — so a keystroke cannot overwrite «Думаю…». Other writers of `#status` stay as they are: an
  error (`show_error`, the 🔊 failure at `app.js` «if (failed) status.textContent = failed») shows until the next
  voice or keyboard event redraws the line, as the voice errors do today; the textarea's `input` → `dispatch({type: "typed", text: value})`; `show_draft` sets `value`;
  `show_error` sets `#status` text (no longer the draft); after `send_message` the textarea is emptied and blurred
  (the keyboard hides, J-1 step 4); `render()` sets `send.disabled = !canSend`, `mic.disabled = !canMic`. Enter in
  the textarea is a new line (no key handler; AC-18 comes free).
- `reveal.js`: `revealBlock(replyHeight, visibleHeight) → "end" | "start"` — "end" when the new reply fits between
  the bars, else "start" (from its heading). `app.js` after each `show(reply)` and `renderMine(...)`: sets the
  document's `scroll-padding-top/bottom` to the bars' heights and calls `scrollIntoView({block})` on the reply's
  first (start) or last (end) node.
- Does NOT do: any new API endpoint (the one new route is the script `/reveal.js`, Seam C); any change to what is sent (`send_message` keeps `{text, reply_to}`).

**Seam C — `src/mamamemory/integrations/tts.py`, `src/mamamemory/http/app.py`.**
- `tts.VOICE = "Charon"`; the docstring says Charon.
- `GET /reveal.js` = `_script("reveal.js")`, registered like every other web module (`app.py` serves each by its own
  route; `app.js` imports by absolute path), tested like `test_screen_state_js_is_served_like_the_other_scripts`
  (`tests/test_e2e_seam_2_web.py`). Without it the page's module graph fails to load.
- `POST /api/speak` 200 gets the header `X-Voice: <tts.VOICE>` — so the deployed revision can show which voice it
  asked for (exit check 3). Nothing else in the response changes.
- Errors: unchanged (502 on a TTS failure). `X-Voice` is a new observable header; only the exit script reads it.
- Sealed test changed: `tests/test_read_aloud_speaker.py` (seal of slice read-aloud) asserts `request.voice.name ==
  "Kore"`. After this contract is sealed and before the builder touches it, `python3 .claude/hooks/testing.py request
  read-aloud --tester supersede --by basics-1127 --package <file>` — the package names the test, quotes this
  contract's line «`tts.VOICE = "Charon"`» word for word, and says why — asks the independent tester to rule on it;
  the tester rewrites the assertion, the read-aloud seal follows. Same form (`request <old slug> --tester supersede
  --by basics-1127 --package …`) for any other sealed test the builder finds holding an old hint or `#draft` as a
  paragraph (voice-to-text, e2e-seam-2, calm-open seals) — the tester rules, the builder does not edit a sealed file.

## Decisions (with WHY)

- Q1: Pin the bars with `position: sticky` in the document's own scroll — chosen because the page keeps one
  scrolling surface (pinch-zoom, Android's own overscroll, the existing e2e locators and `scrollIntoView` keep
  working) and a sticky element takes its own room in the flow, so nothing hides under the bottom dock. Rejected:
  a full-height flex layout with `#conversation` as an inner scroll box (`100dvh`) — strong too (exact visible area),
  but an inner scroller breaks the document-level scroll the existing specs and the walker read, and `dvh` with the
  keyboard differs between browsers. Rejected: `position: fixed` + body padding — the padding must track the dock's
  height (the status line and a multi-line field change it), one more thing to keep in sync.
- Q2: The field is a `<textarea>` that replaces `<p id="draft">`, same id — chosen because Enter must be a new line
  (AC-18, owner «Б») and a multi-line phrase must stay visible; keeping the id keeps `app.js`'s `getElementById("draft")` and the
  `#draft` CSS rule; the journey specs' `inField` finds it by its tag (`input, textarea`). Rejected: `<input type="text">` — Enter submits/does nothing, one line only;
  `contenteditable` — no `placeholder`, `value` handling by hand.
- Q3: Keyboard edits flow through `voice_state.js` as a `typed` event, not read from the DOM at send time — chosen
  because the rules «🎤 drops only unedited recognised text», «typed text is never lost on a failure» and «typed during
  Розпізнаю… goes after the recognised text» are state rules, testable without a DOM (Seam 1). Rejected: read
  `textarea.value` on ➤ and let the state machine ignore the field — simpler, but then 🎤 in `ready`, `discard` and a
  late `transcribed` overwrite what she typed, which is the exact class of feedback 004.
- Q4: Include the cheap rules of the same field from J-1 v3 that this state change would otherwise break — J-1 S8
  (typing during «Розпізнаю…», presses there do nothing — AC-16), AC-19 (🎤 after a correction appends), the state half of AC-22 (discard keeps typed
  text) — chosen because leaving them out means writing the field so that it loses her text, and they cost a few lines
  of the same functions. Rejected: strictly AC-10…15 — would ship a field that wipes typed text on 🎤.
- Q5: Prove the voice on the deployed revision with a response header `X-Voice` — chosen because a browser script
  cannot hear and the audio bytes of a generative TTS differ every call; the header comes from the same constant the
  request to Google is built from (`tts.VOICE`, asserted by the unit test of the request). Rejected: compare the audio
  to the spike sample — not deterministic; read the Cloud Run logs — the voice is not logged and the operator's step
  would grow. The check also saves the OGG so the owner can listen.
- Q6: The verification is a separate Playwright spec outside `e2e/` (`scripts/check_basics_1127.spec.ts`), run by
  the operator on the walker tag — chosen because `journey_e2e.py operator-run` runs every spec in `e2e/` and the
  journey specs are still on v1/v2 (D1); a slice-local check proves only this slice. Rejected: add the checks into
  `e2e/J-1…spec.ts` — the journey tester's sealed file.
- Q7: Reveal the newest reply by `scrollIntoView` decided by a pure `revealBlock` — chosen because the rule «fits →
  show its end above the field; taller → from its heading» (AC-10) is a two-way decision that a node test can pin;
  the DOM call is wiring, checked on the deployed page. Rejected: always scroll to the bottom — a card taller than
  the screen would show its tail and hide its heading, against AC-10.

## Hardest seams (test-confidence points — distinct from the contract Seam above)

- **Seam 1: whose text survives (voice_state).** Naive tests feed only voice events and never a keyboard edit, so a
  machine that overwrites `draft` on `mic`/`transcribed`/`discard` passes. Test approach: sequences that interleave
  `typed` with every voice event — typed → 🎤 → ➤ → transcribed (typed + recognised); recognised → typed edit → 🎤
  (edit kept) vs recognised → 🎤 (dropped); typed during transcribing (after the recognised text), then 🎤, and
  separately then `discard` (all kept); typed → failed transcription (typed kept); typed → `waiting` → ➤ (nothing
  sent, ➤ disabled, label stays «Думаю…») → `answered` → ➤ (sent). File: new
  `src/mamamemory/web/voice_state_typed.test.js` (with `test_I1_…`, `test_I2_…`); the first RED: «typed → 🎤 keeps the
  typed text» (today `onMic` sets `draft: ""`). Rules out: tests that only cover the empty field.
- **Seam 2: pinned bars on a real page.** A unit test of CSS proves nothing; jsdom has no layout. Test approach: the
  exit script on the deployed revision at 390×844, after a conversation of at least twice the viewport's height
  (asserted, not assumed), scrolls to the top, to the middle and to the end, and at each position asserts the field,
  🎤, ➤, ＋ and «Що я вмію» are in the viewport — rules out «dock at the document's end, not pinned», which an
  after-answer check alone passes. For the newest reply it asserts, by bounding boxes, that the node `revealBlock`
  names (its last node — 🔊 and buttons — when the reply fits, its first node / card heading when it does not) lies
  wholly between the header's bottom and the dock's top — rules out a node hidden under the sticky dock, which
  `toBeInViewport` alone counts as visible. Also rules out «sticky» defeated by an ancestor with `overflow`.
- **Seam 3: the voice really asked of Google.** A test that reads only the constant passes when the constant is not
  what the request uses. Test approach: the existing fake-TTS request test asserts `request.voice.name == "Charon"`
  (from the built request, not the constant); the app test asserts the `/api/speak` 200 carries `X-Voice: Charon`.
- **Seam 4: AC-11 on the deployed page.** The state test exists; the wiring could still miss (mic disabled during
  recording, or the click hits a moved button). Test approach: the exit script presses 🎤, then 🎤 again (fake
  microphone, `/api/transcribe` answered with a phrase) and expects «Розпізнаю…» and then the phrase in the field.

## Invariants (rules that hold for every input in the stated domain)

- **I1** — Text the mother typed or corrected from the keyboard is never removed by a voice event: every non-blank
  word she typed is still in the field, in the order she typed it (whitespace at the joins normalised), until ➤ sends
  it.
  - Domain: every sequence of events that starts after a `typed` with a non-blank text and contains no `send` from
    `silence` or `ready` (a `send` or `mic` in `recording` is the stop, not a send): any mix of `mic`, `send` in
    `recording`/`transcribing`, `transcribed` (ok, blank or failed), `recording_failed`, `discard`, `cancel`,
    `assistant_reply`, `expired`, `waiting`, `answered` and further `typed` events that add text.
  - Source: J-1 v3 S1, S8 and S14 («набраний чи правлений лишається»; «набране під час «Розпізнаю…» — після
    розпізнаного»), feedback 004, this contract's Seam A.
  - Broken by: `mic` or `discard` setting `draft = ""` as before this slice; `transcribed` replacing `draft` with the
    recognised text; `transcribed` after typing during «Розпізнаю…» leaving `edited = false`, so a later 🎤 or
    `discard` cuts the field back to `before`.
- **I2** — What ➤ sends is exactly the field's text as shown (trimmed), with the `reply_to` of the last reply on the
  screen.
  - Domain: `send` in `silence` or `ready` with a non-blank `draft` and no request in flight (`waiting` null),
    whatever events led there (typed, recognised,
    recognised then corrected, typed then recognised).
  - Source: J-1 v3 S14 «➤ → S2 (надсилає текст поля, як він є після правки)», AC-14, AC-15; the voice-to-text
    contract's I2 (request 1 never changes `reply_to`).
  - Broken by: sending the last recognised text instead of the corrected one; sending a typed phrase without
    `reply_to`.

## Conversation delta

немає — `.engine/architecture/conversation-model.json` does not exist, and the slice adds no intent, `reply_to` kind
or question: a typed phrase goes to `/api/message` exactly as a spoken one.

## Exit criterion

1. Node tests (`node --test src/mamamemory/web/`) green, among them the Seam 1 sequences, `test_I1_…`, `test_I2_…`,
   a `revealBlock` test, and the updated `voice_state.test.js` labels; existing contract tests of `voice_state`
   (`voice_state_contract.test.js`, `redraw_all_contract.test.js` seam4, `rename_narrow_name.test.js` p5,
   `voice_state_mic_ends.test.js`) green unchanged.
2. `uv run pytest`, `uv run ruff check`, `uv run mypy` green; `tests/test_read_aloud_speaker.py` asserts Charon (the
   old «Kore» assertion is this slice's change of a requirement — the owner's AC-12); a test of `/api/speak` asserts
   `X-Voice: Charon`.
3. Deployed walker revision (operator, the usual path: a tagged no-traffic revision of `mamamemory-walker`, then the
   production service `mamamemory`), check script `scripts/check_basics_1127.spec.ts` run by the operator with
   `BASE_URL` = the tag's host and the walker's storage state, Chromium, viewport 390×844 — the real-environment
   smoke. Four checks, each with a screenshot in `.engine/artifacts/basics-1127/`:
   - (a) AC-10: typed questions («що в мене на цей тиждень?», «які в мене задачі?», «що в мене сьогодні?», repeated
     in that order, at most six) until `document.scrollingElement.scrollHeight ≥ 2 × innerHeight` — asserted, red
     with a clear message otherwise; after each answer the node `revealBlock` names (last node of a reply that fits,
     its first node when it does not) lies, by bounding box, wholly between the header's bottom and the dock's top;
     then the page is scrolled to the top, the middle and the end, and at each the field, 🎤, ➤, ＋ and «Що я вмію»
     are in the viewport. Screenshots: after the last answer and scrolled to the top.
   - (b) AC-11, AC-13, AC-14: fake microphone; 🎤, 🎤 again → «Розпізнаю…» (answered by a routed `/api/transcribe`
     with «що в мене зьогодні?»), then that text in the field and «Перевірте текст, виправте, якщо треба. ➤ —
     надіслати, 🎤 — сказати знову.»; the field is corrected to «що в мене сьогодні?», ➤ → the captured
     `/api/message` request body has `text` == «що в мене сьогодні?», that text is on the right, and the new reply
     node (not the page) contains «На сьогодні».
   - (c) AC-15: typed «які в мене задачі?» in an empty field, ➤ → the captured `/api/message` body has `text` ==
     «які в мене задачі?», the phrase is on the right, and the new reply node contains «Задачі в списку» or
     «Відкритих задач немає.».
   - (d) AC-12: 🔊 under the last answer → the `/api/speak` response is 200 with `X-Voice: Charon`; the audio is saved
     as `.engine/artifacts/basics-1127/speak.ogg`.
   Run with `--retries=0`; on a red the screenshot and the reply text are saved, so a model failure (an error
   reply) is told apart from a layout one. Passing: `4 passed` in the operator's output.

## Deferred to later slices

- D1. The journey specs `e2e/J-1…J-4.spec.ts` to J-1 v3 hints and the field — why later: the journey tester's sealed
  files, its mode `journey`. Act at slice close (not a trigger to wait for): a board item in `proposed/`
  («journey specs J-1…J-4 to J-1 v3: hints, the field») via `board.py open-item --to proposed`, so the next
  `journey_e2e.py operator-run` is not spent on a red known in advance.
- D2. AC-17, AC-20, AC-21 and the remaining AC-22 wiring — why later: not in task 503; revisit trigger: the owner's
  next task on J-1 or the owner's walk. Known consequence until AC-20: a phrase sent with no network is shown as
  failed but does not come back into the field (the field was emptied on ➤).
- D3. The keyboard lifting the field on the mother's phone (P3), and how much conversation stays visible between
  the bars with the keyboard open (J-1 «Відкрите», line 214) — why later: no on-screen keyboard in headless Chromium;
  revisit trigger: the owner's walk on the deployed app. If the mother's phone is an iPhone, the walk also checks the
  sticky bars on iOS Safari (P2 is checked only in Chromium).

## Open items requiring human decision (if any)

None.

## Critic notes (non-blocking)

- Phase 2: with the phone keyboard open little conversation stays visible between the bars (J-1 line 214) — D3.
- Phase 3: I1's domain has only `typed` events that add text — her own deletions are outside it; its tests do not
  build cases where she deletes text.
- Phase 4: check (b) routes `/api/transcribe`, so it proves the wiring and the field, not real recognition (an
  earlier slice's work); the report says so in one line.
- Cold-reader (round 2), for the builder: `upload` writes «Надсилаю…» — it sends `waiting` with that label (the sealed
  `tests/test_e2e_seam_2_web.py` reads the literal labels in each function and `render()` in `message`; keep them);
  a state without `inflight` reads it as `0`; set scroll padding by property assignment (`style.scrollPaddingTop =
  …`), not `setProperty` (the sealed page harness `plan_edit_more_page_contract.test.js` has `style = {}`);
  `transcribed` acts only in `transcribing` — in any other phase nothing, as today (`rename_narrow_name.test.js` p5).
