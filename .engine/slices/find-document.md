# Slice find-document — J-3 v2: MEMORY.md, a document by what it is, «Справи й файли» — planning artifact

## Goal
Асистент знає, що де лежить і на чому зараз фокус, і знаходить документ за тим, що це за документ (J-3 v2, власник
2026-11-17: «Добре, я затверджую і запускаю розробку»). Прохід власника 2026-11-17: «покажи мені моє резюме» → «Не
зрозуміла» (резюме — PDF у справі «Робота», текст англійською «Myron Leskiv, PhD Senior AI Engineer…»); «які в нас є
папки і файли?» → розклад. Спосіб — від власника: «при загрузці документа можна його зробити коротке summary, потім по
тих самарях шукати»; «той файл і є memory MD… поточний фокус… що де лежить». Покриває J-3#AC-6..AC-13 і нові тексти
J-3 v2 (S5, S6, S7, S11). Вимірний сигнал: тести; smoke на Flash (підсумок резюме, вибір документа, фрази →
інструмент); прохід власника.

## Premise verified
- Файли власника: справа «Робота» — PDF з текстом резюме; фото без справи (`unplaced`) — Firestore
  (`~/sonko/done/2026-11-17-mamamemory-materials-inventory.md`); журнал — жодного `ToolFailed`: модель не викликала
  `case_show_material`.
- Кожен фото й файл має `text` (розпізнаний вміст чи опис; `cases._file_text`); справа має `description`
  (`describe_case`) — код.
- Журнал роботи — `worklog.recent` (найновіші спершу); справа, про яку щойно говорили, — `recall/last` — код.
- `documents.show` / `press` / `CURRENT` / `Reply.documents` / `Question("document_choose")`, `Card` /
  `CardSection` / `CardItem`, `web/card.js` `buildCard` — код.
- Модель розуміє «резюме» ↔ підсумок резюме — `unverified` — smoke.

## Out of scope (deliberately)
- Пошук у нотатках (recall); зміни файлів; журнал завантаження (J-3 «Відкрите»: прогалина INDEX).
- Два кроки пошуку (справа → файл) — trigger нижче.
- Редагування MEMORY.md людиною чи моделлю — його збирає система.

## Seam (contract)
- Моделі: `DEFAULT_MODELS["find_document"] = ModelChoice("gemini-3.8-flash", "low")`,
  `DEFAULT_MODELS["summarize_document"] = ModelChoice("gemini-3.5-flash-lite")`.
- **Підсумок файла.**
  - `cases.Material.summary: str | None = None` (останнє поле); у Firestore `summary`; старий запис без поля — `None`.
  - `cases.summarize(material, *, ai) -> str | None` — `ai.generate_json("summarize_document", prompt,
    SUMMARY_SCHEMA)`; prompt — вид, `mime`, перші 400 слів `text` і правило: один рядок українською до 15 слів — що
    це за документ, про кого чи що, дата документа, якщо є (J-3 v2 «що це за документ»); `SUMMARY_SCHEMA` =
    `{summary: string}`; порожньо чи виняток моделі (крім `DeadlinePassed`) → `None`.
  - `cases.add_file`: після розкладання (відповідь мамі — та сама), коли `summary` `None` і дедлайн ще не минув, —
    `summarize` і збереження; не встигло чи впало — `None` (доповнить `ensure_summaries`). Розкладання не чекає підсумку.
  - `documents.ensure_summaries(session, materials, *, store, ai, deadline)` — файлам без `summary` робить і зберігає
    підсумок, поки `deadline` не минув (решта лишаються `None`); невдалий — `None`, наступний пошук спробує знову.
