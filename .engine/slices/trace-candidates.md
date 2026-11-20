# Slice trace-candidates — the operator exports the owner's traces, marks candidates and drafts cases (F8 S4) — planning artifact

## Goal
Одна команда оператора вивантажує траси `turn` за N днів лише зі сховища `mamamemory-turns` і лише акаунтів переліку
(фільтр у самому запиті журналу) у файл на цій машині поза git; будь-який інший акаунт у вікні — лише id і кількість
рядків, жодного його рядка, код ≠ 0 з нагадуванням про перегляд доступу; позначає кандидатів (крім `walker`) і для
кожного — і для названих оператором повідомлень — пише чернетку випадку з входом кроку, що вирішив, яку `dataset.load`
читає (F8 AC-2, AC-3; `.engine/architecture/feature/f8-eval.md`, S4). Власник 2026-11-20: «Траси можеш читати. Там поки
що маминих нема, тільки мої, так що цілком можеш читати, а там, якщо будемо подумати про якийсь продакшн, то будемо
різати». Driven mode. Вимірний сигнал: тести; вивантаження Сонька за 7 днів пише файли й чернетки, які читає
`dataset.load`.

## Premise verified
- Рядок траси (turn-trace, запечатано): `{"event": "turn", "at", "revision", "account", "conversation", "message_id",
  "text", "path": [{"step", "input", "result"}], "context_cut", "intent", "tools", "reply": {"text", "kind"}, "calls":
  [{"type", "model", "seconds", "outcome"}], "seconds", "error"}`; `input` — лише в `route` (`reply_to` — `{"id", "kind"}`
  (`trace._jsonable`; справжні рядки) чи null, `titles`, `asked`), `loop` (`memory`, `exchanges`, `zone`, `now`) і
  `short` «коли» (`draft`, `zone`, `now`); `now` — ISO UTC; `calls[].type` — `tools`, `route`, `parse_task`,
  `parse_when`…; понад 64 КБ — `input` null, `context_cut` true —
  `trace.emit`, код. `account` — `sub` Google (`http/app.py:127`, лише цифри), тестовий — `"walker"`
  (`walker.WALKER_ACCOUNT`). Клієнт після обриву мережі шле те саме тіло з тим самим `message_id`
  (`web/message.js:41-58`), а сервер пише трасу на кожен POST — тож два рядки можуть мати один `message_id` — код
  (критик раунду 1).
- Sink `mamamemory-turns` пише рядки сервісу `mamamemory` (з 2026-11-20 17:48 — і `mamamemory-walker`) у сховище
  europe-west3, 90 днів —
  `~/sonko/done/2026-11-20-mamamemory-turn-trace-deploy.md`. Траси walker-а (сервіс `mamamemory-walker`) — лише в
  `_Default` (той самий звіт, крок перевірки).
- `gcloud logging read FILTER --bucket=mamamemory-turns --location=europe-west3 --view=_AllLogs` з `--format=json` і з
  `--format='value(jsonPayload.account)'` приймається сховищем (код 0) — проба
  `~/sonko/done/2026-11-20-mamamemory-probe-turns-bucket.md`; записів 0: sink брав лише сервіс `mamamemory`, а реплік
  там після 16:24 не було. Sink розширено на `mamamemory-walker` (рішення агента, AUTONOMOUS — за F8 траси `walker`
  вивантажуються, не як кандидати) і три репліки walker-а — `~/sonko/done/2026-11-20-mamamemory-turns-sink-walker.md`:
  фільтр оновлено, 8 рядків `turn` акаунта `walker` у сховищі, обидві форми читання — код 0 (`8 walker`) — `verified`
  (runtime, 2026-11-20 18:00). Справжні рядки — `evals/local/turns/probe-2026-11-20.json` (поза git): `route` —
  `reply_to` `{"id", "kind"}`; [loop(none), which(asked)] на «видали його»; [short(when)] на «завтра о дев'ятій»; [loop,
  route] з двома `ServerError` циклу і `route` ok; запис `gcloud` — `{insertId, jsonPayload, labels, logName, …}`.
