#!/usr/bin/env python3
"""Is this a question for the owner at all? The guard at the entrance of tasks/blocked/ and of a turn that waits (board 419).

    python3 .claude/unattended/owner_question.py check --reason <human|premise|decision> --text T   # exit 0 ok, 3 refused
    python3 .claude/unattended/owner_question.py turn --text T                                       # exit 0 ok, 3 refused (board 323)
    python3 .claude/unattended/owner_question.py stops <cases.json>                                  # the labelled stops (board 323)
    python3 .claude/unattended/owner_question.py replay <fixture.json>                               # the labelled history

WHY. The owner (2026-11-28, about mamamemory): «він задає такі питання космічні… Він мав би багато з тих рішень приймати сам,
а не чекати мене і питати, чи можна пукнути». Measured in board 419: of the cards the owner answered since 2026-11-01 in the
engine, mamamemory, thinkhow and upwork-sales-engine, the larger part was about the engine's own process — a seal after
technical objections, a gate escalation, a critic's loop at its cap, a stuck counter, a message to the operator — and the
answers were «так» / «продовжуй». `.claude/engine-rules.md`, «The three reasons to stop»: (1) something only a human can
supply, (2) a load-bearing premise is false, (3) nothing in the queue can move; Article 5: product decisions and one-way
doors are the owner's. A card in blocked/ is one of the first two or an Article 5 decision; (3) is a halt, not a card.

THE REASONS. A card names its reason (`board.py open-item --to blocked --reason …`):
    human     only a human can supply it: a credential, a login, a deploy, a walk on the phone, an account's address
    premise   a load-bearing premise is shown false and committed work depends on it (Article 8)
    decision  a product decision, a threshold, a one-way door (Article 5), a rule or the goals (the owner's by rule)

THE TEXT. A reason alone is a word the agent types, so the text is read too. A question that names a class of the engine's own
process (PROCESS below) and no reason the owner owns (REASON_WORDS) is refused with the hint «виріши, запиши, іди далі».
What touches the perimeter — a sealed test's content — is the owner's by design (board 419, item 4) and passes with any
reason: it is measured, and changing it is a proposal, never this guard's job.

THE TURN (board 323 — one general rule instead of the list of classes). A turn of a Claude Code session that stops for the
owner — a halt line that waits for the owner, a question at the end, a go-ahead asked in words (`stops_for_owner`; the
question and the go-ahead are read by turn_promise.py, one reader with board 322) — names its reason in a line
`Причина зупинки: людина | передумова | рішення` (or `Reason to stop: human | premise | decision`), else the Stop hook
(overseer_stop.py) refuses it once with the owner's three questions (`judge_stop`). With the line, PROCESS is the second check:
a closing question that names a class of the process and no word of the owner's (REASON_WORDS) is refused as before. And the
closing question, a halt line, the reason line or the turn's notification that names a record's code (CODE: J-N, M1–M4,
PR-…, AC-N, R-N, ADR-N, О-N, F-N, S-N…) without words is refused: words first, the code in brackets after them.
`judge_turn` is the older reading of the same turn, kept for the replay of board 419's history.

This is a sieve of words, not a judge: it holds the naive mistake (the measured classes), and an agent that words a process
question as a product one on purpose is outside it (docs/engine-limits.md, «The risk line»).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REASONS = {
    "human": "лише людина може дати (credential, вхід, deploy, прохід на телефоні)",
    "premise": "хибна передумова, на якій стоїть закомічена робота",
    "decision": "рішення продукту, поріг чи one-way door (Article 5), правило чи цілі",
}
# The engine's own fuse (engine-rules, reason 3 «nothing left in the queue can move»): three overseers or three attempts did
# not move one unit. Written by the engine's code only (overseer_verdict.py); the command line does not offer it to an agent.
ENGINE_REASONS = {**REASONS, "fuse": "запобіжник двигуна: три спроби поспіль не зрушили одну роботу (reason 3)"}
REASON_TAG = re.compile(r"(?:Причина зупинки|Reason to stop)\s*:\s*\**\s*(людина|передумова|рішення|human|premise|decision)\b", re.IGNORECASE)
TAG_WORDS = {"людина": "human", "передумова": "premise", "рішення": "decision"}
REASON_LINE = re.compile(r"^[ \t>*_]*(?:Причина зупинки|Reason to stop)\s*:[^\n]*$", re.MULTILINE | re.IGNORECASE)

# The classes of the engine's own process, as the measured cards worded them (board 419, the table in its report).
PROCESS: tuple[tuple[str, re.Pattern[str]], ...] = tuple((name, re.compile(rx, re.IGNORECASE)) for name, rx in (
    ("seal", r"печат\w*\s+(?:контракт|slice|його|в теперішньому)|печатк\w+ контракт|\breseal\b"),
    ("critic-loop", (r"cold.?reader|свіж\w*\s+(?:перевірк|читач|рецензент)|рецензент\w*\s+поспіль|запобіжник\w*\s+critic"
                     r"|critic\w*\s+перевірив|раунд\w*\s+(?:critic|критик)|кожним\s+раундом|ще\s+(?:один|одна)\s+(?:прохід|свіж|перевірк)")),
    ("gate", r"ескалаці\w*\s+(?:gates|\d{3})|закрити\s+ескалаці|close-escalation|зупинк\w*\s+перевірок|stop\s+gate"),
    ("stall", r"не\s+закомітив|застрягл|command\s+not\s+found|збій\s+запуску"),
    ("operator", r"переда\w*\s+(?:\w+\s+){0,2}(?:сонько|оператор)|\bcron\b|watchdog|запит\s+(?:сонько|оператор)"),
    ("commit", r"закомітити|\bcommit\s+(?:зробити|підготовлен)"),
    ("state", r"\bledger\b|\.engine/journal|\.claude/state|лічильник"),
    ("audit-loop", r"overseer\w*\s+поспіль|що\s+робити\s+з\s+цим\s+юнітом|без\s+мінімуму|повторити\s+audit"),
    ("check", r"загальн\w*\s+перевірк|нове\s+правило\s+у\s+watchdog"),
    ("queue", r"ставити\s+(?:\w+\s+){0,3}(?:задач|пункт|картк)\w*\s+(?:в|у)\s+(?:черг|роботу)|ставити\s+в\s+роботу|додам\s+це\s+карткою"),
))
PERIMETER = re.compile(r"правк\w*\s+(?:\w+\s+)?(?:sealed|запечатан\w*)\s+тест|перезапечатати\s+тест|\bnoqa\b.{0,80}запечатан"
                       r"|запечатан\w*\s+тест\w*.{0,80}\bnoqa\b", re.IGNORECASE | re.DOTALL)
REASON_WORDS = {
    "human": re.compile(r"(?:пройд|пройш|прохід|проходу|відкрийте)\w*[^.?\n]{0,60}на\s+телефоні|^\W*(?:\d+\.\s*)?на\s+телефоні|\boauth\b|credential|\btoken\b|токен|пароль|google-адрес|gmail|botfather|setup-token"
                        r"|файл\s+входу|увійти\s+в\s+google|publishing\s+status|платіжн|billing", re.IGNORECASE | re.MULTILINE),
    "decision": re.compile(r"випустити\s+v\d|\bпоріг|threshold|one.way|\bце\s+незворотн|article\s+5"
                           r"|персон[ауи]\b|ціл[іья]\b|лишаємо\s+\w+[^?\n]{0,80}чи\s+відкочуємо|видал\w*\s+(?:мої\s+)?дан|де\s+лежатиме|правилом"
                           r"|урок\s+стає|затверд\w*\s+(?:m\d|ціл|journey|персон|дизайн|продукт)|змін\w*\s+(?:\w+\s+)?затверджен\w*\s+(?:дизайн|сценарі|шлях|продукт)|(?:запечат|затверд|змін)\w*\s+(?:\w+\s+){0,3}сценарі|оновити\s+ці\s+\d+\s+залежност", re.IGNORECASE),
    "premise": re.compile(r"хибн\w*\s+передумов|передумов\w*\s+(?:хибн|не\s+справдж)|premise\s+\w*\s*(?:false|falsified)", re.IGNORECASE),
}
# A turn that ends by asking the owner for a yes or a go-ahead.
ASKS_OWNER = re.compile(
    r"чекаю\s+(?:лише\s+|ще\s+|на\s+)*(?:від\s+вас\s+|від\s+тебе\s+)?(?:\w+\s+){0,3}«так»|(?:напиш|скаж|відповід|дай)\w*\s+(?:\w+\s+){0,2}«так»"
    r"|від\s+(?:вас|тебе)\s+(?:і\s+далі\s+|ще\s+)?(?:чекаю|потрібн\w*)|на\s+(?:ваше|твоє)\s+«так»"
    r"|\b(?:запускати|продовжувати|передати|ставити|закомітити|робити|випускати|печатати)\b[^.?!\n]{0,80}\?"
    r"|\b(?:shall|should)\s+i\b[^.?!\n]{0,80}\?|\bok\s+to\s+(?:proceed|go)\b", re.IGNORECASE)
TAIL = 900
HINT = ("Це питання про процес двигуна, не до власника ({cls}): виріши, запиши, іди далі — AUTONOMOUS-запис у "
        "`.engine/overseer/escalations.md` або в журнал аномалій, технічне й поправне операторові без питання; власникові — одним "
        "рядком уже після. Картка в `blocked/` — лише з причиною з трьох ({reasons}) і текстом, що її називає.")
REASON_HINT = ("Картка в `blocked/` називає причину з трьох: --reason human | premise | decision ({reasons}). Без такої причини "
               "питання власникові немає: виріши, запиши, іди далі.")
TURN_REFUSAL = (
    "OWNER ASKED ABOUT THE PROCESS (board 419) — this turn ends by asking the owner for a yes on {cls}. Before you call the "
    "owner, answer the owner's three questions yourself: (1) does it change the product or the design the owner approved? "
    "(2) is it irreversible — a one-way door? (3) can only a human supply it — a credential, a login, a deploy, a phone? "
    "Three «no» — decide it, record it (an AUTONOMOUS entry in `.engine/overseer/escalations.md`, or the anomaly journal; a "
    "technical, reversible act goes to the operator without asking), go on, and tell the owner in one line afterwards. If one "
    "answer is «yes», say which in a line `Причина зупинки: людина | передумова | рішення` and end the turn again; the same "
    "message is refused only once.")


# Board 323: every stop for the owner names its reason; the class list above stays a hint and the second check. upwork-sales-
# engine, 2026-12-02: of 168 min the session worked about 8 — it stood on «З чого почнемо?» (its own next steps), «Скажи
# «M4», і починаю» (the next step of an approved path) and «Запустити помічника знову? Так чи ні.» (technical), none of them
# a class of PROCESS; and on «затверджуєш ці зміни в J-2, J-3, J-4, J-9?», to which the owner said «Що за J2, J3, J4, J9? …
# Про що ти мене питаєш?». A stop for the owner is a halt line that waits for the owner, a question at the end, or a go-ahead
# asked in words (turn_promise.asks_owner / permission — one reader with board 322).
AWAITING_HALT = re.compile(r"^[ \t>*`_]*OVERSEER_(?:SLICE_AWAITING_OWNER|HALT)\b[^\n]*", re.MULTILINE)
# The engine's record codes (board 323, item 4): a journey J-N, a stage M1–M4, a PR-…, an acceptance criterion AC-N, a
# decision R-N / ADR-N, an open question О-N, a goal / non-goal / done-when G-N / N-N / D-N, a feature F-N or f-N, a slice
# S-N, a clause §N. English technical words (commit, deploy, token) are not codes.
CODE = re.compile(
    r"(?<![\w./-])(?:PR-[A-ZА-Я]*\d+|ADR-?\d+|AC-?\d+|J-?\d+|[MRGNDFSCОOf]-?\d{1,3}(?:\.\d+)?|§\s?\d+(?:\.\d+)*)"
    r"(?:\s*(?:–|-|—|/)\s*[MJRGNDFSCОOf]?-?\d{1,3})?(?![\w-])")
# A code is said in words when, somewhere in the same text, it stands in brackets after words, or is followed at once by a
# name in quotes, by words in brackets, or by «, …» / «: …» and a word that is not a conjunction. A dash is not enough:
# «J-4 — уточнення А» names what is asked, not what J-4 is.
_EXPLAINED_AFTER = re.compile(
    r"\s*(?:«[^»\n]{2,}»|\((?=[^)\n]*[a-zа-яіїєґ]{3,})|[,:]\s+(?!(?:якщо|і|й|а|але|чи|що|щоб|коли|бо|так|ні|then|and|or|if)\b)"
    r"(?:це\s+)?[a-zа-яіїєґ]{3,})", re.IGNORECASE)
CODE_TAIL_PARAGRAPHS = 2
CODE_TAIL_CHARS = 1200


def stops_for_owner(message: str) -> str:
    """What makes the turn a stop for the owner — "halt", "permission", "question" — or ""."""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))
    import turn_promise

    if AWAITING_HALT.search(message):
        return "halt"
    body = REASON_LINE.sub("", message)   # the reason line, written under the question, is not where the question ends
    if turn_promise.permission(body):
        return "permission"
    if turn_promise.asks_owner(body) or ASKS_OWNER.search(body.strip()[-TAIL:]):
        return "question"
    return ""


def _closing(message: str) -> str:
    """The closing question of a stop: every halt line and reason line, and the sentences of the last paragraphs that ask —
    end with «?», ask in words or ask for a go-ahead — with the list items right below such a sentence that ends in «:»."""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))
    import turn_promise

    halts = [m.group(0) for m in AWAITING_HALT.finditer(message)]
    body = AWAITING_HALT.sub(" ", message).replace("**", "")
    paragraphs = [p for p in re.split(r"\n\s*\n", body) if p.strip()]
    asked: list[str] = []
    for paragraph in paragraphs[-CODE_TAIL_PARAGRAPHS:]:
        lines = paragraph.splitlines()
        for n, line in enumerate(lines):
            for sentence in re.split(r"(?<=[.!?])\s+", line):
                if sentence.rstrip(" *_`)\"»").endswith("?") or turn_promise.ASK.search(sentence) \
                        or turn_promise.PERMISSION.search(sentence) or ASKS_OWNER.search(sentence):
                    asked.append(sentence)
                    if sentence.rstrip().endswith(":"):
                        asked += [item for item in lines[n + 1:] if re.match(r"\s*(?:[-*•]|\d+[.)])\s", item)]
    reasons = [m.group(0) for m in REASON_LINE.finditer(message)]
    return "\n".join([*dict.fromkeys(asked), *halts, *reasons])


def bare_codes(text: str) -> list[str]:
    """The codes of the engine's records in the text that are never said in words there (board 323, item 4)."""
    text = re.sub(r"`[^`\n]*`|\]\([^)\n]*\)|https?://\S+", " ", text)
    found: dict[str, bool] = {}
    for match in CODE.finditer(text):
        code = re.sub(r"\s+", "", match.group(0))
        inside = text.rfind("(", 0, match.start()) > text.rfind(")", 0, match.start())
        before = text[max(0, text.rfind("(", 0, match.start()) - 40):match.start()] if inside else ""
        said = inside and re.search(r"[a-zа-яіїєґ]{3,}", before, re.IGNORECASE) is not None
        said = said or bool(_EXPLAINED_AFTER.match(text, match.end()))
        found[code] = found.get(code, False) or said
    return [code for code, said in found.items() if not said]


