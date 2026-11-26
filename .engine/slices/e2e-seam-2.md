# Slice e2e-seam-2 — planning artifact

Driven mode: feature f9-buttons (`.engine/architecture/feature/f9-buttons.md`, slice S1; паралельно з S2, не на шляху
tracer-а). Межі — від критика фічі, раунд 2. Картка `tasks/proposed/788-open-item-e2e-seam-2.md` (частина J-1 / J-2).

## Goal
Запечатані специфікації `e2e/J-1-shcho-v-mene.spec.ts` і `e2e/J-2-zminyty-chy-vydalyty.spec.ts` можуть пройти на тегу
walker-а: екран розмови несе `data-state` за видом стану (колонка «Вид» J-1 / J-2), поки чекає відповіді — «Думаю…»
(J-1 S2, J-2 S2), а емулятор walker-а має тестові дані J-2 Q2 — другий «Перукар» післязавтра 10:00–11:00 і щомісячну
«Finanzamt Umsatzsteuer, Miete», яка після видалення чи виконання ставить наступну на місяць пізніше.

Вимірюваний сигнал: повторний прогін Сонька J-1 і J-2 на тегу walker-а, у якому класів провалу «the screen's data-state
is …», «Given (Q2) …» і відсутнього «Думаю…» немає (прогін 2026-11-20 `.engine/e2e/5f75dce…/results.json`: J-2 0 з 57,
J-1 9 з 24), а кожен червоний тест, що лишився, названо з його класом.

## Premise verified
- Специфікації читають стан як `data-state` найзовнішнього видимого елемента, що його несе (`e2e/J-2-…spec.ts:151-164`,
  `e2e/J-1-…spec.ts:128-141`; Q4: «the conversation's shell»), і чекають «Думаю…» текстом (`THINKING`, `J-1…:49`,
  `J-2…:55`) — код специфікацій, 2026-11-25.
- Види, які специфікації перевіряють: J-1 — `ideal`, `listening`, `processing` (S8 «Розпізнаю…» і «Перевірте текст…», S2),
  `no-input` (S9), `error` (S10, мікрофон), `offline` (S11); J-2 — `ideal`, `question`, `processing`, `listening`,
  `no-match` (S5 «Не знайшла …», S14 «Не зрозуміла, котру саме …») — `grep expectState` по обох файлах, 2026-11-25.
- `#mamamemory-shell data-state="ideal"` — статичний з e2e-seam (`index.html:59`); `#sign-out-window` — `question`
  (J-4, не змінюється).
- `walker.MemoryGoogle` — синхронний емулятор у пам'яті одного процесу (`--max-instances=1`, ADR-0009); стан між
  прогонами не скидається; ревізія засіває заново (`walker.seeded`, `walker.py:136-157`).
- `/api/open` відновлює питання справ, що чекають (`assistant.py:583-602`), з Firestore; вони не минають, і новий засів
  емулятора їх не чистить — після статичного `ideal` вони б фарбували S1 у `question`. Перевірка перед прогоном (у
  запиті Сонькові): `GET /api/open` для walker-а — без відповіді з `question`; інакше — прибрати їх відповіддю «ні» на
  кожне до прогону й записати це у звіт.
