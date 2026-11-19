# Slice sign-out — «Вийти» at the bottom of «Що я вмію» (F7 S3) — planning artifact

## Goal
Людина виходить з акаунта сама: «Що я вмію» → внизу «Вийти» → вікно «Вийти з акаунта <адреса>? Ваші справи й файли
залишаться; щоб повернутися, треба буде знову увійти через Google.» з «так» «ні» → «Виходжу…» → «Ви вийшли.» і велика
кнопка «Увійти», що веде на вибір акаунта Google (J-4 кроки 4–5, S5, S6; J-4#AC-6, AC-7, AC-10, AC-12; 4a; 5a; рішення
власника 1, 2, 7 від 2026-11-19 «Все так»; власник 2026-11-18 «Добре, а як мені вилогінитись?»). Вихід відкликає й
скопійовані cookie сесії (stay-signed-in «Deferred», f7 S3). Driven mode, frame — `.engine/architecture/feature/f7-sign-in.md`,
S3. Вимірний сигнал: тести; smoke на викладеній адресі; прохід власника J-4 (кроки 4–5, AC-6, AC-7, AC-10, AC-12).

## Premise verified
- `current_session` (`http/app.py`) — єдині ворота сесії для `GET /` і всіх `/api/*`; `LoginExpired` → 302 на вхід на
  `/` і 401 на `/api/*` (`_login_needed`) — код.
- Cookie сесії — підписане, без серверного стану (`access.session_cookie_value`, `iat` у ньому); `Store.get/set` на
  акаунт — код (`integrations/store.py`).
- `GoogleAuth.authorization_url` сьогодні — `prompt="consent"`; `prompt="select_account consent"` показує вибір акаунта
  навіть з одним акаунтом на телефоні — `unverified` (P-CHOOSER): документація OAuth Google; перевірка — прохід власника
  (AC-6).
- Браузер іде за 303 на `POST` звичайним `GET` (форма без JS) — `untested — common knowledge` (RFC 9110 15.4.4).
- `Cache-Control: no-store` на `/` змушує «назад» після виходу запитати `/` наново (без cookie → 302 на вхід), а не
  показати розмову з кешу — `untested — common knowledge` (RFC 9111 5.2.2.5); middleware `no_cache` ставить
  `no-cache` лише `setdefault` — код.
- Сервіс-воркера немає (`src/mamamemory/web/`, cold-reader stay-signed-in) — код.

## Out of scope (deliberately)
- Фраза «як вийти з акаунта?» — S4 sign-out-phrase.
- Відкликання доступу Google (refresh token) — справи й файли лишаються (текст вікна); видалення даних — картка 781.
- Вихід голосом (4b: «сам застосунок голосом не виходить»).
- Walker: його вхід (`/walker/login`) — як був; вихід walker-а — той самий `POST /auth/logout`, але без запису виходу (Q6).

## Seam (contract)
Сервер:
- `access.SIGN_OUT_PATH = "private/sign_out"` (документ акаунта `{"at": <epoch s>}`).
- `access.record_sign_out(store: Store, account_id: str, now: datetime) -> None` — пише `{"at": epoch(now)}`.
- `access.signed_out_since(store: Store, account_id: str, iat: int) -> bool` — документ є і `iat <= at`; документа немає
  чи він не читається (без `at`, не число) — `False`.
- `current_session`: після перевірки cookie й walker-а — `signed_out_since(store, sub, iat)` → `LoginExpired("signed out")`.
  Читання синхронне, як решта читань сховища в тих самих обробниках (`_answer` уже кличе сховище в циклі подій); помилка
  сховища — як у кожному іншому читанні (піднімається, рядок журналу обробника помилок), крім `_signed_in` у callback:
  там будь-яка помилка — `False` (сторінка S8, рядок таблиці f7 про збій Firestore). Читань на одне відкриття — близько
  19 (`/`, 16 модулів `_script`, `/api/open`, `/api/guide`): за цього масштабу (P1) непомітно.