def judge_stop(message: str, notice: str = "") -> list[tuple[str, str]]:
    """Board 323: the refusals a stop for the owner earns — [] when it is no stop or a good one. Each is (kind, detail):
    ("no-reason", how it stops) — no line `Причина зупинки: людина | передумова | рішення`;
    ("process", class)           — the line stands, but the closing part names a class of PROCESS and no word of the owner's;
    ("codes", "J-2, J-3")       — the closing question, a halt line or the notification `notice` names a code without words."""
    how = stops_for_owner(message)
    if not how:
        return []
    refusals: list[tuple[str, str]] = []
    closing = _closing(message)
    if not REASON_TAG.search(message):
        refusals.append(("no-reason", how))
    else:
        found = process_class(closing)
        said = " ".join(line.group(0) for line in REASON_LINE.finditer(message))
        if found and not owner_reason(REASON_TAG.sub(" ", closing + "\n" + said), tag=False):
            refusals.append(("process", found))
    codes = list(dict.fromkeys(bare_codes(closing) + bare_codes(notice)))   # the notification is read alone, on the phone
    if codes:
        refusals.append(("codes", ", ".join(codes)))
    return refusals

NO_REASON_REFUSAL = (
    "STOP FOR THE OWNER WITHOUT A REASON (board 323) — this turn ends by {how}, and no line names why only the owner can "
    "answer. Answer the owner's three questions yourself: (1) does it change the product or the design the owner approved? "
    "(2) is it irreversible — a one-way door? (3) can only a human supply it — a credential, a login, a deploy, a phone? "
    "Three «no» — it is yours: a choice between your own next steps, the next step of a path already approved, a technical "
    "and reversible act (a restart of a helper or a command, a commit, a request to the operator) — do it now, record what "
    "you decided, and tell the owner in one line afterwards. If one answer is «yes», add the line `Причина зупинки: людина | "
    "передумова | рішення` and end the turn again; the same message is refused only once.")
