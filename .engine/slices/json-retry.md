# Slice json-retry — a structured model call repeats once after a Vertex 5xx — planning artifact

## Goal
Виклик моделі з відповіддю JSON (`AI.generate_json`, `AI.generate_json_with_file`) після помилки сервера Vertex (5xx,
зокрема `504 DEADLINE_EXCEEDED`) повторюється один раз, поки не минув дедлайн ланцюжка запиту, тож розбір відповіді «коли?», маршрутизатор і розбір задач не
дають «Не вдалося, спробуйте ще раз» на поодинокому збої Vertex. Власник 2026-11-20 (розмова з Claude Code): «Ну, а оце
вже взагалі катастрофа.»; «А якщо буде, скажімо, давай на другу, то воно тоді впаде чи ні?» Проба
(`~/sonko/done/2026-11-20-mamamemory-probe-timeout-why.md`): з межею виклику 15 с, як на сервері, gemini-3.8-flash
`low` — 1 з 21 викликів `ServerError: 504 DEADLINE_EXCEEDED`. Вимірний сигнал: тести; викладка.

## Premise verified
- `AI._generate` кличе `generate_content` один раз; виняток іде в `_answer` → `FAILED_TEXT` — код.
- Цикл інструментів уже повторює крок раз після `errors.ServerError`, поки є час (tools-speed, `run_tools`) — код;
  повтор допомагав (журнал tools-speed).
- `errors.ServerError` — 5xx Vertex у google-genai; `errors.ClientError` — 4xx (не повторюються) — код tools-speed.
- Межа виклику 15 с (`CALL_TIMEOUT_S`); дедлайн ланцюжка запиту — `start + REQUEST_TIMEOUT_S − 2×CALL_TIMEOUT_S` = 30 с
  (`http/app.py::_deadline`); `GoogleWork._call` після нього відмовляє (`DeadlinePassed` → `FAILED_TEXT`;
  `google_work.py:222-223`) — код. Правило архітектури: «Перед кожним викликом ланцюжок перевіряє дедлайн і, якщо часу
  нема, іде шляхом спійманої помилки» (`architecture-map.md:191-195`); `run_tools` і `speech` його тримають — код.
- Виклики відповіді «коли?»: прийнята — `calendar.timezone()` → `parse_when` → `_advance`/`_refresh` → `list_events`;
  не відповідь — `parse_when` → `route` (`assistant.py:134`) → `parse_task` (`assistant.py:259-262` →
  `planning/__init__.py:1361`): до трьох викликів JSON — код. Повтор 504 займає до 15 с; повтор, що закінчиться після
  30 с, однаково дасть «Не вдалося», лише пізніше — тому повтор лише поки дедлайн не минув.
- `AI.generate_json` дедлайну не приймає; 19 запечатаних фейків `generate_json` у `tests/` — новий аргумент їх
  зламав би — код (критик раунду 1).

## Out of scope (deliberately)
- `run_tools` (свій повтор), `speech`, озвучення.
- Повтор після `ClientError` (4xx: схема, квота) і після будь-якого іншого винятку.
- Більше одного повтору; паузи між спробами.

## Seam (contract)
- Дедлайн запиту для `AI`: `mamamemory.integrations.ai.request_deadline(deadline: datetime)` — контекстний менеджер
  (`contextvars`), який відкриває `http/app.py::_message` з тим самим `_deadline(config, now)`, що отримує
  `handle_message`. Без відкритого — дедлайну немає.
- `AI._generate(task_type, contents, schema)`: `generate_content` кидає `errors.ServerError` → ще один виклик з тими
  самими `model`, `contents` і `config`, якщо дедлайну немає або `datetime.now(UTC)` ще раніше за дедлайн; інакше чи
  після другого `ServerError` чи будь-якого іншого винятку — виняток іде далі (як досі). `errors.ClientError` та інші
  винятки першої спроби — без повтору.
- Повтор пише рядок журналу `{"event": "model", "kind": "retried", "task_type": …}` (`flush=True`, без тексту
  підказки), як рядки `tools`.
- Does NOT do: змін `run_tools`, `speech`, моделей, межі виклику.

## Decisions (with WHY)
- Q1: Один повтор без паузи, лише до дедлайну ланцюжка. Чому: 504 Vertex — разовий збій (проба: 1 з 21, наступна
  спроба тієї ж фрази пройшла); дедлайн 30 с не вміщує більше; так само робить `run_tools` (tools-speed Q2). Rejected:
  повтор з паузою й кількома спробами — найсильніше за: краще переживає перевантаження; але друга й третя спроба по
  15 с виводять ланцюжок за дедлайн.
