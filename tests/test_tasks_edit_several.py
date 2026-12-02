"""rename-core eval regression `move-both` (2026-12-02): with `rename` declared, «перенеси обидві на
завтра» after a list of two moved one task. `tasks_edit` moves one task per call; its description says so,
and this test keeps that sentence from being dropped by a later edit (the eval would only catch it in the
next paid run).
"""

from mamamemory import tools


def test_tasks_edit_description_says_one_task_per_call_and_no_call_for_several() -> None:
    text = tools.tasks_edit.description
    assert "One task per call" in text
    assert "«обидві»" in text and "«усі»" in text
    assert "do not call it" in text
