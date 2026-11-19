"""Показ документів справи (F6 S6 show-document): «покажи мені сам документ» — фото чи файл справи, про яку
щойно розповідали (`recall/last`), чи названої; кілька — список із натиском чи словами.

Не робить: змін і видалень документів, читання вмісту файла (`http` віддає його з `Files`), Drive.
"""

import dataclasses
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4
from zoneinfo import ZoneInfo

from mamamemory import actions, cases
from mamamemory.access import Session
from mamamemory.cases import recall
from mamamemory.integrations.ai import AI, DeadlinePassed
from mamamemory.integrations.google_work import GoogleWork
from mamamemory.integrations.store import Store
from mamamemory.planning.schedule import MONTHS
from mamamemory.replies import Card, CardItem, CardSection, Document, Question, Reply

RECALL_LAST = "recall/last"
CURRENT = "documents/current"
CASE_QUESTION = "Документ якої справи? Скажіть ім'я чи назву."
OPEN_FAILED = "Не вдалося відкрити документ. Спробуйте ще раз чи спитайте «які в мене файли?»."
LOGIN_AGAIN = "Щоб показати документ, увійдіть знову."
STOPPED = "Добре."
MAX_REPEATS = 2
CHOOSE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"number": {"type": ["integer", "null"], "description": "номер документа зі списку"}},
    "required": ["number"],
}
FIRST_WORDS = 12


def remember(session: Session, store: Store, case_id: str) -> None:
    """Справа, про яку щойно говорили, — для «сам документ» без назви; без строку."""
    store.set(session.account_id, RECALL_LAST, {"case_id": case_id})


def show(session: Session, case_name: str | None, *, store: Store, ai: AI, calendar: GoogleWork) -> Reply:
    """Документи справи: названої чи з `recall/last`; один — показ, кілька — список, жодного — словами."""
    known = cases.catalogue(session, store)
    if case_name is None:
        case = _remembered(session, store, known)
        if case is None:
            return _ask_case(session, store)
    else:
        case = _named(known, case_name, ai)
        if case is None:
            return Reply(recall.NOT_FOUND)
        remember(session, store, case.case_id)
    return _documents_reply(session, store, case, calendar)


def answer(
    session: Session, reply_to: Question, text: str, *, store: Store, ai: AI, calendar: GoogleWork
) -> Reply | None:
    """Слова під `document_case` / `document_choose`; `None` — не відповідь."""
    current = store.get(session.account_id, CURRENT)
    if current is None or current.get("id") != reply_to.id:
        return None
    said = " ".join(text.casefold().strip(" .,!?…").split())
    if said in actions.NO:
        store.delete(session.account_id, CURRENT)
        return Reply(STOPPED)
    if said in actions.REPEAT:
        return _repeat(session, store, current, reply_to, calendar)
    if reply_to.kind == "document_case":
        case = _named(cases.catalogue(session, store), text, ai)
        if case is None:
            return None
        remember(session, store, case.case_id)
        return _documents_reply(session, store, case, calendar)
    return _chosen_by_words(session, store, current, text, ai, calendar)


def press(
    session: Session, question_id: str, material_id: str, *, store: Store, calendar: GoogleWork
) -> Reply:
    """Натиск документа в списку → показ; старе питання чи чужий документ — `actions.NOT_ACTUAL`."""
    current = store.get(session.account_id, CURRENT)
    if (
        current is None
        or current.get("id") != question_id
        or material_id not in current.get("material_ids", [])
    ):
        return Reply(actions.NOT_ACTUAL)
    material = stored_file(session, store, material_id)
    if material is None:
        return Reply(actions.NOT_ACTUAL)
    if current.get("case_id") is None:
        store.delete(session.account_id, CURRENT)
        return _shown(session, store, material, _zone(calendar))
    case = _case(cases.catalogue(session, store), current.get("case_id"))
    if case is None or material.case_id != case.case_id:
        return Reply(actions.NOT_ACTUAL)
    store.delete(session.account_id, CURRENT)
    return _one(case.name, material, _zone(calendar))