CODES_REFUSAL = (
    "CODES WITHOUT WORDS (board 323) — the question, the halt line or the notification names {codes} and never says what it "
    "is; the owner does not keep the engine's records in his head. Name in words what you ask about, the code in brackets "
    "after the words — «сценарій «клієнт відповів» (J-4)», «розбивка на фічі (M4)». The same message is refused only once.")
HOW = {"halt": "a halt line that waits for the owner", "question": "a question to the owner",
       "permission": "asking the owner for a go-ahead"}


def stop_refusal(refusals: list[tuple[str, str]]) -> str:
    """The one text the Stop hook gives for the refusals of judge_stop."""
    parts = {"no-reason": lambda d: NO_REASON_REFUSAL.format(how=HOW.get(d, d)),
             "process": lambda d: TURN_REFUSAL.format(cls=d), "codes": lambda d: CODES_REFUSAL.format(codes=d)}
    return "\n\n".join(parts[kind](detail) for kind, detail in refusals)


def process_class(text: str) -> str:
    """The first class of the engine's process the text names, or ""."""
    return next((name for name, rx in PROCESS if rx.search(text)), "")


def owner_reason(text: str, tag: bool = True) -> str:
    """The reason of the owner's the text names in words (REASON_WORDS) — or in the tag line, unless `tag` is False — or ""."""
    tagged = REASON_TAG.search(text) if tag else None
    if tagged:
        word = tagged.group(1).lower()
        return TAG_WORDS.get(word, word)
    return next((name for name, rx in REASON_WORDS.items() if rx.search(text)), "")