- **MEMORY.md** (власник: «той файл і є memory MD»):
  - Новий модуль `mamamemory.memory`; `MEMORY_PATH = "memory/current"` (`{markdown, updated}`).
  - `render(session, *, store, now, zone) -> str` — markdown без виклику моделі:
    `# MEMORY.md` / `## Фокус` (рядок «Зараз: {найновіший запис журналу} ({дата час у зоні})», коли записи є;
    «Щойно говорили: справа «X»», коли `recall/last` вказує на справу) / `## Що де лежить` (на кожну справу в порядку
    каталогу «- {назва} — {опис справи}» і під нею файли «  · {summary чи вид} — {вид}, {дата}»; розділ «- Без
    справи», коли такі файли є; нічого — «- Поки нічого не збережено.»).
  - `refresh(session, *, store, now, zone) -> str` — `render` і запис у `MEMORY_PATH`, коли текст змінився.
  - `assistant.handle_message` під прапорцем `settings/use_tools`: перед циклом `memory.refresh`; системна підказка циклу —
    `_tools_system(calendar, now)` + «\n\nПам'ять асистента:\n{MEMORY.md}»; помилка читання пам'яті — цикл без неї.
- **Пошук за змістом** (`documents`):
  - `NO_CASE = "Без справи"`; `stored_documents(session, store)` — матеріали акаунта з `gs_uri`, крім `state` `new`,
    від найстаршого.
  - `find(session, what, *, store, ai, calendar, deadline) -> Reply` (J-3 2d, 2f, 2g): файлів немає →
    `Reply(NO_FILES)`; `ensure_summaries`; кандидати — коли `recall/last` вказує на справу, спершу файли цієї справи
    (2g); prompt — нумерований покажчик (справа з описом; «N. {summary чи перші 30 слів тексту} — {вид}, {дата}») і
    `what`; перед викликом — перевірка дедлайну (минув — `DeadlinePassed`, як інші виклики; цикл → `None`);
    `ai.generate_json("find_document", prompt, FIND_SCHEMA)`, `{numbers: array of integer}`; числа поза
    межами, не цілі — відкидаються, повтори знімаються. У справі з фокусу нічого → те саме серед усіх файлів. 0 →
    `Reply(not_found(what))`; 1 → показ `Reply(f"{title} · {date}", documents=[doc])` (`title` — справа чи
    `NO_CASE`), документ у справі — `remember(case_id)`; ≥ 2 → `Reply(FOUND_SEVERAL, Question("document_choose", id),
    choices, documents)`, `CURRENT` = `{id, case_id: None, material_ids, repeats: 0}`.
  - Мітки кнопок (J-3 v2 S5): список однієї справи — «{summary чи вид} · {дата}»; список з `find` — «{справа чи «без
    справи»} · {summary чи вид} · {дата}»; однакові — « (1)», « (2)».
  - Список з `CURRENT.case_id` `None`: натиск, слова («другий») і «повтори» беруть документи `material_ids` акаунта з
    `gs_uri` без перевірки справи; «повтори» — той самий текст і документи до `MAX_REPEATS`, далі «Добре.»; вибір
    документа у справі — `remember(case_id)`. Список з `case_id` — як було, з новими мітками.
  - Тексти: `NO_FILES` = «Поки немає жодного файла. Додайте фото чи PDF кнопкою ＋.»; `not_found(what)` = «Не знайшла
    документа «{what}». Скажіть інакше чи спитайте «які в мене файли?».»; `FOUND_SEVERAL` = «Знайшла кілька. Який
    показати?»; `OPEN_FAILED` (сервер і `web/documents.js`) = «Не вдалося відкрити документ. Спробуйте ще раз чи
    спитайте «які в мене файли?».» (J-3 v2 S7, AC-13).
- **«Справи й файли»** (J-3 v2 S11, AC-7, AC-11): `catalogue(session, *, store, ai, calendar, deadline) -> Reply`: ні
  справ, ні файлів → `Reply(NO_FILES)`; `ensure_summaries`; `Reply(text, Question("document_choose", id), choices,
  documents, card=Card("Справи й файли", sections))`: розділ на справу (у порядку каталогу) з `CardItem` на файл
  (`text` — «{summary чи вид} · {дата}», `material_id` — його id), без файлів — один `CardItem` «лише записи» без
  `material_id`; розділ `NO_CASE`, коли такі файли є; `CURRENT` = `{id, case_id: None, material_ids (усі файли
  картки), repeats: 0}`; `text` — те саме простим текстом (для 🔊).
