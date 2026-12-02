# ADR-0010 — Опис `rename` забирає «додай до <назва> X» собі, ніколи не `cannot_do` (поправка до контракту cannot-do)

Статус: ACCEPTED, 2026-12-02 (будівник, AUTONOMOUS; аудит `20261202T213157Z-e9795d`, ADR_REQUIRED #8). Оборотне.

## Контекст
Запечатаний контракт `.engine/slices/cannot-do.md` (f11 S4) у «Seam → Does NOT do» каже, що S4 не міняє описів
інших інструментів. Спайк планування P-LOOP-CANNOT (63 прогони) не мав фрази «додай до <назва> <слово>». На збудованому
коді повний eval `evals/local/results/20261202T204919Z-bad490f-dirty.json` дав випадку S1 `rename-add-to` («додай до
Prep Codecentric нотатки») 0/3: цикл щоразу кликав `cannot_do {"what": "нотатки"}` — модель прочитала «нотатки» як
опис. Проти баз 83eb019 і name-by-time це регресія, яку той самий контракт («Exit criterion») забороняє. Обидва рядки
контракту разом не виконуються. Розходиться з `cannot-do.md` § Seam «Does NOT do» (технічна межа планувальника, не
одне з рішень Q1–Q4).

## Рішення
- Наприкінці опису `rename` (`src/mamamemory/tools.py`) — одне речення: «Whatever X is — «нотатки», a word, a note —
  «додай до <item> X» and «допиши X» add X to the title: this tool, never cannot_do.»
- Тест `tests/test_cannot_do.py::test_b8_rename_says_add_to_x_is_a_title_change_never_cannot_do`; eval-випадки
  `cannot-do-add-to`, `cannot-do-add-to-text` (`evals/cannot-do.jsonl`).
- Запечатаний опис самого `cannot_do` не змінено.
- Підстава: J-2 1l, затверджений власником 2026-12-01 — «додай до <наявної> X» є зміною назви.
- Відхилено: правити опис `cannot_do` («не для дописування до назви») — це зсунуло б межу для кожної виміряної фрази,
  а речення в `rename` стосується лише родини «додай до / допиши», що й так належить `rename`.

## Наслідки
- Спайк із реченням: `.engine/artifacts/spikes/cannot-do-loop-add-to-fix-2026-12-02.txt`, 23 фрази × 3 = 69/69.
- Повний eval `evals/local/results/20261202T211259Z-bad490f-dirty.json` (копія
  `.engine/artifacts/spikes/cannot-do-full-eval-2026-12-02.json`): усі 23 `cannot-do-*` 3/3, `rename-add-to` 3/3,
  регресій немає проти 83eb019, name-by-time і c4ccbcc.
- Опис `rename` тепер називає інший інструмент: S5 loop-synonyms, що переписує всі описи, має зберегти чи замінити це
  речення й переміряти `cannot-do-add-to*` (разом із рештою `cannot-do-*`, рядок f11 «S4 → S5»).
- Відкат: прибрати речення й `test_b8`, і прийняти `rename-add-to` 0/3.