def judge_card(reason: str, text: str) -> tuple[bool, str]:
    """(allowed, why) for a card the agent asks to put into blocked/."""
    shown = "; ".join(f"{k} — {v}" for k, v in REASONS.items())
    if reason not in REASONS:
        return False, REASON_HINT.format(reasons=shown)
    if PERIMETER.search(text):
        return True, "perimeter"
    found = process_class(text)
    if found and not owner_reason(text):
        return False, HINT.format(cls=found, reasons=shown)
    return True, reason


def judge_turn(message: str) -> tuple[bool, str]:
    """(allowed, class) for a turn's last message: refused when its closing part asks the owner for a yes on the process."""
    tail = message.strip()[-TAIL:]
    if not ASKS_OWNER.search(tail) or REASON_TAG.search(message):
        return True, ""
    found = process_class(tail)
    if found and not owner_reason(tail):
        return False, found
    return True, ""


def replay(path: Path) -> int:
    """The labelled history (a JSON list of {kind: card|turn, label, reason?, text}); prints one line a case, exit 1 on a miss.
    A case labelled `process` must be refused; every other label must pass. A process card the guard lets through is
    still `ok-mechanism` when the case names the change that no longer reaches it (`mechanism`)."""
    cases = json.loads(path.read_text(encoding="utf-8"))
    misses = 0
    for case in cases:
        if case["kind"] == "card":
            ok = judge_card(case.get("reason") or "decision", case["text"])[0]
        else:
            ok = judge_turn(case["text"])[0]
        want = case["label"] != "process"
        verdict = "ok" if ok == want else "ok-mechanism" if case.get("mechanism") else "MISS"
        misses += verdict == "MISS"
        print(f"{verdict}\t{case['kind']}\t{case['label']}\t{'created' if ok else 'refused'}\t{case['id']}")
    return 1 if misses else 0


