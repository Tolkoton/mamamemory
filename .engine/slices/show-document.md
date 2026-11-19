# Slice show-document — F6 S6, driven by /feature-architect f6-tools — planning artifact

## Goal
«Покажи мені сам документ» показує мамі фото чи PDF справи прямо в розмові, з назвою справи й датою, і на весь
екран (J-3#AC-1, J-3#AC-2); кілька документів — список із натиском (J-3#AC-3); немає документів чи справи — людськими
словами (J-3#AC-4); чужий документ не видно і не вгадати (J-3#AC-5). Справа без назви — та, про яку асистент щойно
розповідав (`recall/last`), без окремої тривалості; не було — «Документ якої справи? Скажіть ім'я чи назву.» (власник
2026-11-15: «справу треба знайти в списку. Не треба якусь окрему пам'ять»). Вимірний сигнал: тести; smoke на Flash
(виклик `case_show_material` на фразах J-3); прохід власника на телефоні з прапорцем (J-3 кроки 1–5).

## Premise verified
- P-FILE-STREAM — Cloud Run віддає відповідь до 32 MiB; оригінали до `max_upload_bytes` = 20 МБ (`config.py`) — документація
  Cloud Run (ліміт відповіді 32 MiB для HTTP/1), `unverified` на нашій ревізії — smoke викладки (Сонько: `GET
  /api/files/<id>` власного фото → 200, `content-type` фото, розмір = розмір об'єкта).
- `google.cloud.storage.Blob.download_as_bytes(timeout=…)` повертає вміст об'єкта — документація бібліотеки,
  `unverified` — той самий smoke.
- Оригінали лежать у `gs://{bucket}/{account_id}/{material_id}` (`integrations.files.Files.put`), у матеріалі —
  `gs_uri` і `mime`; у нотатки `gs_uri` немає — код (`cases.add_note`, `cases.add_file`).
- `recall.recall` обирає справу моделлю `classify_case` з каталогу (`_chosen`, `_choose_prompt`) — код.
- Android Chrome не показує PDF вбудовано в `<iframe>`; відкриття адреси PDF у новій вкладці віддає його переглядачу —
  `untested — common knowledge`; перевіряє прохід власника (Q6).

## Out of scope (deliberately)
- `recall` / нотатки / переміщення як інструменти циклу — S7 (тут `recall` лише записує `recall/last`).
- Видалення, перейменування, завантаження документів; Drive (власник: показ у застосунку, не в Drive).
- Сторінки PDF усередині застосунку (pdf.js) — PDF відкривається переглядачем телефона (Q6).
- Голосове читання вмісту документа — 🔊 читає лише текст відповіді (назва й дата).
- Ввімкнення `use_tools` мамі — S8.

## Seam (contract)
- `replies.QuestionKind` += `"document_choose"`, `"document_case"`.
- `replies.Document` (frozen): `material_id: str, kind: str, mime: str, title: str, date: str` — `kind` — `photo` чи `file`;
  `title` — назва справи; `date` — `created` матеріалу в зоні календаря, «13 листопада» (`planning.schedule.MONTHS`).
  `Reply.documents: list[Document] | None = None`; у JSON (`_reply_json`) — лише коли не `None`.
- Новий модуль `mamamemory.cases.documents`:
  - `RECALL_LAST = "recall/last"` (`{case_id}`), `CURRENT = "documents/current"` (`{id, case_id, material_ids,
    repeats}`) — чинне питання документів, обох видів (`document_case`: `case_id` — `None`, `material_ids` — `[]`).
  - `MAX_REPEATS = 2` (f6-tools Conversation delta: «Повторне питання — не більше двох разів»).
  - `OPEN_FAILED` = «Не вдалося відкрити документ, спробуйте ще раз.» (J-3 S7); `STOPPED` = «Добре.»;
    `LOGIN_AGAIN` = «Щоб показати документ, увійдіть знову.» (J-3 S9).
  - `remember(session, store, case_id) -> None` — пише `recall/last`; кличе `recall.recall`, щойно справу обрано (і
    коли відповідь — «поки нічого не записано»); і `show`, коли справу знайдено за назвою. Перезаписує, не має строку.
  - `show(session, case_name: str | None, *, store, ai, calendar) -> Reply`:
    - `case_name` є → справа моделлю `classify_case` (той самий вибір, що `recall`); не знайдено → `recall.NOT_FOUND`.
    - `case_name` немає → справа з `recall/last`; немає запису чи справи з тим `case_id` → `Reply(CASE_QUESTION,
      Question("document_case", <новий id>, None))`, `CURRENT` = `{id, None, [], 0}`, `CASE_QUESTION` = «Документ якої справи? Скажіть ім'я чи назву.»
    - документи справи — її матеріали з `gs_uri` (фото й файли), від найстаршого (`created`, `material_id`);
      0 → `Reply(f"У справі «{name}» немає документів, лише записи.")`;
      1 → `Reply(f"{name} · {date}", documents=[doc])`;
      ≥ 2 → `Reply(f"Документи справи «{name}». Який показати?", Question("document_choose", <новий id>, None),
      choices=<мітки>, documents=<усі, у тому ж порядку>)`, `CURRENT` = `{id, case_id, material_ids}`. Мітка —
      `f"{вид} · {date}"` (`repeats` 0) (`вид` — «фото» / «файл», `recall.KINDS`), однакові — « (1)», « (2)»… за порядком.
    - Новий id питання — `uuid4().hex` (32 hex).
  - `answer(session, reply_to: Question, text, *, store, ai, calendar) -> Reply | None` — слова під питанням:
    - під обома: `reply_to.id` ≠ `CURRENT.id` → `None`; «повтори» (`actions.REPEAT`) втретє (`repeats` = `MAX_REPEATS`) →
      `Reply(STOPPED)`, `CURRENT` видаляється; раніше — `repeats` + 1 і те саме питання, як нижче.
    - `document_case`: «повтори» (`actions.REPEAT` цілою фразою) → `CASE_QUESTION` з тим самим `Question("document_case",
      reply_to.id, None)`, без моделі (J-3 S8 «перепитує → S8»); інакше `text` — назва справи → `show(session, text, …)`, коли справу знайдено; не знайдено → `None` (J-3 S8 «інше → S2»: недочута назва
      йде в цикл, а не в «Не знайшла» — бо під питанням мама може й передумати; Rejected: `NOT_FOUND` — найсильніше за:
      ближче до S6; але «що в мене завтра?» під питанням дало б «Не знайшла такої справи»).
    - `document_choose`: «повтори» (`actions.REPEAT`) → той самий список ще раз
      (те саме питання); інакше модель `choose_option` за нумерованим списком (мітка й перші слова тексту матеріалу) →
      `number` ціле в межах → `Reply` одного документа, `CURRENT` видаляється; інакше → `None`.
    - під обома: фраза зі словника `actions.NO` («ні», «стоп»…) цілою фразою → `Reply(STOPPED)`, `CURRENT` видаляється
      (J-3 S5, S8 «стоп → S1»), без моделі.
    - `None` — не відповідь: питання знято, фраза йде далі (крок 3 порядку f6-tools).
  - `press(session, question_id, material_id, *, store, calendar) -> Reply` — натиск у списку: `question_id` = `CURRENT.id`
    і `material_id` у `CURRENT.material_ids` і матеріал досі з `gs_uri` під акаунтом і досі в `CURRENT.case_id` → `Reply` одного документа,
    `CURRENT` видаляється; інакше → `Reply(actions.NOT_ACTUAL)`.
  - `stored_file(session, store, material_id) -> cases.Material | None` — матеріал акаунта з `gs_uri`, інакше `None`.
- `integrations.files.Files.get(account_id, material_id) -> bytes` — вміст об'єкта `{account_id}/{material_id}`.
- `tools.case_show_material`: `parameters_json_schema` = `{case_name: string}` (не обов'язкове, без інших ключів);
  `run` → `documents.show(session, args.get("case_name") or None, …)` → `ToolResult(reply, reply.text)`; опис —
  англійською з прикладами: «покажи мені сам документ», «покажи аналізи пані Шмідт», «відкрий документ»; `case_name`
  — лише коли мама назвала справу. `TOOLS` += `case_show_material`.
- `assistant`: `TOOLS_RULE` = «викликай інструмент, лише коли фраза про календар, список задач чи документ справи; інакше
  нічого не відповідай»; `handle_message` — вхідний `reply_to.kind` у `document_choose` / `document_case` → `answer_pending`
  → `documents.answer`; `None` → `reply_to = None` і далі, як для `action`.
- `http`:
  - `GET` і `HEAD /api/files/{material_id}` (HEAD — той самий код і заголовки з матеріалу, без тіла і без `Files.get`): без сесії — 401, як інші `/api`; `material_id` не за `[0-9A-Za-z_-]{1,64}`, чужий,
    неіснуючий, без `gs_uri` чи `Files` не налаштовано — 404 з тим самим тілом `{"detail":"Not Found"}`; є — 200, вміст
    `Files.get`, `content-type` = `mime` матеріалу, `Content-Disposition: inline`, `Cache-Control: private, no-store`, `X-Content-Type-Options: nosniff`; `text/*` — з `; charset=utf-8`;
    виняток сховища — 502 і рядок журналу без подробиць. `mime` — той, з яким оригінал завантажено (`cases.add_file`):
    вид показу залежить від нього (Hyrum: адреса й заголовки — контракт для `<img>` і переглядача PDF).
  - `POST /api/document/answer` `{question_id, material_id}` → `documents.press`; кривий запит → `actions.NOT_ACTUAL`;
    збій Google (зона календаря для дати) — чинний `_answer`: «Не вдалося…»; протухлий вхід — 401, як інші `/api`.
    Під циклом той самий збій — `run_tools` → `None` (tools-loop I2).
  - `GET /documents.js` — як інші модулі (лише з сесією).
- Сторінка (`web/documents.js`, `app.js`, `index.html`):
  - `fileUrl(doc)` → `/api/files/${material_id}`; `isImage(doc)` — `mime` один із `image/png`, `image/jpeg`,
    `image/webp` (браузер малює їх); HEIC/HEIF і решта — як файл (нова вкладка).
  - `buildDocument(make, doc, open)` → блок `.doc`: фото — `<img src=fileUrl>`; інше — рядок «📄 Документ»; кнопка
    «Відкрити на весь екран» → `open(doc)`.
  - `OPEN_FAILED` — той самий текст, що на сервері.
  - Фото не завантажилось (`error` у `<img>` — і в розмові, і в шарі) → `page.fetch(fileUrl, {method: "HEAD"})`: 401 →
    замість фото рядок `LOGIN_AGAIN` і кнопка «Увійти» (`page.location.assign("/")` — оболонка веде на вхід); інакше —
    рядок `OPEN_FAILED`.
  - `openDocument(doc, page)`: фото — шар `#viewer` на весь екран (фото з `touch-action: pinch-zoom`, кнопка «Закрити» →
    шар прибрано); інше — спершу `page.fetch(fileUrl(doc), {method: "HEAD"})`: `ok` → `page.open(fileUrl(doc), "_blank")`;
    401 → вкладка не відкривається, `LOGIN_AGAIN` і «Увійти»; інший не `ok` чи виняток → вкладка не відкривається, під
    документом рядок `OPEN_FAILED` (J-3 S7, S9, 3a).
  - Відповідь з `documents` і без питання — текст і `buildDocument` для кожного; з питанням `document_choose` — текст і
    кнопки `choices`; натиск → `POST /api/document/answer` `{question_id, material_id}` (документ того ж індексу), кнопки
    сіріють, як інші (`retire`).
- Does NOT do: інструментів `recall`/нотаток; змін документів; pdf.js; Drive; вмикання мамі.

## Decisions (with WHY)
- Q1: `recall/last` — лише `case_id`, без `material_ids` і без строку; документи шукаються в списку справи в момент показу.
  Чому: власник 2026-11-15 «справу треба знайти в списку. Не треба якусь окрему пам'ять»; f6-tools писав `{case_id,
  material_ids, at}` і «тривалість — від власника» — слова власника пізніші й точніші. Rejected: `material_ids` з
  відповіді `recall` — найсильніше за: показ «того самого», з чого розповіла; але `recall` бере всі матеріали справи, тож
  список той самий, а збережений список старіє після нового фото.
- Q2: Кілька документів — усі в списку, без межі (J-3 «Відкрите»: скільки в списку). Чому: власник про події 2026-11-15
  «Всі, що в майбутньому показати» — та сама логіка; у маминих справах документів одиниці. Rejected: перші 5 і «ще» —
  найсильніше за: довгий список на маленькому екрані; але п'ятий-шостий документ ховався б, а «ще» — новий крок.
  Записано AUTONOMOUS (двосторонні двері: число в одному місці).
- Q3: Справу за назвою обирає `classify_case` (3.8 Flash), як `recall`. Чому: «пані Шмідт» / «Шмідт» / «Шмідтової» —
  та сама справа, і `recall` уже вміє. Rejected: точний збіг рядка — найсильніше за: без моделі; але відмінки ламають.
- Q4: Слова під списком — `choose_option` (Flash-Lite) за номером; немає числа → `None` (питання знято, фраза далі).
  Чому: J-3 S5 «назвала → S3; інше → S2». Rejected: власний розбір «другий» — найсильніше за: без моделі; але «аналізи від
  13-го» потребує тексту матеріалу.
- Q5: Чужий і неіснуючий документ — однакові 404 і однаковий текст (J-3#AC-5). Чому: інакше можна перебором дізнатися, що
  id існує. Rejected: 403 для чужого — найсильніше за: чесніший код; але він розкриває існування.
- Q6: PDF на весь екран — адреса файла в новій вкладці (переглядач телефона), фото — власний шар. Чому: Android Chrome не
  малює PDF у `<iframe>`; pdf.js — ~1 МБ коду для одного виду. Rejected: pdf.js — найсильніше за: J-3 S4 «гортати
  сторінки» в застосунку; але переглядач телефона теж гортає, а «Закрити» — кнопка «назад». Перевіряє прохід власника.
- Q7: Відповіді на питання документів — до циклу (`answer_pending`), як `action`. Чому: f6-tools «Порядок маршрутизації»
  крок 1. Rejected: віддати слова циклу з контекстом — найсильніше за: одна точка; але цикл не знає списку.

- Q8: Мітка кнопки списку — «вид · дата» («фото · 13 листопада»), назва справи — у тексті над списком. Чому: у
  `Material` немає назви (f6-tools), а назва справи однакова для всіх кнопок; J-3#AC-3 «(назва, дата)» — назва справи
  видна над списком. Rejected: «пані Шмідт · фото · 13 листопада» на кожній — найсильніше за: дослівність AC; але
  довгі однакові кнопки, мама шукає різницю. Перевіряє прохід власника.

## Hardest seams (test-confidence points — distinct from the contract Seam above)
- **Seam 1: «щойно говорили»** — справжній `recall.recall` (фейк моделі обирає справу) пише `recall/last`; далі
  `case_show_material` без `case_name` показує її фото; друга справа в `recall` — показ уже другої; після `recall` з `NOT_FOUND` —
  досі попередня справа (власник: «до розмови про іншу справу»); без `recall` — `document_case`; під ним «повтори» → те саме питання з тим самим id, без моделі; «стоп» → «Добре.»; «повтори» втретє → «Добре.» і питання знято
  (так само під `document_choose`). Не підставляти `recall/last` руками в тест «після recall».
- **Seam 2: список** — три документи → три мітки й три `documents` у тому ж порядку; натиск другого → саме його
  `material_id`; повторний натиск / старий `question_id` / `material_id` не зі списку, матеріал перенесено в іншу справу → «Питання вже не діє.»; слова
  «другий» → фейк `choose_option` число 2 → другий; `null` → `None` і фраза далі (через `handle_message`).
- **Seam 3: файл** — `GET /api/files/{id}`: власний → 200, байти й `content-type` з матеріалу; чужий (матеріал під іншим
  акаунтом у тому ж сховищі), неіснуючий, нотатка, кривий id → 404 з однаковим тілом; без сесії → 401; виняток `Files.get`
  → 502. Фейк `Files` записує, з яким `account_id` його покликали.
- **Seam 4: сторінка** — `buildDocument` (фото → `img` з адресою; PDF → рядок «📄 Документ»; кнопка кличе `open` з тим
  документом; `error` фото + `HEAD` 401 → `LOGIN_AGAIN` і «Увійти»; `error` + інший → рядок рівно `OPEN_FAILED`, без фото); `openDocument` (фото → шар з «Закрити», що прибирає
  шар; PDF з `HEAD` `ok` → `page.open(url, "_blank")`; `HEAD` не `ok` чи виняток → `page.open` не кличеться, рядок
  `OPEN_FAILED`; `HEAD` 401 → `LOGIN_AGAIN`). `HEAD /api/files/{id}` не кличе `Files.get`. Фейк `page` записує виклики `fetch` і `open`.

## Invariants (rules that hold for every input in the stated domain)
- **I1** — Відповідь показу документів містить лише матеріали акаунта сесії, з `gs_uri`, і лише тієї справи, яку названо
  в тексті відповіді.
  - Domain: будь-який стан сховища з матеріалами кількох акаунтів і кількох справ, будь-яка `case_name` чи її
    відсутність, будь-який `recall/last`, будь-який натиск чи слово під списком.
  - Source: Seam (`documents.show`, `press`, `answer`); J-3#AC-5.
  - Broken by: пошук матеріалу за `material_id` без акаунта; список справи, що бере й нотатки чи матеріали іншої справи.
- **I2** — `GET /api/files/{material_id}` віддає байти лише з сесією і лише для матеріалу її акаунта з `gs_uri`; для
  будь-якого іншого `material_id` відповідь та сама (404, `{"detail":"Not Found"}`), і `Files.get` не кличеться з чужим
  акаунтом.
  - Domain: будь-який рядок `material_id` (свій, чужий, неіснуючий, нотатка, кривий), будь-яка сесія чи її відсутність.
  - Source: Seam (`http`); J-3#AC-5; Q5.
  - Broken by: `Files.get(<акаунт з матеріалу іншого користувача>)`; 403 для чужого; різні тіла 404.

## Exit criterion
- `pytest` зелений: Seam 1–4, `test_I1_…`, `test_I2_…`; усі запечатані — зелені (зокрема переписані supersede тести
  tools-loop про `TOOLS_RULE`); `node --test src/mamamemory/web/` зелений.
- Smoke `scripts/smoke_show_document.py` (Сонько, Vertex `eu`, Flash, фейкові сховище й календар): «покажи мені сам
  документ» → `case_show_material` без `case_name`; «покажи аналізи пані Шмідт» → `case_show_material` з `case_name`, що
  містить «Шмідт»; «відкрий документ пані Шмідт» → те саме; «що в мене завтра?» → `calendar_list(tomorrow)`; «що ми знаємо
  про пані Шмідт?» → без інструмента (`None`). PASS — 5 з 5 і жоден виклик не впав винятком.
- Викладка Соньком; smoke доступу (`smoke_access_shell`) зелений; Сонько: `GET /api/files/<id>` фото власника з
  cookie сесії → 200 і `content-type` фото, без cookie → 401 (P-FILE-STREAM).
- Прохід власника — картка (J-3 кроки 1–5 на телефоні: фото і PDF).

## Deferred to later slices
- `recall` як інструмент циклу (тоді `recall/last` пише той самий `recall.recall`) — S7.
- Межа списку документів — trigger: справа з понад 10 документами в маминих даних.
- pdf.js у застосунку — trigger: прохід власника каже, що PDF у переглядачі незручний.

## Open items requiring human decision (if any)
- (немає — власник 2026-11-15; Q2 записано AUTONOMOUS)

## Critic notes (non-blocking)
- Раунд 1 (cold-reader): BLOCKING — J-3 S7/3a без виробника; виправлено (`OPEN_FAILED`, `error` фото, `HEAD` перед PDF).
  Раунд 2 (cold-reader): BLOCKING — J-3 S8 «перепитує» без виробника; виправлено (`REPEAT` під `document_case`). Нотатки
  виправлено: HEAD без `Files.get`; S9 — `LOGIN_AGAIN` за 401; Q8 мітки; `press` перевіряє справу.
  Раунд 3 (cold-reader): BLOCKING — межа «не більше двох разів» з f6-tools; додано `MAX_REPEATS`, `CURRENT` для обох
  видів. Нотатки виправлено: HEIC/HEIF — як файл; `charset=utf-8`; `nosniff`; збій зони; недочута назва → цикл (записано);
  `recall/last` після `NOT_FOUND` — у Seam 1.
  Нотатки раунду 1: «стоп» під списком (додано — `actions.NO` → `STOPPED`); S9 (у «Does NOT do»); Hyrum `mime` (записано в Seam).