- `POST /auth/logout` → 303 `Location: /auth/signed-out`; чинна сесія — `record_sign_out(account, now)`, крім акаунта
  walker-а (`walker.WALKER_ACCOUNT`): його вихід лише знімає cookie, без запису (Q6). `mm_session`
  знімається (`delete_cookie` з `Secure; HttpOnly; SameSite=Lax`) лише коли запит його приніс: `POST` з чужого сайту
  cookie `SameSite=Lax` не несе, тож і не знімає його (вихід мами не робить чужа сторінка). Без cookie — 303 без
  `Set-Cookie` і без запису; з нечинним — 303, зняте cookie, без запису. `GET /auth/logout` — 405 (лише `POST`).
- `GET /auth/signed-out` → `sign_in_page(*SIGNED_OUT_PAGE, "/auth/login?again=1")`, `http.SIGNED_OUT_PAGE = ("Ви
  вийшли.", "Увійти")` — окрема стала, не в `SIGN_IN_PAGES` (запечатаний `tests/test_sign_in_pages.py:137` чекає рівно
  чотири причини); без сесії.
- `GoogleAuth.authorization_url(*, choose_account: bool = False)` — `prompt="select_account consent"` коли `True`,
  `"consent"` інакше. `_login` без `again=1` кличе `authorization_url()` без аргументів (фейки запечатаних тестів
  мають `authorization_url(self)`), з `again=1` — `authorization_url(choose_account=True)`.
- `access.login_cookie_value(state, verifier, now, *, key, again: bool = False)` — `again` у `mm_login`;
  `access.login_cookie_again(cookie: str | None, *, key: str) -> bool` — чинний підпис і `again` — `True`, інакше
  `False` без винятку.
- `GET /auth/login?again=1` → `authorization_url(choose_account=True)` і `mm_login` з `again=True`; без `again=1` — як
  було.
- `_sign_in_failed`: кнопка сторінки — `/auth/login?again=1`, коли `login_cookie_again(mm_login)`; інакше `/auth/login`.
- `GET /` — `Cache-Control: no-cache, no-store` (решта маршрутів — як були, `no-cache`).
- `GET /api/guide` → `{reply, email}` — `email` з cookie сесії (`verify_session_cookie`).

Веб (усе — у `help.js`, що вже віддається `GET /help.js`; нового модуля й маршруту немає — інакше без маршруту не
завантажився б увесь `app.js`):
- `help.loadGuide(fetchFn)` → `{text}` як було, і `email`, лише коли тіло несе непорожній рядок `email`
  (`{text, email}`); `"login"` / `null` — як були (запечатаний calm-open `help_contract.test.js` чекає рівно `{text}` на
  тілі без `email`).
- `help.signOutQuestion(email)` → «Вийти з акаунта <email>? Ваші справи й файли залишаться; щоб повернутися, треба
  буде знову увійти через Google.»; без адреси (`null`, порожньо) — «Вийти з акаунта? …» з тим самим хвостом.
- `help.nextSignOut(state, event)` → `{state, effect}`; стани `closed | asking | leaving`, події `open | yes | no |
  outside | popstate`:
  - `closed` + `open` → `asking`, `push` (запис історії);
  - `asking` + `yes` → `leaving`, `post` (показати «Виходжу…» і надіслати форму `POST /auth/logout`);
  - `asking` + `no` чи `outside` → `closed`, `back` (`history.back()` знімає запис);
  - `asking` + `popstate` → `closed`, `none`;
  - `leaving` + `popstate` → `closed`, `reload` (`location.replace("/")`: «назад» Android під час виходу скасовує
    перехід, а вихід, можливо, вже записано — що показати, вирішує сервер: розмова чи вхід);
  - усе інше → той самий стан, `none`.
