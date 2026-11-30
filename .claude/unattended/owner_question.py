#!/usr/bin/env python3
"""Is this a question for the owner at all? The guard at the entrance of tasks/blocked/ and of a turn that waits (board 419).

    python3 .claude/unattended/owner_question.py check --reason <human|premise|decision> --text T   # exit 0 ok, 3 refused
    python3 .claude/unattended/owner_question.py turn --text T                                       # exit 0 ok, 3 refused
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

THE TURN. A turn of a Claude Code session that ends by asking the owner for a yes (ASKS_OWNER) and whose closing part names a
class of the process and no reason of the owner's is refused once by the Stop hook (overseer_stop.py) with the owner's three
questions. A turn can name its reason itself in a line `Причина зупинки: людина | передумова | рішення` (or `Reason to stop:
human | premise | decision`); such a line is taken as said.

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

# The classes of the engine's own process, as the measured cards worded them (board 419, the table in its report).
PROCESS: tuple[tuple[str, re.Pattern[str]], ...] = tuple((name, re.compile(rx, re.IGNORECASE)) for name, rx in (
    ("seal", r"печат\w*\s+(?:контракт|slice|його|в теперішньому)|печатк\w+ контракт|\breseal\b"),
    ("critic-loop", (r"cold.?reader|свіж\w*\s+(?:перевірк|читач|рецензент)|рецензент\w*\s+поспіль|запобіжник\w*\s+critic"
                     r"|critic\w*\s+перевірив|раунд\w*\s+(?:critic|критик)|кожним\s+раундом|ще\s+(?:один|одна)\s+(?:прохід|свіж|перевірк)")),
    ("gate", r"ескалаці\w*\s+(?:gates|\d{3})|закрити\s+ескалаці|close-escalation|зупинк\w*\s+перевірок|stop\s+gate"),
    ("stall", r"не\s+закомітив|застрягл|command\s+not\s+found|збій\s+запуску"),
    ("operator", r"переда\w*\s+(?:\w+\s+){0,2}сонько|\bcron\b|watchdog|запит\s+сонько"),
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
                           r"|урок\s+стає|затверд\w*\s+(?:m\d|ціл|journey|персон)|(?:запечат|затверд|змін)\w*\s+(?:\w+\s+){0,3}сценарі|оновити\s+ці\s+\d+\s+залежност", re.IGNORECASE),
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


def process_class(text: str) -> str:
    """The first class of the engine's process the text names, or ""."""
    return next((name for name, rx in PROCESS if rx.search(text)), "")


def owner_reason(text: str) -> str:
    """The reason of the owner's the text names in words (REASON_WORDS), or ""."""
    tagged = REASON_TAG.search(text)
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
    args = parser.parse_args()
    if args.command == "replay":
        return replay(args.fixture)
    if args.command == "check":
        ok, why = judge_card(args.reason, args.text)
        print(why if not ok else f"ok: {why}", file=sys.stderr if not ok else sys.stdout)
        return 0 if ok else 3
    ok, found = judge_turn(args.text)
    if not ok:
        print(TURN_REFUSAL.format(cls=found), file=sys.stderr)
    return 0 if ok else 3


if __name__ == "__main__":
    sys.exit(main())