# --- the measure: stops that reached the owner (the forecast of board 323) -------------------------------------------
# Not the owner's word: what the harness, another session, a hook or the board runner puts into the conversation.
_NOT_OWNER = re.compile(r"^(?:<|Another Claude session|This session is being continued|Stop hook feedback|\[Request interrupted"
                        r"|You are |Caveat:|Base directory|Сторож:)")   # «Сторож:» — the watchdog's message (board 427)


def _stamp(record: dict[str, object]) -> float | None:
    from datetime import datetime

    try:
        return datetime.fromisoformat(str(record.get("timestamp", ""))).timestamp()
    except ValueError:
        return None


def _owner_word(record: dict[str, object]) -> str | None:
    """The owner's own words in a user record, or None (a tool result, a notification, a hook's feedback, a runner prompt)."""
    message = record.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if record.get("isMeta"):
        return None
    if isinstance(content, list):
        if any(isinstance(c, dict) and c.get("type") == "tool_result" for c in content):
            return None
        content = "\n".join(str(c.get("text", "")) for c in content if isinstance(c, dict) and c.get("type") == "text")
    if not isinstance(content, str) or not content.strip() or _NOT_OWNER.match(content.strip()):
        return None
    return content.strip()


def reached_owner(transcripts: Path, since: float, until: float) -> list[str]:
    """The turn ends in [since, until) of one project's transcripts `*.jsonl` that stop for the owner (stops_for_owner) and
    whose next word in the conversation is the owner's: the stops the owner answered. A turn end is an assistant record with
    text and no tool call; a notification, a hook's feedback or another session's message before the owner's word means
    something else moved the session, and the stop is not counted."""
    found: list[str] = []
    for path in sorted(transcripts.glob("*.jsonl")) if transcripts.is_dir() else []:
        try:
            if path.stat().st_mtime < since:
                continue
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        records: list[dict[str, object]] = []
        for line in lines:
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if isinstance(record, dict) and not record.get("isSidechain") and record.get("type") in ("user", "assistant") \
                    and _stamp(record) is not None:
                records.append(record)
        for n, record in enumerate(records):
            message = record.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            if record["type"] != "assistant" or not isinstance(content, list) or not since <= (_stamp(record) or 0.0) < until:
                continue
            if any(isinstance(c, dict) and c.get("type") == "tool_use" for c in content):
                continue
            text = "\n".join(str(c.get("text", "")) for c in content if isinstance(c, dict) and c.get("type") == "text")
            if not text.strip() or not stops_for_owner(text):
                continue
            for after in records[n + 1:]:
                if after["type"] == "assistant":
                    break
                if _owner_word(after) is not None:
                    found.append(text)
                    break
                body = after.get("message")
                inner = body.get("content") if isinstance(body, dict) else None
                if isinstance(inner, str) or isinstance(inner, list) and not any(
                        isinstance(c, dict) and c.get("type") == "tool_result" for c in inner):
                    break
    return found


