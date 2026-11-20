# Slice json-retry — a structured model call repeats once after a Vertex 5xx — planning artifact

## Goal
Виклик моделі з відповіддю JSON (`AI.generate_json`, `AI.generate_json_with_file`) після помилки сервера Vertex (5xx,
зокрема `504 DEADLINE_EXCEEDED`) повторюється один раз, тож розбір відповіді «коли?», маршрутизатор і розбір задач не
дають «Не вдалося, спробуйте ще раз» на поодинокому збої Vertex. Власник 2026-11-20 (розмова з Claude Code): «Ну, а оце
вже взагалі катастрофа.»; «А якщо буде, скажімо, давай на другу, то воно тоді впаде чи ні?» Проба
(`~/sonko/done/2026-11-20-mamamemory-probe-timeout-why.md`): з межею виклику 15 с, як на сервері, gemini-3.8-flash
`low` — 1 з 21 викликів `ServerError: 504 DEADLINE_EXCEEDED`. Вимірний сигнал: тести; викладка.

## Premise verified
- `AI._generate` кличе `generate_content` один раз; виняток іде в `_answer` → `FAILED_TEXT` — код.
- Цикл інструментів уже повторює крок раз після `errors.ServerError`, поки є час (tools-speed, `run_tools`) — код;
  повтор допомагав (журнал tools-speed).
- `errors.ServerError` — 5xx Vertex у google-genai; `errors.ClientError` — 4xx (не повторюються) — код tools-speed.
- Межа виклику 15 с (`CALL_TIMEOUT_S`), межа запиту Cloud Run 60 с (`REQUEST_TIMEOUT_S`); у відповіді на «коли?» —
  один-два виклики JSON; повтор додає щонайбільше 15 с — конфіг.

## Out of scope (deliberately)
- `run_tools` (свій повтор), `speech`, озвучення.
- Повтор після `ClientError` (4xx: схема, квота) і після будь-якого іншого винятку.
- Більше одного повтору; паузи між спробами.

## Seam (contract)
- `AI._generate(task_type, contents, schema)`: `generate_content` кидає `errors.ServerError` → ще один виклик з тими
  самими `model`, `contents` і `config`; другий `ServerError` чи будь-який інший виняток — іде далі (як досі).
  `errors.ClientError` та інші винятки першої спроби — без повтору.
- Повтор пише рядок журналу `{"event": "model", "kind": "retried", "task_type": …}` (без тексту), як рядки `tools`.
- Does NOT do: змін `run_tools`, `speech`, моделей, межі виклику.

## Decisions (with WHY)
- Q1: Один повтор без паузи. Чому: 504 Vertex — разовий збій (1 з 21), а межа запиту 60 с не вміщує більше; так само
  робить `run_tools`. Rejected: повтор з паузою й кількома спробами — найсильніше за: краще переживає перевантаження;
  але друга й третя спроба по 15 с виводять запит за межу Cloud Run (60 с).
- Q2: Повтор у `AI._generate`, не в кожному місці виклику. Чому: одна точка для розбору «коли?», маршрутизатора й
  розбору задач. Rejected: повтор лише в `try_answer_when` — найсильніше за: найменша зміна; але маршрутизатор і розбір
  задач мають той самий збій.
- Q3: Без межі часу запиту в `_generate`. Чому: `AI` не знає дедлайну запиту (`generate_json` його не приймає); один
  повтор ≤ 15 с; у відповіді «коли?» — щонайбільше два виклики JSON (розбір і маршрутизатор). Rejected: передати
  дедлайн у `generate_json` — найсильніше за: точна межа; але змінює сигнатуру, яку кличуть десятки місць і запечатаних
  фейків.

## Hardest seams (test-confidence points — distinct from the contract Seam above)
- **Seam 1: повтор** — фейковий клієнт `generate_content`: `ServerError`, потім відповідь — `generate_json` повертає
  другу відповідь, два виклики з тими самими аргументами, рядок `retried`; `ServerError` двічі — виняток, два виклики;
  `ClientError` — виняток, один виклик; інший виняток — один виклик; успіх з першого разу — один виклик, без рядка.
  Те саме для `generate_json_with_file`.

## Invariants (rules that hold for every input in the stated domain)
- **I1** — `generate_content` кличеться щонайбільше двічі на один `generate_json`/`generate_json_with_file`, і вдруге
  — лише після `errors.ServerError`.
  - Domain: будь-яка послідовність відповідей клієнта (успіх, `ServerError`, `ClientError`, інший виняток) у першій і
    другій спробі.
  - Source: Seam (один повтор лише після `ServerError`).
  - Broken by: повтор після `ClientError`; цикл повторів; повтор після успіху з невалідним JSON.

## Exit criterion
- `pytest` зелений: Seam 1, `test_I1_…`; запечатані — зелені.
- Викладка Соньком; `smoke_access_shell.py`, `smoke_when_answer_all.py` — `SMOKE PASSED`.

## Deferred to later slices
- Повтор `speech` — тригер: такий самий збій у журналі розпізнавання.

## Open items requiring human decision (if any)
- Немає.

## Critic notes (non-blocking)
