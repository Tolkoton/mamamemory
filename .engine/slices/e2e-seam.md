# Slice e2e-seam — the screens of J-4 carry `data-state`, and the project can run its journey spec — planning artifact

## Goal
[тех] Запечатана специфікація `e2e/J-4-uviity-i-vyity.spec.ts` (journey-тестувальник, 2026-11-19) може пройти на
викладеній ревізії: екрани J-4 несуть `data-state` за видом стану з колонки «Вид» J-4 (відповідь на Q1 специфікації:
S1, S6 `ideal`; S3, S7, S8 `error`; S4 `empty`; S5 `question`), проєкт має `@playwright/test` тієї версії, чий
Chromium уже є в оператора, і налаштування, без якого `journey_e2e.py operator-run` не стартує (`E2E_CLEANUP_CMD`). Це шов тестованості,
який e2e.md вимагає («A product without them cannot be walked; that is a slice»), і який sign-out відклав до цієї
специфікації («Deferred»: `data-state` для S5 і S6). Вимірний сигнал: тести; `npx playwright test e2e/ --list` бачить
33 тести, Chromium запускається; прогін оператора (після коміту — справа власника).

## Premise verified
- Оператор (Сонько, `~/sonko/done/2026-11-19-mamamemory-e2e-probe.md`, 2026-11-19): `node` v24.19.0, `npx playwright
  --version` → 1.65.1; у `~/.cache/ms-playwright` — Chromium ревізій 1208 і 1248; файл входу walker-а для адреси тегу
  він робить через `POST /walker/login`; трафік walker-а лишається на `00002-rax` (`clean`).
- Ревізія браузера (критик, `browsers.json` у `playwright-core`): 1.65.x вимагає Chromium 1255 (немає), 1.64.0 і 1.64.1
  — 1248 (є); `@playwright/test@1.64.1` опубліковано 2026-10-14 (`npm view`), реєстр доступний.
- `sign_in_page` (`http/app.py`) — один шаблон `SIGN_IN_HTML` з `<body>`; запечатані тести не фіксують `<body>`
  дослівно (grep `tests/`); інтеграційний тест S1 → S3 порівнює структуру тегів сторінок — однакову для обох.
- `journey_e2e.py operator-run` відмовляється без `E2E_CLEANUP_CMD` у `.claude/project.env`; `journey-close` рахує
  неігноровані файли, що лишає прогін (`test-results/`, `playwright-report/`, `node_modules/`) — e2e.md.
- Специфікація сама читає `BASE_URL` і `E2E_STORAGE_STATE` (конфігу Playwright немає) — хенд-ін тестувальника.

## Out of scope (deliberately)
- Сам прогін на ревізії й `journey-close` — оператор, після коміту дерева (`journey-close` вимагає HEAD = дерево;
  коміт — власника).
- `data-state` для станів інших журнеїв (J-1 `listening` тощо) — коли їхні специфікації.
- Прибирання записів: J-4 записів не пише (акаунт walker-а без Google) — `E2E_CLEANUP_CMD` нічого не видаляє.

## Seam (contract)
- `http.sign_in_page(text, button, href, state="error")` — `<body data-state="<state>">` (`html.escape`); інше — як було.
- `http.SIGN_IN_STATES = {"scopes": "error", "cancelled": "empty", "slow": "error", "failed": "error"}`;
  `_sign_in_failed` передає `SIGN_IN_STATES[reason]`; `GET /auth/signed-out` — `state="ideal"`.
- `index.html`: `<main id="mamamemory-shell" data-state="ideal">`; `#sign-out-window` — `data-state="question"`.
- `package.json` у корені: `{"private": true, "devDependencies": {"@playwright/test": "1.64.1"}}` (рівно ця версія,
  без `^`; без `"type"` — node-тести `web/*.test.js` дають ті самі результати, плюс по попередженню
  `MODULE_TYPELESS_PACKAGE_JSON` на модуль; `"type"` змінив би, як Playwright вантажить `.ts`) і `package-lock.json` з
  `npm install --ignore-scripts`.
- `.gitignore` += `node_modules/`, `test-results/`, `playwright-report/` — поза блоком `# >>> engine … # <<< engine`
  (його переписує engine.py).
- `.claude/project.env` += `E2E_CLEANUP_CMD="true"` (коментар: J-4 записів не пише; журней, що пише, замінює команду
  справжньою). `E2E_STORAGE_STATE` до `project.env` не йде: `operator_run` передає Playwright-у лише своє оточення
  (`journey_e2e.py`), тож шлях — у команді оператора (картка).
- Does NOT do: змін текстів, кнопок, поведінки, маршрутів; запуску Playwright у pytest.

## Decisions (with WHY)
- Q1: `data-state` — вид стану з «Вид», не номер стану. Чому: відповідь на Q1 запечатаної специфікації; номери стану
  збігаються між журнеями на одному екрані (J-1 S5 `error`, J-4 S5 `question`). Rejected: `S1…S8` — найсильніше за:
  точніше; але конфлікт між журнеями.