- Другий «Перукар» специфікація читає фразою «що в мене післязавтра?» (J-2#AC-8), а періоду «післязавтра» в застосунку
  немає (`tools.py:54-56`: today, tomorrow, week, next_week; `schedule.period` теж): 2026-11-20 (п'ятниця) модель тричі
  відповіла карткою тижня («На цей тиждень П'ятниця, 20 листопада … Субота, 21 листопада 15:00 Перукар …»,
  `.engine/e2e/5f75dce…/results.json`, AC-8), а картка тижня закінчується в понеділок 00:00 (`schedule.py:151-152`).
  Тож у суботу й неділю за Берліном післязавтра — поза карткою, і AC-8 червоний з правильними тестовими даними; прогін —
  з понеділка по п'ятницю за Берліном.
- Зовнішніх систем slice не торкається: емулятор — наш код; Google не кличеться. Premise про справжню повторювану
  задачу Google (P-TASK-REPEAT, `unverified-runtime`) тут не несе ваги: емулятор — тестові дані специфікації Q2 («as
  Google does»), не модель Google.

## Out of scope (deliberately)
- `data-state` збою надсилання файла (`upload`: власний `catch` і невдача `uploadFile` без `failed`) — J-3, f9 його не
  змінює; рядок `upload` таблиці дає лише `processing` на час запиту;
- видимий текст «Не почула. Натисніть 🎤 і скажіть ще раз.» (сервер каже «Не почула, спробуйте ще раз.»,
  `http/app.py:74`) — J-1#AC-7 3a падає на тексті раніше, ніж на `no-input`; `/bugfix`;
- клас «her «…» on the right of the conversation» і видимий текст J-1#AC-5 4c / AC-7 2b (`MIC_REFUSED`, `OFFLINE` не
  видно) — `/bugfix` до journey-close (feature Integration exit), не тут; тут лише `data-state` цих станів;
- `partial` (J-1 S12 «Задачі зараз не вдалося прочитати.») і J-1 S6 («Щоб показати план, увійдіть знову.» і
  «Увійти» для фраз) — таких відповідей у коді немає (не збудовано); специфікації їх не перевіряють;
- тестові дані J-3 (справи й файли) з картки 788 — f9 не змінює J-3;
- оновлення специфікацій під J-1 v2 / J-2 v4 — тестувальник у режимі `journey` наприкінці фічі;
- зміни поведінки розмови: жодного нового тексту, питання чи маршруту.

## Seam (contract)
- Signature (server):
  - `replies.Reply.state: ReplyState | None = field(default=None, compare=False)`, `ReplyState = Literal["no-match",
    "empty", "error"]` (як `QuestionKind`) — вид стану, коли сервер знає його краще за сторінку; `compare=False`: стан —
    підпис для показу, не зміст відповіді, тож рівність `Reply` у запечатаних тестах (`test_recent_turns_prompt.py:130`,
    `test_read_failure_words.py:99-103`, `test_read_failure_words_disputed.py:28`) лишається; `"no-match"` —
    `tools._not_found` («Не знайшла задачі чи події «…» …»), відповідь `recent.WHICH_TEXT` («Не зрозуміла, котру саме.
    …»);
    `"empty"` — `schedule.tasks` → `NO_OPEN_TASKS`, `schedule.show` без подій і задач («На … в календарі нічого
    немає.»); `"error"` — `TASKS_FAILED`, `CALENDAR_FAILED`, `FAILED_TEXT` (`http/app.py:71`, `_answer`) і
    `actions.FAILED` перед тим самим питанням — обидва шляхи, `_question(prefix=FAILED)` (`actions.py:120`) і
    `_edit_question(prefix=FAILED)` (`actions.py:466`) («Не вдалося змінити, спробуйте ще раз.» — J-2 S7 `error`, питання
    живе). Відповідь `actions._last` з `missing` («Видалила «…». Не знайшла «…».» — J-2 S4 `ideal`, AC-15) і перше
    питання з `missing` («Не знайшла «…». Видалити …?» — `question`) — без `state`.
    Решта відповідей — `None`. `_reply_json` пише `state` лише коли воно є.
- Signature (page):
  - новий чистий модуль `web/screen_state.js` (маршрут `/screen_state.js`), без `document`, як `voice_state.on`:
    - `initialFacts() -> {phase: "silence", awaiting: false, pressing: false, failure: null, reply: null,
      questionLive: false}`;
    - `next(facts, event) -> facts` — таблиця переходів (одна подія — один рядок):

      | подія | що ставить | що знімає |
      |---|---|---|
      | `{type: "voice", phase}` (кожна зміна фази `voice_state`) | `phase` | `failure`, коли нова фаза `recording` (🎤) |
      | `{type: "request_start"}` (`message`, натиск рядка картки — S2 row-press, `upload`) | `awaiting: true` | `failure` |
      | `{type: "execute_start"}` (`pressed` — кнопки під питанням, будь-яка: «так» — J-2 S4 `ideal` з «Видаляю…»; «ні» і вибір — J-2 S3 → S8 без S2) | `pressing: true` | `failure` |
      | `{type: "request_end"}` (кожен кінець запиту, і вдалий, і ні; **до** `show`) | — | `awaiting` |
      | `{type: "reply", reply}` (`show` відповіді сервера; не `NOT_SENT`) | `reply`, `questionLive: !!reply.question` | `failure`, `pressing` |
      | `{type: "offline"}` (сам `fetch` відхилено — `catch` навколо `fetch` у `post` / `message`) | `failure: "offline"` | `pressing` |
      | `{type: "http_failed"}` (відповідь не 2xx, чи 2xx, тіло якої не JSON — `answerOf`) | `failure: "error"` | `pressing` |
      | `{type: "mic_refused"}` (`recording_failed`) | `failure: "error"` | — |
      | `{type: "not_heard"}` (`transcribed` зі статусом 400 — сервер `AudioRejected`, «Не почула…»; і `recorder.onNoAudio` — нічого не записано, J-1 S8 «не почула → S9») | `failure: "no-input"` | — |
      | `{type: "transcribe_failed"}` (`transcribed` з іншим не-2xx чи статусом 0) | `failure: "error"` | — |
      | `{type: "retire"}` (`retirePrevious`, лише коли він щось посірів) | — | `questionLive` |

      `NOT_SENT` проходить через `show`, але подія `reply` для нього не шлеться (`reply.failed`): збій ставить подія
      `offline` / `http_failed` раніше, і `show(NOT_SENT)` його не знімає;
    - `kindOf(facts) -> kind`, порядок: `recording` → `listening`; `transcribing` / `ready` → `processing` (J-1 S8);
      `awaiting` → `processing`; `failure` `offline` → `error`, коли `questionLive` (J-2 S13: питання живе), інакше
      `offline` (J-1 S11); `failure` `error` / `no-input` → він; `pressing` → `ideal` (J-2 S4: кнопки сірі, «Видаляю…»);
      `reply.state` з `KINDS` → він; `reply.question` і `questionLive` → `question`; інакше → `ideal`. `KINDS = ["ideal", "processing", "question", "no-match", "error",
      "listening", "no-input", "offline", "empty"]`; `reply.state` поза `KINDS` — як немає.
    - `questionLive` — після відповіді з питанням не було нової фрази, що посірила його кнопки (подія `retire`); натиск
      кнопки під питанням його не знімає (кнопки сірі лише на час натиску — це `pressing`; збій натиску вмикає їх
      знову, і питання живе); будь-яке питання — з кнопками чи без («На коли перенести …?»).
  - `app.js`: один стан `facts` і одна функція `emit(event)` (`facts = next(facts, event)`, потім
    `#mamamemory-shell.dataset.state = kindOf(facts)`), кличеться в кожній точці таблиці; у `show` подія `reply` — після
    `retirePrevious()` (інакше `retire` зняв би `questionLive` щойно показаного питання).
  - рядок стану `#status` пише `message`, не `emit`: поки запит відповіді в дорозі — «Думаю…», на кінці запиту —
    підпис голосу, як його ставить `render()` (порожньо в тиші; «Слухаю…», якщо вона тим часом натиснула 🎤); `pressed` — як був (лише «так» показує `pendingText` — «Видаляю…» тощо, J-2 крок 3; «ні» і вибір — нічого);
    `upload` лишає «Надсилаю…».
- Signature (walker):
  - `walker.seeded` — як був (запечатані `tests/test_walker_seed.py`, `tests/test_walker_mode.py` тримають його вміст);
    нова `walker.journey_data(memory: MemoryGoogle) -> MemoryGoogle` додає подію «Перукар» на післязавтра 10:00–11:00 і
    задачу «Finanzamt Umsatzsteuer, Miete» з терміном першого числа наступного місяця й позначкою щомісячного повтору;
    `main._walker_google` засіває `walker.journey_data(walker.seeded(started))` (і на новому дні Берліна теж,
    `main.py:57-61`);
  - `MemoryGoogle`: `DELETE` такої задачі чи `PATCH` зі `status: completed` — лише над відкритою — створює нову з тією ж
    назвою, терміном на місяць пізніше (те саме число) і тим самим повтором, з новим `id`; над уже виконаною — нової
    немає (`DELETE` її прибирає, `PATCH` нічого не додає); позначка повтору — внутрішня, у відповідях
    API її немає (Google теж не показує повтору).
- Returns: без змін форм відповідей, крім `state` у JSON відповіді, коли воно є.
- Errors: жодних нових; `next` на невідому подію — `facts` без змін; `kindOf` на невідоме — `ideal`.
- Dependencies (injected): `next` і `kindOf` — чисті функції; `MemoryGoogle(now, zone)` — як був.
- Does NOT do: не змінює текстів, питань, маршрутизації, моделі; не чіпає production-поведінку, крім атрибута
  `data-state` і «Думаю…» в рядку стану.

## Decisions (with WHY)
- Q1: `data-state` на `#mamamemory-shell` (найзовнішній видимий) — бо так читає специфікація Q4 («the conversation's
  shell, as e2e-seam defers it»). Rejected: атрибут на кожному повідомленні — специфікація бере найзовнішній, і стан
  екрана — один.
- Q2: сервер дає `state` лише для `no-match`, `empty`, `error` — бо лише сервер знає, що «Не знайшла …» — це «не
  знайдено», а не звичайна відповідь; решту (`listening`, `processing`, `offline`, `no-input`, `question`, `ideal`)
  знає сторінка. Rejected: сторінка вгадує за текстом — у найкращому разі жодної зміни сервера й один модуль, але
  ламається на першій зміні тексту й не відрізняє «Не знайшла …» в одній відповіді зі звітом (AC-15, `ideal`); сервер
  дає стан завжди — він не знає про мікрофон і мережу.
- Q7: тестові дані Q2 — окрема `journey_data`, не в `seeded`, і `main._walker_google` засіває обидві — бо так
  запечатані тести, що кличуть `seeded()` прямо (walker-seed `test_seam_the_two_open_tasks_stay_as_they_were`;
  walker-mode `test_seam3_seeded_timezone_today_agenda_and_two_open_tasks`,
  `test_seam3_foreign_page_token_is_an_empty_last_page_and_list_agenda_ends`, disputed q1), лишаються як є, а змінюються
  лише три тести walker-mode, що будують календар walker-а через `main` і перевіряють точний набір відкритих задач
  (`tests/test_walker_mode.py::test_seam4_with_token_the_walker_calendar_does_not_ask_for_google_credentials`,
  `::test_seam4_with_token_one_emulator_per_process_for_the_walker`,
  `tests/test_walker_mode_disputed.py::test_q2_main_reseeds_the_walker_emulator_when_a_new_day_starts_in_the_zone`) —
  supersede (Exit). Rejected: дописати в `seeded` — ті самі три плюс чотири тести, що кличуть `seeded()` прямо, тобто
  сім перезаписів; прапорець середовища для тестових даних на сервісі walker — нуль перезаписів, але новий параметр
  конфігу й крок оператора, а тестові дані J-2 і так лише для walker-а.
- Q8: `Reply.state` з `compare=False` — бо стан не змінює того, що мама бачить і чує, лише підпис екрана; рівність
  `Reply` у запечатаних тестах recent-turns і read-failure-words лишається. Rejected: supersede трьох запечатаних тестів
  — та сама поведінка, три перезаписи; ціна `compare=False` — рівність не ловить різницю стану, тому Seam 3 перевіряє
  `state` окремо.
- Q6: стан сторінки — редуктор `next(facts, event)` з таблицею, а не функція «знімка» фактів — бо коли збій ставиться й
  знімається, вирішує подія; таблицю перевіряють послідовностями в node, а не текстом `app.js`. Rejected: `paint()` з
  фактів, які `app.js` тримає в змінних, — коли збій знімається, тоді не видно, і текстовий тест цього не ловить.
- Q3: `next` і `kindOf` — чисті функції в окремому модулі — бо `app.js` node не імпортує (верхній рівень торкається `document`,
  `Audio`, `MediaRecorder`), а тестувальник пише тести сліпо. Rejected: стан у `voice_state.js` — він про голос, не про
  відповіді сервера й мережу.
- Q4: повтор Finanzamt — новий `id` після видалення й після виконання — бо так `actions._next_one` знаходить наступну
  (пізніший термін, будь-який `id` не з пропозиції), і специфікація Q2 вимагає лише «puts the next one of the same name a
  month later». Rejected: той самий `id` після виконання — теж можливе в Google (task-names), але емулятор тоді
  підміняв би стару задачу, і тест AC-18 залежав би від накладання карток S2.
- Q5: «Думаю…» ставить сторінка в `#status` на час запиту — бо J-1 S2 / J-2 S2 «своє повідомлення праворуч, «Думаю…»», а
  `#status` уже несе «Розпізнаю…» і «Видаляю…». Rejected: окремий елемент у розмові — друге місце для того самого стану.

## Hardest seams (test-confidence points — distinct from the contract Seam above)
- **Seam 1: послідовності `next` / `kindOf`** — node-тести послідовностями подій у тому порядку, у якому їх дає
  `app.js` (фраза: `retire` від `renderMine` перед `request_start`): порожній запис (`not_heard`) →
  `no-input`, далі 🎤 (`voice recording`) → `listening`; `request_start`, `offline`, `request_end`, `show(NOT_SENT)` →
  `offline`, далі `request_start`, `request_end`, `reply` (картка) → `ideal` (J-1 AC-5); `execute_start` → не
  `processing` (J-2 S4); натиск без `retire` (`bindButtons` прибирає кнопки на успіху, збій спорожнює
  `previousButtons`): reply(питання) → `execute_start` → `ideal`; … → `offline` → `error` (J-2 S13); … → reply(`state:
  "error"`, питання) → `error` (J-2 S7); `recorder.onNoAudio` → `no-input`; питання без кнопок («На коли перенести …?»): `retire` немає (нічого не сіріє), фраза без
  мережі → `error` (J-2 S13); `request_start`, `request_end`, `reply` → не `processing`; відповідь `state: "error"` з питанням →
  `error` (J-2 S7); відповідь з питанням, потім `retire` → `ideal`; `reply.state` поза `KINDS` → `ideal`. Виключає:
  збій, що не знімається, і `processing` після відповіді.
- **Seam 2: `emit` у кожній точці таблиці** — тест тексту `app.js` (у `show` — `reply` після `retirePrevious()`) (як `tests/test_action_ui_web.py`): кожна подія
  таблиці емітиться у своїй точці (`dispatch`, `show` для відповіді сервера, `retirePrevious`, початок і кінець запиту в
  `message`, `pressed`, `upload`, `catch` у `post` / `message`, `answerOf` не-2xx і 2xx без JSON, `recording_failed`,
  `transcribed` 400 і інший не-2xx, `recorder.onNoAudio` — окремою подією `not_heard`, не через статус 0); `request_end` — до `show`; `#status` «Думаю…» на `request_start` і порожній на `request_end`.
- **Seam 3: `state` сервера там, де текст** — тести: `tools._not_found` → `state == "no-match"`; `WHICH_TEXT` →
  `"no-match"`; «які в мене задачі?» без задач → `"empty"`; збій читання задач і календаря → `"error"`; виняток у
  `_answer` → `"error"`; `actions.FAILED` з тим самим питанням — і `_question`, і `_edit_question` → `"error"`; `_last`
  з `missing` («Видалила «…». Не знайшла «…».») і перше питання з `missing` — `state` немає; звичайна картка — `state` немає в JSON. Виключає: стан, доданий лише в одному з
  шляхів того самого тексту.
- **Seam 4: повтор у емуляторі** — тест `MemoryGoogle` після `journey_data` (і `seeded` без неї — без Finanzamt;
  `PATCH completed` і `DELETE` над уже виконаною — нової немає): видалити Finanzamt → у переліку відкритих рівно одна
  Finanzamt з терміном на місяць пізніше й новим `id`; позначити виконаною — так само, виконана — у переліку з
  `showCompleted`; двічі поспіль — термін ще на місяць; звичайна задача («Купити ліки») після видалення не повертається.
  Виключає: повтор лише на одну з двох дій.

## Invariants (rules that hold for every input in the stated domain)
- **I1** — `data-state` екрана розмови завжди один із видів колонки «Вид» J-1 / J-2 (`KINDS`).
  - Domain: кожен стан `facts`, досяжний з `initialFacts()` будь-якою послідовністю подій таблиці `next` (будь-яка фаза
    голосу, `awaiting`, `failure`, будь-яка відповідь сервера, зокрема з невідомим `state`), і невідома подія.
  - Source: специфікація Q4 («the kind from the journey's column «Вид»»); Seam `KINDS`.
  - Broken by: `kindOf`, що повертає `reply.state` як є (невідоме значення сервера), чи `undefined` на невідомій
    події.
- **I2** — Після будь-якої послідовності видалень і позначень виконаною щомісячної Finanzamt у емуляторі відкрита рівно
  одна задача з цією назвою, і її термін на стільки місяців пізніший за засіяний, скільки було дій над відкритою.
  - Domain: будь-яка послідовність `DELETE` і `PATCH status=completed` (у будь-якому порядку, будь-якої довжини ≥ 0) над
    поточною відкритою Finanzamt, а також `DELETE` і `PATCH status=completed` над уже виконаною Finanzamt — вони нової не
    створюють і в лік «дій» не йдуть (рахуються лише дії над відкритою).
  - Source: специфікація J-2 Q2 («deleted or marked done, puts the next one of the same name a month later»); J-2 3b.
  - Broken by: повтор лише на `DELETE`; нова задача без позначки повтору (друга дія вже не повторює); дві відкриті після
    виконання (стара не закрита).

## Conversation delta (only where `.engine/architecture/conversation-model.json` exists)
немає — файлу моделі розмови в проєкті немає; slice не додає ні наміру, ні питання, ні тексту.

## Exit criterion
- `pytest` зелений після supersede трьох тестів walker-mode (Q7: `testing.py request walker-mode --tester supersede --by
  e2e-seam-2 --package .engine/testing/e2e-seam-2-supersede-walker-mode.md`; рядок контракту, що їх змінює, — Seam
  (walker) «`main._walker_google` засіває `walker.journey_data(walker.seeded(started))`»): Seams 2–4, I2; node-тести (`node --test src/mamamemory/web/*.test.js`) зелені — Seam 1 і I1 (вони й
  є доказом для `no-input`, `error`, `offline`: їхні кроки e2e J-1 спершу перевіряють видимий текст, що поза цим slice);
  ruff, mypy
  чисті; запечатані тести e2e-seam (`tests/test_e2e_seam.py`) — зелені (`#mamamemory-shell` і далі має
  `data-state`, статичне `ideal` у `index.html` лишається початковим).
- Модель і підказки не змінено — прогону eval не треба.
- Прогін Сонька (новий запит, як `~/sonko/done/2026-11-19-mamamemory-j4-e2e-run.request.md`): `journey_e2e.py
  operator-run f9-buttons --service mamamemory-walker …` на коміті цього slice — специфікації J-1, J-2 і J-4 (J-4 — бо
  `data-state` оболонки тепер змінюється, а J-4 чекає `ideal` і закрите вікно без видимого `question`) на тегу
  `e2e-<sha7>`; прогін — з понеділка по п'ятницю за Берліном (див. Premise про «післязавтра»); перед прогоном `GET /api/open` для walker-а (з cookie сесії з `E2E_STORAGE_STATE`) — без питань (див.
  Premise); прогін не через північ Берліна
  (`main.py:57-61` засіває заново); production не чіпати; трафік walker-а — назад на `clean`. Успіх: у `.engine/e2e/<sha>/results.json`
  немає провалів з повідомленням «the screen's data-state is …» і «Given (Q2)…», а «Думаю…» знайдено (тести з
  `THINKING` не падають на ньому); провал AC-8 «Given (Q2)…», у якому відповідь — не картка тижня з другим «Перукар»,
  клас «період моделі для «післязавтра»», а не тестові дані: його названо, не зараховано проти цього slice; J-4 — не
  гірше за 2026-11-20 (32 з 33, червоний лише AC-12 «her question «які в мене файли?»…»); до кожного червоного тесту з «data-state is ideal (S1)» звіт додає вивід
  `GET /api/open` walker-а після прогону (питання справи, що могло з'явитися під час прогону); класи «Given: «aSXSA» in her tasks» і «three tasks of one name» можуть зникнути разом із
  `data-state` (здогадка, причину не з'ясовано), а як ні — їх виписано; кожен червоний тест, що лишився, виписано в PROGRESS з класом (першим рядком
  повідомлення) — вони йдуть у `/bugfix` чи в slice f9, що їх закриває.
- Записи: `.engine/PROGRESS.md` — «## Slice екран несе стан, «Думаю…» і тестові дані J-2 — e2e-seam-2 (…)»; картка 788
  — частину J-1 / J-2 закрито, J-3 лишається.

## Deferred to later slices
- `emit` у натиску рядка картки (`/api/task/press`) — why later: S2 row-press будується паралельно; хто з двох slices
  будується другим, той з'єднує `request_start` / `request_end` натиску рядка з `emit` (рядок таблиці вже є) — revisit
  trigger: будова другого з S1 / S2.
- J-2 S13 голосом під питанням з кнопками (без мережі питання живе й не сіріє) — why later: зараз `renderMine` сірить
  кнопки питання до запиту, тож без мережі вид — `offline`, не `error` (під питанням без кнопок — уже `error`); живе питання без мережі — S7 question-expiry (J-2#AC-53) — revisit trigger: S7.
- `partial` (J-1 S12) — why later: відповіді «Задачі зараз не вдалося прочитати.» не збудовано — revisit trigger: slice,
  що будує S12.
- видимий текст `MIC_REFUSED` / `OFFLINE` / «Не почула» і клас «her «…» on the right» — why later: `/bugfix` поза
  шляхом S2–S7 (feature) — revisit trigger: перелік червоних тестів цього прогону.

## Open items requiring human decision (if any)
- немає.

## Units (по одному аудиту на кожен)
- UNIT 1 — сервер: `Reply.state` (`ReplyState`, `compare=False`) і `_reply_json`; Seam 3.
- UNIT 2 — сторінка: `web/screen_state.js`, `emit` в `app.js`, «Думаю…» у `message`, маршрут `/screen_state.js`;
  Seams 1–2, I1.
- UNIT 3 — walker: `journey_data`, повтор у `MemoryGoogle`, `main._walker_google`, supersede walker-mode; Seam 4, I2.

## Critic notes (non-blocking)
- Cold-reader 2 (2026-11-26): PASS. Нотатки для будівника й тестувальника: (1) перетворення статусу розпізнавання на
  подію — у `transcribe()`, де `fetch`; `recorder.onNoAudio` емітить лише `not_heard`; (2) `#status` на `request_end` —
  підпис голосу (`render()`), не порожній рядок (як у Seam (page)); (3) `operator-run` проганяє всі чотири специфікації
  (`npx playwright test e2e/`), J-3 не рахується; (4) після закриття S1 — рядок у PROGRESS для S2 про `emit` натиску
  рядка; (5) `KINDS` — серед експортів `screen_state.js`; (6) ширина slice — три UNIT, аудит кожного; (7) фраза без
  мережі й без живого питання — `offline` (J-1 S11), не `error` (J-2 S2 → S13) — вибір за J-1, бо J-2 S13 описує
  відповідь на питання; (8) звіт прогону рахує досягнуті й зелені `expectState`.
- Cold-reader 1 (2026-11-26): REVISE — «Given (Q2)» для AC-8 залежить від періоду моделі для «післязавтра» (такого немає,
  картка тижня до понеділка) → Premise, прогін пн–пт, клас «період моделі». Нотатки: I2 — `DELETE` над виконаною, лік
  лише дій над відкритою; `onNoAudio` і 2xx без JSON у Seam 2; J-4 не гірше за 32/33; причина `said()` — здогадка;
  «Не почула» — поза межами.
- Критик фаз 2–5, раунд 4 (2026-11-26): REVISE — під час «Видаляю…» редуктор давав `question` (натиск не знімає
  `questionLive`, `retire` на натиск немає) → факт `pressing` (`execute_start` ставить; `reply` / `offline` /
  `http_failed` знімають), `pressing` → `ideal`; збій натиску з живим питанням — `error`. Нотатки: повтор лише над
  відкритою; `emit` натиску рядка — хто другий з S1 / S2; кінець запиту — підпис голосу; не-JSON на 2xx — `http_failed`;
  `onNoAudio` — `no-input`; послідовності натиску без `retire`; cookie для `/api/open`. Запобіжник «4 раунди» —
  AUTONOMOUS 2026-11-26: чотири різні вади, далі свіжий cold-reader.
- Критик фаз 2–5, раунд 3 (2026-11-26): REVISE — три запечатані тести walker-mode будують календар через `main` і
  червоніли б від `journey_data` (проба: 3 failed) → supersede трьох (Q7 з правильним рахунком: сім для варіанту
  «у `seeded`», нуль, але прапорець конфігу — для варіанту середовища). Нотатки: три UNIT; питання без кнопок — `error`
  без мережі; «Думаю…» лише для фраз (`pressed` — `execute_start`); `upload` — поза межами; `PATCH` над виконаною —
  без нової; `/api/open` до кожного провалу S1.
- Критик фаз 2–5, раунд 2 (2026-11-26): REVISE — шість запечатаних тестів чотирьох slices червоніли б (`Reply.state` у
  рівності, тестові дані в `seeded`) → `compare=False` і окрема `journey_data` (Q7, Q8). Нотатки: `retire` лише коли
  щось посіріло, порядок подій як в `app.js`, S13 голосом — S7; `reply` після `retirePrevious`; прибрано мертве
  речення про `_last`, перше питання з `missing` — без `state`; обидва шляхи FAILED; «Думаю…» пишуть `message` /
  `pressed`; «так» — `execute_start` (J-2 S4 `ideal`); `index.html:59`, північ; J-4 у прогоні; `Literal`.
- Критик фаз 2–5, раунд 1 (2026-11-26): REVISE — збій сторінки мав тригер, якого не буває (порожнє `transcribed`; сервер
  дає 400), не знімався й не був видимий виходу → редуктор `next(facts, event)` з таблицею переходів, `kindOf`, тести
  послідовностями. Нотатки: J-2 S7 і S13 — `error` з живим питанням; `/api/open` перед прогоном; `offline` — лише відмова
  `fetch`; `_last` з `missing` — без `state`; «Думаю…» знімається на `request_end`; `questionLive` визначено; steelman
  Q2; J-1 S6 — поза межами; Seam 1 — node.
