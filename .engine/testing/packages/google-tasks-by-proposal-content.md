# Supersede package: google-tasks by proposal-content

Contract lines (.engine/slices/proposal-content.md, Seam): «Звіт про задачі: `TO_TASKS = "Задачі без часу — у списку задач: {}."` з назвами всіх задач цієї пропозиції, що після цього запису є в Tasks (`source == "speech"`, `written.tasks_id` і не прибрана правкою …) через «, », у порядку задач чернетки …»; «`TASKS_LATER = "Ці задачі запишу в список задач пізніше."`»; Q1a — тексти спільні з плануванням тижня; Exit — supersede для тестів, яким нові тексти змінюють точний вигляд.

Why each changes: the expected text was «Задачі без часу — у Tasks.» / «Ці задачі запишу в Tasks пізніше.»; now it is «Задачі без часу — у списку задач: <назви>.» (names of the spoken tasks now in Tasks, in draft order) / «Ці задачі запишу в список задач пізніше.». What each test writes, reads and orders stays.

- tests/test_google_tasks_planning.py::test_without_use_tasks_tasks_are_neither_read_nor_written
- tests/test_google_tasks_planning.py::test_yes_writes_all_events_then_closings_then_new_tasks
- tests/test_google_tasks_planning.py::test_untimed_spoken_tasks_go_to_tasks_and_the_answer_is_only_the_tasks_line
- tests/test_google_tasks_planning.py::test_spoken_task_that_did_not_fit_goes_to_tasks_on_yes
- tests/test_google_tasks_planning.py::test_seam2_failure_on_the_second_new_task_next_yes_adds_only_the_rest
- tests/test_google_tasks_planning.py::test_tasks_error_gives_the_failed_reply_and_the_next_yes_finishes
