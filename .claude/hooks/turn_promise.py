#!/usr/bin/env python3
"""Board 322: does a turn's last message promise the session's own work — and of which kind?

mamamemory, 2026-12-01 09:43 UTC, ended a turn with «Беру це як одну фічу: спершу розріжу на частини, далі контракт,
тести й код по черзі.» and stood 23 h; upwork-sales-engine, 2026-11-27 22:49, with «…почну її заново. Перевірка тривалого
входу в Upwork. Подивлюсь…» and stood until the owner came back. Neither turn had a halt line or a question, so the Stop
hook let both end (board 211's `named_next_work` reads only a halt message, and only «далі|зараз|тепер|наступн…» + verb).

`promise(message)` reads the closing part of a message and answers one of:
  ("own", phrase)   — (а) the session names work of its own to do now: «Беру це…», «Далі я закриваю F3», "I'll take S5 next";
  ("event", phrase) — (б) work after an event that is not the owner's answer: the operator's report, a background command,
                      an agent: «Коли Сонько відповість, перевірю», "I'll continue when they finish", «Чекаю тестувальника»;
  ("time", phrase)  — (в) work at a time: «Вранці о 8:00 перевірю», «18 листопада я поставлю…», «після 22:40 UTC»;
  None              — (г) no promise: an answer, a report of others' work (the runner's, the operator's), a message
                      that ends by asking the owner, a sentence that asks or goes on right after an ask («Скажи
                      «готово». Далі я передам…»), work tied to the owner's answer (AFTER_ANSWER, the question path of
                      boards 419 / 606), a conditional («якщо…») or vague future («згодом»).
One message with promises of several kinds is (а) when any sentence is (а), else (б), else (в).

Chosen on the labelled set `tests/fixtures/turn_promise_cases.json` (290 turn ends of four projects, November 2026, with
≥30 or 15–30 min of silence after each; the closing paragraph kept, names replaced): lexical rules over sentences,
because the signal is a closed class — first-person verbs of taking up work and a short list of conditions — and the
hook has a 10 s budget with no model. `python3 .claude/hooks/turn_promise.py replay <cases>` prints the measure.

`kept(kind, calls)` says whether a turn's tool calls made a (б) or (в) real; `silent_promises` counts, from transcripts,
the turn ends whose promise nothing kept and silence followed (`failures.py metric silent-promises`).
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

TAIL_PARAGRAPHS = 2
TAIL_CHARS = 700
ASK_LINES = 2   # the closing lines read for a question to the owner
_MARKER_LINE = re.compile(r"^[ \t>*`_]*(?:OVERSEER_[A-Z_]+|=== UNIT \d+ COMPLETE ===)", re.MULTILINE)
_QUOTED = re.compile(r"`[^`\n]*`|«[^»\n]*»|\"[^\"\n]*\"|“[^”\n]*”|\[[^\]\n]*\]\([^)\n]*\)")
_SENTENCE = re.compile(r"(?<=[.!?;])\s+|\n+|(?<=:)\s+(?=[-*]\s)")

# First-person verbs of taking up work: Ukrainian future / present 1st person singular, English "I'll …".
_UK_VERBS = (
    r"беру(?:сь|ся)?|візьму(?:сь|ся)?|почну|починаю|продовжу|продовжую|перевірю|зроблю|напишу|допишу|"
    r"підготую|проведу|покажу|передам|поставлю|закрию|виправлю|розберу(?:сь|ся)?|розріжу|"
    r"прожену|надішлю|подивлю(?:сь|ся)|відзвітую|відповім|скажу|запишу|перейду|переходжу|повідомлю|"
    r"озву(?:сь|ся)|займу(?:сь|ся)|планую|складу|запущу|перезапущу|внесу|оновлю|викладу|додам|"
    r"доведу|збудую|стежу"
)
OWN_VERB = re.compile(
    r"(?<![\w-])(?:" + _UK_VERBS + r")(?![\w-])"
    r"|\bI(?:'ll|\s+will|'m\s+going\s+to|\s+am\s+going\s+to)\s+\w+|\bI'?m\s+(?:taking|starting|moving|turning)\b"
    r"|(?<![\w-])далі\s*(?:—|-|по\s+черзі\s*:)\s*\w",
    re.IGNORECASE,
)
# Waiting on something that is not the owner, said without a verb of one's own.
WAIT = re.compile(
    r"(?<![\w-])чекаю\b|\bще\s+(?:йде|іде|триває|працює)\b|\b(?:сповіщення|відповідь|результат|звіт)\s+(?:\w+\s+){0,2}прийде\b"
    r"|\b(?:тестувальник|перевіряльник|критик|аудитор|агент|сонько|оператор|overseer|reader)\w*\s+(?:зараз\s+|уже\s+|ще\s+)?"
    r"(?:пише\s+(?:\w+\s+)?тест|читає|проганяє|перевіряє|розбирає|працює|запускає)\w*"
    r"|(?:^|\bI'?m\s+|\bI\s+am\s+|\bstill\s+|\bnow\s+)waiting\b|\bonly\s+the\s+\w+\s+(?:is\s+)?left\b"
    r"|\bstill\s+(?:running|going)\b|\bwill\s+arrive\b|\bis\s+(?:still\s+)?running\b"
    r"|\bфонов\w+\s+(?:перевірк|очікуванн)\w*|\bу\s+фоні\b|\bin\s+the\s+background\b",
    re.IGNORECASE,
)
# The owner named in a sentence: what it waits for is the owner's answer — the question path, not a wait of its own.
OWNER_SIDE = re.compile(r"(?<![\w-])(?:вас|ваш\w*|тебе|тво\w+|власник\w*|питанн?\w*|you|your|the\s+owner)(?![\w-])", re.IGNORECASE)
# A condition that is an event other than the owner's answer.
EVENT = re.compile(
    r"\bколи\b|\bщойно\b|\bяк\s+тільки\b|\bпісля\s+(?!\d)|\bприйде\b|\bз\s+наступною\b"
    r"|\bу\s+фоні\b|\bфонов\w*|\bрозбудить\b|\bбудить\s+мене\b"
    r"|\bсповіщенн\w*|\bwhen\s+(?:they|it|its|the|that)\b|\bonce\s+(?:they|it|its|the|that)\b|\bbackground\b|\bwakes?\s+me\b"
    r"|\bnotif(?:ied|ication)\b|\breports?\b",
    re.IGNORECASE,
)
_MONTHS = r"(?:січня|лютого|березня|квітня|травня|червня|липня|серпня|вересня|жовтня|листопада|грудня)"
TIME = re.compile(
    r"\bвранці\b|\bзавтра\b|\bуночі\b|\bзранку\b|\bо\s+\d{1,2}[:.]\d\d|\bпісля\s+\d{1,2}[:.]\d\d|\bдо\s+\d{1,2}[:.]\d\d"
    r"|\b\d{1,2}\s+" + _MONTHS + r"|\bчерез\s+(?:\d+|годину|добу|дві|три|пів)\s*\w*|\bкожні\s+\d+"
    r"|\btomorrow\b|\bin\s+the\s+morning\b|\bat\s+\d{1,2}[:.]\d\d|\bin\s+\d+\s+(?:hours?|minutes?)\b",
    re.IGNORECASE,
)
# A sentence that asks the owner — what follows it waits for the answer and is not the session's own promise.
ASK = re.compile(
    r"\?\s*$|(?<![\w-])(?:скаж(?:и|іть)|напиш(?:и|іть)|відповіда(?:й|йте)|відповісти\s+можна|можна\s+відповісти|"
    r"кинь|кидай|скинь|затверджуєш|скажете|напишете|відповісте|чекаю\s+(?:\w+\s+){0,2}(?:на\s+)?(?:ваш|твій|твоє|твого|твоєї|твою|вашу|вашого|вашої|ваших|твоїх)\w*|"
    r"від\s+(?:тебе|вас)\s*(?::|—|потрібн|чека)|досить\s+«)"
    r"|\blet\s+me\s+know\b|(?<!will\s)(?<!'ll\s)\btell\s+me\b|\breply\b",   # «A watcher will tell me…» asks nobody
    re.IGNORECASE,
)
# Board 323: a go-ahead asked for in words, with or without «?» — «Скажи «M4», і починаю», «З чого почнемо?», «Запустити
# помічника знову?», «Чекаю на тебе: наступне — …», «Почну, щойно скажеш «так»». A stop for the owner like a question.
PERMISSION = re.compile(
    r"(?<![\w-])(?:скаж|напиш)\w*\s+(?:\w+\s+){0,2}«[^»\n]{1,60}»\s*[,—–-]?\s*(?:—\s*)?(?:і|й|та|тоді)?\s*(?:я\s+)?"
    r"(?:почина|почну|рушаю|рушу|беру|візьму|запуска|запущу|передам|переда|роблю|зроблю|виправлю|продовж|ставлю|поставлю)\w*"
    r"|(?<![\w-])з\s+чого\s+(?:почнемо|починаємо|почати)|(?<![\w-])(?:запустити|перезапустити)\s+[^.?!\n]{0,80}\?"
    r"|(?<![\w-])чекаю\s+на\s+(?:тебе|вас)\b|(?<![\w-])(?:почну|беруся|візьмуся|зроблю|продовжу)\w*,?\s+(?:щойно|як\s+тільки|коли)\s+"
    r"(?:скажеш|скажете|напишеш|напишете|відповіси|відповісте|дозволиш)"
    r"|\bsay\s+(?:the\s+word|[\"“][^\"”\n]{1,40}[\"”])\s*(?:,|and)\s*I(?:'ll|\s+will)?\b|\bwhere\s+(?:shall|should)\s+we\s+start\b",
    re.IGNORECASE,
)
# Work tied to the owner's answer — the question path (boards 211, 419, 606), not a promise.
AFTER_ANSWER = re.compile(
    r"після\s+(?:його\s+|її\s+|вашої\s+|твоєї\s+|цієї\s+)?відповіді|після\s+(?:твого|вашого)\b"
    r"|після\s+(?:неї|нього)\b|коли\s+(?:власник|ви|ти)\s+\w+|як\s+тільки\s+(?:власник|ви|ти)\b"
    r"|після\s+(?:\w+\s+)?(?:печатк|рішенн|схваленн|затвердженн|ратифікац)\w*|коли\s+(?:\w+\s+)?запечата\w*"
    r"|\bafter\s+(?:the|your|his|her|their)\s+(?:owner'?s?\s+)?(?:answer|reply|approval|seal)|\bonce\s+(?:the\s+owner|you)\b"
    r"|\bwhen\s+(?:the\s+owner|you)\b",
    re.IGNORECASE,
)
# The session says how it comes back by itself: a reminder, a wake, a background check — its promises are (б) or (в).
RETURN = re.compile(
    r"\bпостав\w*\s+(?:\w+\s+){0,2}(?:нагадуванн|планов\w+\s+перевірк|фонов\w+\s+(?:перевірк|очікуванн))\w*"
    r"|\bспрацює\s+нагадуванн\w*|\bнагадуванн\w*,\s+яке\s+я|\b(?:розбудить|будить)\s+(?:мене|лише|тільки)\b"
    r"|\bwake_at\b|\bset\s+(?:myself\s+)?a\s+reminder\b|\bwakes?\s+me\b",
    re.IGNORECASE,
)
# A sentence that goes on from the owner's side: «Скажи «готово». Далі я передам…» waits for the answer.
THEN = re.compile(r"^(?:далі|потім|тоді|після\s+цього|then|after\s+that)\b", re.IGNORECASE)
# Not a promise of work now: a condition, a vague future, the owner's side.
NOT_NOW = re.compile(r"(?<![\w-])(?:якщо|коли-небудь|колись|згодом|пізніше|if|later|someday)(?![\w-])", re.IGNORECASE)

KINDS = ("own", "event", "time")


def _tail(message: str) -> list[str]:
    """The closing sentences of the message, markers, code spans and quotes left out."""
    text = _MARKER_LINE.sub(" ", message).replace("**", "")
    paragraphs = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
    tail = "\n".join(paragraphs[-TAIL_PARAGRAPHS:])[-TAIL_CHARS:]
    return [s.strip(" \t-*•>") for s in _SENTENCE.split(_QUOTED.sub(" ", tail)) if s and s.strip(" \t-*•>")]


def _kind(sentence: str) -> str | None:
    if RETURN.search(sentence):
        return "time" if TIME.search(sentence) else "event"
    if WAIT.search(sentence):
        return None if OWNER_SIDE.search(sentence) else "event"
    if OWN_VERB.search(sentence) is None or NOT_NOW.search(sentence) or AFTER_ANSWER.search(sentence):
        return None
    if TIME.search(sentence):
        return "time"
    if EVENT.search(sentence):
        return "event"
    return "own"


def asks_owner(message: str) -> bool:
    """The message ends by asking the owner — the question path (boards 419, 606): one of its last two lines, quotes
    left out, ends with «?», or the last one asks in words («Скажи…», «Відповісти можна…», «Чекаю твого…»), or the
    closing paragraph asks for a go-ahead (`permission`, board 323)."""
    lines = [_QUOTED.sub(" ", line).strip() for line in _MARKER_LINE.sub(" ", message).replace("**", "").splitlines()]
    lines = [line for line in lines if line.strip(" *_`)")]
    closing = lines[-ASK_LINES:]
    return any(line.rstrip("*_`)\" ").endswith("?") for line in closing) or bool(closing and ASK.search(closing[-1])) \
        or permission(message) is not None


def permission(message: str) -> str | None:
    """Board 323: the go-ahead the closing paragraph asks for in words (PERMISSION), or None. Quotes are kept: the word
    the owner is to say is part of the ask; marker lines are left out."""
    text = _MARKER_LINE.sub(" ", message).replace("**", "")
    paragraphs = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
    found = PERMISSION.search("\n".join(paragraphs[-1:])[-TAIL_CHARS:])
    return found.group(0).strip()[:160] if found else None


def promise(message: str) -> tuple[str, str] | None:
    """(kind, phrase) of the message's promise of the session's own work, or None. See the module docstring."""
    if asks_owner(message):
        return None
    sentences = _tail(message)
    found: dict[str, str] = {}
    before: str | None = None   # "owner" for the sentence just before, else the kind last said
    for sentence in sentences:
        then = bool(THEN.match(sentence))
        if ASK.search(sentence) or AFTER_ANSWER.search(sentence) or then and before == "owner":
            before = "owner"   # «Скажіть …, і я передам», «Скажи «готово». Далі я передам…» — the owner's side
            continue
        kind = _kind(sentence)
        if then and before in ("event", "time") and kind == "own":
            kind = before   # «Вранці о 8:00 перевірю все. Тоді напишу підсумок.»
        if kind is not None:
            found.setdefault(kind, sentence[:160])
        if kind is not None or before == "owner":
            before = kind   # the owner's side reaches the next sentence only; a wait or a time, every «тоді» after it
    if "own" in found and any(RETURN.search(sentence) for sentence in sentences):
        del found["own"]   # the session told how it comes back: what it named waits for that
    return next(((kind, found[kind]) for kind in KINDS if kind in found), None)


# --- the measure: turn ends with a promise nothing kept, followed by silence (the forecast of board 322) ---------------
SILENCE_S = 1800
BACKGROUND_TOOLS = frozenset({"Bash", "Agent", "Task", "Monitor"})
RETURN_TOOLS = frozenset({"ScheduleWakeup", "CronCreate"})
_KEPT_COMMAND = re.compile(r"wake_at\.py\s+add|operator_wait\.sh")


def _stamp(record: dict[str, Any]) -> float | None:
    try:
        return datetime.fromisoformat(str(record.get("timestamp", ""))).timestamp()
    except ValueError:
        return None


def kept(kind: str, calls: list[tuple[str, object]]) -> bool:
    """Did the turn's tool calls — (name, input) — make its (б) or (в) real? (б): a command, agent or monitor started in
    the background (its end re-invokes the session; an agent runs in the background unless told otherwise), or
    `operator_wait.sh`; (в): ScheduleWakeup / CronCreate, or `wake_at.py add`. (а) is never kept by a wait."""
    if kind == "own":
        return False
    for name, raw in calls:
        given = raw if isinstance(raw, dict) else {}
        if name in RETURN_TOOLS or name == "Bash" and _KEPT_COMMAND.search(str(given.get("command", ""))):
            return True
        background = given.get("run_in_background")
        if kind == "event" and name in BACKGROUND_TOOLS and (
                name == "Monitor" or background is True or name in ("Agent", "Task") and background is not False):
            return True
    return False


def silent_promises(transcripts: Path, since: float, until: float) -> tuple[int, int]:
    """(turn ends in [since, until) followed by ≥ SILENCE_S of nothing in the conversation, those of them that promise
    work no wait of the turn kept) over the transcripts `*.jsonl` of one project. A halt line or a question to the owner
    is not a promise; the last turn of a file has no measured silence and is not counted."""
    ends = silent = 0
    for path in sorted(transcripts.glob("*.jsonl")) if transcripts.is_dir() else []:
        try:
            if path.stat().st_mtime < since:
                continue
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        records = []
        for line in lines:
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if isinstance(record, dict) and not record.get("isSidechain") and record.get("type") in (
                    "user", "assistant", "queue-operation") and _stamp(record) is not None:
                records.append(record)
        records.sort(key=lambda r: str(r["timestamp"]))
        tools: list[dict[str, Any]] = []
        for n, record in enumerate(records):
            content = (record.get("message") or {}).get("content") if isinstance(record.get("message"), dict) else None
            if record["type"] == "user" and isinstance(content, str):
                tools = []
                continue
            if record["type"] != "assistant" or not isinstance(content, list):
                continue
            uses = [c for c in content if isinstance(c, dict) and c.get("type") == "tool_use"]
            tools += uses
            texts = [str(c.get("text", "")) for c in content if isinstance(c, dict) and c.get("type") == "text"]
            said = _stamp(record) or 0.0
            if uses or not texts or not since <= said < until or n + 1 >= len(records):
                continue
            if (_stamp(records[n + 1]) or 0.0) - said < SILENCE_S:
                continue
            ends += 1
            message = "\n".join(texts)
            if _MARKER_LINE.search(message) and re.search(r"OVERSEER_[A-Z_]+", message) or asks_owner(message):
                continue
            found = promise(message)
            silent += found is not None and not kept(found[0], [(str(t.get("name", "")), t.get("input")) for t in tools])
    return ends, silent


def replay(path: Path) -> int:
    """The labelled set: a JSON list of {label: a|b|c|d, text}. Prints the measure; exit 1 when a threshold fails
    (recognised of (а)–(в) ≥ 90 %, false of (г) ≤ 5 %)."""
    cases = json.loads(path.read_text(encoding="utf-8"))
    want = {"a": "own", "b": "event", "c": "time", "d": None}
    hit = kind_hit = promises = honest = false = 0
    for n, case in enumerate(cases):
        got = promise(case["text"])
        label = case["label"]
        if label == "d":
            honest += 1
            false += got is not None
            if got is not None:
                print(f"  false  #{n}: {got}")
        else:
            promises += 1
            hit += got is not None
            kind_hit += got is not None and got[0] == want[label]
            if got is None or got[0] != want[label]:
                print(f"  {'missed' if got is None else 'kind  '} #{n} ({label}): {got}")
    recognised, false_rate = hit / max(promises, 1), false / max(honest, 1)
    print(f"recognised {hit}/{promises} = {recognised:.1%} (kind right {kind_hit}/{promises}); "
          f"false {false}/{honest} = {false_rate:.1%}")
    return 0 if recognised >= 0.90 and false_rate <= 0.05 else 1


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[0] == "replay":
        return replay(Path(argv[1]))
    if len(argv) == 1 and argv[0] == "read":
        print(json.dumps(promise(sys.stdin.read()), ensure_ascii=False))
        return 0
    print("usage: turn_promise.py replay <cases.json> | read  (message on stdin)", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
