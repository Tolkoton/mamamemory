# Запит 2 Сонькові: dev-сервіс `mamamemory-dev` — викладка, розклад, TTL у dev-базі, звірка cookie

Картка 11 «ops: dev-сервіс — Dockerfile і запит 2 Сонькові». Джерело: `docs/architecture.md` — 2.11 «Сервер»
(Cloud Run), 2.13 «Пульт», 3.2 (`expire_at` і TTL), 6.2, 7.2, розділ 8 «Що чекає на Сонька чи власника і коли»
п. 3, 9.1 ризик 21, 9.2 П12, П18; `docs/essence.md` — E-08, уроки 42, 43.

Мами це не зачіпає: живого сервісу `mamamemory`, бази `mamamemory` і бакета `pocket-lawyer-431614-mamamemory-files`
не чіпати. Усе нижче — лише dev: сервіс `mamamemory-dev`, база `mamamemory-dev`, секрет `mamamemory-dev-session-key`.

## На яких словах власника

Окремого слова власника запит не потребує:

- «…але його АУС ти можеш взяти.» [власник, 2026-12-19]
- «Якщо мова йде про деплой, то це просто передай Сонькові.» [власник, 2026-10-24]

## Де код

- Тека проєкту: `/home/lao/projects/mamamemory`; origin — `git@github.com:Tolkoton/mamamemory.git`.
- Гілка slice: та гілка `feature/…` на origin, у яку engine останньою відправив commit; нині —
  `feature/vkhid-i-porozhnii-ekran` (engine відправляє її на origin при здачі картки 11).
- Образ: `/home/lao/projects/mamamemory/Dockerfile` (у збірку йдуть лише `pyproject.toml`, `uv.lock`, `src/` —
  `/home/lao/projects/mamamemory/.dockerignore`).
- Значення змінних: `/home/lao/projects/mamamemory/deploy/dev.toml`, таблиця `[env]` і `[secrets]`.

## Що зробити

### (а) Створити й викласти `mamamemory-dev` — лише з чистої закоміченої гілки, не з робочого дерева

Тека проєкту — робоче дерево карток, у ньому бувають незакомічені зміни (урок 42): з неї не викладати.

1. Окремий клон гілки (тека поза текою проєкту, наприклад `~/sonko/mamamemory-dev-deploy`):
   `git -C /home/lao/projects/mamamemory fetch origin` і
   `git -C /home/lao/projects/mamamemory worktree add --detach КЛОН origin/feature/vkhid-i-porozhnii-ekran`
   (наступного разу — `git -C КЛОН checkout --detach origin/ГІЛКА` після `fetch`). `git -C КЛОН status --short` —
   порожньо.
2. Викладка:

   ```
   gcloud run deploy mamamemory-dev --source КЛОН --project pocket-lawyer-431614 --region europe-west3 \
     --min-instances 0 --timeout 60 --no-allow-unauthenticated \
     --set-env-vars ЗМІННІ \
     --set-secrets SESSION_KEY=mamamemory-dev-session-key:latest,OAUTH_CLIENT_SECRET=mamamemory-oauth-client-secret:latest
   ```

   `ЗМІННІ` — усі пари `НАЗВА=значення` з таблиці `[env]` файла `/home/lao/projects/mamamemory/deploy/dev.toml`
   дослівно, через кому: `GCP_PROJECT`, `FIRESTORE_DATABASE` (`mamamemory-dev`), `FILES_BUCKET`
   (`pocket-lawyer-431614-mamamemory-dev-files`), `REGION`, `VERTEX_LOCATION`, `TTS_ENDPOINT`, `SESSION_MAX_AGE_S`,
   `LOGIN_MAX_AGE_S`, `REQUEST_TIMEOUT_S`, `CALL_TIMEOUT_S`, `OAUTH_CLIENT_ID` (нинішній клієнт «Mama memory», другого
   немає) і `BASE_URL` (адреса `mamamemory-dev`). Секретів у змінні не писати — лише `--set-secrets`, як вище.
   Service account сервісу — default compute, як у живого (запит 0 дав йому читання dev-секретів і доступ до
   dev-бакета); окремого не створювати.
3. Адреса, яку дав `gcloud`, має збігтися з `BASE_URL` у `deploy/dev.toml`
   (`https://mamamemory-dev-1017046526541.europe-west3.run.app`). Не збіглася — нічого не міняти, повернути обидві.
4. **Пізніші зміни змінних — лише `--update-env-vars`** (`--set-env-vars` затирає решту, урок 43). Повторні викладки
   з розкладу (б) змінних не передають — вони лишаються зі створення.
5. Після кожної викладки звірити, що digest образу змінився (урок 42):
   `gcloud run revisions describe РЕВІЗІЯ --project pocket-lawyer-431614 --region europe-west3 --format='value(status.imageDigest)'`
   для нової й попередньої ревізії (`gcloud run revisions list --service mamamemory-dev --region europe-west3`).
   Той самий digest після нового commit — викладка не вдалася, повернути це.

### (б) Розклад на сервері: після кожного push гілки slice — та сама викладка