def stored_file(session: Session, store: Store, material_id: str) -> cases.Material | None:
    """Матеріал акаунта з оригіналом (`gs_uri`), інакше `None`."""
    found = [m for m in cases.materials_catalogue(session, store) if m.material_id == material_id]
    return found[0] if found and found[0].gs_uri else None


# ------------------------------------------------------------------ steps


def _remembered(session: Session, store: Store, known: list[cases.Case]) -> cases.Case | None:
    last = store.get(session.account_id, RECALL_LAST)
    return _case(known, last.get("case_id")) if last else None


def _case(known: list[cases.Case], case_id: Any) -> cases.Case | None:
    return next((c for c in known if c.case_id == case_id), None)


def _named(known: list[cases.Case], name: str, ai: AI) -> cases.Case | None:
    """Справа за назвою — той самий вибір `classify_case`, що в `recall`."""
    if not known:
        return None
    return recall.choose(known, name, ai)


def _ask_case(session: Session, store: Store) -> Reply:
    question_id = uuid4().hex
    current: dict[str, Any] = {"id": question_id, "case_id": None, "material_ids": [], "repeats": 0}
    store.set(session.account_id, CURRENT, current)
    return Reply(CASE_QUESTION, Question("document_case", question_id, None))


def _documents_of(session: Session, store: Store, case_id: str) -> list[cases.Material]:
    """Фото й файли справи, від найстаршого; нотатки — ні."""
    found = [m for m in cases.texts(session, case_id, store) if m.gs_uri]
    return sorted(found, key=lambda m: (m.created, m.material_id))


def _documents_reply(session: Session, store: Store, case: cases.Case, calendar: GoogleWork) -> Reply:
    found = _documents_of(session, store, case.case_id)
    if not found:
        return Reply(f"У справі «{case.name}» немає документів, лише записи.")
    tz = _zone(calendar)
    if len(found) == 1:
        return _one(case.name, found[0], tz)
    question_id = uuid4().hex
    current = {
        "id": question_id,
        "case_id": case.case_id,
        "material_ids": [m.material_id for m in found],
        "repeats": 0,
    }
    store.set(session.account_id, CURRENT, current)
    return _list_reply(case, found, tz, question_id)


def _list_reply(case: cases.Case, found: list[cases.Material], tz: ZoneInfo, question_id: str) -> Reply:
    return Reply(
        f"Документи справи «{case.name}». Який показати?",
        Question("document_choose", question_id, None),
        choices=_numbered([_label(m, tz) for m in found]),
        documents=[_document(case.name, m, tz) for m in found],
    )


def _found_reply(
    session: Session, store: Store, found: list[cases.Material], tz: ZoneInfo, question_id: str
) -> Reply:
    """Список знайдених з різних справ: мітки зі справою (J-3 v2 S5)."""
    names = _case_names(session, store)
    return Reply(
        FOUND_SEVERAL,
        Question("document_choose", question_id, None),
        choices=_numbered([f"{_case_word(names, m)} · {_label(m, tz)}" for m in found]),
        documents=[_document(_title(names, m), m, tz) for m in found],
    )


def _listed(
    session: Session, store: Store, current: dict[str, Any]
) -> tuple[cases.Case | None, list[cases.Material]]:
    """Справа чинного списку і його документи, що досі в ній і з оригіналом."""
    case = _case(cases.catalogue(session, store), current.get("case_id"))
    if case is None:
        return None, []
    listed = [stored_file(session, store, i) for i in current.get("material_ids", [])]
    return case, [m for m in listed if m is not None and m.case_id == case.case_id]