- `replies.CardItem.material_id: str | None = None`; у JSON — лише коли не `None`.
- Сторінка: `buildCard` — рядок з `material_id` — кнопка (`button.card-row`), натиск → та сама дія, що кнопка списку
  (`POST /api/document/answer` з `question_id` відповіді й `material_id` рядка); рядки без `material_id` — як були.
  Відповідь з `card` і питанням `document_choose` — без окремих кнопок `choices` під карткою; кнопки рядків — ті самі
  цілі `show()`: одна сторожа `bindButtons` на повідомлення, `previousButtons` (сіріють на наступну відповідь),
  `pressed` з міткою рядка.
- `tools`: `document_find` (`{what: string}`, обов'язковий) → `documents.find`; `documents_list` (без параметрів) →
  `documents.catalogue`; описи з прикладами («покажи моє резюме», «відкрий аналізи від 13-го», «де мій договір?» /
  «які в мене справи?», «які є папки і файли?»); `case_show_material` — межа: документ за змістом — `document_find`;
  `TOOLS` += `document_find`, `documents_list` у кінці.
- Does NOT do: пошуку в нотатках, змін файлів, двох кроків пошуку.

## Decisions (with WHY)
- Q0: Підсумок при завантаженні + MEMORY.md як покажчик (власник 2026-11-17). Rejected: перші слова тексту —
  найсильніше за: без нового виклику; але перші слова резюме — ім'я й посада англійською, не «резюме».
- Q1: Вибір документа — модель за покажчиком. Rejected: збіг слів `matching` — найсильніше за: без моделі; але не
  знаходить жодного з двох прикладів власника.
- Q2: MEMORY.md збирається з бази при кожній фразі під прапорцем і зберігається, коли змінився. Чому: завжди відповідає
  збереженому; без моделі — без затримки. Rejected: оновлення на кожну подію (завантаження, переклад, журнал) —
  найсильніше за: менше читань; але п'ять місць запису і ризик застарілої пам'яті.
- Q3: Рядки картки — кнопки через те саме питання `document_choose`. Чому: J-3 v2 AC-11; без нового шляху сервера.
  Rejected: окремий маршрут «відкрити файл» — найсильніше за: картка без питання; але другий шлях показу.
- Q0a: Підсумок — окремий виклик після розкладання. Чому: мама не чекає довше на «Поклала в «…»»; `ensure_summaries`
  доповнює. Rejected: поле `summary` у `READ_SCHEMA` (без виклику, модель бачить сам файл) — найсильніше за: дешевше;
  але змінює запечатаний розбір файла (F3) і текстові файли однаково йдуть окремо.
- Q4: `find_document` — Flash `low`; `summarize_document` — Flash-Lite. Чому: вибір за змістом — Flash (як
  `choose_material`), підсумок — простий виклад. Rejected: Flash для підсумку — найсильніше за: якість; але повільніше
  завантаження.

## Hardest seams (test-confidence points — distinct from the contract Seam above)
- **Seam 0: підсумок** — `add_file` зберігає `summary`; модель упала чи порожньо — файл збережено й розкладено,
  `summary` `None`; `ensure_summaries` доповнює лише файли без підсумку й зупиняється на дедлайні; старий запис без
  поля — `None`.
- **Seam 1: MEMORY.md** — фокус з найновішого запису журналу й `recall/last`; справи з описами й файлами, «Без
  справи», «Поки нічого не збережено.»; запис у `memory/current` лише при зміні; система циклу містить MEMORY.md;
  помилка читання — цикл без пам'яті.
- **Seam 2: вибір моделлю** — фейк бачить покажчик; `[1]` → резюме «Робота · 15 листопада»; `[2]` → фото «Без справи
  · 7 листопада»; `[1, 2]` → список (мітки зі справою); `[]`, `[0]`, `[3]`, `["1"]` → не знайдено; `[1, 1]` → один;
  фокус «пані Шмідт» і аналізи в неї й у пана Вольфа → лише її (кандидати prompt — лише її файли); у фокусі нічого →
  другий виклик серед усіх.
- **Seam 3: список поза справою** — натиск, «повтори» (третій — «Добре.»), «другий»; вибір у справі → `recall/last`.
- **Seam 4: картка** — розділи, «лише записи», «Без справи», `material_id` рядків, натиск рядка → документ;
  `buildCard` робить кнопку лише з рядка з `material_id`.

## Invariants (rules that hold for every input in the stated domain)
- **I1** — `find`, `catalogue`, натиск, слова й «повтори» під їхніми списками і MEMORY.md показують лише матеріали
  акаунта сесії з `gs_uri` (MEMORY.md — лише справи й файли цього акаунта).
  - Domain: будь-який стан сховища з матеріалами кількох акаунтів (у справах, без справи, нотатки, `new`), будь-яка
    відповідь моделі, будь-який натиск, слово чи «повтори».
  - Source: Seam; J-3#AC-5, J-3#AC-9.
  - Broken by: перелік без фільтра акаунта чи `gs_uri`; номер моделі як індекс без перевірки меж.

## Exit criterion
- `pytest` і `node --test` зелені: Seam 0–4, `test_I1_…`; запечатані — зелені (supersede: show-document — `OPEN_FAILED`,
  мітки списку справи, `press` з `case_id` `None`; tools-loop / confirm-core / tools-all — `TOOLS`; `case_show_material`
  опис; тести карток, що порівнюють JSON `CardItem`).
- Smoke `scripts/smoke_find_document.py` (Сонько, справжні моделі, ланцюжком): (а) справжній `summarize_document` на
  справжньому тексті резюме (перші 400 слів `text` матеріалу `e5eaf9b1…`, читає Сонько з Firestore) і на тексті
  аналізів TSH — рядки друкуються (чи є «резюме» — спостереження); (б) `find_document` на покажчику, складеному з
  **цих** підсумків, справи «Робота» з описом і фото без справи: «моє резюме» → резюме; «аналізи» → аналізи; «рецепт
  від лікаря» → нічого; (в) фрази → інструмент зі справжньою системою циклу `_tools_system` + MEMORY.md, який
  `memory.render` дає для того самого покажчика: «покажи мені моє резюме» → `document_find`; «які в нас є папки і
  файли?» → `documents_list`; «які в мене справи?» → `documents_list`; «покажи документ пані Шмідт» →
  `case_show_material`; час кожного виклику. PASS — (б) і (в) повністю; (а) — спостереження.
- Викладка Соньком; прохід власника — J-3 v2 кроки 6–9 на телефоні.

## Deferred to later slices
- Два кроки пошуку («структура папок» власника) — trigger: понад 50 файлів на акаунті.
- Пошук у нотатках — trigger: власник.

## Open items requiring human decision (if any)
- (немає — J-3 v2 затверджено 2026-11-17)

## Critic notes (non-blocking)
- Раунд 1 (до J-3 v2): слова й «повтори» під списком з `find` — у Seam 3.
- Раунд 3: BLOCKING — smoke не ланцюжком; тепер (б) і (в) на справжніх підсумках. Нотатки: підсумок після
  розкладання (Q0a); дедлайн перед `find_document`; кнопки картки в сторожі `show()`; прапорець названо; «до 15 слів»
  — не межа для тестів, лише інструкція моделі.
- Раунд 2: J-3 v2 спершу — зроблено (затверджено власником 2026-11-17); дедлайн у `find` / `ensure_summaries`;
  `DeadlinePassed`; `new` поза покажчиком.
