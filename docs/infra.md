# Infrastructure — the operator's facts

Written by the operator; read by `/master-architect` at pre-flight, so the architect does not ask the
owner for what only the operator knows. Replace every `<…>` with the real value, or write «немає».

Записано зі слів власника 2026-10-24; ID проєкту дописує оператор (Сонько).

## Хмарний проєкт
Google Cloud, проєкт уже є. ID: pocket-lawyer-431614
Білінг: увімкнено (акаунт 010D67-7CE4F1-3B7AD3 / Pocket_lawyer); OAuth consent screen: налаштовано (External, Testing); проєкт: окремий (без Google Workspace / Cloud Identity організації).

## Регіон
europe-west3 (Франкфурт) — власник: «Регіон та Франкфурт підходить».

## Доступ для runner-а
немає. Runner у хмару не ходить; розгортання робить оператор (Сонько) — власник: «Якщо мова йде про деплой, то це просто передай Сонькові».

## Що вже розгорнуто
Підготовка F1 (Сонько, 2026-11-05 21:35 UTC, звіт `~/sonko/done/2026-11-05-mamamemory-f1-provisioning.md`):
- Firestore: `projects/pocket-lawyer-431614/databases/mamamemory`, `europe-west3`, `FIRESTORE_NATIVE`.
- Cloud Run: сервіс `mamamemory`, `europe-west3`, тимчасовий образ hello, min-instances 0, без автентифікації Cloud Run;
  адреса `https://mamamemory-2mfebgg56q-ey.a.run.app` (синонім `https://mamamemory-1017046526541.europe-west3.run.app`).
- Secret Manager: `mamamemory-session-key` (заповнено), `mamamemory-oauth-client-secret` (без значення — чекає клієнта OAuth).
- API увімкнено: calendar-json, tasks, firestore, run, secretmanager, aiplatform.
- Клієнт OAuth — немає: створюється лише в Cloud Console (власник). Мамин акаунт у Test users — немає (адреси не знає ніхто, крім власника).

## Акаунт користувачки
Мамин акаунт — звичайний Gmail (не Workspace) — власник: «мамин аккаунт, це звичайний Gmail».

## Траси реплік (F8 turn-trace)
- Кожна відповідь `POST /api/message` друкує один рядок `{"event": "turn", …}` (фраза, шлях рішення з входами кроків,
  виклики моделі, відповідь). Сховище журналу `mamamemory-turns` у europe-west3, строк 90 днів, sink з фільтром
  `resource.type="cloud_run_revision" AND resource.labels.service_name=("mamamemory" OR "mamamemory-walker") AND
  jsonPayload.event="turn"` (walker-сервіс — з 2026-11-20 17:48, F8 S4: траси тестового акаунта теж вивантажуються).
- Копія тих самих рядків 30 днів лишається в `_Default` (`global`, ADR-0005); вивантаження (F8 S4) читає лише
  `mamamemory-turns`.
- Вивантаження (F8 trace-candidates): `DAYS=7 [DRAFT=<message_id>,…] uv run python scripts/export_turns.py` — рядки
  `turn` за `DAYS` днів лише акаунтів переліку `evals/local/accounts.txt` (поза git; `walker` завжди, рядок
  `<id> <хто> <дата>`, `#` — коментар) пише в новий `evals/local/turns/turns-<UTC-мітка>.jsonl` (з `"flags"`), чернетки
  кандидатів і `DRAFT` — у новий `evals/local/drafts-<мітка>.jsonl` (`expect` null; агент дописує очікуване); інші
  акаунти — лише id і кількість рядків (`gcloud` для цього запиту завантажує їхні записи цілком і проєктує у своїй
  пам'яті — до процесу Python, файлів і виводу доходить лише `account`). Коди: 0; 1 — є траси акаунтів поза переліком (перед читанням переглянути
  доступ); 2 — `DAYS` чи перелік хибні; 3 — збій (файл з тією міткою вже є, gcloud), названо в підсумку. Непотрібну
  чернетку не видаляють, а лишають з `expect` null (видалена повернеться з наступним вивантаженням у вікні). Id власника
  в перелік: власник надсилає фразу-мітку, оператор читає лише `value(jsonPayload.account)` рядків з
  `jsonPayload.text` = ця фраза, агент пише рядок `<id> власник <дата>` (власник не впізнає `sub` Google).

## Прогін eval перед викладкою (F8 eval-run)
- Перед кожною викладкою, що змінює модель, підказку чи схему розбору, оператор запускає у фоні:
  `nohup sh -c 'GCP_PROJECT=pocket-lawyer-431614 VERTEX_LOCATION=eu uv run python scripts/eval_run.py; echo "exit $?"'
  > evals/local/eval-run.log 2>&1 &` і чекає на рядок `exit` у лозі (прогін ~25–30 хв). Кожен запит Сонькові на таку
  викладку містить цей крок (агент його пише).
- Датасет: `evals/*.jsonl` (посів, у git), `evals/local/*.jsonl` (з трас, поза git), корпус `evaluation.CORPUS`; кожен
  випадок 3 рази (`RUNS`), правильний — у більшості оцінених прогонів; збій моделі не оцінюється.
- Результати — `evals/local/results/<UTC-час>-<sha7>[-dirty][-unjudged].json`; база — найновіший файл без позначок;
  регресії бази переносяться, доки їх не виправлено чи не змінено `expect` у git.
- Коди: 0 — регресій і неоцінених немає; 1 — названо в підсумку, викладка чекає рішення агента; 2 — датасет чи
  `RUNS` хибні; 3 — прогін упав (база не читається — відкладіть названий файл з теки; інший виняток), підсумку немає.