def _repeat(
    session: Session, store: Store, current: dict[str, Any], reply_to: Question, calendar: GoogleWork
) -> Reply:
    """Те саме питання ще раз; третє «повтори» — «Добре.» і питання знято."""
    repeats = int(current.get("repeats", 0))
    if repeats >= MAX_REPEATS:
        store.delete(session.account_id, CURRENT)
        return Reply(STOPPED)
    store.set(session.account_id, CURRENT, current | {"repeats": repeats + 1})
    if reply_to.kind == "document_case":
        return Reply(CASE_QUESTION, Question("document_case", reply_to.id, None))
    if current.get("case_id") is None:
        loose = _listed_any(session, store, current)
        if not loose:
            store.delete(session.account_id, CURRENT)
            return Reply(actions.NOT_ACTUAL)
        return _found_reply(session, store, loose, _zone(calendar), reply_to.id)
    case, found = _listed(session, store, current)
    if case is None or not found:
        store.delete(session.account_id, CURRENT)
        return Reply(actions.NOT_ACTUAL)
    return _list_reply(case, found, _zone(calendar), reply_to.id)


def _chosen_by_words(
    session: Session, store: Store, current: dict[str, Any], text: str, ai: AI, calendar: GoogleWork
) -> Reply | None:
    """«другий», «аналізи від 13-го» → документ списку за номером `choose_option`; немає — `None`."""
    tz = _zone(calendar)
    if current.get("case_id") is None:
        found = _listed_any(session, store, current)
        names = _case_names(session, store)
        labels = _numbered([f"{_case_word(names, m)} · {_label(m, tz)}" for m in found])
        title = None
    else:
        case, found = _listed(session, store, current)
        if case is None:
            return None
        labels = _numbered([_label(m, tz) for m in found])
        title = case.name
    if not found:
        return None
    number = ai.generate_json("choose_option", _choose_prompt(found, labels, text), CHOOSE_SCHEMA).get(
        "number"
    )
    if type(number) is not int or not 1 <= number <= len(found):
        return None
    store.delete(session.account_id, CURRENT)
    if title is None:
        return _shown(session, store, found[number - 1], tz)
    return _one(title, found[number - 1], tz)


def _choose_prompt(found: list[cases.Material], labels: list[str], text: str) -> str:
    listed = "\n".join(
        f"{n}. {label} — {' '.join(m.text.split()[:FIRST_WORDS])}"
        for n, (label, m) in enumerate(zip(labels, found, strict=True), start=1)
    )
    return (
        "Мамі показано список документів справи (номер. мітка — перші слова документа):\n"
        f"{listed}\n"
        "Який документ вона обрала словами? number — номер зі списку, якщо вона назвала документ "
        "(«другий», «аналізи від 13-го»), інакше null.\n"
        f"Мама сказала: {text}"
    )


def _one(title: str, material: cases.Material, tz: ZoneInfo) -> Reply:
    doc = _document(title, material, tz)
    return Reply(f"{title} · {doc.date}", documents=[doc])


def _shown(session: Session, store: Store, material: cases.Material, tz: ZoneInfo) -> Reply:
    """Показ документа з будь-якої справи чи без неї; у справі — вона стає «щойно говорили»."""
    if material.case_id is not None:
        remember(session, store, material.case_id)
    return _one(_title(_case_names(session, store), material), material, tz)


def _document(title: str, material: cases.Material, tz: ZoneInfo) -> Document:
    return Document(
        material_id=material.material_id,
        kind=material.kind,
        mime=material.mime or "",
        title=title,
        date=_day(material, tz),
    )


def _day(material: cases.Material, tz: ZoneInfo) -> str:
    day = material.created.astimezone(tz).date()
    return f"{day.day} {MONTHS[day.month - 1]}"


def _kind(material: cases.Material) -> str:
    return recall.KINDS.get(material.kind, material.kind)


def _label(material: cases.Material, tz: ZoneInfo) -> str:
    """«опис файла · дата»; без опису — «фото · дата» (J-3 v2 S5, S11)."""
    return f"{material.summary or _kind(material)} · {_day(material, tz)}"


def _case_names(session: Session, store: Store) -> dict[str, str]:
    return {c.case_id: c.name for c in cases.catalogue(session, store)}


def _title(names: dict[str, str], material: cases.Material) -> str:
    return names.get(material.case_id or "", NO_CASE)


def _case_word(names: dict[str, str], material: cases.Material) -> str:
    return names.get(material.case_id or "", "без справи")


