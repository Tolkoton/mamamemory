# Slice walker-mode — the walker signs in without Google: a test mode on a separate walker service only — planning artifact

## Goal
User-walker (автоматичний «користувач», задача 760) проходить застосунок без входу Google. Власник 2026-11-18: «Хід
йому треба. Я думаю, що йому хід не конче. Найди спосіб, щоб він працював без входу.» — замість файла входу
(storage state) Google-акаунта власника (картка 761 (в)). На ревізіях з `WALKER_TOKEN` (лише калібрувальні, без
трафіку, в окремому сервісі) є тестовий вхід для окремого тестового акаунта, а Календар і Задачі цього акаунта — емулятор у пам'яті;
моделі Gemini — справжні. На робочій ревізії (без `WALKER_TOKEN`) нічого з цього немає. Вимірний сигнал: тести; на
калібрувальній ревізії — вхід за токеном і J-1 («що в мене на сьогодні?») з картою емулятора; на робочій — `/walker/login`
→ 404.

## Premise verified
- Сесія застосунку — власний cookie `mm_session` (`access.session_cookie_value(sub, email, now, key)`), не Google;
  Google потрібен лише для `access.google_credentials` і `GoogleWork` — код (`http/app.py` `current_session`,
  `main._calendar`).
- `GoogleWork` говорить з Google лише через `session.request(method, url, params=…, json=…, timeout=…)`; адреси —
  `EVENTS_URL`, `TIMEZONE_URL`, `TASKS_URL` — код; тести вже підставляють такий об'єкт (`FakeGoogle`/транспорти).
- Калібрувальні patch-і (`.engine/calibration/*.patch`) накладаються на поточне дерево (`git apply --check` —
  2026-11-18), тож калібрувальні ревізії можна збирати з поточного коду.
- Моделі Gemini — сервісний акаунт Cloud Run, без входу людини — код (`main._genai_client`).

## Out of scope (deliberately)
- Справжній Google для walker-а; файл входу Google (власник: «не конче»).
- Скидання стану між прогонами (емулятор живе в пам'яті екземпляра; Firestore-дані тестового акаунта — під
  `accounts/walker`) — trigger нижче.
- Зміни `walker.py` / рушія (поза проєктом): він уже приймає `--storage-state`; файл з cookie `mm_session` знімає
  оператор.

## Seam (contract)
- `config.Config.walker_token: str = ""`; `load_config` читає `WALKER_TOKEN` (необов'язкова; порожня чи відсутня — тестового
  режиму немає).
- Новий модуль `mamamemory.walker`:
  - `WALKER_ACCOUNT = "walker"`, `WALKER_EMAIL = "walker@mamamemory.invalid"`.
  - `MemoryGoogle(now, zone="Europe/Berlin")` — емулятор REST Google Calendar і Tasks у пам'яті з методом
    `request(method, url, *, params=None, json=None, timeout=None)` → об'єкт з `status_code`, `json()`,
    `raise_for_status()`; підтримує саме ті запити, які робить `GoogleWork`: `GET TIMEZONE_URL`; `GET EVENTS_URL`
    (`timeMin`, `timeMax`, `singleEvents`, `orderBy`, `pageToken` — одна сторінка); `POST EVENTS_URL` (тіло з `id`,
    `summary`, `start`, `end`); `GET|PATCH|DELETE EVENTS_URL/{id}` (404 / 410 як Google); `GET TASKS_URL`
    (`showCompleted=false` тощо), `POST TASKS_URL`, `PATCH|DELETE TASKS_URL/{id}`; інше — 404.
  - Відповідь `GET EVENTS_URL` несе `timeZone` (зона емулятора), як Google; `PATCH TASKS_URL/{id}` зі
    `status=completed` прибирає задачу з `GET TASKS_URL` при `showCompleted=false`; зміни під одним замком (запити йдуть
    з `run_in_threadpool`).
  - `POST EVENTS_URL` з `id`, що вже є, — 409 (як Google; на ньому тримається ідемпотентність `insert_event`).
  - `seeded(now) -> MemoryGoogle` — з подіями «Лікар» сьогодні о 10:00–11:00, «Перукар» завтра о 15:00–16:00 (у зоні) і
    задачами «Купити ліки», «Подзвонити нотаріусу».