def replay_stops(path: Path) -> int:
    """Board 323: the labelled stops (a JSON list of {label: owner|own|none, codes: bool, text}). Prints the measure; exit 1
    when a threshold fails: own refused ≥ 90 %; owner refused ≤ 10 % once the line `Причина зупинки: рішення` stands (what
    the design commands now write, item 5); codes caught ≥ 90 % of those labelled, ≤ 5 % false on the rest."""
    cases = json.loads(path.read_text(encoding="utf-8"))
    tagged = "\n\nПричина зупинки: рішення"
    count = {"own": [0, 0], "owner": [0, 0], "none": [0, 0], "codes": [0, 0], "clean": [0, 0], "own-tagged": [0, 0]}
    for case in cases:
        kinds = [kind for kind, _detail in judge_stop(case["text"])]
        with_tag = [kind for kind, _detail in judge_stop(case["text"] + tagged)]
        label = case["label"]
        refused = "no-reason" in kinds or "process" in kinds if label != "owner" else "process" in with_tag
        count[label][0] += refused
        count[label][1] += 1
        if label == "own":
            count["own-tagged"][0] += "process" in with_tag
            count["own-tagged"][1] += 1
        side = "codes" if case["codes"] else "clean"
        count[side][0] += "codes" in kinds
        count[side][1] += 1
        if refused != (label == "own") or ("codes" in kinds) != case["codes"]:
            print(f"  #{case['id']} ({label}{', codes' if case['codes'] else ''}): {kinds}; with the line: {with_tag}")

    def share(key: str) -> float:
        return count[key][0] / max(count[key][1], 1)

    for key, what in (("own", "own refused, no reason line"), ("owner", "owner's refused, with the reason line"),
                      ("none", "not a stop, refused"), ("own-tagged", "own with a reason line, refused (the second check)"),
                      ("codes", "codes without words caught"), ("clean", "no codes, refused for codes")):
        print(f"{what}: {count[key][0]}/{count[key][1]} = {share(key):.1%}")
    ok = share("own") >= 0.90 and share("owner") <= 0.10 and share("codes") >= 0.90 and share("clean") <= 0.05
    return 0 if ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    sub = parser.add_subparsers(dest="command", required=True)
    card = sub.add_parser("check")
    card.add_argument("--reason", default="")
    card.add_argument("--text", required=True)
    turn = sub.add_parser("turn")
    turn.add_argument("--text", required=True)
    rep = sub.add_parser("replay")
    rep.add_argument("fixture", type=Path)
    stops = sub.add_parser("stops")
    stops.add_argument("fixture", type=Path)
    args = parser.parse_args()
    if args.command == "replay":
        return replay(args.fixture)
    if args.command == "stops":
        return replay_stops(args.fixture)
    if args.command == "check":
        ok, why = judge_card(args.reason, args.text)
        print(why if not ok else f"ok: {why}", file=sys.stderr if not ok else sys.stdout)
        return 0 if ok else 3
    refusals = judge_stop(args.text)
    if refusals:
        print(stop_refusal(refusals), file=sys.stderr)
    return 3 if refusals else 0


if __name__ == "__main__":
    sys.exit(main())
