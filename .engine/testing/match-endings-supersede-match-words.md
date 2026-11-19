# Supersede package — match-words, changed by the sealed contract match-endings

Seam match-endings: «`matching.same_word(a, b)` … хвости … кожен без кінцевого «ся» / «сь»; так, коли `p ≥ 3`, усі
літери `ta` і `tb` — з `ENDING_LETTERS`, і (`max(len(ta), len(tb)) ≤ 2` або (`p ≥ 4` і `max(...) ≤ 3`))» і «Замінює
формулу `same_word` контракту match-words; його I1 звужено: `q` — слова назви, обрізані на 1–2 останні літери, лише коли
обрізане — літери `ENDING_LETTERS` чи «ся» / «сь», і лишається спільний початок ≥ 3».

- `tests/test_match_words_disputed.py::test_q1_liky_and_likar_match_by_the_same_word_numbers` («ліки»/«Лікар» — тепер ні)
- `tests/test_match_words.py::test_same_word_differs_only_in_the_ending_by_its_numbers` («бул»/«булка» — тепер ні)
- `tests/test_match_words.py::test_I1_matches_any_query_of_the_titles_own_words_full_or_cut_by_one_or_two` («лік», «ліка» ↔ «Лікар» — тепер ні)

Requested: rewrite the listed tests to the new rule; the other match-words tests (лікар ≠ «Випити ліки») stay.
