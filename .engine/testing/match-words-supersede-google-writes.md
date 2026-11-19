# Supersede package — google-writes, changed by the sealed contracts match-words and match-endings

Seam match-words: «`GoogleWork.find_tasks(text)` — відкриті задачі з `matching.matches(text, task.title)`»;
«`GoogleWork.find_events(text, time_min, time_max)` — … події вікна (усі сторінки, без `q`, без скасованих) з
`matching.matches(text, summary)`»; ««SXS» ↔ «aSXSA» — ні (частина слова з середини більше не шукається — замінює
google-writes I1 «частина слова»)». Seam match-endings: `same_word` — хвіст лише з `ENDING_LETTERS` («світл» ↔
«світлиці» — тепер ні: «ц» не закінчення).

- `tests/test_google_writes.py::test_seam1_find_events_asks_q_single_events_by_start_and_reads_every_page` (без `q`)
- `tests/test_google_writes.py::test_I1_find_tasks_returns_the_open_tasks_holding_the_stripped_text_in_order_never_writing` (збіг слів, не підрядок)

Requested: rewrite the listed tests to the new contracts; the rest of the file stands.