- `index.html`: `#guide` — `<div>` з текстом `#guide-text` і під ним кнопкою `#sign-out` «Вийти»; вікно `#sign-out-window`
  (прихований шар на весь екран: текст, «так», «ні») і форма `#sign-out-form` (`method="post"`, `action="/auth/logout"`).
  `app.js` пише гайд у `#guide-text` (не `textContent` усього `#guide`, що стер би кнопку); «Вийти» — лише в блоці
  «Що я вмію», не в підказці розмови (рішення власника 1); шар закриває 🎤, поле, ➤, ＋; натиск поза вікном —
  `outside`; `popstate` — `popstate`; `lastReplyTo` і розмову не чіпає.
- Supersede: `tests/test_f1_skeleton_integration.py:377` (`== "no-cache"` на `/` → `no-cache, no-store`).
- Does NOT do: змін входу walker-а, відкликання Google, фрази виходу, нових маршрутів API.

## Decisions (with WHY)
- Q1: Вихід — форма `POST`, сервер відповідає 303 на сторінку «Ви вийшли.». Чому: браузер сам іде за 303, після виходу в
  сторінці не лишається JS-стану розмови; `POST`, бо вихід змінює стан (C10), і cookie `SameSite=Lax` не йде з чужого
  сайту на `POST`. Rejected: `fetch` і `location` — найсильніше за: можна показати помилку мережі у вікні; але після
  виходу сторінка розмови з даними A лишалась би в пам'яті, і ще одна гілка коду.
- Q2: Відкликання — документ акаунта `private/sign_out` з часом виходу проти `iat` cookie. Чому: одне читання на запит,
  жодної зміни формату cookie, скопійоване й оновлене до виходу cookie — `iat <= at`. Rejected: лічильник сесій у cookie
  і в акаунті — найсильніше за: явніше; але те саме читання і зміна формату cookie (усі видані — нечинні). Rejected:
  нічого не відкликати — найсильніше за: без читання; але S2 зробив cookie безстроковим (stay-signed-in «Deferred»).
  Видимий наслідок: вихід на одному телефоні виходить з акаунта на всіх пристроях (усі cookie акаунта з `iat` до виходу)
  — AUTONOMOUS, у картці проходу J-4. Rejected: `sid` сесії в cookie і множина відкликаних — найсильніше за: вихід не
  чіпає інших пристроїв; але запечатаний S2 `renewed_session_cookie` мав би нести нове поле (перепечатка), а cookie,
  видані до викладки, `sid` не мають.
- Q3: `iat <= at` (рівно в секунду виходу — відкликано). Чому: новий вхід людини після виходу проходить через Google
  (секунди), тож cookie тієї самої секунди — лише старе чи копія; walker, що входить без Google (`/walker/login`), вихід
  не записує (Q6), тож та сама секунда йому не шкодить.
- Q6: Вихід акаунта walker-а не записується — лише знімає cookie. Чому: файл входу walker-а
  (`~/sonko/walker-storage-state.json`) — скопійоване cookie, яке кожен прохід (3 на прогін, `walker.py`) і специфікація
  J-4 (`--repeat-each=3`) завантажують знову; перший прохід з «так» відрізав би всі наступні (GAVE_UP на `/auth/login`,
  Google поза дозволеними адресами). Cookie walker-а чинне лише на сервісі walker-а без справжніх даних (walker-mode),
  тож відкликати нічого цінного. Rejected: walker відкликається, як усі, і входить щоразу через `POST /walker/login`
  після секунди виходу — найсильніше за: одне правило для всіх; але змінює запечатаний файл входу й рецепт Сонька, а
  захищає порожній акаунт.
- Q4: Адреса для вікна — у `GET /api/guide` (рамка f7 S3: «без нового маршруту»). Кнопка «Вийти» з'являється лише після
  відкриття «Що я вмію», тож адреса вже прийшла з гайдом.
- Q5: Запис історії для вікна й закриття на `popstate` (рамка f7 S3: «назад» Android без запису закрив би застосунок).

