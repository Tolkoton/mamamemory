# Slice sign-in-pages — the app says why the sign-in did not finish — planning artifact

## Goal
Повернення з Google, що не закінчилось входом, — не мовчазний 302 на екран Google, а сторінка застосунку з поясненням
і великою кнопкою (J-4#AC-2, J-4#AC-3, J-4#AC-5, J-4#AC-9), і 30 хвилин на вхід замість 10 (J-4#AC-4; рішення власника 3,
2026-11-19). Власник 2026-11-18: «Добре, а як мені вилогінитись? Ти багофікси, тому що воно має сказати.» Driven mode,
frame — `.engine/architecture/feature/f7-sign-in.md`, S1 (tracer). Вимірний сигнал: тести; smoke викладки; прохід
власника (картка J-4).

## Premise verified
- `_callback` сьогодні: `error` чи без `code` → 302 `/auth/login`; `read_login_cookie` → `NotSignedIn` і для «немає
  cookie», і для «прострочене» (`access.py`) → 302; `OAuthStateMismatch` → 400 текст без кнопки; `MissingScopes` в
  `exchange` → 302 — код (`http/app.py`, `access.py`, `google_auth.py`).
- `mm_login` має `Max-Age` = `login_max_age_s` (`_login`), тож через `LOGIN_MAX_AGE_S` браузер його вже стер — код.
- Неповні галочки → `MissingScopes` на callback — `verified` (P-SIGNIN-SCOPES, журнали 2026-11-18).
- «Cancel» на екрані Google → `error=access_denied` — `unverified` (P-SIGNIN-CANCEL); перевірка — лише прохід власника
  (smoke може послати `error` сам, Google це не перевіряє).
- `GoogleAuth.exchange` → `OAuth2Session.fetch_token(timeout=None)` (без межі), запит сертифікатів
  `verify_id_token` — типова межа `google.auth.transport.requests` 120 с, а Cloud Run обриває запит за 60 с — помилкою
  платформи без кнопки; Gemini, GoogleWork, Files, Speaker обмежені `call_timeout_s` (`main.py`); `GoogleAuth.refresh`
  і Firestore — ні (Deferred) — код (критики S1).
- Налаштування Cloud Run: `LOGIN_MAX_AGE_S=600` на обох сервісах (`~/sonko/done/2026-11-06-mamamemory-deploy-f1.request.md`,
  `…-2026-11-18-mamamemory-walker-service.md`) — викладка цього slice ставить 1800.

## Out of scope (deliberately)
- Сесія на 400 днів і її оновлення — S2 stay-signed-in.
- «Вийти», сторінка «Ви вийшли.», вибір акаунта (`again`) — S3 sign-out (бере `sign_in_page` звідси).
- Протухла сесія (`LoginExpired` на `/`, `/api/*`) — як була (302 на вхід, 401 на API; J-1 5c).
- «Не виходить — попросіть допомогти» після другої невдачі — Deferred фічі.

## Seam (contract)
- `http.SIGN_IN_PAGES: dict[str, tuple[str, str]]` — причина → (текст, напис кнопки), дослівно J-4:
  - `"scopes"` → («Без обох галочок я не бачу вашого календаря й задач. Натисніть «Увійти ще раз» і поставте обидві
    галочки.», «Увійти ще раз») — S3;
  - `"cancelled"` → («Вхід скасовано. Натисніть «Увійти»; на попередженні Google — маленьке «Advanced», як в інструкції.»,
    «Увійти») — S4;
  - `"slow"` → («Вхід тривав задовго. Натисніть «Увійти ще раз».», «Увійти ще раз») — S7;
  - `"failed"` → («Вхід не вдався. Натисніть «Увійти ще раз».», «Увійти ще раз») — S8.
- `http.sign_in_page(text: str, button: str, href: str) -> HTMLResponse` — 200, `text/html; charset=utf-8`, одна
  сторінка: заголовок «Мамина пам'ять», абзац `text`, одне посилання-кнопка `button` на `href` (великий шрифт, як
  кнопки застосунку); текст і напис — екрановані HTML; без сесії, без скриптів; `Cache-Control: no-store`.
- `access.LoginTooSlow(NotSignedIn)` — `read_login_cookie` кидає її, коли cookie читається й підпис чинний, але вік
  більший за `max_age_s`; «немає cookie» чи не читається — `NotSignedIn`, як було.
- `_login`: `mm_login` з `Max-Age` = `LOGIN_COOKIE_S = 34560000` ([тех], межа браузера 400 днів — набагато довше за
  перевірку віку, тож «задовго» видно будь-коли; cookie підписане, вік перевіряє сервер); перевірка віку на сервері —
  `login_max_age_s`, як була.