def _listed_any(session: Session, store: Store, current: dict[str, Any]) -> list[cases.Material]:
    """Документи списку поза справою, що досі під акаунтом з оригіналом."""
    listed = [stored_file(session, store, i) for i in current.get("material_ids", [])]
    return [m for m in listed if m is not None]


def _numbered(raw: list[str]) -> list[str]:
    """Однакові мітки — « (1)», « (2)»… між собою за порядком."""
    seen: dict[str, int] = {}
    labels = []
    for label in raw:
        if raw.count(label) == 1:
            labels.append(label)
            continue
        seen[label] = seen.get(label, 0) + 1
        labels.append(f"{label} ({seen[label]})")
    return labels


def _zone(calendar: GoogleWork) -> ZoneInfo:
    return ZoneInfo(calendar.timezone())


NO_CASE = "Без справи"
NOTES_ONLY = "лише записи"
CATALOGUE_TITLE = "Справи й файли"
INDEX_WORDS = 30
FIND_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "numbers": {"type": "array", "items": {"type": "integer"}, "description": "номери з покажчика"}
    },
    "required": ["numbers"],
}
NO_FILES = "Поки немає жодного файла. Додайте фото чи PDF кнопкою ＋."
FOUND_SEVERAL = "Знайшла кілька. Який показати?"


def not_found(what: str) -> str:
    return f"Не знайшла документа «{what}». Скажіть інакше чи спитайте «які в мене файли?»."


def stored_documents(session: Session, store: Store) -> list[cases.Material]:
    """Матеріали акаунта з оригіналом, крім ще не прочитаних (`new`), від найстаршого."""
    found = [m for m in cases.materials_catalogue(session, store) if m.gs_uri and m.state != "new"]
    return sorted(found, key=lambda m: (m.created, m.material_id))


def ensure_summaries(
    session: Session, materials: list[cases.Material], *, store: Store, ai: AI, deadline: datetime
) -> list[cases.Material]:
    """Короткі описи файлам без них, поки не минув дедлайн; невдалі лишаються `None`."""
    done = []
    for material in materials:
        if material.summary is None and datetime.now(UTC) < deadline:
            summary = cases.summarize(material, ai=ai)
            if summary is not None:
                material = dataclasses.replace(material, summary=summary)
                cases.save_material(session, store, material)
        done.append(material)
    return done


def find(
    session: Session, what: str, *, store: Store, ai: AI, calendar: GoogleWork, deadline: datetime
) -> Reply:
    """Документ за тим, що це за документ (J-3 v2 2d, 2f, 2g): спершу справа з фокусу, далі всі файли."""
    files = stored_documents(session, store)
    if not files:
        return Reply(NO_FILES)
    files = ensure_summaries(session, files, store=store, ai=ai, deadline=deadline)
    known = cases.catalogue(session, store)
    focus = _remembered(session, store, known)
    picked: list[cases.Material] = []
    if focus is not None:
        in_focus = [m for m in files if m.case_id == focus.case_id]
        if in_focus:
            picked = _pick(known, in_focus, what, ai, deadline)
    if not picked:
        picked = _pick(known, files, what, ai, deadline)
    tz = _zone(calendar)
    if not picked:
        return Reply(not_found(what))
    if len(picked) == 1:
        return _shown(session, store, picked[0], tz)
    question_id = uuid4().hex
    current: dict[str, Any] = {
        "id": question_id,
        "case_id": None,
        "material_ids": [m.material_id for m in picked],
        "repeats": 0,
    }
    store.set(session.account_id, CURRENT, current)
    return _found_reply(session, store, picked, tz, question_id)


