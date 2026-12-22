# Що відповіли справжні сервіси

Сюди картка дописує відповідь своєї проби — одним рядком:

`РРРР-ММ-ДД — команда — що відповів сервіс`

Лише коди, назви ресурсів, регіони, числа й так/ні — без змісту розмов, фраз, назв записів, тексту файлів, адрес, id акаунтів і токенів (docs/architecture.md, «Вивід `mm`»).

## Факти

- `2026-12-22 — uv run mm about --ready — Firestore admin get_database: база mamamemory-dev, locationId europe-west3, тип FIRESTORE_NATIVE; Cloud Storage: бакет pocket-lawyer-431614-mamamemory-dev-files є, location EUROPE-WEST3; Secret Manager: mamamemory-dev-session-key, mamamemory-oauth-client-secret, mamamemory-dev-account — читаються обліковими даними сервера через google.auth.default(), без окремих credentials (П2); код 0`
- `2026-12-22 — uv run mm store probe — Firestore у mamamemory-dev під accounts/probe-МІТКА/probe/check: set — час запису від сервера; get — записане; change транзакцією — n 1 → 2, перечитане збігається; delete — час видалення від сервера; get після delete — None; код 0`
- `2026-12-22 — uv run mm store probe --clean — list_documents у accounts: акаунтів-проб 0, документів 0 (проба прибирає за собою сама); код 0`
- `2026-12-22 — uv run mm store probe --file pyproject.toml — Cloud Storage у pocket-lawyer-431614-mamamemory-dev-files: upload_from_string у probe-МІТКА/m-… — об'єкт є, size 648, contentType application/octet-stream (у mimetypes .toml немає); get_blob + download_as_bytes — 648 байтів, sha256 і тип збігаються; той самий id під probe-МІТКА-x і неіснуючий id під своїм акаунтом — get_blob None в обох, відмова однакова; delete — get_blob після нього None; облікові дані сервера через google.auth.default() (П2); код 0`
- `2026-12-22 — uv run mm store probe --file src/mamamemory/web/static/icon-192.png — Cloud Storage у dev-бакеті: size 414, contentType image/png зберігся й повернувся, sha256 збігається, дві відмови однакові, об'єкт прибрано; код 0`
- `2026-12-22 — uv run mm signin probe — oauth2.googleapis.com/token (прямий requests.post, нинішній клієнт «Mama memory», redirect_uri — dev-адреса, code_verifier зі своєї mm_login) на код, якого Google не видавав: error invalid_grant → сторінка «Вхід не вдався…», mm_login знято; з чужим state — та сама сторінка без запиту до Google, mm_login лишився; код 0`
- `2026-12-22 — uv run mm whoami — оновлення доступу Google (refresh_token акаунта власника в dev-базі, нинішній клієнт) прийнято: «діє за акаунт власника»; код 0`
