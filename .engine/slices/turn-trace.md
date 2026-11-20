# Slice turn-trace — one trace line per answered message, with the input of every step that decides (F8 S1, tracer) — planning artifact

## Goal
Кожна відповідь `POST /api/message` на робочому сервісі після перевірки сесії лишає рівно один рядок журналу
`{"event": "turn", …}`: фраза, шлях рішення з входом кроків `route`, `loop` і короткої відповіді «коли» в мить кроку,
намір чи інструменти з аргументами, відповідь, кожен виклик моделі, загальний час, ревізія, акаунт, розмова,
повідомлення (F8 AC-1; `.engine/architecture/feature/f8-eval.md`, S1, TRACER BULLET). Власник 2026-11-19: «збери
датасет з наших розмов»; 2026-11-20: «Траси можеш читати». Оператор створює сховище журналу `mamamemory-turns`
(europe-west3, 90 днів) і sink (F8 AC-2, build parameters). Вимірний сигнал: тести; викладка; справжні репліки власника
дають рядки `turn` у сховищі `mamamemory-turns`.

## Premise verified
- Рядок `print(json.dumps(...), flush=True)` сервера потрапляє в Cloud Logging як `jsonPayload` і читається
  `gcloud logging read` за `jsonPayload.event` (Сонько, `~/sonko/done/2026-11-20-mamamemory-loop-failures.md`) —
  runtime.
- Усі виклики моделі відповіді `/api/message` ідуть через `AI` (`generate_content` лише в `integrations/ai.py`:
  `_generate` для `generate_json` і `generate_json_with_file`, `_model_step` для `run_tools`); повз `AI` — лише `speech`
  у `/api/transcribe` — код (feature-critic раунд 1, Q2).
- `_answer` кличе `handle()` синхронно в тому самому контексті корутини (`async def _message`), тож `contextvars`
  бачить той самий збирач — код (feature-critic раунд 2).
- Вхід кроків: маршрутизатор отримує `reply_to` після можливих скидань (`handle_message`: `reply_to = None` після
  відмови питання дії, короткої відповіді, уточнення) і `titles`/`asked`; цикл — систему `_with_memory`
  (MEMORY.md з `memory.refresh` і обміни `recent.exchanges` — до `KEEP`=3, кожен `said`/`answered` ≤ 1500 знаків);
  `try_answer_when` читає увесь документ `plans/current` — код.
- Cloud Run дає ревізію в змінній середовища `K_REVISION` — документація Cloud Run (runtime contract).
- Скрипти підкласують `AI` (`CountingAI` у `smoke_when_answer_all.py`, `RecordingAI`) і кличуть кроки поза запитом —
  код.

## Out of scope (deliberately)
- Вивантаження, кандидати, випадки, прогін — S2–S4 F8.
- Траси `/api/transcribe`, `/api/upload`, `/api/action/answer`, кнопок; відповідь 401 до `_answer`; тіло, що не
  розбирається (не JSON, хибні ключі `reply_to` → 500 до `_answer`).
- Вхід кроків `pending`, `which`, `clarify` і коротких відповідей, крім «коли» (лише назва й результат; спрощувач F8).
- Маскування; інший строк; BigQuery.

## Seam (contract)
- Рядок `turn` несе фразу, відповідь і аргументи інструментів як є (ADR-0005; власник 2026-11-20 «Траси можеш
  читати»); правило «рядки журналу не несуть тексту нотатки» далі тримає кожен рядок, крім `event: turn`.
