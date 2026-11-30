# Supersede package: several-tasks by proposal-content

Contract lines (.engine/slices/proposal-content.md, Seam): «Звіт про задачі: `TO_TASKS = "Задачі без часу — у списку задач: {}."` з назвами всіх задач цієї пропозиції, що після цього запису є в Tasks (`source == "speech"`, `written.tasks_id` і не прибрана правкою …) через «, », у порядку задач чернетки …»; «`TASKS_LATER = "Ці задачі запишу в список задач пізніше."`»; Q1a — тексти спільні з плануванням тижня; Exit — supersede для тестів, яким нові тексти змінюють точний вигляд.

Why each changes: the expected text was «Задачі без часу — у Tasks.» / «Ці задачі запишу в Tasks пізніше.»; now it is «Задачі без часу — у списку задач: <назви>.» (names of the spoken tasks now in Tasks, in draft order) / «Ці задачі запишу в список задач пізніше.». What each test writes, reads and orders stays.

- tests/test_several_tasks_planning.py::test_seam2_yes_writes_each_timed_task_once_with_its_own_event_id
- tests/test_several_tasks_planning.py::test_seam2_plan_of_only_untimed_tasks_answers_only_tasks_later_line
