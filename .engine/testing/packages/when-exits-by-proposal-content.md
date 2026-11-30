# Supersede package: when-exits by proposal-content

Contract lines (.engine/slices/proposal-content.md, Seam): «Звіт про задачі: `TO_TASKS = "Задачі без часу — у списку задач: {}."` з назвами всіх задач цієї пропозиції, що після цього запису є в Tasks (`source == "speech"`, `written.tasks_id` і не прибрана правкою …) через «, », у порядку задач чернетки …»; «`TASKS_LATER = "Ці задачі запишу в список задач пізніше."`»; Q1a — тексти спільні з плануванням тижня; Exit — supersede для тестів, яким нові тексти змінюють точний вигляд.

Why each changes: the expected text was «Задачі без часу — у Tasks.» / «Ці задачі запишу в Tasks пізніше.»; now it is «Задачі без часу — у списку задач: <назви>.» (names of the spoken tasks now in Tasks, in draft order) / «Ці задачі запишу в список задач пізніше.». What each test writes, reads and orders stays.

- tests/test_when_exits.py::test_seam2a_a_named_task_that_did_not_fit_goes_to_tasks_without_due