- `http.app`:
  - `create_app(…)` реєструє `/walker/login` для всіх методів **лише** коли `config.walker_token` не порожній; усе, крім
    `POST` з правильним токеном, — той самий 404, що й неіснуючий маршрут (не 405).
  - `POST /walker/login`, тіло `application/x-www-form-urlencoded` `token=…` (не в адресі — адреси пишуться в журнал
    запитів), розбір — `urllib.parse.parse_qs(await request.body())` (без `python-multipart`; кривий чи порожній
    розбір — як невірний токен); порівняння — байтів: `hmac.compare_digest(token.encode(), config.walker_token.encode())` → cookie `mm_session` для `WALKER_ACCOUNT` / `WALKER_EMAIL` (той
    самий `access.session_cookie_value`, ті самі атрибути, що після Google-входу) і 302 на `/`; токен невірний, порожній
    чи відсутній → 404 з тим самим тілом, що й неіснуючий маршрут.
  - `current_session`: коли `config.walker_token` порожній, сесія з `sub == WALKER_ACCOUNT` — як невалідна (той самий
    шлях, що протухлий cookie: `/api` → 401, сторінка → вхід).
- `main.py`: коли `config.walker_token` не порожній, фабрика календаря для `session.account_id == WALKER_ACCOUNT`
  будує `GoogleWork(memory, …)` над одним `walker.seeded(...)` на процес, засіяним наново, коли в зоні настав новий день
  (події «сьогодні»/«завтра» не старіють) (без `google_credentials`); для інших акаунтів —
  як було. Без токена — як було.
- `MemoryGoogle`: `pageToken`, якого він не видавав, — порожня сторінка без `nextPageToken` (цикл сторінок
  закінчується).
- **Межа довіри сервісу walker-а:** той самий образ, та сама база Firestore і сервісний акаунт, що й у робочого, але
  дані walker-а — лише `accounts/walker`; Google-вхід там лишається, як на робочому (будь-який Google-акаунт, C10), —
  токен лише додає вхід для `walker`, нічого понад те, що вже дає робочий сервіс. Токен — `openssl rand -hex 32` (секрет у Secret Manager).
- **Розгортання (процедура оператора, картка 761):** калібрувальні ревізії — в **окремому** сервісі Cloud Run
  `mamamemory-walker` (europe-west3), не в `mamamemory`; у нього свій `SESSION_KEY` (інший секрет, ніж у робочого) і
  `WALKER_TOKEN`; `--max-instances=1` (стан емулятора — в пам'яті одного екземпляра; без `min-instances` — засинає між прогонами, без
  постійної плати, C6); решта змінних —
  як у робочого. Робочий сервіс `mamamemory` не отримує `WALKER_TOKEN` ніколи.
- Does NOT do: тестового режиму на робочій ревізії; справжнього Google для walker-а; змін Google-входу.

## Decisions (with WHY)
- Q1: Вмикач — сам секрет `WALKER_TOKEN`, а не окремий прапорець. Чому: одна змінна — немає стану «режим увімкнено, а
  токена нема» і не можна ввімкнути режим без секрету. Rejected: `WALKER_MODE=1` + токен — найсильніше за: явніше; але
  дві змінні, дві помилки конфігурації.
- Q2: Емулятор на рівні HTTP-об'єкта під справжнім `GoogleWork`. Чому: walker бачить справжній код розбору подій,
  задач і пошуку (match-words). Rejected: підставний клас замість `GoogleWork` — найсильніше за: простіше; але walker не
  перевіряв би код, що працює в мами.
- Q3: Окремий тестовий акаунт `walker`, не власника. Чому: власник не дав входу; дані walker-а (справи, журнал,
  MEMORY.md) не змішуються з його. Rejected: акаунт власника з емулятором — найсильніше за: ті самі справи; але walker
  писав би в Firestore власника.
- Q4: 404 на невірний токен, як на відсутній маршрут. Чому: не видно, що тестовий режим існує. Rejected: 403 —
  найсильніше за: чесніший код; але розкриває режим.

## Hardest seams (test-confidence points — distinct from the contract Seam above)
- **Seam 1: вимкнено за замовчуванням** — `create_app` з `walker_token=""`: `POST /walker/login` з будь-яким токеном → 404,
  тіло як у неіснуючого маршруту; `GET` теж 404; `load_config` без `WALKER_TOKEN` → `""`; cookie, підписаний для
  `walker` тим самим ключем, на такому застосунку → 401 на `/api/open` і вхід на `/`.
- **Seam 2: вхід** — з токеном: правильний → 302 на `/` і cookie, з яким `/api/open` відповідає 200 для `walker`;
  невірний, порожній, відсутній токен, токен кирилицею, криве чи порожнє тіло, `GET`, `HEAD`, `PUT` → 404 з тим самим тілом, cookie
  немає.
- **Seam 3: емулятор** — справжній `GoogleWork` над `seeded(now)`: `timezone`, `list_agenda` сьогодні показує «Лікар»
  10:00, `list_open_tasks` — дві задачі; `insert_event` → `get_event` знаходить; `find_tasks("ліки")` → «Купити ліки»;
  `delete_task` → `True`, вдруге → `False`; `move_event` змінює час; `complete_task` → задачі немає в `list_open_tasks`; день події — з `timeZone`
  відповіді (подія о 00:30 за Берліном — того дня, не попереднього за UTC); невідома адреса → 404; чужий `pageToken` — порожня сторінка, `list_agenda` закінчується.
