# Slice stay-signed-in — sign-in lasts until she signs out herself — planning artifact

## Goal
Людина, що увійшла й не виходила, через тиждень і пізніше відкриває застосунок і бачить розмову, а не екран Google
(J-4#AC-8; рішення власника 5, 2026-11-19: «вхід тримається, поки людина не вийде сама чи Google не відкличе доступ»;
ADR-0007 А «щотижневого повторного входу немає»). Сьогодні сесія живе 7 днів (`SESSION_MAX_AGE_S=604800`), і мама
щотижня проходила б шість кроків входу. Driven mode, frame — `.engine/architecture/feature/f7-sign-in.md`, S2. Вимірний
сигнал: тести; налаштування викладеної ревізії; прохід власника через 8+ днів (журнал).

## Premise verified
- `verify_session_cookie` відкидає cookie старше за `max_age_s` (`LoginExpired`), `iat` — у підписаному cookie; `_shell`
  (`GET /`) кличе лише `current_session`, cookie не оновлює — код (`access.py`, `http/app.py`).
- Chrome на Android обрізає `Max-Age` до 400 днів — `untested — common knowledge` (P-SESSION-LONG, RFC 6265bis).
- Refresh token Google у робочому режимі без перевірки не спливає за тиждень — ADR-0007 (P-SESSION-LONG). Але єдиний
  запис статусу — «External, Testing» (`docs/infra.md:10`, 2026-10-24), перемикання на «In production» ніде не записано
  (ADR-0007 «Наслідки» — дія власника, картка 701 закрита без неї); у режимі «Testing» Google обриває refresh token через
  7 днів, і перше питання про календар на 8-й день дасть 401 і екран Google. Статус видно лише в консолі власника
  (`console.cloud.google.com/auth/audience?project=pocket-lawyer-431614`, «Publishing status»): gcloud його не показує,
  у Сонька немає браузера з сесією власника (`~/sonko/done/2026-11-19-mamamemory-consent-status.md`). Код цього slice
  від статусу не залежить (той самий за обох): статус вирішує лише, чи J-4#AC-8 справджується самим slice — «In
  production»: так; «Testing»: ще й дія власника «Publish app» (ADR-0007 «Наслідки» — його рішення, не код). Тож питання
  власнику — до проходу на 8-й день, не до печатки; печатка й викладка йдуть, викладка нічого не погіршує (сесія 7 днів
  сьогодні). Через 8+ днів після проходу — пошук `LoginExpired` на будь-якому шляху і `NotSignedIn` на `/` у журналі.
- Налаштування Cloud Run: `SESSION_MAX_AGE_S=604800` на обох сервісах (записи Сонька 2026-11-06, 2026-11-18).

## Out of scope (deliberately)
- Сторінки входу — S1 sign-in-pages; вихід — S3 sign-out.
- Відкликаний Google доступ (`LoginExpired` з `google_credentials`) — як був: 401 на API, «Увійти» (J-4 1b, J-1 5c).
- Оновлення cookie на `/api/*` — лише на `GET /` (відкриття застосунку).

## Seam (contract)
- `access.RENEW_AFTER_S = 86400` ([тех]: оновлювати cookie сесії не частіше раз на добу; Q3).
- `access.renewed_session_cookie(cookie: str | None, now: datetime, *, key: str, max_age_s: int) -> str | None`: cookie
  чинне (`verify_session_cookie`) і старше за `RENEW_AFTER_S` — нове значення `session_cookie_value(sub, email, now)` з
  тими самими `sub` і `email`; молодше, нечинне, прострочене — `None` (нечинне не кидає — `None`).
- `_shell` (`GET /`): як було (`current_session` → 302 на вхід без сесії); коли `renewed_session_cookie` дав значення —
  відповідь несе `Set-Cookie` `mm_session` з ним і `Max-Age` = `session_max_age_s` (`_set_cookie`, ті самі прапорці).