## Hardest seams (test-confidence points — distinct from the contract Seam above)
- **Seam 1: вихід і відкликання** — `TestClient(app, base_url="https://testserver")`, справжній вхід (cookie з відповіді
  callback, як `Rig` у `tests/test_auth_callback.py`), годинник — `app.state.now`: `POST /auth/logout` → 303 на
  `/auth/signed-out`, `Set-Cookie` знімає `mm_session` (`Max-Age=0`, ті самі прапорці), `private/sign_out` `at` = зараз;
  потім `GET /` з тим самим cookie (копія, збережена до виходу) → 302 на вхід, `GET /api/guide` → 401; cookie, оновлене
  `GET /` до виходу (stay-signed-in) — теж 302; новий вхід тим самим акаунтом пізніше → `GET /` 200; інший акаунт B не
  зачеплено. `POST` без cookie чи з підробленим → 303 без запису. `GET /auth/logout` → 405. `GET /auth/signed-out` → 200,
  «Ви вийшли.», кнопка `/auth/login?again=1`, `no-store`.
- **Seam 2: вибір акаунта** — справжній `GoogleAuth.authorization_url(choose_account=True)` → URL з `prompt=select_account
  consent` (`select_account+consent` чи `%20`), без аргументу — `prompt=consent`; застосунок з фейком, що записує
  аргументи: `GET /auth/login?again=1` → фейк покликано з `choose_account=True`, `mm_login`, з яким `login_cookie_again` —
  `True`; `GET /auth/login` → фейк покликано без аргументів, `False`; callback `error=access_denied` з `mm_login` `again` → сторінка «Вхід скасовано» з кнопкою
  `/auth/login?again=1`; без `again` — `/auth/login`.
- **Seam 3: оболонка й гайд** — `GET /` з сесією → `Cache-Control: no-cache, no-store`; `/manifest.webmanifest` —
  `no-cache`, як було; `GET /api/guide` → `email` акаунта сесії. Node: `signOutQuestion` з адресою й без; `nextSignOut`
  за таблицею Seam; `loadGuide` → `{text, email}` з `email` у тілі, `{text}` без. Розмітка (джерело `index.html`,
  `app.js`): `#sign-out` усередині `#guide`; `#sign-out-form` — `post` на `/auth/logout`; `app.js` не пише
  `textContent` у `#guide`. `POST /auth/logout` без cookie — без `Set-Cookie`; вихід walker-а на сервісі з
  `WALKER_TOKEN` — cookie знято, `private/sign_out` walker-а не записано, наступний `GET /` з файлом входу walker-а —
  200. Callback без `mm_login`, коли сховище падає на читанні виходу, — сторінка S8, не 500.

## Invariants (rules that hold for every input in the stated domain)
- **I1** — Після виходу акаунта A жоден cookie сесії A з `iat` не пізніше за вихід не відкриває ні `/`, ні `/api/*`, а
  cookie нового входу — відкриває; інші акаунти вихід не зачіпає.
  - Domain: будь-який акаунт A, крім walker-а (Q6); cookie A — те саме, копія, оновлене до виходу, видане в ту саму
    секунду; вихід раз і двічі; новий вхід A після; акаунт B з чинним cookie; walker на сервісі з `WALKER_TOKEN` — як B
    (вихід A його не чіпає); документ `private/sign_out` відсутній, без `at`, з `at` не числом.
  - Source: Seam; f7 S3 «Вихід відкликає й скопійовані cookie сесії»; stay-signed-in «Deferred»; C10.
  - Broken by: перевірка лише на `/`; `iat < at`; вихід, що лише знімає cookie браузера; запис виходу в чужий акаунт;
    виняток на зіпсованому документі.
- **I2** — Вікно виходу ніколи не виходить без «так»: для будь-якої послідовності подій `effect` = `post` лише на `yes`
  у стані `asking`; `no` чи `outside` у `asking` і `popstate` в `asking` чи `leaving` ведуть у `closed`.
  - Domain: будь-яка послідовність подій `open | yes | no | outside | popstate`, почата з `closed`.
  - Source: J-4 S5 («так → S6; ні → S1; …стоп (назад) → S1»), AC-7, 4a; interference J-4 S5.
  - Broken by: `post` на `outside`; повторне `open` у `asking` з новим записом історії; `yes` у `closed`.
