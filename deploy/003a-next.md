# Запит 3а Сонькові: новий код у живий сервіс `mamamemory` — без трафіку, з тегом `next`

Картка 36 «ops: перемикання й повернення — три запити Сонькові». Джерело: `docs/architecture.md` — правило переходу
на початку розділу 7, 7.3 п. 1, «Спільні домовленості» («Налаштування»), 2.11, 6.2, 9.1 ризики 7 і 12, розділ 8
рядок 36 і «Що чекає на Сонька чи власника» п. 5; `docs/essence.md` — §6.2 «Рецепт викладки», §6.3, уроки 42 і 43.

Мама цього не помічає: трафік лишається 100 % на `mamamemory-00082-bc5`. Ревізія з тегом `next` — лише для
`mm smoke`; адреси повернення для неї в клієнті входу немає, входу на ній немає.

## На яких словах власника

Окремого слова власника запит не потребує (технічна викладка без трафіку, розділ 8 «Що чекає на Сонька чи власника»
п. 5):

- «Якщо мова йде про деплой, то це просто передай Сонькові.» [власник, 2026-10-24]
- «Так само і ті всі рішення ми вже приймали. Там ж є документи.» [власник, 2026-12-19]

## Що викладати

- ТЕКА — `/home/lao/projects/mamamemory`.
- ХЕШ — `267a9c5e68cbd557251d2bcfe6380ba1806ba3d1` (commit, на якому сесія картки 36 звірила `mm smoke --local` і
  `python3 -m check`; дерево було чисте). Викласти можна **лише його**.
- ПРОЄКТ — `pocket-lawyer-431614` (`GCP_PROJECT` з `/home/lao/projects/mamamemory/deploy/dev.toml`); регіон
  `europe-west3`. Кожна команда `gcloud` нижче — з `--region europe-west3 --project pocket-lawyer-431614` (де
  команда регіону не має — лише `--project`).

## Що зробити

1. **Умова.** ХЕШ уже в головній гілці:
   `git -C /home/lao/projects/mamamemory merge-base --is-ancestor 267a9c5e68cbd557251d2bcfe6380ba1806ba3d1 unattended/work`
   — код 0. Інший код — нічого не викладати, відповісти «ХЕШ ще не в `unattended/work`» і зупинитись.
2. **Чиста копія — не тека проєкту** (урок 42: у ній бувають незакомічені зміни карток):
   `git -C /home/lao/projects/mamamemory worktree add --detach /tmp/mamamemory-267a9c5e68cbd557251d2bcfe6380ba1806ba3d1 267a9c5e68cbd557251d2bcfe6380ba1806ba3d1`;
   `git -C /tmp/mamamemory-267a9c5e68cbd557251d2bcfe6380ba1806ba3d1 status --short` — порожньо. Копію лишити: запит
   3б бере образ, а не дерево.
3. **Стан до викладки** — записати для звірки:
   `gcloud run services describe mamamemory --region europe-west3 --project pocket-lawyer-431614 --format='value(status.traffic)'`
   — 100 % на `mamamemory-00082-bc5`;
   `gcloud run revisions describe mamamemory-00082-bc5 --region europe-west3 --project pocket-lawyer-431614 --format='yaml(spec.containers[0].env,status.imageDigest)'`
   — список змінних і digest старої ревізії.
4. **Викладка без трафіку:**

   ```
   gcloud run deploy mamamemory --source /tmp/mamamemory-267a9c5e68cbd557251d2bcfe6380ba1806ba3d1 \
     --no-traffic --tag next --min-instances 0 --quiet \
     --region europe-west3 --project pocket-lawyer-431614
   ```

   Без `--update-env-vars`, без `--set-env-vars`, без `--set-secrets`: змінні й секрети ревізія бере з
   `mamamemory-00082-bc5` (ті самі назви й значення, включно з `BASE_URL`) — міняється лише образ. `--min-instances 0`
   — інакше ревізія з тегом тримала б другий теплий екземпляр. Секретів не змінювати. Якщо колись знадобиться змінити
   змінну — лише `--update-env-vars`, ніколи `--set-env-vars` (урок 43); у цьому запиті змінних не міняють.
5. **Звірка ревізії** (НОВА_NEXT — ревізія, яку дав крок 4):
   `gcloud run revisions describe НОВА_NEXT --region europe-west3 --project pocket-lawyer-431614 --format='yaml(spec.containers[0].env,status.imageDigest)'`
   проти кроку 3: ті самі назви змінних і ті самі значення, включно з `BASE_URL`; ті самі секрети (назва секрету й
   версія, значень не читати); digest **новий**. Той самий digest або інша змінна — трафіку не чіпати, відповісти,
   що саме не так (урок 42).
6. **`mm smoke` на адресі `next`.** ОСНОВНА — значення
   `gcloud run services describe mamamemory --region europe-west3 --project pocket-lawyer-431614 --format='value(status.url)'`;
   АДРЕСА_NEXT — `https://next---` і хост з ОСНОВНОЇ (та сама адреса стоїть у `status.traffic` біля тегу `next`).
   У ТЕКА, з профілем за замовчуванням (без `MM_PROFILE`):
   `cd /home/lao/projects/mamamemory && uv run mm smoke --at АДРЕСА_NEXT`.
   `mm smoke` шле ще й токен ідентичності dev-адреси; живий сервіс відкритий без входу, код продукту цей заголовок не
   читає. Якщо кожен рядок — 401 чи 403 від самого Cloud Run, нічого не обходити: повернути вивід.

## Що вважати успіхом

- `status.traffic` після викладки — 100 % на `mamamemory-00082-bc5`, у `next` — 0 %;
- крок 5: змінні й секрети ті самі, що в `mamamemory-00082-bc5`, digest новий;
- `uv run mm smoke --at АДРЕСА_NEXT` — код 0: `GET /` 302 з `Location: /auth/login`, `GET /api/open` 401, manifest
  200 зі `start_url` і значками, `/static/*` і `/privacy` 200, `Cache-Control` — `no-cache, no-store` на `/` і
  `no-cache` на решті, 404 на `/docs`, `/redoc`, `/openapi.json`; останній рядок «усі коди ті, що чекали».

Червоне — трафіку не чіпати (він і так на `mamamemory-00082-bc5`), нічого не виправляти, повернути вивід. Мама цього
не відчуває.

**Далі нічого не робити:** запит 3б (`deploy/003b-traffic.md`) чекає слова власника «перемикай». Відповісти й
зупинитись.

## Що повернути

ХЕШ; назву ревізії `next` і повну назву образу з digest (`…/cloud-run-source-deploy/mamamemory@sha256:…`) — її бере
запит 3б; digest `mamamemory-00082-bc5`; список назв змінних і секретів обох ревізій зі «збігається так/ні» для
кожної; вивід `status.traffic`; повний вивід `uv run mm smoke --at АДРЕСА_NEXT` і код виходу. Без ключів, токенів,
cookie й адрес пошти. Відповідь — у `/home/lao/projects/mamamemory/docs/answers.md`, розділ «Що відповів оператор»,
`### <дата> — запит 3а: новий код без трафіку (виконано)`; закомітити лише цей файл у поточну гілку теки проєкту.
