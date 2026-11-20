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