- Q2: Повтор у `AI._generate`, не в кожному місці виклику. Чому: одна точка для розбору «коли?», маршрутизатора й
  розбору задач. Rejected: повтор лише в `try_answer_when` — найсильніше за: найменша зміна; але маршрутизатор і розбір
  задач мають той самий збій.
- Q3: Дедлайн через `contextvars`, відкритий HTTP-шаром, не аргумент `generate_json`. Чому: правило архітектури
  (перевірка дедлайну перед кожним викликом) тримається, а сигнатура, яку кличуть десятки місць і 19 запечатаних
  фейків, не змінюється. Rejected: аргумент `deadline` у `generate_json` — найсильніше за: явна залежність (DI); але
  supersede запечатаних фейків багатьох слайсів. Rejected: повтор без дедлайну — найсильніше за: найпростіше; але
  повтор, що кінчається після 30 с, лише відтягує «Не вдалося» і порушує правило архітектури.
- Q4: Повтор лише `ServerError` (зокрема `504 DEADLINE_EXCEEDED`), не тайм-аут клієнта (`httpx`). Чому: саме 504 бачила
  проба; tools-speed не повторює тайм-аутів клієнта, бо «таймаут удвічі довшає запит» — тепер це стримує дедлайн, але
  тайм-аутів клієнта в журналі ще не видно. Rejected: повторювати й тайм-аут клієнта — найсильніше за: та сама
  природа; але без свідчення з журналу (Deferred з тригером).

## Hardest seams (test-confidence points — distinct from the contract Seam above)
- **Seam 1: повтор** (файл `tests/test_json_retry.py`) — фейковий клієнт `generate_content`: `ServerError`, потім
  відповідь — `generate_json` повертає другу відповідь, два виклики з тими самими аргументами, рядок `retried` без
  тексту підказки; `ServerError` двічі — виняток, два виклики; `ClientError` — виняток, один виклик; інший виняток —
  один виклик; успіх з першого разу — один виклик, без рядка; відкритий `request_deadline` у минулому — `ServerError`
  без повтору (один виклик); у майбутньому — повтор. Те саме для `generate_json_with_file`.
- **Seam 2: випадок власника** — через `/api/message`: `reply_to` виду «коли», фейковий клієнт кидає `ServerError`
  один раз на `parse_when`, потім відповідає — відповідь не `FAILED_TEXT`, час задачі поставлено.

## Invariants (rules that hold for every input in the stated domain)
- **I1** — `generate_content` кличеться щонайбільше двічі на один `generate_json`/`generate_json_with_file`, і вдруге
  — лише після `errors.ServerError`.
  - Domain: будь-яка послідовність відповідей клієнта (успіх, `ServerError`, `ClientError`, інший виняток) у першій і
    другій спробі; дедлайн відкритий у минулому, у майбутньому, не відкритий.
  - Source: Seam (один повтор лише після `ServerError`).
  - Broken by: повтор після `ClientError`; цикл повторів; повтор після успіху з невалідним JSON.

## Exit criterion
- `pytest` зелений: Seam 1–2, `test_I1_…`; запечатані — зелені.
- Рядок «Поправка 2026-11-20 (slice json-retry)» в `architecture-map.md` біля правила повторів: виклики Gemini з
  відповіддю JSON повторюються раз після 5xx, поки дедлайн ланцюжка не минув (дедлайн — через `request_deadline`).
- Викладка Соньком; `smoke_access_shell.py`, `smoke_when_answer_all.py` — `SMOKE PASSED`.

## Deferred to later slices
- Повтор тайм-ауту клієнта (`httpx` `ReadTimeout`/`TimeoutException`) — тригер: такий вид у рядках `error` журналу
  (`_log_error`). (`speech` уже повторює будь-який виняток до дедлайну.)

## Open items requiring human decision (if any)
- Немає.

## Critic notes (non-blocking)
- Раунд 1 (cold-reader): REVISE — хибний підрахунок викликів і не та межа: дедлайн ланцюжка 30 с, правило архітектури
  «перевіряти дедлайн перед кожним викликом» — повтор лише до дедлайну через `request_deadline` (B1). Нотатки: `speech`
  уже повторює — Deferred замінено (N1); чому 504, а не тайм-аут клієнта — Q4 (N2); рядок без тексту, `flush` (N3);
  Seam 2 через HTTP (N4); файл тестів (N5). Виправлено за ліками критика; печатаю (AUTONOMOUS).
