"""Builder's tests of the real eval (task 501, `mamamemory.real_eval`): the dataset's form, a whole
conversation replayed through `POST /api/message` on the walker's Google emulator with the historic clock,
the judge's answer read, and `main` writing one result file under a `tmp_path` root.

The model is the scripted `google-genai` client of `tests.eval_run_world`; nothing leaves the machine.
"""

import dataclasses
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from mamamemory import real_eval
from mamamemory.integrations.ai import AI
from mamamemory.real_eval import Conversation, Played, RealEvalError, Turn, Verdict
from tests.eval_run_world import FakeClient, Sent, call_answer, text_answer


def connect(app: Any) -> TestClient:
    return TestClient(app, base_url="https://testserver")


FRIDAY = "2026-11-27T15:37:45+00:00"


def turn_row(text: str, at: str = FRIDAY, **more: Any) -> dict[str, Any]:
    return {
        "at": at,
        "text": text,
        "source": "trace:m-1",
        "wanted": "побачити план",
        "expect": "картка",
    } | more


def conversation_row(*turns: dict[str, Any], **more: Any) -> dict[str, Any]:
    world = {
        "events": [{"title": "Лікар", "start": "2026-11-27T18:00", "minutes": 30}],
        "tasks": [{"title": "Хліб"}],
    }
    return {"id": "m-2026-11-27", "who": "мама", "turns": list(turns), "world": world} | more


