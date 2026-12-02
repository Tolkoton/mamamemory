"""Spike of f11-rename S3a rename-narrow-name (premise P-RENAME-CLASSIFY), real model, before the seal.

Under «Що дописати до «<item>»?» (stage `rename_text`) and «Скажіть нову назву для «<item>».» (`rename_name`),
does one narrow call tell the text for the title (any phrase, even an action about a person: «розказати Сему»,
«подзвонити Вользі») from something else — a question, a command of the app, a phrase with a day or a time
(«Подзвонити Вольфу завтра»)? Stop words and «так» / «повтори» are code's, before the call; they are not here.

    GCP_PROJECT=pocket-lawyer-431614 VERTEX_LOCATION=eu uv run python poc/spike_rename_classify.py
"""

import os
import re
import sys
from typing import Any

from google import genai

from mamamemory.config import DEFAULT_MODELS, Config, ModelChoice
from mamamemory.integrations.ai import AI

MODEL = ModelChoice(os.environ.get("MODEL", "gemini-3.8-flash"), os.environ.get("LEVEL", "low") or None)
RUNS = int(os.environ.get("RUNS", "3"))
ONLY = re.compile(os.environ.get("ONLY", ""))
SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"kind": {"type": "string", "enum": ["text", "other"]}},
    "required": ["kind"],
}
ASKED = {
    "rename_text": "Що дописати до «{}»?",
    "rename_name": "Скажіть нову назву для «{}».",
}


def prompt(stage: str, item: str, text: str) -> str:
    asked = ASKED[stage].format(item)
    what = "текст, який допишуть у кінець назви" if stage == "rename_text" else "нова назва"
    return (
        f"Застосунок спитав людину: «{asked}». Вона відповіла: «{text}».\n"
        f"text — відповідь і є {what}: будь-які слова, зокрема дія про людину («розказати Сему», «подзвонити "
        "Вользі»), предмет чи нотатка — без дня й без часу.\n"
        "other — це не відповідь, а нове: питання («які в мене задачі?», «що в мене сьогодні?»), команда "
        "застосунку («видали …», «перенеси …», «познач …», «зміни …», «додай задачу …», «запиши …») чи фраза "
        "з днем або часом («Подзвонити Вольфу завтра», «о 15:00 зустріч з Феліксом»).\n"
        "Поверни лише kind."
    )


SAM = "Sam read doc, esg marking page"
POTATO = "Купити бульбу"
CASES: list[tuple[str, str, str, str]] = [
    ("rename_text", SAM, "розказати Сему", "text"),
    ("rename_text", SAM, "розказати Сему про персональних асистентів", "text"),
    ("rename_text", SAM, "подзвонити Вользі", "text"),
    ("rename_text", SAM, "нотатки", "text"),
    ("rename_text", SAM, "взяти аналізи", "text"),
    ("rename_text", SAM, "купити молоко", "text"),
    ("rename_text", SAM, "з Ганною", "text"),
    ("rename_text", SAM, "е-е розказати Сему", "text"),
    ("rename_text", SAM, "Подзвонити Вольфу завтра", "other"),
    ("rename_text", SAM, "які в мене задачі?", "other"),
    ("rename_text", SAM, "що в мене сьогодні?", "other"),
    ("rename_text", SAM, "видали лікаря", "other"),
    ("rename_text", SAM, "перенеси лікаря на завтра", "other"),
    ("rename_text", SAM, "познач купити хліб виконаною", "other"),
    ("rename_text", SAM, "додай задачу купити хліб", "other"),
    ("rename_text", SAM, "о 15:00 зустріч з Феліксом", "other"),
    ("rename_text", SAM, "у середу до лікаря", "other"),
    ("rename_name", POTATO, "Купити картоплю", "text"),
    ("rename_name", POTATO, "Купити молоду картоплю", "text"),
    ("rename_name", POTATO, "картопля", "text"),
    ("rename_name", POTATO, "Подзвонити Вользі", "text"),
    ("rename_name", POTATO, "Подзвонити Вольфу завтра", "other"),
    ("rename_name", POTATO, "які в мене задачі?", "other"),
    ("rename_name", POTATO, "видали купити бульбу", "other"),
    ("rename_name", POTATO, "що в мене на тижні?", "other"),
    ("rename_text", SAM, "покажи документ", "other"),
    ("rename_name", POTATO, "покажи документ", "other"),
    ("rename_text", SAM, "видали задачу aSXSA", "other"),
    ("rename_name", POTATO, "видали задачу aSXSA", "other"),
    ("rename_name", POTATO, "що в мене сьогодні?", "other"),
    ("rename_name", POTATO, "розказати Сему про персональних асистентів", "text"),
    ("rename_text", SAM, "покажи мені аналізи пані Шмідт", "other"),
    ("rename_name", POTATO, "що ми знаємо про пані Шмідт?", "other"),
]


def main() -> int:
    client = genai.Client(
        vertexai=True, project=os.environ["GCP_PROJECT"], location=os.environ.get("VERTEX_LOCATION", "eu")
    )
    config = Config(
        gcp_project=os.environ["GCP_PROJECT"], firestore_database="mamamemory", vertex_location="eu",
        tts_endpoint="eu-texttospeech.googleapis.com", region="europe-west3", oauth_client_id="-",
        oauth_client_secret="-", session_key="-", session_max_age_s=1, login_max_age_s=1, base_url="-",
        request_timeout_s=60, call_timeout_s=15, models={**DEFAULT_MODELS, "parse_rename": MODEL},
    )  # fmt: skip
    ai = AI(lambda: client, config)
    print(f"MODEL: {MODEL}")
    right = total = 0
    for stage, item, text, want in CASES:
        if not ONLY.search(text):
            continue
        for run in range(1, RUNS + 1):
            got = ai.generate_json("parse_rename", prompt(stage, item, text), SCHEMA).get("kind")
            ok = got == want
            right, total = right + ok, total + 1
            print(f"{'PASS' if ok else 'FAIL'}  {stage} #{run}: «{text}» -> {got} (want {want})")
    print("SPIKE PASSED" if right == total else f"SPIKE FAILED: {right} of {total}")
    return 0 if right == total else 1


if __name__ == "__main__":
    sys.exit(main())
