"""Цикл моделі розмови: інструкція, історія, фраза → до 8 кроків з інструментами → відповідь `{items, live}`;
хід `say` і хід `file` (картка 19: внесене фото чи файл стає ходом розмови — 2.7, 3.2, 4.5 кроки 3–7).

Джерело: docs/architecture.md — 2.7 «Розмова» (веде цикл до 8 кроків інструментів, складає відповідь однієї
форми), 2.4 «Моделі», «Спільні домовленості» («Хід і відповідь», «Інструмент для моделі», «Збій для мами»,
«Журнал», «Час»), 2.11 (виклик моделі 15 с, хід 30 с), 3.2 (`talks/{talk}.zone`, поля ходу); docs/essence.md —
E-13, уроки 2–4; основа — `_loop`, `_cut`, `_shown`, сталі `MAX_STEPS`, `TOOL_RESULT_CHARS` у
`src/mamamemory/lead.py` гілки `backup/before-rewrite-2026-12-17`. Інструмент, що повертає `question`, — питання
Згоди через `gate/questions.py` (картка 16; абзац під таблицею slice 3, 2.6, 3.2 `talks/{talk}.live`); `question`
з `material` — питання про папку для внесеного, той самий конструктор (картка 18а; 3.2 абзац «Питання про папку
для внесеного»). Примітки
застосунку (`talks/{talk}.notes`) — перед фразою рядками `[примітка]`, як `turn` старого `lead.py` (картка 17; 2.7,
3.2, 4.8 п. 6). Хід `press` з натиском «вибрати» на рядку однакових подій чи задач (картка 26а) — модель, як на
`say` (2.7 `offer_choice`).

Виклики кроку виконуються по одному (паралельних викликів моделі немає — урок 2), відповіді йдуть одним `Content`
(урок 4). Виняток інструмента чи невідома назва — `{"error": "…"}` моделі; збій для мами (`errors.Failure`)
іде вгору, до Сервера. `zone` розмови цей модуль не пише.
"""

import time
from datetime import UTC, datetime, timedelta
from typing import Any

from google.genai import types

from mamamemory.base import clock, texts
from mamamemory.base.errors import Failure, ModelFailed, TooSlow
from mamamemory.gate import questions
from mamamemory.models import gemini
from mamamemory.models.gemini import Ctx
from mamamemory.store.account import Account, Material
from mamamemory.talk import history, instruction, tools
from mamamemory.talk.turn import TALKS
from mamamemory.talk.turn import file as turn_file
from mamamemory.talk.turn import is_menu as turn_menu_row
from mamamemory.talk.turn import is_pick as turn_pick_row
from mamamemory.talk.turn import menu as turn_menu
from mamamemory.talk.turn import pick as turn_pick
from mamamemory.talk.turn import press as turn_press
from mamamemory.talk.turn import say as turn_say

MAX_STEPS = 8
TOOL_RESULT_CHARS = 20_000


