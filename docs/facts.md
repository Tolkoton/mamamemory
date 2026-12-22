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
- `2026-12-22 — uv run mm model ask "привіт МІТКА" — Vertex AI location eu, gemini-4-hydrogen, thinking_level LOW, без інструкції й інструментів: відповів текстом за 2,5 с; токени — вхід 39, вихід 14, роздуми 182 (П1: модель розмови чинна); код 0`
- `2026-12-22 — uv run mm model read poc/out/poc1-images/c02-0.png — gemini-3.5-flash-lite у eu читає PNG 43003 байти як gs:// з dev-бакета (Part.from_uri, response_json_schema): 1,8 с, 256 знаків; опис 0,7 с, 81 знак; об'єкт прибрано; код 0`
- `2026-12-22 — uv run mm model read samples/owner-01.jpg — JPEG 2485318 байтів як gs://: читання 1,5 с, 18 знаків; опис 0,8 с, 46 знаків; об'єкт прибрано (П3, без змісту); код 0`
- `2026-12-22 — uv run mm model read samples/owner-03.jpg — JPEG 1807573 байти як gs://: читання 1,5 с, 109 знаків; опис 0,7 с, 66 знаків; об'єкт прибрано (П3, без змісту); код 0`
- `2026-12-22 — uv run mm model read samples/owner-02.pdf — PDF 1845720 байтів як gs://: читання 3,8 с, 2672 знаки; опис 0,8 с, 53 знаки; об'єкт прибрано (П3, без змісту); код 0`
- `2026-12-22 — П1 (виклик оголошеної функції) — uv run mm say "що ти вмієш?" тричі, щоразу нова розмова — gemini-4-hydrogen у eu, thinking_level LOW, оголошено один інструмент guide: усі 3 з 3 першим кроком кличуть guide, другим — текст; хід 12,0 / 3,8 / 3,7 с (крок 1 — 1,4 / 1,3 / 1,4 с; крок 2 — 9,2 / 1,3 / 1,1 с); токени за хід — вхід 788 / 780 / 783, вихід 46 / 70 / 69, роздуми 125 / 104 / 105; код 0`
- `2026-12-22 — П9 (перша й дванадцята фраза) — uv run mm say "фраза N МІТКА" --talk Т2, N = 1…12, одна розмова, історія з попередніх ходів, інструмент лише guide (не кликали): перша — хід 2,8 с, вхід 336 токенів; дванадцята — хід 3,5 с, вхід 1060 токенів; вхід росте ≈ 66 токенів на хід; найдовший хід — восьмий, 12,3 с (сам виклик моделі 11,0 с); 17 інструментів ще немає; код 0 усіх 12`