- Новий модуль `mamamemory.trace` (без залежностей від решти пакета, крім стандартної бібліотеки):
  - `turn(*, account: str, conversation: str | None, message_id: str, text: str, revision: str, now: datetime)` —
    контекстний менеджер: відкриває збирач запиту (`contextvars`); на виході — нічого не друкує сам.
  - `step(name: str, input: dict[str, Any] | None = None, result: str | None = None) -> None` — додає крок шляху
    (`name` ∈ `pending`, `loop`, `which`, `short`, `clarify`, `route`); `input` копіюється в мить виклику (глибока
    копія, приведена до JSON: `Question` → `{"kind", "id"}`, `datetime` → ISO-рядок UTC).
  - `call(task_type: str, model: str, seconds: float, outcome: str) -> None` — виклик моделі (`outcome` — `"ok"` або
    ім'я класу винятку).
  - `tool(name: str, args: dict[str, Any]) -> None`; `intent(name: str) -> None`.
  - `emit(reply_text: str, reply_kind: str, seconds: float, error: str | None) -> None` — друкує один рядок
    `{"event": "turn", "at", "revision", "account", "conversation", "message_id", "text", "path" ([{"step", "input",
    "result"}]), "context_cut", "intent", "tools" ([{"name", "args"}]), "reply" ({"text", "kind"}), "calls" ([{"type",
    "model", "seconds", "outcome"}]), "seconds", "error"}`; рядок довший за 64 КБ — без усіх `input` і з
    `context_cut: true`.
  - Без відкритого збирача кожна функція нічого не робить (скрипти, тести поза HTTP). Будь-який виняток усередині
    `trace` перехоплено: відповідь не змінюється; один рядок `{"event": "error", "kind": "TraceFailed"}` без подробиць.
- HTTP (`http/app.py::_message`): відкриває `trace.turn(...)` після `_api_call` (ревізія — `os.environ["K_REVISION"]`,
  нема — `""`), передає в `_answer` збір відповіді: та сама відповідь, що піде клієнту (зокрема `FAILED_TEXT` після
  винятку, з `error` = ім'я класу), її вид (`reply_kind`: вид питання відповіді, `plan`, `card`, `documents`,
  `choices` чи `text`) і загальний час; `emit` — один раз.
- `AI`: кожен `generate_content` (`_generate`, `_model_step`) міряє свій час і викликає `trace.call(task_type,
  choice.model, seconds, outcome)` — і в разі винятку (той самий виняток іде далі); `run_tools` перед `tool.run`
  кличе `trace.tool(name, args)`.
- `assistant.handle_message`: кроки в порядку проходження — `pending` (результат `answered`/`passed`), `loop` (вхід
  `{"memory", "exchanges", "zone", "now"}`; результат — ім'я останнього `trace.tool`, коли цикл відповів, або
  `none`), `which`, `short` (результат — вид питання; для «коли» цей крок пише `try_answer_when`, `handle_message` —
  ні), `clarify`, `route` (вхід `{"reply_to", "titles", "asked"}` — саме те, що отримали `_route_prompt` і
  `route_schema`; результат — намір; `trace.intent`). Останній крок `path` — той, що вирішив (відмовлена коротка
  відповідь — за нею `route`).
- `assistant.loop_system(zone: str, now: datetime, memory_text: str | None, exchange_items: list[dict]) -> str` —
  чиста функція системи циклу (`None` — пам'ять не прочиталась, розділу немає, як було); `_with_memory` читає пам'ять,
  обміни й пояс один раз і будує систему лише нею; вхід кроку `loop` — ці самі `memory_text` (або `null`) і
  `exchange_items`.
- `planning.try_answer_when`: після `tz = _zone(deps)` — `trace.step("short", {"draft": draft, "zone": tz.key,
  "now": now}, "when")` (документ як прочитано, до запису); на ранніх виходах (застарілий, не той план, інший вид
  питання) — крок `short` без входу. Траса не робить жодного нового звернення до Calendar.
- Оператор (Сонько, викладка): сховище журналу `mamamemory-turns` у europe-west3, строк 90 днів, sink з фільтром
  `resource.type="cloud_run_revision" AND resource.labels.service_name="mamamemory" AND jsonPayload.event="turn"`;
  рядок у `docs/infra.md` (копія 30 днів лишається в `_Default`, ADR-0005).
- Does NOT do: змін рішень, відповідей, текстів, моделей; запису в Firestore.

## Decisions (with WHY)
- Q1: Збирач через `contextvars`, не параметр у кожній функції. Чому: виклики моделі сидять глибоко (`AI` у
  планування, справах, інструментах); параметр — зміна сигнатур десятків функцій і запечатаних тестів. Rejected:
  `trace` як аргумент `handle_message` і далі — найсильніше за: явна залежність (DI); але переписує сигнатури
  запечатаних шарів, і скрипти мусили б його передавати.
- Q2: Один рядок наприкінці, не рядок на кожен крок. Чому: один запис = одна репліка, вивантаження й кандидати
  читають цілу картину; менше записів. Rejected: рядок на крок — найсильніше за: видно, де застряг запит, що впав по
  таймауту; але `emit` іде й після винятку (`_answer` ловить), а таймаут Cloud Run обриває весь запит без рядка в обох
  варіантах.
- Q3: Межа 64 КБ, понад — без входів. Чому: запис журналу ≤ 256 КБ; найбільший вхід — MEMORY.md, і рядок без входів
  ще корисний для кандидатів. Rejected: обрізати окремі поля — найсильніше за: зберегти частину входу; але обрізаний
  вхід відтворює не те рішення, і це тихо.
- Q4: `loop_system` — чиста функція в `assistant`. Чому: прогін (S3) має будувати ту саму систему з входу траси;
  копія склеювання в скрипті розійдеться з сервером саме тоді, коли міняють підказку (feature-critic раунд 2, N2).
  Rejected: зберігати в трасі готовий текст системи — найсильніше за: відтворення без коду; але тоді зміну підказки
  прогін не побачить — він проганяв би стару підказку.

## Hardest seams (test-confidence points — distinct from the contract Seam above)
- **Seam 1: один рядок на відповідь** — через HTTP (`TestClient`, `capsys`/stdout): маршрутизатор, цикл, коротка
  відповідь «коли», питання дії, «котру саме?», виняток у `handle_message` (`FAILED_TEXT`, `error`) — кожен дає рівно
  один рядок `turn` з полями Seam і своїм `path`; 401 — жодного.
- **Seam 2: вхід маршрутизатора** — під питанням «коли» фраза, яку `try_answer_when` відмовила: крок `route` має
  `reply_to: null` (як отримав маршрутизатор), не вид з клієнта.
- **Seam 3: виклики моделі** — фейковий клієнт `generate_content`: кожен виклик — `calls` з типом, моделлю,
  `outcome` `ok`; виняток клієнта — `outcome` з ім'ям класу, і виняток іде далі; інструменти циклу — `tools` з
  аргументами.
- **Seam 4: безпека** — збирач, що кидає в `step`/`emit`, — відповідь та сама, рядок `TraceFailed`; без відкритого
  збирача `trace.*` нічого не друкує (виклик `AI` поза запитом); рядок > 64 КБ — без `input`, `context_cut: true`.
- **Seam 5: `loop_system`** — для тих самих пам'яті й обмінів `_with_memory` дає той самий текст, що `loop_system`
  з входу кроку `loop`.

## Invariants (rules that hold for every input in the stated domain)
- **I1** — Кожна відповідь `POST /api/message` після перевірки сесії дає рівно один рядок `{"event": "turn"}`.
  - Domain: будь-який шлях `handle_message` (питання дії, цикл з інструментом і без, «котру саме?», коротка відповідь
    будь-якого виду, уточнення, маршрутизатор з будь-яким наміром), виняток у `handle_message`, виняток у `step`,
    `call` чи `tool` (рядок `turn` без того запису і рядок `TraceFailed`), рядок понад 64 КБ (threshold owner-ratified:
    F8 build parameters). Виняток у самому `emit` — поза доменом: рядок `TraceFailed`, без `turn` (I2 тримає
    відповідь).
  - Source: F8 AC-1 («рівно один рядок траси»).
  - Broken by: `emit` у `finally` і ще раз після `_answer`; жодного рядка, коли `handle_message` кинув виняток.
- **I2** — Відповідь клієнту з трасою та сама, що без неї.
  - Domain: ті самі шляхи й збої, що в I1.
  - Source: F8 AC-1 («Збій запису траси не змінює відповіді»).
  - Broken by: виняток у `trace` піднімається в `_answer` і дає `FAILED_TEXT`; `emit` міняє `Reply` (обрізає текст).

## Exit criterion
- До коду: `testing.py request note-to-case --tester supersede --by turn-trace` —
  `tests/test_note_to_case_http.py::test_log_lines_carry_neither_the_note_nor_the_case_name` (рядок `turn` несе
  фразу; правило лишається для інших рядків). `pytest` зелений: Seam 1–5, `test_I1_…`, `test_I2_…`; запечатані —
  зелені (після цього рішення).
- Викладка Соньком разом зі сховищем журналу й sink; `smoke_access_shell.py` — `SMOKE PASSED`; одна репліка на
  тестовому сервісі walker (тег ревізії, cookie walker-а) — рядок `turn` у журналі сервісу з `path`, `calls`,
  `revision`; одна репліка робочого сервісу (будь-якого акаунта) — рядок, прочитаний `gcloud logging read` саме зі
  сховища `mamamemory-turns` (europe-west3) — sink працює. Справжні репліки власника в `mamamemory-turns` — tracer F8 (S4).

## Deferred to later slices
- Вивантаження й кандидати (F8 S4), випадки (S2), прогін (S3).
- Траси інших маршрутів — тригер: потреба eval для голосу чи кнопок.

## Open items requiring human decision (if any)
- Немає: власник 2026-11-19/20; строк і сховище — AUTONOMOUS (escalations.md).

## Critic notes (non-blocking)
- Раунд 1 (cold-reader): REVISE — запечатаний `test_note_to_case_http.py::test_log_lines_carry_neither_the_note_nor_the_case_name`
  не пускає текст нотатки в журнал, а рядок `turn` несе фразу: рядок контракту для supersede і крок у Exit (B1).
  Нотатки: домен I1 і виняток в `emit` (N1); вхід «коли» після `_zone`, без нового звернення до Calendar (N2);
  серіалізовані форми (N3); копія входу (N4); ім'я інструмента циклу (N5); `memory_text: str | None`, пояс один раз
  (N6); один крок `short` для «коли», останній крок вирішив (N7); тіло, що не розбирається (N8); перевірка sink (N9);
  позначка порогу 64 КБ (N10). Виправлено за ліками критика; печатаю після того, як рамка F8 ляже в репозиторій.