def run(ctx: Ctx, said: str, record: dict[str, Any], file: tuple[str, str] | None = None) -> dict[str, Any]:
    """Хід моделі на фразу `said`; у `record` ходу дописує `contents`, `calls` (секунди й токени кожного виклику
    моделі, назви викликаних у ньому інструментів) і `tools`. `file` — `(gs_uri, mime)` фото ходу внесення: модель
    бачить його частиною `gs://`, а в збережених `contents` лишається лише текст `said` (3.2, картка 19).

    Відповідь моделі без частин чи без тексту, коли хід уже має елементи (`ctx.items` — питання Згоди, картка), —
    хід закінчується ними з тим самим `live`, без `ModelFailed`; без елементів — `ModelFailed` (картка 36з;
    architecture «Хто що каже мамі», 4.9 п. 4 «Модель не відповіла»)."""
    system = instruction.build(ctx)
    contents = history.history(ctx.account, ctx.talk)
    said = "".join(f"[{note}]\n" for note in take_notes(ctx.account, ctx.talk)) + said
    contents.append(gemini.said(said, file))
    record["contents"].append(history.said(said))
    live = _kept(ctx.account, ctx.talk)
    for _ in range(MAX_STEPS):
        response = _step(ctx, contents, system, record)
        model = response.candidates[0].content if response.candidates else None
        parts = (model.parts or []) if model else []
        if model is None or not parts:
            # хід уже дав елементи (питання Згоди, картку) — закінчується ними: питання вже живе, і мама має його
            # бачити (картка 36з; architecture «Хто що каже мамі», 4.9 п. 4); без елементів — «Не вдалося…»
            if ctx.items:
                return {"items": list(ctx.items), "live": live}
            raise ModelFailed("порожня відповідь")
        contents.append(model)
        record["contents"].append(history.entry(model))
        calls = [part.function_call for part in parts if part.function_call]
        record["calls"][-1]["tools"] = [str(call.name or "") for call in calls]
        if not calls:
            text = "".join(part.text for part in parts if part.text and not part.thought).strip()
            if not text and not ctx.items:
                raise ModelFailed("порожня відповідь")
            items = list(ctx.items)
            if text:
                items.append(
                    {"id": ctx.turn, "kind": "text", "state": "live", "text": text, "actions": [], "speech": text}
                )
            return {"items": items, "live": live}
        results = []
        for call in calls:
            ctx.call += 1
            name = str(call.name or "")
            record["tools"].append(name)
            before = len(ctx.items)
            result = _run_tool(ctx, name, dict(call.args or {}))
            if isinstance(result.get("question"), dict):
                result, asked = _ask(ctx, result["question"])
                live = asked or live
            # питання, яке Згода поставила сама (`propose_changes`, картка 26), — теж живе питання ходу
            for added in ctx.items[before:]:
                if added.get("kind") == "question" and added.get("state") == "live":
                    live = str(added["id"])
            results.append(history.cut(result, TOOL_RESULT_CHARS))
        answer = gemini.answers(calls, results)
        contents.append(answer)
        record["contents"].append(history.answered(answer))
    raise ModelFailed(f"{MAX_STEPS} кроків без тексту")


def take_notes(account: Account, talk: str) -> list[str]:
    """Примітки застосунку, що чекають наступного ходу моделі (`talks/{talk}.notes`): забирає й чистить однією
    транзакцією (2.7, 3.2, 4.8 п. 6)."""
    taken: list[str] = []

    def take(current: dict[str, Any] | None) -> dict[str, Any] | None:
        taken.clear()
        notes = (current or {}).get("notes") or []
        if current is None or not notes:
            return None
        taken.extend(str(note) for note in notes)
        return {**current, "notes": []}

    account.change(f"{TALKS}/{talk}", take)
    return taken


def _kept(account: Account, talk: str) -> str | None:
    """Живе питання розмови, яке фраза моделі не гасить, — питання про папку для внесеного (`m:…`, 3.2)."""
    live = (account.get(f"{TALKS}/{talk}") or {}).get("live")
    return live if isinstance(live, str) and live.startswith(questions.MATERIAL) else None


def _step(
    ctx: Ctx, contents: list[types.Content], system: str, record: dict[str, Any]
) -> types.GenerateContentResponse:
    """Один крок моделі: кожна спроба виклику — до `ctx.call_deadline()` (15 с, не пізніше ходу), повтор — лише
    в межах дедлайну ходу; час ходу вийшов — `TooSlow`. Секунди й токени — у `record["calls"]`."""
    if datetime.now(UTC) >= ctx.turn_deadline:
        raise TooSlow("час ходу вийшов")
    started = time.monotonic()
    try:
        response = gemini.step(list(contents), system, tools.TOOLS, ctx.turn_deadline, ctx.call_deadline())
    except ModelFailed:
        if datetime.now(UTC) >= ctx.turn_deadline:
            raise TooSlow("час ходу вийшов") from None
        raise
    usage = response.usage_metadata
    record["calls"].append(
        {
            "seconds": round(time.monotonic() - started, 3),
            "tokens_in": usage.prompt_token_count if usage else None,
            "tokens_out": usage.candidates_token_count if usage else None,
            "tokens_thought": usage.thoughts_token_count if usage else None,
            "tools": [],
        }
    )
    return response