- `GoogleAuth` (`integrations/google_auth.py`): `exchange` передає `timeout=config.call_timeout_s` у `fetch_token`;
  запит сертифікатів `verify_id_token` — з тим самим `timeout` (обгортка над `certs_request`). Кожен виклик без
  відповіді обривається за `call_timeout_s` (для `requests` — з'єднання й кожна пауза читання), тож «Google не відповів»
  стає винятком і сторінкою S8 (J-4#AC-9) задовго до 60 с Cloud Run.
- `_callback` → за таблицею, перший рядок згори, що підходить (кнопка завжди на `/auth/login`); помилки ловить
  локальний `try` у `_callback` (Q4); «сесія чинна» — `current_session(request)` не кидає (той самий шлях, що в
  застосунку, і для walker-а):

  | сигнал на callback | відповідь | `kind` у журналі |
  |---|---|---|
  | `error=access_denied` | `sign_in_page` `"cancelled"` | `SignInCancelled` |
  | інший `error`, чи немає `code` | `"failed"` | `SignInError` |
  | `mm_login` немає чи не читається, сесія не чинна | `"failed"` | `NotSignedIn` |
  | `mm_login` немає чи не читається, сесія чинна (callback перезавантажено після входу) | 302 на `/` | — |
  | `LoginTooSlow` | `"slow"` | `LoginTooSlow` |
  | state не збігся (`OAuthStateMismatch`) | `"failed"`, `mm_login` лишається (це cookie іншої, новішої спроби — вхід почато двічі) | `OAuthStateMismatch` |
  | `MissingScopes` в `exchange` | `"scopes"` | `MissingScopes` |
  | інший виняток `exchange` (зокрема таймаут), `verify_id_token` чи `store.set` токенів | `"failed"` | тип винятку |
  | усе вдалося | як було: токени, cookie сесії, 302 на `/` | — |

  Кожна сторінка — рядок журналу `{"event": "error", "kind": <з таблиці>, "path": "/auth/callback", "status": 200}` (як
  `_log_error`; `SignInCancelled`, `SignInError` — рядки, не класи винятків); на всіх сторінках `mm_login` видаляється,
  крім рядка state і рядків `error`, коли `state` запиту не той, що в cookie (cookie іншої, новішої спроби). Глобальний
  обробник `OAuthStateMismatch → 400` у `_add_error_handling` прибирається (його ніщо більше не кидає).
- Does NOT do: змін `/auth/login` (крім `Max-Age`), сесії, `_login_needed` для інших шляхів, текстів інших екранів.

## Decisions (with WHY)
- Q1: «Задовго» — cookie входу живе 400 днів (межа браузера, `LOGIN_COOKIE_S`), вік перевіряє сервер
  (`login_max_age_s`). Чому: лише так «прострочене» відрізняється від «немає»
  (перезавантажений callback, втрачене cookie); без нового сховища (критик F7). Rejected: запис початку входу в Firestore
  на `state` — найсильніше за: не залежить від браузера; але анонімний документ на кожен вхід і прибирання. Rejected:
  «немає cookie» = «задовго» — найсильніше за: нуль коду; але «задовго» після перезавантаження успішного входу — неправда.
- Q2: Сторінки — HTML з сервера, не екрани в `app.js`. Чому: callback — навігація браузера з Google, сесії ще немає, а
  `app.js` віддається лише з сесією (I1 open-sign-in); P1 — без нових сервісів. Rejected: 302 на `/?signin=<причина>` і
  показ в `app.js` — найсильніше за: один стиль з застосунком; але `/` без сесії — знову 302 на Google.
- Q3: Перезавантажений callback із чинною сесією — 302 на `/`, не «не вдався». Чому: людина вже увійшла; сторінка
  «Вхід не вдався» тоді — неправда. Rejected: завжди «failed» без cookie — найсильніше за: простіше; але неправда після
  кнопки «назад».
- Q4: Помилки callback ловить локальний `try` у `_callback`, не обробники застосунку. Чому: «інший виняток» — будь-який
  тип, а обробник Starlette на `Exception` іде через ServerErrorMiddleware і кидає далі; callback — одна точка з
  власною таблицею; решта маршрутів — як були («одна обробка помилок», `http/app.py`). Rejected: обробник
  `OAuthStateMismatch` / `MissingScopes` у `_add_error_handling` — найсильніше за: як заведено; але `_login_needed` діє й
  на інші шляхи, і «інший виняток» обробником не зловити.
- Q5: Таймаут Google — `call_timeout_s`, як Gemini й Calendar. Чому: інакше «Google не відповів» — хвилина порожнього
  екрана й помилка платформи (I1). Rejected: окремий коротший таймаут входу чи пара `(connect, read)` — найсильніше за:
  вхід — найчутливіше місце, коротша межа швидше покаже S8; але ще одне число без джерела, а 15 с уже тримає 60 с.

## Hardest seams (test-confidence points — distinct from the contract Seam above)
- **Seam 1: таблиця callback** — кожен рядок таблиці через `TestClient` з підставним Google (як
  `tests/test_auth_callback.py` `Rig`): статус, текст сторінки дослівно, напис і `href` кнопки, немає `mm_session`,
  `mm_login` видалено, рядок журналу з kind; `LoginTooSlow` — годинник застосунку пересунуто за `LOGIN_MAX_AGE_S`, а
  cookie є (як у браузері, що тримає його 400 днів); «немає cookie» без сесії — `"failed"`, з чинною сесією — 302 `/`;
  `store.set` токенів падає — `"failed"`, сесії немає; `error=access_denied` без `mm_login` — `"cancelled"` (перший рядок);
  state не збігся — `mm_login` не видалено. Конфіг з `login_max_age_s=1800`: +20 хвилин — вхід (302 `/`, сесія, J-4#AC-4),
  +31 хвилина — `"slow"` (J-4#AC-5).
- **Seam 1a: таймаут Google** — як Seam 1a `tests/test_auth_callback.py` (справжній `GoogleAuth`, підставний транспорт
  `GoogleServers`): адаптер, що кидає `requests.exceptions.ReadTimeout`, → `"failed"`; `send` отримав `timeout ==
  call_timeout_s`; запит сертифікатів отримав той самий `timeout`.
- **Seam 2: cookie входу** — `Set-Cookie` `mm_login` на `/auth/login` має `Max-Age=34560000` (> `login_max_age_s`
  конфігу тестів); `read_login_cookie`: вік > межі — `LoginTooSlow`, немає / чужий підпис / не JSON — `NotSignedIn` (не
  `LoginTooSlow`).
- **Seam 3: сторінка** — `sign_in_page` екранує `<`, `&`, лапки в тексті й написі; `href="/auth/login?again=1&x=<"` —
  саме цей `href` у посиланні, екранований (S3 бере `href` звідси); `no-store`; одна кнопка.

## Invariants (rules that hold for every input in the stated domain)
- **I1** — Жоден callback, що не закінчився входом, не відповідає 302 на `/auth/login` чи текстом без кнопки: або
  сторінка входу з однією кнопкою на `/auth/login`, або (сесія вже чинна) 302 на `/`; і жоден не дає `mm_session`.
  - Domain: будь-які параметри callback (`error` будь-який чи немає, `code` є / немає, `state` будь-який), `mm_login`
    є / немає / прострочений / чужий підпис, сесія чинна / немає, будь-який виняток `exchange`, `verify_id_token`,
    `store.set`, токен-сервер чи сертифікати Google відповідають довше за `call_timeout_s`.
  - Source: Seam (таблиця); J-4#AC-2, AC-3, AC-5, AC-9; власник 2026-11-18 «воно має сказати».
  - Broken by: забутий рядок таблиці (виняток → 500 чи 302 на вхід); сесія при помилці після `store.set`; сторінка без
    кнопки; `exchange` без таймауту (хвилина очікування й помилка платформи).

## Exit criterion
- `pytest` зелений: Seam 1–3, `test_I1_…`; запечатані — зелені; supersede (мовчазне повернення замінено сторінками):
  `tests/test_auth_callback.py::test_callback_state_other_than_login_cookie_is_400`,
  `::test_callback_second_tab_overwrites_login_cookie_so_first_callback_is_400`,
  `::test_callback_without_login_cookie_redirects_to_login`,
  `::test_callback_with_login_cookie_expired_by_injected_now_redirects_to_login`,
  `::test_callback_with_error_and_no_code_redirects_to_login`, `::test_callback_missing_scopes_redirects_to_login`;
  `tests/test_error_log.py::test_error_through_the_one_handler_writes_one_stdout_line_without_token_cookie_or_email`
  (400 на чужий state → 200 `"failed"`). Пакети — обом старим slices: access-shell і open-sign-in.
- Викладка Соньком: перевірка значення (`gcloud run services describe … | grep LOGIN_MAX_AGE_S`);
- 30 хвилин на вхід — обидва сервіси з `LOGIN_MAX_AGE_S=1800` (threshold owner-ratified)
- Smoke викладки: `scripts/smoke_access_shell.py` — `SMOKE PASSED`; `scripts/smoke_sign_in_pages.py` (новий, на
  робочій адресі): `GET /auth/callback?error=access_denied` з `mm_login` від `/auth/login` → 200 і «Вхід скасовано»;
  `GET /auth/callback?code=x&state=y` без `mm_login` і без сесії → 200 і «Вхід не вдався»; `Set-Cookie` `mm_login` —
  `Max-Age=34560000`. PASS — 3 з 3.
- Прохід власника — картка J-4 після slice S3 sign-out (одна на фічу).

## Deferred to later slices
- «Back to safety» на попередженні Google (`access_denied`?) — що дає зараз: «cancelled» уже ловить будь-яке
  `access_denied`; що коштує потім: якщо Google повертає інше — один рядок таблиці — trigger: прохід власника.
- `GoogleAuth.refresh` і Firestore без таймауту (критик S1 N2) — trigger: 504 чи `LoginExpired` на `/api/*` у журналі.

## Open items requiring human decision (if any)
- Немає: тексти — J-4 (власник 2026-11-19 «Все так»).

## Critic notes (non-blocking)