- **Seam 4: main** — з `WALKER_TOKEN` календар `walker` не кличе `google_credentials`; інший акаунт — кличе (як було);
  без `WALKER_TOKEN` — `walker` теж іде звичним шляхом (і падає на вході, як будь-який акаунт без токенів Google).

## Invariants (rules that hold for every input in the stated domain)
- **I1** — Без `WALKER_TOKEN` застосунок поводиться так само, як до slice: маршруту `/walker/login` немає, жоден акаунт не
  отримує емулятор.
  - Domain: будь-який запит на будь-яку адресу, будь-який метод, будь-який акаунт, зокрема cookie з `sub == "walker"`,
    підписаний чинним ключем.
  - Source: Goal; Q1; власник — робоча ревізія мами без змін. `sub` Google — числовий рядок, тож справжній акаунт не
    збігається з «walker».
  - Broken by: маршрут, зареєстрований завжди з перевіркою всередині; емулятор за назвою акаунта без перевірки токена;
    `current_session`, що приймає `walker` без токена.
- **I2** — Cookie тестового входу видається лише на точний `WALKER_TOKEN` і лише для `WALKER_ACCOUNT`.
  - Domain: будь-який рядок `token` (порожній, префікс, довший, інший регістр, не ASCII), будь-яке тіло (криве,
    порожнє), будь-які інші параметри запиту.
  - Source: Seam; Q4.
  - Broken by: порівняння префікса; `sub` з параметра запиту; `compare_digest` на `str` з не-ASCII (500, не 404);
    `request.form()` без `python-multipart` (500).

## Exit criterion
- `pytest` зелений: Seam 1–4, `test_I1_…`, `test_I2_…`; запечатані — зелені.
- Smoke (Сонько): `git apply --check` усіх чотирьох patch-ів на дереві після slice; сервіс `mamamemory-walker`
  (окремий, свій `SESSION_KEY`, `WALKER_TOKEN`, 1 екземпляр), ревізія `clean` з поточного дерева — `curl -X POST
  -d token=<токен> …/walker/login` → 302 і `Set-Cookie: mm_session`; з цим cookie `POST /api/message` «що в мене на
  сьогодні?» → картка з «Лікар» 10:00; той самий cookie на робочому `mamamemory` → 401; `POST /walker/login` на
  робочому → 404; `gcloud run services describe mamamemory` — у шаблоні немає `WALKER_TOKEN`. Файл storage state з
  cookie — шлях оператора.
- Картку 761 (б) і (в) оновлено: калібрувальні ревізії — в `mamamemory-walker`, не в `mamamemory`; замість входу
  Google — storage state з тестовим cookie. ADR `docs/adr/0008-walker-service-test-login.md` (окремий сервіс і вхід
  без Google; оборотне).

## Deferred to later slices
- Прибирання: після закриття задачі 760 (чи вимкнення калібрування) оператор видаляє сервіс `mamamemory-walker` і
  секрети `WALKER_TOKEN` та його `SESSION_KEY`; перевірка — `gcloud run services list` без `mamamemory-walker`.
  Записано в картку 761 і ADR 0008 як строк життя сервісу.
- Перевірка шаблону робочого сервісу на `WALKER_TOKEN` — trigger: кожна робоча викладка після калібрування (рядок у
  запиті оператора).
- Скидання стану walker-а між прогонами — trigger: калібрування (задача 760) потребує чистого стану.
- `use_tools` для walker-а — trigger: walker проходить J-2/J-3 (інструменти).

## Open items requiring human decision (if any)
- (немає — власник 2026-11-18: «Найди спосіб, щоб він працював без входу»)

## Critic notes (non-blocking)
- Раунд 3 (cold-reader): BLOCKING — сервіс без кінця й завжди ввімкнений (C6); без `min-instances`, прибирання після
  760. Нотатки: усі методи → 404; межа довіри чесно; `timeZone`; `complete_task`; замок; `sub` числовий.
- Раунд 2 (cold-reader): BLOCKING — 500 замість 404 (`compare_digest` на не-ASCII `str`; форма без
  `python-multipart`, перевірено запуском); байти й `parse_qs`, Domain і Seam 2. Нотатки: «сьогодні» не старіє; 409 на
  повторний `id`; токен `openssl rand -hex 32`; заголовок; межа довіри; ADR.
- Раунд 1 (cold-reader): BLOCKING — `WALKER_TOKEN` у шаблоні того самого сервісу перейшов би в робочу викладку;
  окремий сервіс зі своїм `SESSION_KEY`. Нотатки виправлено: `current_session` відкидає `walker` без токена (N1);
  токен у тілі POST (N2); 1 екземпляр (N3); перевірка всіх patch-ів (N4); чужий `pageToken` (N5).