- Тексти відповідей: «Не зрозуміла…» (`assistant.CANNOT_TEXT`, `recent.WHICH_TEXT`, `planning.NOT_UNDERSTOOD`,
  `NOT_UNDERSTOOD_EDIT`, `cases.NOT_UNDERSTOOD`, `NOT_WHAT`, `NOT_WHERE`), «Не вдалося…» (7 місць `src`) — код.
- Час запису журналу — кінець запиту, `at` — його початок (у пробі `timestamp` − `at` = `seconds`), а `gcloud` дає
  записи від нового часу запису до старого: повільна перша спроба й швидкий повтор клієнта з тим самим `message_id`
  йдуть у списку не в порядку `at` (cold-reader 3) — дані проби.

## Out of scope (deliberately)
- Маскування й доступ до маминих трас (Deferred F8); траси `_Default` і walker-сервісу.
- Прогін випадків (S3); дописування `expect` — робота агента над чернетками, не код.
- BigQuery, екрани трас.

## Seam (contract)
- Новий модуль `mamamemory.trace_export` (сервер його не імпортує; залежить від стандартної бібліотеки,
  `mamamemory.dataset` і `mamamemory.walker.WALKER_ACCOUNT`):
  - `read_accounts(path: Path) -> list[str]` — перелік акаунтів: `walker` завжди, плюс id з файлу (`<id> <хто> …`
    рядок, `#` — коментар, порожні пропущено); файлу немає — лише `walker`; перше слово рядка не `[0-9]+` і не
    `walker` — `ExportError` з місцем (`файл:рядок`).
  - `turns_filter(accounts: Sequence[str], since: datetime) -> str` — рівно `jsonPayload.event="turn" AND
    timestamp>="<since ISO UTC>" AND jsonPayload.account=("<a>" OR "<b>" …)` (id у порядку переліку; лапки й `\` в id
    екрановано).
  - `others_filter(accounts, since) -> str` — те саме з `NOT jsonPayload.account=(…)`. Обидва фільтри мають
    `timestamp>=`: без нього `gcloud` читає лише 1 день (`--freshness` за замовчуванням).
  - `gcloud_args(filter: str, form: str) -> list[str]` — `["gcloud", "logging", "read", filter,
    "--bucket=mamamemory-turns", "--location=europe-west3", "--view=_AllLogs", "--project=pocket-lawyer-431614",
    f"--format={form}"]` — без `--freshness` і `--limit`.
  - `flags(turns: Sequence[dict]) -> list[list[str]]` — для кожного рядка (у порядку входу): `walker` — `[]`;
    інакше з `"not_understood"` (`reply.text` починається з «Не зрозуміла»), `"failed"` (з «Не вдалося»), `"model_error"`
    (для якогось `type` останній виклик цього типу має `outcome` ≠ `"ok"`, або `error` не null: повтор після 5xx, що
    вдався, — не збій; цикл, що впав і віддав фразу маршрутизатору, — збій), `"slow"` (`seconds` > 15 — межа виклику, Build parameters F8),
    `"repeat"` (відповідь — питання: `reply.kind` не з `card`, `documents`, `choices`, `text` — `http/app.py::_reply_kind`
    дає вид питання, а `plan` — пропозиція «Записати?»; і попередній за
    `at` рядок тієї самої `conversation` має той самий `reply.text`; `conversation` null — ніколи — «повтор того самого
    питання» Goal F8; попередній рядок з тим самим `message_id` — повтор клієнта, не повтор питання); кандидат —
    непорожні. Порядок — лише за `at` (рівні `at` — за `message_id`), ніколи за порядком, у якому їх дав `read_turns`.
  - `draft(turn: dict) -> Case | str` — чернетка з кроку, що вирішив, або причина, чому її немає: останній крок
    `path` з `step` `route`, `loop` чи `short` з непорожнім `input`; `context_cut` — «context_cut»; такого кроку немає —
    «немає кроку з входом». Вид: `route` → `route` (`reply_to` —
    `{"kind", "id"}` з траси чи null; `titles`; `asked`), `loop` → `loop` (вхід як є), `short` → `when` (вхід як є);
    `id` — `trace-<message_id>`, `phrase` — `text`, `expect` null, `source` — `trace:<message_id>`; форма — через
    `dataset.parse` (хибна — «форма: <текст DatasetError>»).
  - `main(root: Path, environ: Mapping[str, str], read_turns: Callable[[str], list[dict]], read_ids: Callable[[str],
    list[str]], clock: Callable[[], datetime], say: Callable[[str], None]) -> int`:
    - `DAYS` (7) і `DRAFT` (id повідомлень через кому, необов'язково) з `environ`; `DAYS` не ціле ≥ 1 — 2.
    - перелік — `read_accounts(root/evals/local/accounts.txt)`; `ExportError` — 2.
    - спершу `read_ids(others_filter(…))` → кожен інший id з кількістю рядків через `say`, без жодного іншого поля.
    - `read_turns(turns_filter(…))` → рядки (`jsonPayload` записів); рядок акаунта поза переліком (запит не мав би
      його дати) — не пишеться й не друкується, лише його `account` додається до інших.
    - чернетки — для кожного кандидата й кожного повідомлення `DRAFT`, по одній на `message_id` — з рядка з
      найранішим `at` (перша спроба: те, що людина сказала першим, і вхід, з яким сервер вирішував уперше; решта —
      «уже є»), крім id, що вже є в будь-якому `root/evals/local/*.jsonl` (`dataset.load(local_paths(root))`);
      id з `DRAFT`, якого немає серед прочитаних рядків, — `say` «DRAFT <id>: немає у вивантаженні».
    - пише нові файли, з міткою запуску `<YYYYMMDDTHHMMSSZ>` (`clock()` UTC): `root/evals/local/turns/turns-<мітка>.jsonl`
      (рядок траси + `"flags"`) і, коли є нові чернетки, `root/evals/local/drafts-<мітка>.jsonl`; кожен — атомарно і
      без перезапису: тимчасовий файл і `os.link` на назву (наявна назва — `say` і код 3, тимчасовий прибрано); наявних
      файлів не змінює й не видаляє.
    - друкує: рядків за акаунтами, кандидатів за позначками, чернеток нових і пропущених (з причиною: немає кроку з
      входом, `context_cut`, форма, уже є), шляхи файлів; рядок акаунта поза переліком — лише `account` і кількість.
    - повертає 1, коли є інший акаунт (з рядком «Є траси акаунтів поза переліком — перед читанням переглянути доступ
      (F8 Deferred: маскування)»), інакше 0; будь-який інший виняток — `say` клас і текст, 3.
- `scripts/export_turns.py` — один рядок зв'язування: `sys.exit(trace_export.main(REPO, os.environ, _turns, _ids,
  lambda: datetime.now(UTC), print))`; `_turns(filter)` — `subprocess` з `gcloud_args(filter, "json")` →
  `jsonPayload` кожного запису; `_ids(filter)` — з `gcloud_args(filter, "value(jsonPayload.account)")` → рядки; код
  gcloud ≠ 0 — виняток.
- `docs/infra.md`: рядок — команда вивантаження (`DAYS=7 [DRAFT=<message_id>,…] uv run python
  scripts/export_turns.py`), що вона пише й коди 0/1/2/3; непотрібну чернетку не видаляють, а лишають з `expect` null
  (видалена повернеться з наступним вивантаженням у вікні); файл переліку `evals/local/accounts.txt` (поза git); як id власника потрапляє в перелік: власник надсилає
  фразу-мітку, оператор читає лише `value(jsonPayload.account)` рядків з `jsonPayload.text` = ця фраза, агент пише
  рядок `<id> власник <дата>` (власник не впізнає `sub` Google).
- Does NOT do: читання `_Default`; запису поза `root/evals/local/`; жодного рядка акаунта поза переліком; змін датасету
  в git.

## Decisions (with WHY)
- Q1: Перелік — файл `evals/local/accounts.txt` поза git, `walker` — завжди. Чому: `sub` власника — персональний id, у
  git не потрібен; перелік змінює агент на слово власника (нове слово — новий рядок з датою). Rejected: змінна
  середовища в запиті оператора — найсильніше за: без файлу; але перелік тоді живе лише в запитах Сонькові й
  розходиться між ними.
- Q2: Траси — у `evals/local/turns/`, чернетки — у `evals/local/drafts-<дата>.jsonl`. Чому: `dataset.local_paths` читає
  лише `evals/local/*.jsonl` як випадки, тож рядок траси там зламав би `load`; чернетки — випадки (`expect` null), їх
  читає `load`, а прогін S3 пропускає, доки агент не допише `expect`. Rejected: один файл трас з чернетками всередині —
  найсильніше за: одне місце; але `load` не читає рядків траси.
- Q3: Інший акаунт — окремий запит лише id (`value(jsonPayload.account)`), до запиту рядків. Чому: AC-2 — «не пише
  жодного його рядка»; запит рядків з фільтром переліку їх не повертає взагалі; перевірка після читання — друга лінія.
  `gcloud` і для запиту id завантажує записи цілком і проєктує їх у своїй пам'яті — рядки іншого акаунта не доходять
  лише до процесу Python, файлів і виводу, який читає агент (так і в `docs/infra.md`). Rejected: один запит усього й
  відсіювання в Python — найсильніше за: один виклик; але тоді рядки маминих трас доходять до коду скрипта, і одна
  помилка відсіювання пише їх у файл.
- Q4: Чернетка — з останнього кроку з входом. Чому: це крок, що дав відповідь (`route` після відмови «коли» чи
  циклу; `loop`, після якого «котру саме?» — детерміноване продовження без моделі). Rejected: перший крок — найсильніше
  за: «коли»-відповідь, відмовлена моделлю, — теж рішення; але відповідь людині дав наступний крок, і тракер F8 вимагає
  випадок `route` для не-відповіді під «коли».
- Q6: Новий файл на кожен запуск, наявні не чіпаються; одна чернетка на `message_id`. Чому: агент дописує `expect`
  у файлах чернеток, тож перезапис файлу дня зітер би його роботу; повтор клієнта дає два рядки з одним `message_id`, і
  дві чернетки з одним id зупинили б `dataset.load` і S3 (критик раунду 1, B1). Rejected: дописування до файлу дня —
  найсильніше за: менше файлів; але файл з `expect` агента тоді змінює скрипт, і запис уже не атомарний для наявних
  рядків.
- Q5: «Повільно» — `seconds` > 15. Чому: межа одного виклику моделі сервера (Build parameters F8, `CALL_TIMEOUT_S`) —
  репліка довша за межу одного виклику, хай і з кількох нормальних викликів, уже довга для людини; у справжніх рядках
  понад 15 с — лише дві репліки з `ServerError` (15,1 і 25,0 с). Поріг внутрішній і оборотний — технічний (AUTONOMOUS).
  Rejected: p90 вивантаження — найсильніше за: відносний
  поріг; але на малому вивантаженні p90 — випадкова репліка.

## Hardest seams (test-confidence points — distinct from the contract Seam above)
- **Seam 1: жодного рядка іншого акаунта.** Фейкові `read_turns`/`read_ids`: фільтр рядків — рівно рядок із Seam
  (не `:` замість `=`, кожен id переліку і жодного іншого), обидва фільтри мають `timestamp>=`, `gcloud_args` — без `--freshness` і `--limit`; `read_ids` дає
  інший id — `say` має лише id і кількість, код 1; `read_turns`, що всупереч фільтру повертає рядок іншого акаунта, —
  ні в файлах (трас, чернеток), ні в `say` немає жодного його поля, крім `account`, код 1.
- **Seam 2: `flags`** — кожна позначка окремо, `walker` без позначок навіть з «Не зрозуміла», `repeat` лише в тій самій
  розмові й лише щодо попереднього за `at` (вхід — у будь-якому порядку, як `gcloud` дає: від нового до старого);
  `model_error` на [tools ServerError, tools ok] — ні, на [tools ServerError, tools ServerError, route ok] — так.
  Фікстури — справжні рядки `evals/local/turns/probe-2026-11-20.json`, переписані в тест (без `sub` людей).
- **Seam 3: `draft`** — `path` [short(when), route] → `route`; [loop, which] → `loop`; [short(when)] → `when`;
  [pending] → «немає кроку з входом»; `context_cut` → «context_cut»; форма, яку відкидає `dataset.parse`, — «форма: …»; `reply_to` з `fingerprint` → `{"kind", "id"}`; кожна чернетка проходить
  `dataset.parse` і `dataset.load` читає файл чернеток.
- **Seam 4: `main` на `tmp_path`** — коди 0/1/2/3, атомарний запис; другий запуск того самого дня після того, як у
  чернетку дописано `expect`, лишає той рядок байт у байт і нових чернеток для тих id не пише («уже є»); два рядки з
  одним `message_id` — одна чернетка з `input` рядка з найранішим `at`, на фікстурі, де цей рядок у списку
  `read_turns` не останній і не перший (повільна перша спроба, швидкий повтор), і `dataset.load` читає файл; `DRAFT` дає чернетку не-кандидата, а `DRAFT` id,
  якого немає у вивантаженні, названо; два запуски з тим самим `clock()` — другий кодом 3, перший файл байт у байт;
  жоден тест не пише в справжню `evals/local/`. Файл тестів — `tests/test_trace_export*.py`; перший RED —
  `read_ids` з іншим id дає `say` лише з id і кількістю й код 1.

## Invariants (rules that hold for every input in the stated domain)
- **I1** — Жодне поле рядка акаунта поза переліком, крім `account`, не потрапляє ні в записаний файл, ні в `say`.
  - Domain: будь-які відповіді `read_turns` і `read_ids` (порожні, лише інші акаунти, змішані), будь-який перелік.
  - Source: F8 AC-2 («називає лише id і кількістю рядків, не пише жодного його рядка»), Seam `main`.
  - Broken by: запис усього, що повернув запит, без перевірки акаунта; чернетка з рядка іншого акаунта; друк рядка
    іншого акаунта в `say` (він потрапляє у звіт оператора).
- **I2** — Кожна записана чернетка читається `dataset.load` як випадок з `expect` None, і id чернеток не повторюють
  id, що вже є в `evals/local/*.jsonl`.
  - Domain: будь-які рядки трас (кожен вид кроку, `context_cut`, вхід із зайвими ключами) і будь-який вміст
    `evals/local/`.
  - Source: F8 S2 → S4 («та сама форма `Case` для чернетки»), Seam `draft`, `main`.
  - Broken by: два рядки з одним `message_id` — дві чернетки з одним id і `DatasetError` у S3; повтор вивантаження,
    що пише чернетку з id, уже наявним у `evals/local/`.
- **I4** — Позначки кожного рядка й рядок, з якого зроблено кожну чернетку, не залежать від порядку, у якому
  `read_turns` повернув рядки.
  - Domain: будь-яка перестановка будь-яких рядків, зокрема коли порядок часу запису журналу не збігається з `at`
    (повільна перша спроба й швидкий повтор з тим самим `message_id`).
  - Source: Seam `flags` («попередній за `at`»), Seam `main` («з рядка з найранішим `at`»).
  - Broken by: порядок `gcloud` (чи обернений) як хронологія; «перший побачений виграє».
- **I3** — Запуск не прибирає й не змінює жодного наявного рядка `evals/local/*.jsonl`.
  - Domain: будь-який вміст `evals/local/` (зокрема чернетки з дописаним `expect`) і будь-які рядки трас.
  - Source: F8 AC-3 («агент дописує очікуване»), Seam `main`, Decision Q6.
  - Broken by: атомарна заміна файлу дня лише новими чернетками; `os.replace` на назву, що вже є (два запуски в ту саму
    секунду).

## Conversation delta
немає — команда оператора поза сервером.

## Exit criterion
- `pytest` зелений: Seam 1–4, `test_I1…I4`; запечатані — зелені.
- Smoke (оператор) — тримається, що б іще не було у вікні (робочий сервіс пише траси з 16:30, e2e walker-а додає свої,
  id власника ще не в переліку): (1) `DAYS=7
  DRAFT=4acc14b2d8604a2bbf6b1ca647e52087,5c63765b4108412f86bdee2cf249346c,109ef48625dd4fefa80d702cd8df6401 uv run python
  scripts/export_turns.py` — файл трас містить 8 `message_id` проби, кожен `walker` з `"flags": []`, і `account`
  кожного рядка — з переліку; файл чернеток — рівно `trace-4acc…` (`when`), `trace-5c63…` (`loop`), `trace-109e…`
  (`route`), і `dataset.load(local_paths(repo))` його читає; код 0, коли скрипт не назвав іншого акаунта, інакше 1, і
  тоді кожен рядок про інший акаунт — лише `<id> <кількість>` і нагадування, а жодного іншого поля тих рядків немає в
  жодному файлі; (2) той самий запуск ще раз — «уже є» ×3, нового файлу чернеток немає, перший — байт у байт; (3) живий
  шлях інших акаунтів: `gcloud logging read` з `others_filter` того запуску і `timestamp<=` часу запуску (лише
  `value(jsonPayload.account)`) — стільки рядків, скільки скрипт назвав сумарно; з `NOT jsonPayload.account=("nobody")`
  і тим самим вікном — щонайменше 8 рядків `walker`. Smoke — до 2026-11-27 17:54 UTC (рядки проби виходять з вікна
  `DAYS=7`), інакше `DAYS` більший.
- Рядок у `docs/infra.md`. Без викладки.

## Deferred to later slices
- Маскування маминих трас — тригер: код 1 вивантаження з id, якого власник не назвав своїм (F8 Deferred).
- Інші позначки кандидатів (повтор фрази людини, скасування) — тригер: кандидат, якого вивантаження не позначило.
- Id власника в переліку (фраза-мітка, рядок у `docs/infra.md`) — тригер: перше вивантаження трас власника (тракер F8);
  тоді ж перевірити, що його рядки (числовий `sub`) потрапляють у файл трас, а не в «інші».

## Open items requiring human decision (if any)
- Немає.

## Critic notes (non-blocking)
- Раунд 1: REVISE — перезапис файлу чернеток дня стирав дописаний `expect`, а повтор клієнта з тим самим `message_id`
  давав дві чернетки з одним id (B1): новий файл на запуск, одна чернетка на `message_id`, I3, I2. Нотатки: smoke з
  `DRAFT` трьох справжніх рядків (N1); `reply_to` у трасі — `{"id", "kind"}` (N3); I1 і `say` (N4); причина «форма»
  (N5); WHY Q5 (N6); `conversation` null (N7); `timestamp>=` і `gcloud_args` (N8); живий шлях інших акаунтів у smoke
  (N9); id власника — фраза-мітка (N10); шлях трас `evals/local/turns/` замість `evals/local/turns-<дата>.jsonl` F8 —
  бо `dataset.local_paths` читає `evals/local/*.jsonl` як випадки (N11, рядок-поправка у f8-eval.md); формат id (N12).
- Раунд 2: REVISE — smoke залежав від того, що ще є у вікні (робочі траси з 16:30, e2e walker-а, id власника поза
  переліком) (B1): smoke тримається за будь-якого вмісту. Нотатки: Seam 3 — причини замість None (N1); запис без
  перезапису, `os.link` (N2); WHY Q3 — `gcloud` завантажує записи цілком (N3); AUTONOMOUS для 15 с (N4); `DRAFT` поза
  вивантаженням (N5); `repeat` — лише питання (N6); файл тестів і перший RED (N7).
- Cold-reader 3: REVISE — правила «попередній за `at`» і «найраніший за `at`» без інваріанта, а порядок `gcloud` — за
  часом запису, не `at` (B1): I4, фікстура повтору, порядок за `at`. Нотатки: smoke (3) з `timestamp<=` і «≥ 8 walker»
  (N1); повтор клієнта — не `repeat`, WHY найранішого (N2); точний рядок фільтра (N3); I3 вужчий за Seam — покрито
  тестом того самого `clock()` (N4); строк smoke (N5); перевірка рядків власника (N6); `DRAFT` у docs (N7); усі тексти
  «Не зрозуміла…» (N8); видалена чернетка повертається (N9). Третє заперечення — цикл не сходиться за правилом
  (`stage.py route`: park): контракт чекає «так» власника.