def _run_tool(ctx: Ctx, name: str, args: dict[str, Any]) -> dict[str, Any]:
    tool = tools.BY_NAME.get(name)
    if tool is None:
        return {"error": f"немає інструмента {name!r}"}
    try:
        return tool.run(ctx, args)
    except Failure:
        # збій для мами — наверх, моделі не віддається; зокрема `SignInAgain("показати план")` з читання Google
        # (картка 25): хід закінчується ним, і Сервер відповідає 401 зі словами
        raise
    except Exception as error:  # noqa: BLE001 — будь-який виняток інструмента стає `{"error"}` моделі (картка 13)
        return {"error": f"{type(error).__name__}: {error}"}


def _ask(ctx: Ctx, question: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    """Опис питання від інструмента → питання Згоди, елемент іде в `items` ходу, моделі — лише що людині
    показано. `{"material": id}` (нотатка чи перекладання в нову назву, картка 18а) — `ask_material`: елемент
    `m:{id}` з самого матеріалу, без документа `questions`, моделі — ще й id матеріалу; інакше (`folder_create`,
    картка 16) — `build` пише документ питання. Повертає й id живого питання — `live` відповіді ходу (None —
    живим питання не стало).

    Одне питання на хід (картка 36є; architecture 2.6 «Одне питання на хід», 4.8 п. 3): у ході вже показано питання
    (не `m:`, `questions.asked_in_turn`) — `folder_create` дає моделі `questions.ONE_PER_TURN`, нічого не прочитано й
    не збережено; живе питання про папку для внесеного (`m:`) Згода ставить, гасячи показане, — тож елементи такого
    питання в `ctx.items` стають `replaced` без кнопок, і у відповіді ходу немає питання, намальованого живим."""
    if "material" in question:
        material_id = str(question.get("material") or "")
        asked = questions.ask_material(ctx.account, ctx.talk, material_id)
        if asked is None:
            return {"error": "немає такого матеріалу"}, None
        if asked.get("state") == "live":
            for index, shown in enumerate(ctx.items):
                if questions.asked_in_turn([shown]):
                    ctx.items[index] = questions.item(
                        str(shown["id"]), questions.REPLACED, str(shown.get("text") or ""), []
                    )
        ctx.items.append(asked)
        live = str(asked["id"]) if asked.get("state") == "live" else None
        return {"shown_to_user": asked["text"], "material": material_id}, live
    if questions.asked_in_turn(ctx.items):
        return {"error": questions.ONE_PER_TURN}, None
    title = str(question.get("title") or "")
    text = texts.FOLDER_CREATE.text.format(name=title)
    step = {
        "verb": questions.WRITING_VERB,
        "text": text,
        "ops": [{"op": question.get("op"), "title": title, "result": None}],
        "state": questions.SHOWN,
    }
    shown = questions.build(ctx.account, ctx.talk, ctx.turn, [step])
    ctx.items.append(shown)
    return {"shown_to_user": text}, str(shown["id"])


def say(
    account: Account,
    talk: str,
    turn: str,
    text: str,
    call_s: int,
    turn_s: int,
    shown: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Хід `say`: `turn.say` — пояс календаря, якщо розмова його ще не знає, тоді Згода, тоді, якщо фраза не її,
    модель; пояс — `talks/{talk}.zone`, якщо є, інакше `clock.DEFAULT_ZONE`; `call_s` і `turn_s` — дедлайни виклику
    моделі й ходу від Сервера; `shown` — останнє живе питання на екрані `{question, step}` (картка 36и)."""
    turn_deadline = datetime.now(UTC) + timedelta(seconds=turn_s)
    deadline = time.monotonic() + turn_s

    def work(record: dict[str, Any]) -> dict[str, Any]:
        zone = str((account.get(f"{TALKS}/{talk}") or {}).get("zone") or clock.DEFAULT_ZONE)
        ctx = Ctx(
            account=account,
            talk=talk,
            turn=turn,
            now=clock.now(zone),
            zone=zone,
            turn_deadline=turn_deadline,
            call_s=call_s,
        )
        return run(ctx, text, record)

    return turn_say(account, talk, turn, text, work, deadline=deadline, shown=shown)


def press(
    account: Account,
    talk: str,
    turn: str,
    item: str,
    action: str,
    call_s: int,
    turn_s: int,
    step: int | None = None,
) -> dict[str, Any]:
    """Хід `press`: натиск «вибрати» на рядку однакових подій чи задач (`events:ІД` / `tasks:ІД`, картка 26а) —
    `turn.pick`, що кличе модель, як `say`, з текстом застосунку «Вибрано: …»; кнопка меню `menu:…` (картка 32) —
    `turn.menu`, що кличе модель так само лише на вибір дії; решта натисків (і ✓ ✗ у рядку задачі, картка 28б) —
    `turn.press`, без моделі, з тим самим дедлайном ходу; `step` — крок намальованого питання (картка 36и)."""
    deadline = time.monotonic() + turn_s
    if not turn_pick_row(item) and not turn_menu_row(item):
        return turn_press(account, talk, turn, item, action, deadline=deadline, step=step)
    turn_deadline = datetime.now(UTC) + timedelta(seconds=turn_s)

    def model(record: dict[str, Any], said: str) -> dict[str, Any]:
        zone = str((account.get(f"{TALKS}/{talk}") or {}).get("zone") or clock.DEFAULT_ZONE)
        ctx = Ctx(
            account=account,
            talk=talk,
            turn=turn,
            now=clock.now(zone),
            zone=zone,
            turn_deadline=turn_deadline,
            call_s=call_s,
        )
        return run(ctx, said, record)

    if turn_menu_row(item):
        return turn_menu(account, talk, turn, item, action, model)
    return turn_pick(account, talk, turn, item, action, model, deadline=deadline)


FILE_LINE = "Людина надіслала {what}. id матеріалу: {id}; вид: {kind}; опис: {summary}"
READ_LINE = "\nПочаток прочитаного:\n{text}"
READ_START_CHARS = 2_000
"""Повідомлення людини в ході внесення (картка 19; 2.7, 3.2 «Історія для моделі», 4.5 п. 4): для фото — рядок з id,
видом і описом (саме фото модель бачить частиною `gs://`); для PDF і тексту — ще й перші 2 000 знаків прочитаного."""


def file_line(material: Material) -> str:
    """Рядок про внесений матеріал для моделі й для збережених `contents` ходу."""
    photo = material.kind == "photo"
    line = FILE_LINE.format(
        what="фото" if photo else "файл",
        id=material.material_id,
        kind=material.kind,
        summary=material.summary or "(опису немає)",
    )
    return line if photo else line + READ_LINE.format(text=material.text[:READ_START_CHARS])


def file(
    account: Account, talk: str, turn: str, data: bytes, mime: str | None, call_s: int, turn_s: int
) -> dict[str, Any]:
    """Хід `file` (картка 19): `turn.file` — тип і розмір, внесення (`folders/intake.py`), тоді цикл моделі з
    рядком `file_line`; фото модель бачить частиною `gs://` лише в цьому ході. Модель кладе матеріал у наявну папку
    (`material_move`), для нової назви — питання про папку для внесеного (картка 18а), або питає, куди. Дедлайн
    ходу (`turn_s`) — на внесення й модель разом."""
    turn_deadline = datetime.now(UTC) + timedelta(seconds=turn_s)

    def model(record: dict[str, Any], material: Material) -> dict[str, Any]:
        zone = str((account.get(f"{TALKS}/{talk}") or {}).get("zone") or clock.DEFAULT_ZONE)
        ctx = Ctx(
            account=account,
            talk=talk,
            turn=turn,
            now=clock.now(zone),
            zone=zone,
            turn_deadline=turn_deadline,
            call_s=call_s,
        )
        attached = None
        if material.kind == "photo" and material.gs_uri and material.mime:
            attached = (material.gs_uri, material.mime)
        return run(ctx, file_line(material), record, attached)

    return turn_file(account, talk, turn, data, mime, model, deadline=turn_deadline)