- Викладка: `SESSION_MAX_AGE_S=34560000` (400 днів) на `mamamemory` і `mamamemory-walker` через `--update-env-vars` (рецепт
  walker-а з `--set-env-vars` уже несе `LOGIN_MAX_AGE_S=1800`, але й `SESSION_MAX_AGE_S=604800` — замінив би значення S2:
  Сонько міняє в рецепті лише `SESSION_MAX_AGE_S`); Сонько перевіряє значення.
- Does NOT do: змін `current_session`, `/api/*`, callback, walker-входу.

## Decisions (with WHY)
- Q1: Оновлення на `GET /`, не на кожному запиті. Чому: відкриття застосунку — те, що людина робить (PWA
  відкривається з `/`); менша поверхня — `current_session` і всі маршрути API не змінюються. Rejected: на кожному
  `/api/*` з тією ж межею раз на добу — найсильніше за: оновлює й без перезавантаження сторінки; але зміна кожного
  маршруту й `current_session`, а застосунок, лишений відкритим місяцями без перезавантаження, — рідкість.
- Q2: 400 днів, не «без строку». Чому: браузер довшого не тримає; людина, що відкриває застосунок хоч раз на 400 днів,
  сесії не губить (рішення 5); refresh token Google, не вживаний півроку, Google відкликає сам — це «Google відкличе
  доступ» (J-4 1b), не сесія. Rejected: cookie без `Max-Age` (сесійне) — найсильніше за: без строку; але браузер стирає
  його, коли закриває застосунок.
- Q3: Оновлення раз на добу, не на кожному `GET /`. Чому: так у рамці (f7 S2: «з чинною сесією старшою за добу
  ([тех])»); виграш малий (один підпис на відкриття), рамку не переграємо. Rejected: на кожному
  `GET /` — найсильніше за: простіше, без сталої, і cookie до викладки (`Max-Age` 7 днів) оновлюється вже на першому
  відкритті; але межа раз на добу коштує лише одноразового: cookie, молодше доби на першому відкритті після викладки й
  не відкрите знову з 1-го до 7-го дня, вимагатиме ще одного входу — прийнято (раз).
- Q4: Оновлення взагалі, не лише cookie на 400 днів. Чому: рамка («оновлення строку на `GET /`», f7 S2; J-4#AC-8
  «поки не вийде сама»), і cookie, видані до викладки з `Max-Age` 7 днів, без оновлення спливли б. Rejected: 400 днів без
  оновлення — найсильніше за: менше коду; але через 400 днів і для старих cookie вхід спливає.
- Прийнятий ризик (критик N8): cookie без серверного стану й з оновленням — скопійоване cookie не спливає, а вихід (S3)
  стирає лише своє. До S2 це тривало до 7 днів. Рішення — на S3 (`signed_out_at` акаунта проти `iat`), AUTONOMOUS.

## Hardest seams (test-confidence points — distinct from the contract Seam above)
- **Seam 1: оновлення** — `GET /` з cookie віком 2 доби → 200 і `Set-Cookie` `mm_session` з новим `iat` (= зараз), тими
  самими `sub`, `email`, `Max-Age` = `session_max_age_s`, `Secure; HttpOnly; SameSite=Lax`; віком рівно 86400 с — без
  оновлення; віком 1 година → 200 без
  `Set-Cookie` `mm_session`; без cookie чи з підробленим → 302 на вхід, як було, без `Set-Cookie` `mm_session`; cookie
  walker-а на сервісі без `WALKER_TOKEN`, віком 2 доби → 302, без `Set-Cookie`. J-4#AC-8: конфіг з
  `session_max_age_s=34560000`, cookie віком 8 днів → 200 (розмова), не 302; ланцюжком — вхід у T0, відкриття в T0+6 днів
  (оновлено), відкриття в T0+10 днів з `session_max_age_s` = 7 днів → 200 (сесія пережила свій перший строк). Ланцюжок —
  через `TestClient(app, base_url="https://testserver")` (оновлене cookie `Secure`, банка по http його не шле), годинник —
  `app.state.now`, cookie T0 — зі справжньої відповіді (не `cookies.set`, інакше в банці два `mm_session`), як `Rig` у
  `tests/test_auth_callback.py`.
