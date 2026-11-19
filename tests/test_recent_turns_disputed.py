"""Disputed contract tests of the slice recent-turns: each depends on a question to the contract and is sealed
only after the slice planner answers it.

Written by the slice tester from the sealed contract `.engine/slices/recent-turns.md`, without the code.
Q1 — the exact layout of `prompt_lines`: the header, then each line of each exchange on the next line, joined
by one line break, with no blank line and no line break at the end.
"""

from mamamemory import recent
from tests.recent_turns_world import HEADER


def test_q1_prompt_lines_is_the_header_and_the_exchange_lines_joined_by_one_line_break() -> None:
    items = [
        {"said": "Покажи задачі", "answered": "Ваші задачі: Купити мило", "at": "2026-11-08T23:30:00+00:00"},
        {"said": "видали його", "answered": "Не зрозуміла.", "at": "2026-11-09T09:07:00+00:00"},
    ]
    assert recent.prompt_lines(items, "Europe/Berlin") == (
        HEADER
        + "\n[2026-11-09 00:30] Людина: «Покажи задачі»"
        + "\n[2026-11-09 00:30] Ти: «Ваші задачі: Купити мило»"
        + "\n[2026-11-09 10:07] Людина: «видали його»"
        + "\n[2026-11-09 10:07] Ти: «Не зрозуміла.»"
    )
