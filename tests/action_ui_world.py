"""Test helpers of the slice action-ui: a fake Google that runs a rival answer while its write is in
flight, and a store that loses the request right after the capture (an abandoned Cloud Run request).

Written by the slice tester from the sealed contract `.engine/slices/action-ui.md`, without the code. A rival
is another answer to the same `action_id` that arrives while the first one is still waiting for Google — the
interleaving the contract's transaction guards against.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, cast

from mamamemory import actions, assistant
from mamamemory.integrations.ai import AI
from mamamemory.integrations.store import Decide, InMemoryStore
from mamamemory.replies import Question, Reply
from tests.confirm_core_world import FLAG, NOW, World, work
from tests.confirm_edit_world import EditWork
from tests.tools_loop_world import ToolsAI

Rival = Callable[[], None]


@dataclass
class RivalWork(EditWork):
    """`EditWork` whose write of `(method, id)` first runs `during[(method, id)]` (once), then answers.

    The write is recorded before the rival runs; a rival refused by the capture reaches no Google at all.
    """

    during: dict[tuple[str, str], Rival] = field(default_factory=dict)

    def _write(self, method: str, item_id: str) -> Any:
        self.writes.append((method, item_id))
        rival = self.during.pop((method, item_id), None)
        if rival is not None:
            rival()
        result = self.results.pop((method, item_id), True)
        if isinstance(result, BaseException):
            raise result
        return result


class Abandoned(BaseException):
    """The request is gone (Cloud Run timeout): nothing after this point of it runs."""


class AbandoningStore(InMemoryStore):
    """`InMemoryStore` whose next `transact` after `abandon()` writes as usual and then loses the request."""

    def __init__(self) -> None:
        super().__init__()
        self._abandon = False

    def abandon(self) -> None:
        self._abandon = True

    def transact(self, account_id: str, path: str, decide: Decide) -> dict[str, Any] | None:
        written = super().transact(account_id, path, decide)
        if self._abandon:
            self._abandon = False
            raise Abandoned()
        return written


def answer_at(world: World, question: Question, said: str, now: datetime) -> Reply | None:
    return actions.answer(
        world.session, question.id, said, store=world.store, calendar=work(world.google), now=now
    )


def say(world: World, question: Question, text: str) -> Reply:
    """A word under the action question, through `handle_message`, the `use_tools` flag on."""
    world.store.set(world.session.account_id, FLAG, {"on": True})
    return assistant.handle_message(
        world.session,
        text,
        question,
        ai=cast(AI, ToolsAI()),
        calendar=work(world.google),
        store=world.store,
        config=world.config,
        now=NOW,
    )