- **I3** — Вхід, почато з «Увійти» після виходу чи з кнопки сторінки входу під час такого входу, завжди просить Google
  вибір акаунта; будь-який інший вхід — як був (`prompt=consent`).
  - Domain: `/auth/login` з `again=1`, без, з іншим значенням; сторінки входу (скасовано, задовго, не вдався, галочки)
    з `mm_login` `again`, без, підробленим, відсутнім.
  - Source: J-4#AC-6; f7 S3 («прапорець … їде в `mm_login`»).
  - Broken by: прапорець лише в URL першого кроку; `again` з підробленого cookie; `select_account` для кожного входу.

## Exit criterion
- `pytest` і `node --test` зелені: Seam 1–3, `test_I1_…`, `test_I2_…`, `test_I3_…`; запечатані — зелені; supersede
  `tests/test_f1_skeleton_integration.py:377`.
- Викладка Соньком; `scripts/smoke_sign_out.py` (без входу: `POST /auth/logout` → 303 на `/auth/signed-out`; сторінка
  «Ви вийшли.» з кнопкою `/auth/login?again=1`; `/auth/login?again=1` → `prompt=select_account consent`) — `SMOKE PASSED`;
  `smoke_access_shell.py`, `smoke_sign_in_pages.py` — `SMOKE PASSED`.
- Власник (картка проходу J-4 після S4): кроки 4–5, AC-6 (вибір акаунта — P-CHOOSER), AC-7, AC-10, AC-12; після «Ви
  вийшли.» — «назад»: розмови акаунта A немає, а екран Google (C10, `no-store`; без `again=1`, тож вибору акаунта може
  не бути); вихід на одному телефоні виходить і на інших пристроях того акаунта (Q2); на 8-й день після входу — AC-8
  (stay-signed-in).

## Deferred to later slices
- `data-state` для вікна S5 і сторінки S6 (специфікація J-4 читає екрани через нього; `sign_in_page` S1 його не має) —
  trigger: специфікація журнею J-4 на закритті функції (O9).
- Читання сховища поза циклом подій для всіх async-обробників (сьогодні `_answer` і `current_session` — у циклі) —
  trigger: затримка відповіді в журналі під навантаженням.
- Помилка мережі під час `POST /auth/logout` (форма покаже помилку браузера) — trigger: скарга чи такий рядок у журналі.
- Вихід на всіх пристроях окремою кнопкою — він і так відкликає всі cookie акаунта (I1); окремої кнопки немає — trigger:
  прохання власника.

## Open items requiring human decision (if any)
- Немає: рішення власника 1, 2, 7 (2026-11-19); технічне — [тех] за рамкою f7.

## Critic notes (non-blocking)
- Раунд 2 (cold-reader): REVISE — вихід відрізав би файл входу walker-а, а Q3 спирався на «через Google»: Q6 (вихід
  walker-а без запису), Q3 переписано, I1 Domain без walker-а. Нотатки: `SIGNED_OUT_PAGE` окремо від `SIGN_IN_PAGES`
  (N1); пункт про пул потоків знято — читання синхронне, як решта (N2); `leaving` + `popstate` → `reload` (N3); Q2 —
  справжня ціна `sid` і AUTONOMOUS (N4); `_signed_in` при збої сховища — S8 (N5); ~19 читань на відкриття (N6);
  `data-state` — Deferred (N7); «назад» після виходу — екран Google (N8).
- Раунд 1 (cold-reader): REVISE — `loadGuide` `{text, email}` ламав запечатаний calm-open тест: `email` лише коли є в
  тілі. Нотатки: функції вікна — у `help.js` без нового маршруту (N1); I2 і `leaving` + `popstate` (N2); читання сховища
  поза циклом подій і помилка сховища (N3); cookie знімається лише коли прийшло (N4); `authorization_url()` без
  аргументів і де перевіряється `prompt` (N5); вихід на всіх пристроях — у Q2 (N6); розмітка `#guide-text` і перевірка
  джерела (N7); «назад» після виходу — у картці проходу (N8).