Розклад (cron на цьому сервері, як зручніше) дивиться на origin: коли в гілці slice з'явився новий commit — `fetch`,
клон на цей commit (чистий, як у (а) 1), викладка (а) 2 **без** `--set-env-vars` і `--set-secrets`, звірка digest
(а) 5. Нового commit немає — нічого не робить. Журнал розкладу (час, commit, ревізія, digest змінився так/ні) — у
`~/sonko/`, не в теці проєкту. Нова гілка slice (`feature/…`, у яку engine почав відправляти) — та сама викладка з
неї. Тека проєкту для викладки не береться ніколи.

### (в) TTL за `expire_at` — лише в базі `mamamemory-dev` (П12)

Для кожної з трьох груп колекцій `talks`, `turns`, `questions`:

```
gcloud firestore fields ttls update expire_at --collection-group=ГРУПА --enable-ttl --database=mamamemory-dev --project pocket-lawyer-431614
```

У базі `mamamemory` (продукція) TTL **не вмикати**: там це автоматичне видалення змісту маминих розмов, і воно чекає
окремого слова власника (картка 36).

### (г) Звірка cookie: новий код приймає cookie старого коду на dev-ключі (П18)

1. Ключ байт у байт — у файл, не підстановкою команди в shell (вона зрізає кінцевий перенос рядка):
   `gcloud secrets versions access latest --secret=mamamemory-dev-session-key --project pocket-lawyer-431614 --out-file=ФАЙЛ`
   (`ФАЙЛ` — поза текою проєкту, права 600).
2. Окремий клон старої гілки:
   `git -C /home/lao/projects/mamamemory worktree add --detach СТАРИЙ_КЛОН backup/before-rewrite-2026-12-17`.
3. У `СТАРИЙ_КЛОН` старим кодом (`src/mamamemory/access.py`, функція `session_cookie_value(sub, email, now, key=…)`)
   видати cookie для вигаданого акаунта, без справжньої адреси; ключ — вміст `ФАЙЛ` без обрізання:

   ```
   uv run python -c "import sys; from datetime import UTC, datetime; from mamamemory.access import session_cookie_value; key = open(sys.argv[1], encoding='utf-8', newline='').read(); print(session_cookie_value('dev-probe-cookie', 'probe@example.invalid', datetime.now(UTC), key=key))" ФАЙЛ
   ```

4. У теці проєкту: `cd /home/lao/projects/mamamemory && uv run mm signin accepts КУКА` — має бути «приймаю».
   Cookie нікуди не записувати й у відповідь не вставляти.
5. `ФАЙЛ` видалити; `git -C /home/lao/projects/mamamemory worktree remove СТАРИЙ_КЛОН`.

### (ґ) Дозвіл на виклик закритого сервісу

`uv run mm smoke --at dev` бере токен ідентичності з облікових даних, якими `uv run mm` користується на цьому сервері
(Application Default Credentials; на VM — її service account). Цей service account дістає `roles/run.invoker` лише на
`mamamemory-dev`:

```
gcloud run services add-iam-policy-binding mamamemory-dev --project pocket-lawyer-431614 --region europe-west3 \
  --member=serviceAccount:SERVICE_ACCOUNT_СЕРВЕРА --role=roles/run.invoker
```

Без нього smoke дістає 403. Ні на живому сервісі `mamamemory`, ні на проєкті роль не давати. Адресу service account
у відповідь не писати.

## Що вважати успіхом

- `cd /home/lao/projects/mamamemory && uv run mm smoke --at dev` — код виходу 0, і рядки `GET …` ті самі, що в
  `uv run mm smoke --local` (302 на `/` з `Location: /auth/login`, 401 на `/api/open`, 200 на manifest, `/privacy` і
  значки, 404 на `/docs`, `/redoc`, `/openapi.json`; останній рядок «усі коди ті, що чекали»). Відрізняються лише рядки
  «сервер: …» і «токен ідентичності: є …».
- (а) 3: адреса збіглася з `BASE_URL`; (а) 5: digest нової ревізії інший, ніж попередньої (на створенні — просто є).
- (б): розклад стоїть; назвати, де він і де його журнал.
- (в): `gcloud firestore fields ttls list --database=mamamemory-dev --project pocket-lawyer-431614` — `expire_at`
  увімкнено на `talks`, `turns`, `questions`, і більше ніде.
- (г): «приймаю»; `ФАЙЛ` видалено.

Входу через Google на dev-сервісі немає (Google повертає лише на живу адресу) — запит його не обіцяє, і його не
перевіряти.

Якщо щось не так — нічого не обходити й не виправляти в коді, повернути вивід.

## Що повернути

Вивід `uv run mm smoke --at dev` і код виходу; адресу сервісу; назви й digest ревізій (нової й попередньої); де
розклад і його журнал; вивід `ttls list`; рядок відповіді `mm signin accepts` (без cookie). Без ключів, токенів,
cookie й адрес пошти. Відповідь — у `/home/lao/projects/mamamemory/docs/answers.md`, розділ «Що відповів оператор»,
`### <дата> — запит 2: dev-сервіс (виконано)`; закомітити лише цей файл у поточну гілку теки проєкту.