- Q2: `@playwright/test` рівно 1.64.1 у `package.json` проєкту. Чому: специфікація імпортує `@playwright/test`, а
  кожна версія Playwright вимагає свою ревізію Chromium: 1.64.1 — 1248, що вже є в оператора; `operator-run` не має
  кроку `playwright install`. Rejected: 1.65.1 і `npx playwright install chromium` у картці оператора — найсильніше за:
  найновіша; але крок завантаження поза однією командою прогону. Rejected: без `package.json`, лише `npx` оператора —
  найсильніше за: менше файлів; але `import` з `@playwright/test` не знайде пакет.
- Q3: `E2E_CLEANUP_CMD="true"`. Чому: J-4 нічого не пише (walker без Google); `operator-run` без команди не стартує.
  Rejected: справжнє прибирання з префіксом — найсильніше за: готове на майбутнє; але жодного запису, що прибирати, і
  команда без справжнього прогону — неперевірена.

## Hardest seams (test-confidence points — distinct from the contract Seam above)
- **Seam 1: сторінки входу** — callback з `error=access_denied` → `<body data-state="empty">`; без обох галочок
  (`MissingScopes`), задовго, не вдався — `error`; `GET /auth/signed-out` — `ideal`; тексти й кнопки — як були;
  `sign_in_page(t, b, h)` без `state` — `error`.
- **Seam 2: оболонка** — `GET /` з сесією: `#mamamemory-shell` має `data-state="ideal"`, `#sign-out-window` —
  `data-state="question"` і `hidden`.
- **Seam 3: проєкт** — `package.json` має `@playwright/test` рівно `1.64.1` і не має `"type"`; `.gitignore` ігнорує три
  теки (`git check-ignore`) рядками поза блоком engine; `project.env` має непорожній `E2E_CLEANUP_CMD`; node-тести
  `web/*.test.js` — зелені.

## Invariants (rules that hold for every input in the stated domain)
- **I1** — Кожна сторінка входу несе рівно один `data-state`, і це вид її стану з «Вид» J-4.
  - Domain: кожна причина `SIGN_IN_PAGES` (scopes, cancelled, slow, failed) і сторінка «Ви вийшли.»; будь-який текст
    і кнопка `sign_in_page`, з символами, що треба екранувати.
  - Source: Seam; відповідь на Q1 специфікації J-4; J-4 «Вид».
  - Broken by: `data-state` лише на одній сторінці; номер стану замість виду; неекранований `state`.

## Exit criterion
- `pytest` і `node --test` зелені: Seam 1–3, `test_I1_…`; запечатані — зелені.
- `npx playwright test e2e/ --list --repeat-each=3` перелічує 33 тести, без помилки імпорту; `node -e
  "require('@playwright/test').chromium.launch().then(b => b.close())"` — код 0 (браузер є).
- Прогін оператора (`journey_e2e.py operator-run f7-sign-in --service mamamemory-walker …`) — після коміту дерева
  власником; картка на дошці.

## Deferred to later slices
- `data-state`, що змінюється з розмовою (`listening`, `question`, `error` на екрані розмови), — замінює статичний
  `ideal` на `#mamamemory-shell`, не стає поруч (інакше перевірка `ideal` проходила б завжди) — trigger: специфікація
  J-1 чи J-2.

## Open items requiring human decision (if any)
- Коміт дерева — справа власника (правило рушія): без нього `journey-close` не прийме результатів.
- Картка оператору (після коміту): тег — з HEAD (`e2e-<sha7>`); файл входу для хоста
  `e2e-<sha7>---mamamemory-walker-2mfebgg56q-ey.a.run.app` — до команди: значення `mm_session` з `POST /walker/login` на
  поточній адресі сервісу (чинне на ревізії з тим самим `SESSION_KEY`), `expires` = зараз + `Max-Age` з `Set-Cookie`,
  не -1 (AC-8 читає строк); команда — `E2E_STORAGE_STATE=<шлях> python3 .claude/hooks/journey_e2e.py operator-run
  f7-sign-in --service mamamemory-walker --region europe-west3 --project pocket-lawyer-431614`; трафік walker-а —
  назад на `clean` (крок 6 `operator-run` переводить його на тег).

## Critic notes (non-blocking)
- Раунд 1 (cold-reader): REVISE — 1.65.1 вимагає Chromium 1255, якого в оператора немає: 1.64.1 (1248). Нотатки:
  `E2E_STORAGE_STATE` не доходить до Playwright — у команді оператора, рядок у engine-feedback (N1); файл входу для
  хоста тегу до команди, `expires` не -1 (N2); `--repeat-each=3` у `--list` (N3); попередження без `"type"` (N4);
  `.gitignore` поза блоком engine (N5); `E2E_PREFIX` прибрано (N6); динамічний `data-state` замінює статичний (N7).
