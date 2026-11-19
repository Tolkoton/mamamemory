# Slice tools-speed — F6 fix: the tools model thinks briefly and retries once — planning artifact

## Goal
Цикл інструментів відповідає за кілька секунд і не падає в «Не зрозуміла» від одного збою Vertex. Прохід власника
2026-11-16: «витри тестові таски» спершу — «Не зрозуміла»; журнал — `{"kind": "ToolFailed", "tool": "model", "error":
"ServerError"}` двічі, після 12–13 с (`~/sonko/done/2026-11-16-mamamemory-not-understood-logs.md`); `/api/message` під
прапорцем — 3–14 с. Та сама причина, що в розпізнаванні (Flash без рівня роздумів: 3–33 с, з `low` — 1,3–2,1 с,
`~/sonko/done/2026-11-16-mamamemory-transcribe-timing.md`). Вимірний сигнал: тести; smoke усіх інструментів на Flash
`low` — ті самі 13/13 і 4/4, з часом кожного виклику; прохід власника.

## Premise verified
- `_tools_config` уже передає `thinking_level` з `config.models[task_type]` — код (`integrations/ai.py`).
- `load_config` ставить `models["tools"] = ModelChoice("gemini-3.8-flash")` без рівня — код (`config.py`).
- Flash `gemini-3.8-flash` приймає `thinking_level="low"` (не `minimal` — 400) — заміри розпізнавання 2026-11-16.
- Вибір інструмента з `low` не гірший — `unverified` — smoke цього slice (`smoke_tools_all.py` 13/13,
  `smoke_match_words.py` 4/4).
- `ServerError` з `google.genai.errors` — 5xx Vertex, тимчасові; `ClientError` (4xx) — помилка запиту, повтор не
  допоможе — документація google-genai.

## Out of scope (deliberately)
- Інші виклики моделей (маршрутизатор, справи) — без змін.
- Вибір між Flash і Flash-Lite — S8 eval.
- Повтор виклику інструмента (запис у Google) — лише виклик моделі.

## Seam (contract)
- `config.load_config`: `models["tools"] = ModelChoice("gemini-3.8-flash", "low")`.
- `AI.run_tools`: один повтор на весь виклик `run_tools` (не на крок): перший `generate_content`, що впав з
  `google.genai.errors.ServerError`, повторюється з тим самим `contents`, якщо `context.deadline` ще не минув; будь-який
  наступний збій — як зараз (`ToolFailed`, `None`). Будь-який інший виняток —
  без повтору, як зараз. Виклики інструментів не повторюються.
- Does NOT do: змін інших моделей, змін інструментів.

## Decisions (with WHY)
- Q1: `low`, як у розпізнаванні. Чому: та сама модель і той самий провал на тих самих днях; `minimal` модель не приймає.
  Rejected: Flash-Lite для циклу — найсильніше за: швидкий без роздумів; але 6/7 на smoke (S1), вибір моделі — S8.
- Q2: Повтор лише на `ServerError`, один, у межах дедлайну. Чому: 5xx тимчасові, а `speech` уже повторює раз.
  Один на весь цикл, бо найгірший час
  лишається коротким. Rejected: повтор на будь-який виняток — найсильніше за: простіше; але `ClientError` (кривий запит) і таймаут 15 с
  повторювати марно, а таймаут удвічі довшає запит. Rejected: `HttpRetryOptions` SDK (attempts 2, 5xx) — найсильніше
  за: без власного коду, з паузою; але він на спільному клієнті (змінив би маршрутизатор і справи) і не бачить дедлайну.

## Hardest seams (test-confidence points — distinct from the contract Seam above)
- **Seam 1: повтор** — фейковий клієнт: перший виклик — `ServerError`, другий — виклик `calendar_list` → картка;
  `ServerError` двічі → `None` і рівно два виклики моделі; `ClientError` → `None`, один виклик; дедлайн минув після
  першого збою → `None`, один виклик; виняток інструмента → без повтору моделі;
  крок 1 — інструмент без `reply`, крок 2 — `ServerError`, повтор → картка, і повтор надсилає той самий `contents` (без
  подвоєного контенту); `ServerError` на кроці 1 і знову на кроці 2 → `None` (повтор уже витрачено).
- **Seam 2: модель** — `load_config(...).models["tools"] == ModelChoice("gemini-3.8-flash", "low")` і запит циклу
  несе `thinking_config.thinking_level == LOW`.

## Invariants (rules that hold for every input in the stated domain)
- **I1** — Цикл кличе модель не більше ніж `max_steps + 1` раз (один повтор на весь виклик) і повторює виклик лише
  після `ServerError`.
  - Domain: будь-яка послідовність відповідей моделі й винятків (`ServerError`, `ClientError`, інші), будь-який дедлайн.
  - Source: Seam (`run_tools`); Q2.
  - Broken by: повтор на кожному кроці (до `2 × max_steps`); повтор на будь-який виняток.

## Exit criterion
- `pytest` зелений: Seam 1–2, `test_I1_…`; запечатані — зелені (supersede: `tests/test_tools_model.py`, якщо фіксує
  `ModelChoice` без рівня).
- Smoke (Сонько, Flash `low`): `smoke_tools_all.py` — `SMOKE PASSED`; `smoke_match_words.py` — `SMOKE PASSED`;
  `smoke_tools_loop.py` — Flash 7/7. PASS — усі три.
- Час кожного виклику smoke записується, але не є порогом: швидкість оцінює власник на проході.
- Викладка Соньком; журнал за годину проходу — `/api/message` з прапорцем; прохід власника.

## Deferred to later slices
- Модель циклу (Flash / Flash-Lite) — S8 eval.

## Open items requiring human decision (if any)
- (немає)

## Critic notes (non-blocking)
- Раунд 1 (cold-reader): BLOCKING — повтор на крок чи на цикл; один на цикл, I1 узгоджено, Seam 1 — кроки 1/2.
  Нотатки виправлено: `HttpRetryOptions` у Q2; час — не поріг. Прийнято: повтор після збою о ~12 с обмежений
  перевіркою дедлайну.
