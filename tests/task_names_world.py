"""Test helpers of the slice task-names: a fake Google whose `find_tasks` finds by name, as
`GoogleWork.find_tasks` does (every word of the text the same word of the title, `matching.matches`), whose
open list is counted, and in which the next task of a repeating one appears only after the write (DELETE /
PATCH) on it; a world of the proposing tools over it; the journal lines of a run.

Written by the slice tester from the sealed contract `.engine/slices/task-names.md`, without the code.
`NOW` is Monday 9 November 2026, 10:07 Berlin (09:07Z).
"""

import json
from dataclasses import dataclass, field
from datetime import date
from typing import Any

import pytest

from mamamemory import matching
from mamamemory.integrations.google_work import TaskItem
from mamamemory.replies import Question, Reply
from tests.confirm_core_world import ACTION_PATH, FakeWork, World, asked, element, tool

FIN = "Finanzamt Umsatzsteuer, Miete"
ASXSA = "aSXSA"
SOAP = "Купити мило"
POTATO = "Купити бульбу"
MEDS = "Купити ліки"
MEDS_DAD = "Купити ліки тату"
NOTHING = "Добре, нічого не змінюю."
FAILED = "Не вдалося змінити, спробуйте ще раз."
HINT = "Скажіть назву інакше чи спитайте «які в мене задачі?», щоб побачити список."
NOV_1 = date(2026, 11, 1)
DEC_1 = date(2026, 12, 1)
JAN_1 = date(2027, 1, 1)


def deleted_repeating(title: str, day: str) -> str:
    """The report of a deleted repeating task with its appendix."""
    return (
        f"Видалила «{title}». Це повторювана задача: Google поставив наступну — до {day}. "
        "Щоб прибрати зовсім, попросіть допомогти вимкнути повтор у Google Tasks."
    )


@dataclass
class NamedWork(FakeWork):
    """`FakeWork` that finds tasks by name and changes its open list on a write.

    `find_tasks(text)` — the open tasks whose title `matching.matches` the text (as `GoogleWork.find_tasks`).
    A successful `delete_task` / `complete_task` takes the task out of the open list (Google lists open
    tasks only) and then adds `after[(method, id)]` — the next task of a repeating one, which Google sets
    right after the write. `list_calls` counts the reads of the open list; `fail_list` is raised by every
    read made after the first write.
    """

    after: dict[tuple[str, str], list[TaskItem]] = field(default_factory=dict)
    list_calls: int = 0
    fail_list: BaseException | None = None

    def find_tasks(self, text: str) -> list[TaskItem]:
        self.task_queries.append(text)
        return [t for t in self.tasks if matching.matches(text, t.title)]

    def list_open_tasks(self) -> list[TaskItem]:
        self.list_calls += 1
        if self.writes and self.fail_list is not None:
            raise self.fail_list
        return list(self.tasks)

    def _write(self, method: str, item_id: str) -> Any:
        result = super()._write(method, item_id)
        if method in ("delete_task", "complete_task") and result:
            self.tasks = [t for t in self.tasks if t.id != item_id]
            self.tasks.extend(self.after.pop((method, item_id), []))
        return result


def named(*tasks: TaskItem) -> NamedWork:
    return NamedWork(tasks=list(tasks))


def all_four() -> NamedWork:
    """The tasks of the contract's Seam 1: «aSXSA», «Finanzamt…» (due 1 November), «Купити мило»,
    «Купити бульбу»."""
    return named(
        TaskItem("t-asx", ASXSA),
        TaskItem("t-fin", FIN, NOV_1),
        TaskItem("t-soap", SOAP),
        TaskItem("t-potato", POTATO),
    )


class Names:
    """One account over a `NamedWork`: proposals are made by the tools and answered by `actions`."""

    def __init__(self, google: NamedWork) -> None:
        self.google = google
        self.world = World(google)

    def ask(self, name: str, title: str, *others: str) -> Reply:
        """Runs the tool `name` with `title` and, when given, `other_titles`; the reply it shows."""
        args: dict[str, Any] = {"title": title}
        if others:
            args["other_titles"] = list(others)
        result = tool(name).run(self.world.context(), args)
        assert result.reply is not None
        return result.reply

    def say(self, question: Question, said: str) -> Reply:
        return self.world.must_answer(question, said)

    def current(self) -> dict[str, Any] | None:
        return self.world.current()

    def items(self) -> list[dict[str, Any]]:
        current = self.current()
        assert current is not None, "no proposal"
        found: list[dict[str, Any]] = current["items"]
        return found

    def proposed(self) -> list[str]:
        current = self.current()
        return [] if current is None else [str(item["id"]) for item in current["items"]]

    def title_of(self, question: Question) -> str:
        """The title of the element the question asks about (`<proposal id>:<index>`)."""
        _, index = element(question)
        return str(self.items()[index]["title"])

    def strip(self, *keys: str) -> None:
        """Takes `keys` out of the stored proposal and each of its items: one written before the rollout."""
        current = self.current()
        assert current is not None, "no proposal"
        for key in keys:
            current.pop(key, None)
            for item in current["items"]:
                item.pop(key, None)
        self.world.store.set(self.world.session.account_id, ACTION_PATH, current)

    def run(self, first: Reply, *said: str) -> list[str]:
        """Answers the questions one after another with `said`; the texts of the answers, in order."""
        texts = []
        reply = first
        for word in said:
            reply = self.say(asked(reply), word)
            texts.append(reply.text)
        return texts

    def answer_by_title(self, first: Reply, said: dict[str, str]) -> list[tuple[str, str]]:
        """Answers every question by the title it asks about, `said[title]`, to the end of the proposal.

        The `(title asked, text of the answer)` pairs, in order.
        """
        steps = []
        reply = first
        while reply.question is not None:
            question = asked(reply)
            title = self.title_of(question)
            reply = self.say(question, said[title])
            steps.append((title, reply.text))
            assert len(steps) <= 10, steps
        return steps


def journal(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> tuple[str, list[dict[str, Any]]]:
    """Everything the run wrote (stdout, stderr, logging) and those of its lines that are JSON objects."""
    out, err = capsys.readouterr()
    lines = (out + err).splitlines() + [record.getMessage() for record in caplog.records]
    found: list[dict[str, Any]] = []
    for line in lines:
        start = line.find("{")
        if start < 0:
            continue
        try:
            parsed = json.loads(line[start:])
        except ValueError:
            continue
        if isinstance(parsed, dict):
            found.append(parsed)
    return out + err + caplog.text, found
