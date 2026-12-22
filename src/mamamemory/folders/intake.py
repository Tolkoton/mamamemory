"""Внесення одного фото, PDF чи текстового файла: перевірка типу й розміру, **спершу** оригінал у бакет і запис у
`materials`, потім прочитаний текст і короткий опис — кожне зберігається одразу.

Джерело: docs/architecture.md — 2.8 «Папки й документи» (одне фото, PDF чи текст до 20 MB; спершу зберігає оригінал
і запис, потім читає й розкладає; опис ≈ 15 слів; типи png, jpeg, webp, heic, pdf, txt), «Спільні домовленості»
(«Збій для мами»: `BadFile` — тип, порожній, понад 20 MB), 3.1 (`materials`, бакет `{sub}/{material_id}`, id файла —
id ходу від телефона), 3.4 (лише поля й значення старої форми), 4.5 (кроки 2–3), 9.2 П3; docs/essence.md — E-49,
E-55, урок 47; «723. Так.» [власник, 2026-11-07]; основа — `add_file`, `_stored_file`, `_file_text`, `_plain_text`,
стала `NO_TEXT` у `src/mamamemory/cases/__init__.py` і межа `max_upload_bytes` у `src/mamamemory/config.py` гілки
`backup/before-rewrite-2026-12-17` (картка 19). Читання й опис — `read_file` і `summarize` з `models/gemini.py`.

Матеріал з цим id уже є (повтор ходу) — бакет не пишеться, доробляється лише те, чого бракує (текст, опис).
Не робить: не розкладає по папках (це хід моделі в Розмові й `notes.move`), не видаляє.
"""

import dataclasses
from datetime import datetime

from mamamemory.base.errors import BadFile
from mamamemory.models import gemini
from mamamemory.store import files
from mamamemory.store.account import MATERIALS, Account, Material, read_material, write_material

TYPES = frozenset({"image/png", "image/jpeg", "image/webp", "image/heic", "application/pdf", "text/plain"})
"""Типи, які приймає внесення (2.8 [затв. 2026-11-07])."""
TEXT = "text/plain"
MAX_BYTES = 20 * 1024 * 1024
"""«до 20 MB» — та сама межа, що `max_upload_bytes` старого коду."""
NO_TEXT = "(без тексту)"
NEW = "new"


def mime_of(raw: str | None) -> str:
    """`Content-Type` без параметрів, у нижньому регістрі (старий `_plain_type`)."""
    return (raw or "").split(";", 1)[0].strip().lower()


def check(data: bytes, mime: str | None) -> str:
    """Тип, порожній, розмір — у цьому порядку (старий `_refusal`): `BadFile("type")`, `BadFile("empty")`,
    `BadFile("too_big")`. Повертає тип без параметрів."""
    plain = mime_of(mime)
    if plain not in TYPES:
        raise BadFile("type")
    if not data:
        raise BadFile("empty")
    if len(data) > MAX_BYTES:
        raise BadFile("too_big")
    return plain


def kind_of(mime: str) -> str:
    """`photo` для image/*, інакше `file` (3.1)."""
    return "photo" if mime.startswith("image/") else "file"


def take_file(
    account: Account, material_id: str, data: bytes, mime: str, *, now: datetime, deadline: datetime
) -> Material:
    """Фото чи файл як матеріал `materials/{material_id}`: перевірка (`check`); матеріалу ще немає — оригінал у
    бакет (`{sub}/{material_id}`), тоді запис `kind`, `text=""`, `state=new`, `gs_uri`, `mime`, `created`,
    `in_description=false`; далі текст (txt — сам вміст, інше — `read_file` з `gs://`; порожньо — «(без тексту)») і
    опис (`summarize`, вид «фото» чи «файл»), кожне записується одразу. Збій моделі (`ModelFailed`) іде вгору — те,
    що вже записано, лишається, і повтор ходу доробить решту."""
    plain = check(data, mime)
    stored = account.get(f"{MATERIALS}/{material_id}")
    if stored is not None:
        material = read_material(material_id, stored)
    else:
        gs_uri = files.put(account.sub, material_id, data, plain)
        material = Material(
            material_id=material_id,
            kind=kind_of(plain),
            text="",
            state=NEW,
            case_id=None,
            pending_case=None,
            gs_uri=gs_uri,
            mime=plain,
            created=now,
            in_description=False,
            asked=None,
            summary=None,
        )
        write_material(account, material)
    if material.text == "":
        material = dataclasses.replace(material, text=_file_text(material, data, deadline))
        write_material(account, material)
    if material.summary is None:
        kind = "фото" if material.kind == "photo" else "файл"
        summary = gemini.summarize(material.text, kind, material.mime or "", deadline)
        material = dataclasses.replace(material, summary=summary or None)
        if material.summary is not None:
            write_material(account, material)
    return material


def _file_text(material: Material, data: bytes, deadline: datetime) -> str:
    """`text/plain` — сам вміст (utf-8 із заміною неправильних байтів); інше — `read_file` з `gs://`; порожньо —
    «(без тексту)» (старі `_file_text`, `_plain_text`)."""
    mime = material.mime or ""
    if mime == TEXT:
        text = data.decode("utf-8", errors="replace")
    else:
        text = gemini.read_file(str(material.gs_uri), mime, deadline)
    return text.strip() or NO_TEXT