def write(path: Path, *rows: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    return path


def test_load_reads_every_conversation_and_its_turns(tmp_path: Path) -> None:
    path = write(tmp_path / "c.jsonl", conversation_row(turn_row("які плани?"), turn_row("а задачі?")))
    (conversation,) = real_eval.load(path)
    assert conversation.id == "m-2026-11-27" and conversation.starts and conversation.zone == "Europe/Berlin"
    assert [t.text for t in conversation.turns] == ["які плани?", "а задачі?"]
    assert conversation.turns[0].at == datetime(2026, 11, 27, 15, 37, 45, tzinfo=UTC)


@pytest.mark.parametrize(
    "row",
    [
        conversation_row(),
        conversation_row(turn_row("x", wanted="")),
        conversation_row(turn_row("x", at="2026-11-27T15:37:45")),
        conversation_row(turn_row("x", extra=1)),
        conversation_row(turn_row("x"), extra=1),
    ],
)
def test_load_names_the_place_of_a_wrong_row(tmp_path: Path, row: dict[str, Any]) -> None:
    path = write(tmp_path / "c.jsonl", conversation_row(turn_row("ok")) | {"id": "a"}, row)
    with pytest.raises(RealEvalError, match=r"c\.jsonl:2"):
        real_eval.load(path)


def test_load_refuses_an_id_twice(tmp_path: Path) -> None:
    path = write(tmp_path / "c.jsonl", conversation_row(turn_row("a")), conversation_row(turn_row("b")))
    with pytest.raises(RealEvalError, match="id двічі"):
        real_eval.load(path)


def test_first_five_is_the_first_three_turns_of_a_conversation_that_starts() -> None:
    started = real_eval.parse(conversation_row(*[turn_row(str(n)) for n in range(5)]))
    middle = real_eval.parse(conversation_row(turn_row("x"), starts=False))
    assert [real_eval.first_five(started, n) for n in range(5)] == [True, True, True, False, False]
    assert not real_eval.first_five(middle, 0)


def test_replay_plays_each_turn_through_the_app_at_its_own_time_on_the_seeded_world() -> None:
    def answer(n: int, sent: Sent) -> Any:
        if not sent.is_tools:
            return text_answer({"intent": "other"})
        if "які плани" in sent.text():
            return call_answer(("calendar_list", {"period": "today"}))
        return call_answer(("tasks_list", {}))

    conversation = real_eval.parse(conversation_row(turn_row("які плани?"), turn_row("а задачі?")))
    config = dataclasses.replace(real_eval.replay_config({}), lead=False)  # the old path's script
    client = FakeClient(answer)
    played = real_eval.replay(conversation, config, AI(lambda: client, config), connect)

    assert [p.error for p in played] == [None, None]
    first, second = (p.reply or {} for p in played)
    assert "Лікар" in json.dumps(first, ensure_ascii=False), first  # the seeded event of that Friday
    assert "Хліб" in json.dumps(second, ensure_ascii=False), second
    assert played[0].writes == {
        "calendar": {"added": [], "removed": []},
        "tasks": {"added": [], "removed": []},
    }
    assert any("які плани?" in s.text() for s in client.models.sent)


def test_next_reply_to_is_the_question_of_the_last_reply() -> None:
    question = {"kind": "plan", "id": "p-1", "fingerprint": "f", "expires_in_s": 60}
    assert real_eval.next_reply_to({"text": "Записати?", "question": question}) == {
        "kind": "plan",
        "id": "p-1",
        "fingerprint": "f",
    }
    assert real_eval.next_reply_to({"text": "Добре"}) is None and real_eval.next_reply_to(None) is None


def test_judge_prompt_holds_the_turn_its_wish_and_the_replayed_answers_before_it() -> None:
    conversation = real_eval.parse(
        conversation_row(turn_row("перша"), turn_row("друга", wanted="хоче друге"))
    )
    played = [
        Played(conversation.turns[0], {"text": "Відповідь один"}, {}, 1.0),
        Played(conversation.turns[1], {"text": "Відповідь два", "plan": {"items": ["x"]}}, {"tasks": 1}, 1.0),
    ]
    prompt = real_eval.judge_prompt(conversation, played, 1)
    assert "Людина: перша\nЗастосунок: Відповідь один" in prompt
    assert "Фраза: друга" in prompt and "Що людина хотіла: хоче друге" in prompt
    assert "Відповідь два" in prompt and '"plan"' in prompt and '{"tasks": 1}' in prompt


def test_judge_reads_the_verdict_and_names_a_place_only_for_a_failure() -> None:
    def judged(answer: dict[str, Any]) -> Verdict:
        return real_eval.judge(FakeClient(lambda n, s: text_answer(answer)), "judge", "prompt")

    assert judged({"ok": True, "place": "asr", "why": "так"}) == Verdict(True, None, "так")
    assert judged({"ok": False, "place": "action", "why": "ні"}) == Verdict(False, "action", "ні")
    assert judged({"ok": False, "place": "none", "why": "?"}).place == "understanding"


def test_main_writes_one_result_with_the_whole_number_and_the_first_five(tmp_path: Path) -> None:
    rows = [conversation_row(*[turn_row(f"фраза {n}") for n in range(4)])]
    write(tmp_path / real_eval.DATASET, *rows)

    def answer(n: int, sent: Sent) -> Any:
        if sent.is_tools:
            return call_answer(("tasks_list", {}))
        if sent.model == real_eval.JUDGE_MODEL:
            return text_answer(
                {"ok": "фраза 0" in sent.text().split("Фраза: ")[1][:10], "place": "action", "why": "-"}
            )
        return text_answer({"intent": "other"})

    said: list[str] = []
    code = real_eval.main(
        tmp_path,
        {},
        lambda config, timeout: FakeClient(answer),
        connect,
        lambda root: ("a" * 40, False),
        lambda: datetime(2026, 12, 3, 12, tzinfo=UTC),
        said.append,
    )
    assert code == 0, said
    (result,) = (tmp_path / real_eval.RESULTS).iterdir()
    assert result.name == "real-20261203T120000Z-aaaaaaa.json"
    doc = json.loads(result.read_text(encoding="utf-8"))
    assert doc["summary"] == {
        "right": 1,
        "total": 4,
        "unjudged": 0,
        "first_five_right": 1,
        "first_five_total": 3,
        "places": {"asr": 0, "understanding": 0, "action": 3, "screen": 0, "outside": 0},
    }
    assert "Усього: 1 з 4" in said[-2] and "Перші п'ять хвилин: 1 з 3" in said[-2]


def test_main_without_a_dataset_is_code_2(tmp_path: Path) -> None:
    said: list[str] = []
    code = real_eval.main(
        tmp_path,
        {},
        lambda c, t: None,
        connect,
        lambda r: ("a" * 40, False),
        lambda: datetime.now(UTC),
        said.append,
    )
    assert code == 2 and "Набір не читається" in said[0]


def test_run_counts_a_failed_request_as_a_failure_without_asking_the_judge() -> None:
    conversation: Conversation = real_eval.parse(conversation_row(turn_row("x")))
    turn: Turn = conversation.turns[0]
    asked: list[str] = []

    def decide(prompt: str) -> Verdict:
        asked.append(prompt)
        return Verdict(True, None, "")

    rows = real_eval.run(
        [conversation], lambda c: [Played(turn, None, {}, 0.1, "boom")], decide, lambda s: None
    )
    assert asked == [] and rows[0]["ok"] is False and rows[0]["place"] == "action"


def test_shifted_puts_the_chain_deadline_thirty_seconds_after_the_real_now() -> None:
    config = real_eval.replay_config({})
    at = datetime(2026, 11, 27, 15, 37, 45, tzinfo=UTC)
    later = real_eval.shifted(config, at)
    deadline = at + timedelta(seconds=later.request_timeout_s - 2 * later.call_timeout_s)
    real = datetime.now(UTC) + timedelta(seconds=config.request_timeout_s - 2 * config.call_timeout_s)
    assert abs((deadline - real).total_seconds()) < 5


def test_a_press_before_a_turn_confirms_the_last_plan_and_its_tasks_are_written() -> None:
    soap = {
        "title": "Купити мило",
        "needs_time": False,
        "start_local": None,
        "day": None,
        "duration_min": None,
    }

    def answer(n: int, sent: Sent) -> Any:
        if sent.is_tools:
            return call_answer(("tasks_list" if "покажи" in sent.text() else "tasks_add", {}))
        schema = getattr(sent.config, "response_json_schema", None) or {}
        if "tasks" in schema.get("properties", {}):
            return text_answer({"tasks": [soap]})
        return text_answer({"intent": "other"})

    rows = (turn_row("додай задачу купити мило"), turn_row("покажи задачі", pressed="plan_yes"))
    conversation = real_eval.parse(conversation_row(*rows))
    config = dataclasses.replace(real_eval.replay_config({}), lead=False)  # the old path's script
    client = FakeClient(answer)
    played = real_eval.replay(conversation, config, AI(lambda: client, config), connect)
    assert played[0].reply and played[0].reply.get("plan"), played[0].reply
    assert played[1].pressed is not None and "натиск" not in played[1].pressed, played[1].pressed
    assert "Купити мило" in played[1].pressed and played[1].writes["tasks"]["added"] == [], played[1]
    assert "натиснула «так» під планом" in real_eval.judge_prompt(conversation, played, 1)


def test_main_keeps_judged_turns_when_one_judge_call_fails(tmp_path: Path) -> None:
    write(tmp_path / real_eval.DATASET, conversation_row(*[turn_row(f"фраза {n}") for n in range(3)]))

    def answer(n: int, sent: Sent) -> Any:
        if sent.is_tools:
            return call_answer(("tasks_list", {}))
        if sent.model == real_eval.JUDGE_MODEL:
            if "Фраза: фраза 1" in sent.text():
                raise TimeoutError("the judge is silent")
            return text_answer({"ok": True, "place": "none", "why": "-"})
        return text_answer({"intent": "other"})

    said: list[str] = []
    code = real_eval.main(
        tmp_path, {}, lambda config, timeout: FakeClient(answer), connect, lambda root: ("a" * 40, False),
        lambda: datetime(2026, 12, 3, 12, tzinfo=UTC), said.append,
    )  # fmt: skip
    assert code == 0, said
    doc = json.loads(next((tmp_path / real_eval.RESULTS).iterdir()).read_text(encoding="utf-8"))
    assert (doc["summary"]["right"], doc["summary"]["total"], doc["summary"]["unjudged"]) == (2, 2, 1)
    assert [row["judged"] for row in doc["turns"]] == [True, False, True]
    assert "Неоцінені (суддя не відповів): 1" in said[-2]