def catalogue(session: Session, *, store: Store, ai: AI, calendar: GoogleWork, deadline: datetime) -> Reply:
    """Картка «Справи й файли» (J-3 v2 S11): розділ на справу, рядок-кнопка на файл, «Без справи»."""
    known = cases.catalogue(session, store)
    files = stored_documents(session, store)
    if not known and not files:
        return Reply(NO_FILES)
    files = ensure_summaries(session, files, store=store, ai=ai, deadline=deadline)
    tz = _zone(calendar)
    sections: list[CardSection] = []
    ordered: list[cases.Material] = []
    for case in known:
        own = [m for m in files if m.case_id == case.case_id]
        ordered += own
        items = [CardItem(None, _label(m, tz), material_id=m.material_id) for m in own]
        sections.append(CardSection(case.name, items or [CardItem(None, NOTES_ONLY)]))
    loose = [m for m in files if m.case_id not in {c.case_id for c in known}]
    if loose:
        ordered += loose
        sections.append(
            CardSection(NO_CASE, [CardItem(None, _label(m, tz), material_id=m.material_id) for m in loose])
        )
    question_id = uuid4().hex
    current: dict[str, Any] = {
        "id": question_id,
        "case_id": None,
        "material_ids": [m.material_id for m in ordered],
        "repeats": 0,
    }
    store.set(session.account_id, CURRENT, current)
    names = _case_names(session, store)
    return Reply(
        _catalogue_text(sections),
        Question("document_choose", question_id, None),
        choices=_numbered([_label(m, tz) for m in ordered]),
        documents=[_document(_title(names, m), m, tz) for m in ordered],
        card=Card(CATALOGUE_TITLE, sections),
    )


def _catalogue_text(sections: list[CardSection]) -> str:
    lines = [CATALOGUE_TITLE + "."]
    for section in sections:
        lines.append(f"{section.heading}: " + "; ".join(item.text for item in section.items) + ".")
    return "\n".join(lines)


def index_lines(known: list[cases.Case], files: list[cases.Material]) -> tuple[str, list[cases.Material]]:
    """Нумерований покажчик для моделі: справа з описом і її файли, далі «Без справи»; номери наскрізні."""
    lines: list[str] = []
    order: list[cases.Material] = []
    groups = [(f"Справа «{c.name}» — {c.description or '(без опису)'}", c.case_id) for c in known]
    for heading, case_id in groups:
        own = [m for m in files if m.case_id == case_id]
        if own:
            lines.append(heading)
            order += own
            lines += [_index_row(len(order) - len(own) + n, m) for n, m in enumerate(own, start=1)]
    loose = [m for m in files if m.case_id not in {c.case_id for c in known}]
    if loose:
        lines.append(NO_CASE)
        order += loose
        lines += [_index_row(len(order) - len(loose) + n, m) for n, m in enumerate(loose, start=1)]
    return "\n".join(lines), order


def _index_row(number: int, material: cases.Material) -> str:
    what = material.summary or " ".join(material.text.split()[:INDEX_WORDS])
    day = material.created.astimezone(UTC).date()
    return f"{number}. {what} — {_kind(material)}, {day.day} {MONTHS[day.month - 1]}"


def _pick(
    known: list[cases.Case], files: list[cases.Material], what: str, ai: AI, deadline: datetime
) -> list[cases.Material]:
    """Номери документів, що підходять, від моделі `find_document`; кривих і повторів — ні."""
    if datetime.now(UTC) >= deadline:
        raise DeadlinePassed("no time left for find_document")
    index, order = index_lines(known, files)
    prompt = (
        "Покажчик файлів (справа з описом, під нею номер, короткий опис файла, вид, дата):\n"
        f"{index}\n"
        "Людина, що користується застосунком, просить показати документ. Які номери підходять до її слів? "
        "numbers — номери з покажчика, що підходять за видом і змістом (резюме, аналізи, договір…); жоден — "
        "порожній список. Усі файли покажчика — її: «моє», «мій» не означає, що в документі стоїть її ім'я; "
        "не відкидай документ через ім'я в ньому.\n"
        f"Вона сказала: {what}"
    )
    numbers = ai.generate_json("find_document", prompt, FIND_SCHEMA).get("numbers")
    chosen: list[cases.Material] = []
    for number in numbers if isinstance(numbers, list) else []:
        if type(number) is int and 1 <= number <= len(order) and order[number - 1] not in chosen:
            chosen.append(order[number - 1])
    return chosen