- **Seam 2: `renewed_session_cookie`** — молодше за добу → `None`; старше → нове значення, `verify_session_cookie` його →
  ті самі `sub`, `email`, `iat` = зараз; прострочене (старше за `max_age_s`) → `None`; чужий підпис → `None` без винятку.

## Invariants (rules that hold for every input in the stated domain)
- **I1** — Оновлене cookie сесії завжди несе ті самі `sub` і `email`, що й старе, і ніколи не видається без чинного
  старого cookie.
  - Domain: будь-яке cookie (немає, підроблене, не JSON, без полів, прострочене, вік 0 — `max_age_s`), будь-який вік
    відносно `RENEW_AFTER_S`, акаунт walker-а теж.
  - Source: Seam; C10 (дані кожного — лише його). Оновлення cookie walker-а з чинного — поза Domain I2 walker-mode
    («видається лише на точний WALKER_TOKEN» — про перший видачу); запечатані тести walker-mode лишаються зеленими.
  - Broken by: оновлення з `sub` з іншого джерела; видача cookie на прострочене; оновлення підробленого.

## Exit criterion
- `pytest` зелений: Seam 1–2, `test_I1_…`; запечатані — зелені.
- Викладка Соньком: `SESSION_MAX_AGE_S=34560000` на обох сервісах — вхід тримається, поки людина не вийде сама
  (threshold owner-ratified)
- Сонько: `gcloud run services describe … | grep SESSION_MAX_AGE_S` на обох; `scripts/smoke_access_shell.py` —
  `SMOKE PASSED`.
- Власник: статус екрана згоди «In production» (або «Publish app») — картка на дошці до проходу на 8-й день.
- Через 8+ днів після входу власника — Сонько читає `private/google.updated_at` його акаунта (пишеться лише на
  callback) і бачить, що вхід старший за 8 днів; того дня власник відкриває застосунок і питає про календар; Сонько
  шукає `LoginExpired` на будь-якому шляху в журналі (P-SESSION-LONG). Крок 8-го дня — у картці проходу J-4.

## Deferred to later slices
- Відкликання скопійованого cookie після виходу: S2 робить сесію без строку (оновлення раз на добу), тож cookie,
  скопійоване з телефона, тепер живе, доки його відкривають (до S2 — до 7 днів); вихід (S3) стирає лише cookie свого
  браузера. Виграш S2: жодного читання сховища на кожен запит. Ціна на S3: `signed_out_at` акаунта, записаний на вихід,
  і `current_session` відкидає cookie з `iat` раніше за нього (читання акаунта на запит) — дизайн S3. Trigger:
  планування S3 sign-out (рядок у f7 S3; AUTONOMOUS у `escalations.md`).
- Оновлення на `/api/*` для застосунку, відкритого без перезавантаження понад 400 днів — trigger: `NotSignedIn` з 401 на
  `/api/*`, за яким `/auth/login`, у журналі.

## Open items requiring human decision (if any)
- Немає: рішення власника 5 (2026-11-19).

## Critic notes (non-blocking)
- Раунд 2 (cold-reader): REVISE — відкликання скопійованого cookie відкладено на S3 лише в «Decisions»: перенесено в
  «Deferred», рядок у f7 S3, AUTONOMOUS. Нотатки: рецепт walker-а (N2), ланцюжок через `Rig` і https (N3), Q3 з рамки
  (N4), Q4 без оновлення (N5), рівно 86400 с (N6), позитивне спостереження 8-го дня (N1).
- Раунд 1: PREMISE_PROBE — статус екрана згоди. Перевірка потребує людини (Сонько не може), тож за правилом «будуй те,
  що від неї не залежить»: код від статусу не залежить, статус перенесено з печатки на прохід власника (картка).
