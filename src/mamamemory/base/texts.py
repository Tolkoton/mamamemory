"""Сталі тексти для мами, три списки слів і точний список заборонених старих рядків — біля кожного джерело.

Джерело: docs/architecture.md — «Спільні домовленості» («Хто що каже мамі», «Збій для мами», перевірки),
2.1 «Основа», 4.8, 4.9, розділ 8 рядок 05; docs/essence.md — E-03, E-05, E-06, E-17, E-18, E-21, E-22;
docs/journeys/J-4-uviity-i-vyity.md (S3, S4, S6, S7, S8; «Все так» 2026-11-19). Старі тексти — `SIGN_IN_PAGES`
і `SIGNED_OUT_PAGE` у `src/mamamemory/http/app.py` гілки `backup/before-rewrite-2026-12-17`.

Усі тексти — «ти» і чоловічий рід: «можна на ти» [власник, 2026-11-13]; «голос чоловічий, значить рід чоловічий»
[власник, 2026-11-27]. Граматику судить власник, а не команда: `mm words` шукає лише рядки зі списку `BANNED`.
Тексту без джерела тут немає — де тексту немає, говорить модель.
"""

from dataclasses import dataclass

_TY = "«можна на ти» [власник, 2026-11-13]; «голос чоловічий, значить рід чоловічий» [власник, 2026-11-27]"


@dataclass(frozen=True)
class Text:
    """Сталий текст для мами і звідки він."""

    text: str
    source: str


@dataclass(frozen=True)
class Page:
    """Сторінка входу: текст і напис єдиної кнопки."""

    text: Text
    button: Text


@dataclass(frozen=True)
class Words:
    """Список слів і звідки він."""

    words: tuple[str, ...]
    source: str


# Збої (E-21, 4.9)
FAILED = Text("Не вдалося, спробуй ще раз.", f"essence E-21; architecture 4.9 п. 1, 4; {_TY}")
CHANGE_FAILED = Text("Не вдалося змінити, спробуй ще раз.", f"essence E-21 (J-2); {_TY}")
NO_INTERNET = Text("Немає інтернету. Спробуй, коли з'явиться.", f"essence E-21; architecture 4.9 п. 5; {_TY}")
NOT_SENT = Text("Не надіслано", "essence E-21 (J-1 S9, S10)")
NOT_HEARD = Text("Не почув. Натисни 🎤 і скажи ще раз.", f"essence E-21; architecture 4.9 п. 5; {_TY}")
MIC_DENIED = Text("Не вдалося ввімкнути мікрофон. Попроси допомогти дозволити мікрофон.", f"essence E-21 (J-1); {_TY}")
SPEAK_FAILED = Text("Не вдалося озвучити.", "architecture 4.9 п. 5")
# Запис голосу (картка 30; 2.12 «таблиця станів запису»; J-1 — «Натисніть» → «Натисни»)
_J1 = "docs/journeys/J-1-shcho-v-mene.md {state} [затв. «J-1 так» 2026-11-27]"
LISTENING = Text(
    "Слухаю… Натисни 🎤 чи ➤, коли закінчиш.",
    f"essence E-11, E-12; architecture 2.12, 9.3 Є-28; {_J1.format(state='S7, крок 2')}; {_TY}",
)
RECOGNIZING = Text("Розпізнаю…", f"essence E-11; architecture 4.2 крок 1; {_J1.format(state='S8')}")
CHECK_HEARD = Text(
    "Перевір текст, виправ, якщо треба. ➤ — надіслати, 🎤 — дописати голосом.",
    f"essence E-12; architecture 2.12, 9.3 Є-29; {_J1.format(state='S14, крок 3')} («🎤 — дописати голосом» — "
    f"S14, Є-29: сказане дописується після тексту); {_TY}",
)
NOT_RECOGNIZED = Text(
    "Не вдалося розпізнати. Натисни 🎤 і скажи ще раз чи напиши.",
    f"essence E-21; architecture «Збій для мами»; {_J1.format(state='S13')}; {_TY}",
)
SIGN_IN_AGAIN = Text("Щоб {action}, увійди знову.", f"essence E-06; architecture 4.9 п. 3; {_TY}")
SIGN_IN = Text("Увійти", "essence E-06; architecture «Збій для мами»")
_E49 = "essence E-49; architecture 2.8, «Збій для мами»; «723. Так.» [власник, 2026-11-07]"
BAD_FILE: dict[str, Text] = {
    # картка 19: E-49 на «ти» («Надішліть» → «Надішли»)
    "type": Text("Такий файл я не читаю. Надішли фото або PDF.", f"{_E49}; {_TY}"),
    "empty": Text("Файл порожній.", _E49),
    "too_big": Text("Файл завеликий — до 20 MB.", _E49),
    # картка 30: запис голосу не той, порожній, понад 6 MB чи модель нічого не почула (старий `_not_heard`)
    "not_heard": NOT_HEARD,
}
"""Текст збою `BadFile` за її `reason` (`errors.BAD_FILE_REASONS`); причина без тексту звучить як `FAILED`."""

# Гайд «Що я вмію»: його показують `guide` і перше відкриття (E-16, E-65; architecture 2.7, 2.12, 4.1 крок 3; картка
# 34). Основа — `GUIDE_UK` у `src/mamamemory/assistant.py` гілки `backup/before-rewrite-2026-12-17`: «справа» → «папка»
# («Давай вживати слово папка.» [власник, 2026-12-04]), «ти», чоловічий рід, приклади без імен людей; рядками «що
# сказати — що зроблю» (форма — затверджений гуртом J-1 «J-1 так» [власник, 2026-11-27], E-65 «Розбіжності»); «про
# все, що воно вміє, що я вмію» [власник, 2026-12-01]. Кожен рядок — лише про збудоване; біля рядка — його джерело.
_GUIDE_LINES: tuple[tuple[str, str], ...] = (
    ("Я допомагаю планувати й пам'ятати. Що можна сказати — що я зроблю:", "essence E-65 (перший рядок `GUIDE_UK`)"),
    (
        "• «Додай задачу подзвонити нотаріусу в понеділок», «Зустріч у четвер о десятій» — запишу після твого «так».",
        "essence E-28, E-17, E-35 (`GUIDE_UK`, рядок «Додай задачу…»)",
    ),
    (
        "• «Перенеси …», «Зміни назву …», «Видали …», «Я зробила …» або ✓ ✗ у списку задач — зміню після «так».",
        "essence E-41, E-42, E-43, E-36, E-37, E-40, E-17",
    ),
    ("• «Які плани на тиждень?», «Які в мене задачі?» — покажу.", "essence E-24, E-25 (`GUIDE_UK`)"),
    (
        "• «Сплануй тиждень» — запропоную, на коли поставити задачі.",
        "essence E-46 (`GUIDE_UK`; речення «сплануй тиждень» у `talk/instruction.py`, картка 31)",
    ),
    (
        "• «Запиши в папку …: …» або ＋ (фото чи файл) — покладу в папку.",
        "essence E-47, E-49, E-50 (`GUIDE_UK`, рядок «Запиши…»)",
    ),
    ("• «Переклади … в папку …» — перекладу.", "essence E-53 (`GUIDE_UK`, рядок «Переклади…»)"),
    ("• «Які в мене файли?», «Покажи …» — покажу.", "essence E-59, E-57, E-60"),
    (
        "• «Працюю над …», «Над чим я працювала?» — запам'ятаю й нагадаю.",
        "essence E-62, E-63 (`GUIDE_UK`, рядок «Працюю над…»)",
    ),
    ("• «Що ми знаємо про …?» — розповім.", "essence E-61 (`GUIDE_UK`, без імені людини)"),
    ("• 🎤 — скажи, текст стане в полі; ➤ — надіслати.", "essence E-11, E-12; architecture 2.12"),
    ("• 🔊 біля відповіді — прочитаю вголос.", "essence E-68 (`GUIDE_UK`)"),
    ("Не зрозумію — перепитаю.", "essence E-66 (`GUIDE_UK`)"),
)
GUIDE = Text(
    "\n".join(line for line, _ in _GUIDE_LINES),
    "рядки: "
    + "; ".join(f"«{line[:24].removeprefix('• ')}…» — {source}" for line, source in _GUIDE_LINES)
    + "; основа — `GUIDE_UK` у `src/mamamemory/assistant.py` гілки `backup/before-rewrite-2026-12-17`; architecture "
    "2.7, 2.12, 4.1 крок 3; essence E-16, E-65; «зроби картку, вдосконалити інструкцію, щоб воно включало … все, що "
    "воно вміє, що я вмію» [власник, 2026-12-01]; «Давай вживати слово папка.» [власник, 2026-12-04]; " + _TY,
)

# Верх Екрана й вікно виходу (E-05, E-16; architecture 2.12, 6.4; J-4 S1, S5, S6, 4a; картка 10). Основа — блок
# `#top` і `#guide` у `src/mamamemory/web/index.html` і `SIGN_OUT_TAIL`, `signOutQuestion` у
# `src/mamamemory/web/help.js` гілки `backup/before-rewrite-2026-12-17`
_J4_OUT = "essence E-05; docs/journeys/J-4-uviity-i-vyity.md {state}, «Все так» [власник, 2026-11-19]"
HELP = Text("Що я вмію", "essence E-16; architecture 2.12; " + _J4_OUT.format(state="S1, крок 4"))
SIGN_OUT = Text("Вийти", "architecture 2.12 («внизу «Вийти»»); " + _J4_OUT.format(state="S1, крок 4"))
SIGN_OUT_ASK = Text(
    "Вийти з акаунта {email}? Твої папки й файли залишаться; щоб повернутися, треба буде знову увійти через Google.",
    _J4_OUT.format(state="S5, крок 4")
    + " («Ваші справи й файли…» на «ти», «справи» → «папки»; старий `signOutQuestion`); {email} — адреса з cookie "
    "сесії; «Давай вживати слово папка.» [власник, 2026-12-04]; "
    + _TY,
)
SIGN_OUT_YES = Text("так", _J4_OUT.format(state="S5 («так» «ні»)"))
SIGN_OUT_NO = Text("ні", _J4_OUT.format(state="S5 («так» «ні»), 4a"))
LEAVING = Text(
    "Виходжу…", _J4_OUT.format(state="S6 («Виходжу…», потім «Ти вийшла.»)") + "; architecture 2.12, урок 23"
)

# Записано «працюю над» (E-62, 2.9)
WORK_SAVED = Text(
    "Записав: {text} — {when}.",
    "essence E-62 («Записала: <її слова>.», `add` у `src/mamamemory/cases/worklog.py` гілки "
    "`backup/before-rewrite-2026-12-17`) у чоловічому роді; дата й час у її поясі — architecture 2.9, 4.6 крок 2; "
    "«Вона просто каже, що зараз я от роблю таке, працюю над таким. І все, і воно пам'ятає.» [власник, 2026-10-23]; "
    + _TY,
)

# Нотатка в папку й перекладання (E-47, E-53; architecture 4.6 п. 1, 3; картка 18)
NOTE_SAVED = Text(
    "Записав у папку «{name}».",
    "architecture 4.6 п. 1; essence E-47 («Записала в папку «[назва папки]».») у чоловічому роді; «сам кладе в "
    "відповідну папочку» [власник, 2026-10-23]; " + _TY,
)
NOTE_THERE = Text(
    "Це вже є в папці «{name}».",
    "architecture 4.6 п. 1; essence E-47 («Це вже є в папці «[назва папки]».»)",
)
MOVED = Text(
    "Переклав «{what}» у «{name}».",
    "essence E-53 («Переклала «<перші слова матеріалу>…» у «Y».», `_move_into` у "
    "`src/mamamemory/cases/__init__.py` гілки `backup/before-rewrite-2026-12-17`) у чоловічому роді; "
    "architecture 4.6 п. 3; " + _TY,
)
ALREADY_THERE = Text(
    "Це вже в «{name}».",
    "essence E-53 («уже там → «Це вже в «Y».»», `move_material` у `src/mamamemory/cases/__init__.py` гілки "
    "`backup/before-rewrite-2026-12-17`)",
)

# Питання Згоди про нову папку (E-17, E-20, E-50; architecture 2.6, 4.5)
FOLDER_CREATE = Text(
    "Створити папку «{name}»?",
    "architecture 2.6, 4.5 («Де тримається згода»); essence E-50; «система питає, а потім створює сама» "
    "[власник, 2026-10-23]",
)

# Питання про папку для внесеного (E-50, E-51, E-52; architecture 3.2, 4.1 крок 3, 4.5 п. 5–6; картка 18а)
_J3 = (
    "docs/journeys/J-3-pokazaty-dokument.md кроки 10–11, {state}, «справа» → «папка»; architecture 4.5 п. 5, "
    "9.3 Є-21 («723. Так.» [власник, 2026-11-07]); «Ні має бути кнопкою… має бути ще можливість не додавати» "
    "[власник, 2026-12-04]; " + _TY
)
ASK_WHICH = Text("У яку папку покласти?", "essence E-51; " + _J3.format(state="S14"))
SKIP = Text("Не треба", "essence E-51; " + _J3.format(state="S14"))
PLACED = Text(
    "Поклав у «{name}».",
    "essence E-50 («Поклала в «<назва>».») у чоловічому роді; «система питає, а потім створює сама» "
    "[власник, 2026-10-23]; " + _J3.format(state="S12, крок 10b"),
)
LEFT_UNPLACED = Text("Гаразд, лишив без папки.", "essence E-51; " + _J3.format(state="S13"))
_WAITING = (
    "essence E-52 («Ще N питань чекають.»), architecture 4.1 крок 3, 9.3 Є-22 («723. Так.» [власник, 2026-11-07]); "
    "форма числа — `_waiting` у `src/mamamemory/assistant.py` гілки `backup/before-rewrite-2026-12-17`"
)
WAITING_ONE = Text("Ще {n} питання чекає.", _WAITING)
WAITING_FEW = Text("Ще {n} питання чекають.", _WAITING)
WAITING_MANY = Text("Ще {n} питань чекають.", _WAITING)

# Картка «Папки й файли», документ і вибір з кількох (E-57, E-58, E-59; architecture 2.7, 2.8, 4.7 кроки 2–3;
# картка 20). Основа — `CATALOGUE_TITLE`, `NOTES_ONLY`, `NO_CASE`, `NO_FILES`, `FOUND_SEVERAL`, `_case_word`,
# `_kind` у `src/mamamemory/cases/documents.py` гілки `backup/before-rewrite-2026-12-17`; «справа» → «папка»
# («Давай вживати слово папка.» [власник, 2026-12-04])
_J3_SHOW = "docs/journeys/J-3-pokazaty-dokument.md {state}, «справа» → «папка» [власник, 2026-12-04]"
FILES_TITLE = Text(
    "Папки й файли",
    "essence E-59; architecture 4.7 крок 3; " + _J3_SHOW.format(state="S11") + " (старий `CATALOGUE_TITLE`)",
)
NOTES_ONLY = Text("лише записи", "essence E-59; " + _J3_SHOW.format(state="S11") + " (старий `NOTES_ONLY`)")
NO_FOLDER = Text("Без папки", "essence E-57; " + _J3_SHOW.format(state="S11, крок 2e") + " (старий `NO_CASE`)")
NO_FOLDER_WORD = Text(
    "без папки", "essence E-58; " + _J3_SHOW.format(state="S5") + " (старий `_case_word`: «без справи»)"
)
NO_FILES = Text(
    "Поки немає жодного файла. Додай фото чи PDF кнопкою ＋.",
    "essence E-59; " + _J3_SHOW.format(state="S6") + " (старий `NO_FILES`, «Додайте» → «Додай»); " + _TY,
)
KIND: dict[str, Text] = {
    "photo": Text("фото", "essence E-57, E-59; " + _J3_SHOW.format(state="S5, S11, крок 2f") + " (старий `_kind`)"),
    "file": Text("файл", "essence E-57, E-59; " + _J3_SHOW.format(state="S5, S11, крок 2f") + " (старий `_kind`)"),
}
"""Рядок файла без опису — «фото · дата» чи «файл · дата» за `kind` матеріалу."""
SHOW = Text("показати", "architecture «Хід і відповідь» («показати» в рядку файла, натиск — без моделі); essence E-59")
WHICH_DOCUMENT = Text(
    "Який показати?",
    "essence E-57, E-58; architecture 2.7 (`offer_choice`), 4.7 крок 2; "
    + _J3_SHOW.format(state="S5")
    + " (старий `FOUND_SEVERAL` без «Знайшла кілька.»: рядки показує застосунок)",
)

# ＋ і документ на екрані (картка 22): `web/plus.js` бере їх дослівно. Основа — `LOST_TEXT` у
# `src/mamamemory/web/picker.js` і `OPEN_FAILED` у `src/mamamemory/web/documents.js` гілки
# `backup/before-rewrite-2026-12-17`; «Натисніть», «спробуйте», «спитайте» → «Натисни», «спробуй», «спитай»
SENDING = Text(
    "Надсилаю…",
    "essence E-49 («Надсилаю…», праворуч «📎 ім'я файла»); architecture 4.5 крок 2; "
    + _J3_SHOW.format(state="крок 10"),
)
PHOTO_LOST = Text(
    "Фото не дійшло: поки була відкрита камера, телефон перезапустив застосунок. Натисни ＋ і спробуй ще раз.",
    "essence E-54, урок 39; architecture 2.12 («один раз «Фото не дійшло…»»), 4.5 крок 1; "
    + _J3_SHOW.format(state="10c, AC-16")
    + "; «Значить, я нажав камеру, зробив фотку, потім не було нічого.» [власник, 2026-12-04]; "
    + _TY,
)
OPEN_FULL = Text(
    "Відкрити на весь екран",
    "essence E-57, E-60; architecture 2.12, 4.7 крок 2; " + _J3_SHOW.format(state="S3, кроки 3–4"),
)
CLOSE = Text("Закрити", "essence E-60; " + _J3_SHOW.format(state="S4, кроки 4–5"))
OPEN_FAILED = Text(
    "Не вдалося відкрити документ. Спробуй ще раз чи спитай «які в мене файли?».",
    "essence E-60; " + _J3_SHOW.format(state="S7, 3a, AC-13") + "; " + _TY,
)

# Подія чи задача без назви (картка 23)
NO_TITLE = Text(
    "(без назви)",
    "architecture 2.5 («подію без назви показує як «(без назви)»» [затв. гуртом]; задачу без назви — як «(без "
    "назви)»), 9.3 Є-31 («Усі рядки без стелі…» [власник, 2026-12-19]): мовчки з картки нічого не зникає",
)

# Картки «плани» і «Задачі в списку» (E-24, E-25, E-40; architecture 2.5, 2.7; J-1 S3–S6, S12; J-2 S1–S2; картка
# 25). Основа — `HEADERS`, `TASKS_HEADER`, `LIST_HEADER`, `NO_OPEN_TASKS`, `NOTHING_ROW`, `TASKS_FAILED`,
# `CALENDAR_FAILED`, `_card_item`, `_task_line` у `src/mamamemory/planning/schedule.py` гілки
# `backup/before-rewrite-2026-12-17`; «спробуйте» → «спробуй»
_E24 = "essence E-24; docs/journeys/J-1-shcho-v-mene.md {state}; старий `{old}`"
_E25 = "essence E-25; «2 список» [власник, 2026-11-27]; docs/journeys/J-1-shcho-v-mene.md {state}; старий `{old}`"
ON_TODAY = Text("На сьогодні", _E24.format(state="S3", old="HEADERS"))
ON_TOMORROW = Text("На завтра", _E24.format(state="S3", old="HEADERS"))
ON_WEEK = Text("На цей тиждень", _E24.format(state="S3, крок 5", old="HEADERS"))
ON_NEXT_WEEK = Text("На наступний тиждень", _E24.format(state="S3", old="HEADERS"))
NO_TIME_TASKS = Text("Задачі без часу", _E24.format(state="S3, крок 5, AC-2", old="TASKS_HEADER"))
ALL_DAY = Text("весь день", _E24.format(state="S3", old="_card_item"))
NOTHING_IN_PERIOD = Text("{header} в календарі нічого немає.", _E24.format(state="S4", old="show"))
NOTHING_IN_CALENDAR = Text("В календарі нічого немає.", _E24.format(state="S4", old="NOTHING_ROW"))
CALENDAR_FAILED = Text(
    "Не вдалося прочитати календар, спробуй ще раз.", _E24.format(state="S5", old="CALENDAR_FAILED") + "; " + _TY
)
TASKS_NOT_READ = Text("Задачі зараз не вдалося прочитати.", _E24.format(state="S12", old="—"))
TASKS_TITLE = Text("Задачі в списку", _E25.format(state="S3, крок 6", old="LIST_HEADER"))
DUE = Text("до {day}", _E25.format(state="S3", old="_task_line") + " («з терміном «до 21 листопада»»)")
NO_OPEN_TASKS = Text("Відкритих задач немає.", _E25.format(state="S4", old="NO_OPEN_TASKS"))
TASKS_FAILED = Text(
    "Не вдалося прочитати задачі, спробуй ще раз.", _E25.format(state="S5", old="TASKS_FAILED") + "; " + _TY
)
DONE_MARK = Text("✓", "essence E-40; architecture 9.3 Є-23; «Галочка хрестик…», «✓ ✗ праворуч» [власник, 2026-12-03]")
DELETE_MARK = Text("✗", "essence E-40; architecture 9.3 Є-23; «Галочка хрестик…», «✓ ✗ праворуч» [власник, 2026-12-03]")
PRINT = Text("Друкувати", "architecture «Хід і відповідь», 2.12; «Так, додавай друкувати.» [власник, 2027-01-01]")
THINKING = Text(
    "Думаю…",
    "docs/journeys/J-1-shcho-v-mene.md S2 і J-2-zminyty-chy-vydalyty.md S2 («своє повідомлення праворуч, «Думаю…»»; "
    "натиск ✓ ✗ — S1 → S2); architecture 2.12 (кнопка одразу стає реплікою з дієсловом)",
)

YES = Text("Так", "essence E-17, E-20; architecture 2.6; «Ні має бути кнопкою» [власник, 2026-12-04]")
NO = Text("Ні", "essence E-20; architecture 2.6; «Ні має бути кнопкою» [власник, 2026-12-04]")
DECLINED = Text(
    "Добре, нічого не змінюю.",
    "essence E-18; architecture 4.8 п. 1, 3.2 (рядок «кнопка «Ні» чи слово відмови»); docs/journeys/interference.md; "
    "«Нехай буде скасувати…» [власник, 2026-11-23]; «Ні має бути кнопкою» [власник, 2026-12-04]",
)
NOT_VALID = Text(
    "Питання вже не діє.",
    "essence E-19; architecture 3.2 (рядок «минуло 10 хвилин»), 4.8 п. 4; «Нехай буде скасувати, і якщо 10 хвилин "
    "не відповідає, то теж скасувати автоматично.» [власник, 2026-11-23]",
)

# Пропозиція «Записати?» — додати подію чи задачу (E-28, E-30, E-32, E-33, E-14 Є-14; architecture 2.6, 4.2 кроки
# 3–4, 4.3 крок 1, 4.8 п. 1, 4; docs/journeys/J-5-dodaty-podiiu-chy-zadachu.md S3, S5, S6, крок 1a; картка 26).
# Рядки пише Згода, не модель; «Пропоную: …» — з затвердженого journey («J-5 так» [власник, 2026-11-27])
_J5 = "docs/journeys/J-5-dodaty-podiiu-chy-zadachu.md {state}; «J-5 так» [власник, 2026-11-27]"
PROPOSE = Text("Пропоную:", "essence E-28, E-30; architecture 4.2 крок 4; " + _J5.format(state="S3, крок 1a"))
EVENT_LINE = Text(
    "{day}, {start}–{end} — {title}.",
    "essence E-28 («<день тижня>, <дата>, <початок>–<кінець> — <назва>»), E-32 (без кінця — 60 хв, «3 так» "
    "[власник, 2026-11-27]); architecture 4.2 крок 4; " + _J5.format(state="S3, AC-16"),
)
NO_TIME_LINE = Text(
    "Без часу: {titles}.",
    "essence E-28 («для задач — «Без часу: …»»), E-30 (одна пропозиція зі списком); architecture 4.2 крок 4; "
    + _J5.format(state="S3, крок 1a, AC-9"),
)
# Задача в список за назвою (картка 36б): «Так, додай цю таску. Це ж вроді базовий функціонал Tasks.» [власник,
# 2026-12-24]; architecture 2.6 («Задача в список за назвою»), 4.2 крок 4; форма — «Без часу: …» J-5
_LIST_SAID = "«Так, додай цю таску. Це ж вроді базовий функціонал Tasks.» [власник, 2026-12-24]"
LIST_LINE = Text(
    "У список «{list}»: {titles}.",
    f"{_LIST_SAID}; architecture 2.6, 4.2 крок 4 (список є; назва — з Google); форма «Без часу: …» — "
    + _J5.format(state="S3, крок 1a")
    + "; "
    + _TY,
)
NEW_LIST_LINE = Text(
    "Новий список «{list}»: {titles}.",
    f"{_LIST_SAID}; architecture 2.6, 4.2 крок 4 (списку немає; назва — як сказала людина); форма «Без часу: …» — "
    + _J5.format(state="S3, крок 1a")
    + "; "
    + _TY,
)
# Порожній список (картка 36д): architecture 2.6 («Порожній список»), 3.2 (рядок `list_add`); форма — `NEW_LIST_LINE`
_EMPTY_LIST_SAID = "«Але краще зробити просто пустий список, якщо можливо.» [власник, 2026-12-26]"
EMPTY_LIST_LINE = Text(
    "Новий список «{list}».",
    f"{_EMPTY_LIST_SAID}; architecture 2.6 («Порожній список»: рядок «Новий список «…».» у «Пропоную: … "
    "Записати?»); форма — «Новий список «…»: …» (картка 36б); " + _TY,
)
TASK_DUE = Text(
    "{title} (до {day})",
    "essence E-28 («Задача «{назва}» (до {число} {місяця})»), E-32 («задача з терміном «(до 25 грудня)»»); "
    "«2б так» [власник, 2026-11-22]: з годиною → календар, без години → список задач",
)
BUSY = Text(
    "У цей час уже є «{title}».",
    "essence E-33; «4 так» [власник, 2026-11-27]; architecture 2.6, 4.2 крок 4; " + _J5.format(state="S3, AC-28"),
)
ASK_WRITE = Text("Записати?", "essence E-17, E-28; architecture 2.6, 4.2 крок 4; " + _J5.format(state="S3"))
TASK_NO_HOUR = Text(
    "Записати в список задач до {day}, без години?",
    "essence E-29; architecture 2.7 («Речення інструкції»), 9.3 Є-14, Є-32 («Питати коли, спитати в котрій годині, "
    "а не коли ти робиш таски.» [власник, 2026-11-14]; «2 список» [власник, 2026-11-27]); " + _J5.format(state="S5"),
)
WRITING = Text(
    "Записую…",
    "architecture 2.12 (кнопка одразу стає реплікою з дієсловом), урок 23; " + _J5.format(state="S12; картка 16"),
)
DECLINED_WRITE = Text(
    "Добре, нічого не записую.",
    "essence E-18; architecture 4.8 п. 1; " + _J5.format(state="S6, крок 3g, AC-7") + "; " + _TY,
)
NOT_WRITTEN = Text(
    "Не записано.",
    "essence E-19; architecture 3.2 (рядок «минуло 10 хвилин»), 4.8 п. 4; " + _J5.format(state="S3, AC-12"),
)

# Підсумок після «так» — з перечитаного з Google (E-35; architecture 2.5 «підсумок з перечитаного з накладеними
# власними записами», 3.2 таблиця станів, 4.2 крок 6, 4.3 крок 3, 4.9 п. 2; J-5 S4, S7, AC-3, AC-9, AC-21; картка 27).
# J-5 у жіночому роді й на «ви» («Записала», «натисніть», «спробуйте») — тут «ти» і чоловічий рід
WRITTEN_EVENTS = Text(
    "Записав у календар: {events}.",
    "essence E-35; architecture 4.2 крок 6; " + _J5.format(state="S4, AC-3") + " (кілька подій — через «; »); " + _TY,
)
WRITTEN_EVENT = Text("{day}, {start}–{end} — {title}", WRITTEN_EVENTS.source)
WRITTEN_TASKS = Text(
    "Задачі без часу — у списку задач: {titles}.",
    "essence E-35; architecture 4.2 крок 6; " + _J5.format(state="S4, AC-9") + "; «у списку задач» [власник, "
    "2026-11-27]",
)
WRITTEN_LIST_TASKS = Text(
    "Задачі без часу — у списку «{list}»: {titles}.",
    f"{_LIST_SAID}; architecture 2.6, 4.2 крок 6; форма «Задачі без часу — у списку задач: …» — "
    + _J5.format(state="S4, AC-9")
    + "; "
    + _TY,
)
LIST_CREATED = Text(
    "Створив список «{list}».",
    f"{_EMPTY_LIST_SAID}; architecture 2.6 («Порожній список»: підсумок — «Створив список «…».»); " + _TY,
)
WRITE_REST_FAILED = Text(
    "Решту записати не вдалося — натисни «так» ще раз.",
    "essence E-35; architecture 3.2 (рядок «частина рядків не записалась»), 4.3 крок 3, 4.9 п. 2; "
    + _J5.format(state="S7, AC-21")
    + "; "
    + _TY,
)
WRITE_FAILED = Text(
    "Не вдалося записати, спробуй ще раз.",
    "essence E-35; architecture 4.9 п. 2; " + _J5.format(state="S7") + "; " + _TY,
)

# Пропозиція — змінити, видалити, «виконано»; кроки (E-36…E-38, E-41…E-43; architecture 2.6, 3.2 `steps`, 4.4 кроки
# 3–5, 4.8 п. 1, 9.3 Є-12; docs/journeys/J-2-zminyty-chy-vydalyty.md S3, S6, S8, S9, AC-63; картка 26а). Рядки пише
# Згода з щойно перечитаних назв (урок 21); жіночий рід J-2 («Не знайшла») — у чоловічому
_J2 = "docs/journeys/J-2-zminyty-chy-vydalyty.md {state}"
_EACH = "«треба спитати, підтвердити видалення кожне, це точно» [власник, 2026-11-15]"
_ONCE = (
    "essence E-43 («лише цього разу (середа, 16:00)» для повторюваної події); architecture 4.4 п. 5, 9.3 Є-12 («1 "
    "так, 2 так, 3 так.» [власник, 2026-12-02]); " + _J2.format(state="AC-63")
)
MOVE = Text(
    "Перенести «{title}» з {was} на {to}",
    "essence E-41 («Перенести «Лікар» з вівторка 14:00 на четвер, 26 листопада, 10:00?»); architecture 4.4 п. 5; "
    + _J2.format(state="S3, крок 4"),
)
MOVE_ONCE = Text("Перенести лише цього разу ({day}, {time}): «{title}» з {was} на {to}", f"{MOVE.source}; {_ONCE}")
RENAME = Text(
    "Змінити назву «{title}» на «{to}»",
    "essence E-43 («Добре, я погоджуюсь з твоїми правками» [власник, 2026-12-01]); architecture 4.4 п. 5; "
    + _J2.format(state="S3, крок 18"),
)
RENAME_ONCE = Text("Змінити назву лише цього разу ({day}, {time}): «{title}» на «{to}»", f"{RENAME.source}; {_ONCE}")
SET_DUE = Text(
    "Поставити термін «{title}» — {to}",
    "essence E-42 («Поставити термін «…» — <п'ятниця, дата>?»; «Так, давай, все так запускай.» [власник, "
    "2026-11-21]); " + _J2.format(state="S3"),
)
MOVE_DUE = Text(
    "Перенести термін «{title}» з {was} на {to}",
    "essence E-42 («Перенести термін «…» з <було> на <день>?»; «Так, давай, все так запускай.» [власник, "
    "2026-11-21]); " + _J2.format(state="S3"),
)
TO_EVENT = Text(
    "Поставити «{title}» в календар на {to}",
    "essence E-42; architecture 4.4 п. 5 («2б так» [власник, 2026-11-22]); " + _J2.format(state="S3, крок 11"),
)
TO_EVENT_GONE = Text(
    "Зі списку задач вона зникне.",
    "essence E-42; architecture 4.4 п. 5 («2б так» [власник, 2026-11-22]); " + _J2.format(state="S3, крок 11"),
)
# Перенести задачу в інший список (картка 36ж): architecture 2.6 («Перенести задачу в інший список»: рядок на кожен
# список, куди, у кроці 0 разом з іншими змінами й «Записати?»; одна задача — «Перенести «…» у список «…»», у список
# задач — «у список задач»; один рядок сам — з «?»), 3.2 (рядок `task_move`); знімок власника 2026-12-26 (на
# «перенеси всі задачі зі списку … у список …» — «Цього я ще не вмію.»); форма «Перенести «…» з … на …» — J-2 S3
_MOVE_SAID = (
    "architecture 2.6 («Перенести задачу в інший список», картка 36ж); знімок і «Так, добре. Значить, друге, давай "
    "так, перероби оце от.» [власник, 2026-12-26]"
)
MOVE_TO_LIST = Text("Перенести у список «{list}»: {titles}", f"{_MOVE_SAID}; форма — {_J2.format(state='S3')}")
MOVE_TO_TASKS = Text(
    "Перенести у список задач: {titles}", f"{MOVE_TO_LIST.source}; «у списку задач» [власник, 2026-11-27]"
)
MOVE_ONE_TO_LIST = Text("Перенести «{title}» у список «{list}»", MOVE_TO_LIST.source)
MOVE_ONE_TO_TASKS = Text("Перенести «{title}» у список задач", MOVE_TO_TASKS.source)
DELETE_TASK = Text(
    "Видалити задачу «{title}»?",
    f"essence E-36; architecture 4.4 п. 2; {_J2.format(state='S3, крок 2')}; {_EACH}",
)
DELETE_EVENT = Text(
    "Видалити подію «{title}» ({day}, {time})?",
    f"essence E-36 («Видалити подію «X» (вівторок, 14:00)?»); {_J2.format(state='S3')}; {_EACH}",
)
DELETE_EVENT_ONCE = Text(
    "Видалити подію лише цього разу ({day}, {time}): «{title}»?", f"{DELETE_EVENT.source}; {_ONCE}"
)
DELETE_COUNTED = Text(
    "Видалити «{title}» ({k} з {n})?",
    f"essence E-38 («Видалити «aSXSA» (1 з 3)?»); architecture 4.4 п. 4; {_J2.format(state='S6')}; {_EACH}",
)
DELETE_ONCE_COUNTED = Text(
    "Видалити лише цього разу ({day}, {time}): «{title}» ({k} з {n})?", f"{DELETE_COUNTED.source}; {_ONCE}"
)
COMPLETE = Text(
    "Позначити «{title}» виконаною?",
    "essence E-37 (вибір власника 2026-11-15); architecture 4.4 п. 2; " + _J2.format(state="S3"),
)
COMPLETE_COUNTED = Text(
    "Позначити «{title}» виконаною ({k} з {n})?",
    f"essence E-38; architecture 4.4 п. 4; {_J2.format(state='S6')}; «або «так» на кожну окремо» [власник, 2026-11-15]",
)
# Видалити список (картки 36е, 36є): architecture 2.6 («Видалити список»: окремий крок з лічбою задач, які Google
# видалить разом зі списком; лише саме — єдиний крок свого питання), 3.2 (рядок `list_delete`), 4.9 п. 1; форма —
# «Видалити задачу «…»?» (E-36)
_LIST_DELETE_SAID = "«Ну і функціонал витрати список не присутній.» [власник, 2026-12-26]"
DELETE_LIST = Text(
    "Видалити список «{list}»? Задач у ньому: {count}.",
    f"{_LIST_DELETE_SAID}; architecture 2.6 («Видалити список»); essence E-36; {_EACH}",
)
DELETING = Text("Видаляю…", "essence E-36 («Видаляю…»); architecture 2.12 (кнопка стає реплікою з дієсловом), урок 23")
MARKING = Text("Позначаю…", "essence E-37 («Позначаю…»); architecture 2.12 (кнопка стає реплікою з дієсловом), урок 23")
NOT_FOUND = Text(
    "Не знайшов {titles}.",
    "essence E-38 («Не знайшла «Купити слона».»; «Так на все…» [власник, 2026-11-19]); architecture 4.4 п. 4; "
    + _J2.format(state="S3, S6 («Не знайшла «A», «B».»)")
    + "; "
    + _TY,
)
KEPT = Text(
    "Добре, «{title}» лишаю.",
    "essence E-38; architecture 4.4 п. 4, 4.8 п. 1; " + _J2.format(state="S8") + " («Все так» [власник, 2026-11-19])",
)

# Підсумок зміни й видалення події після «так» — з перечитаного з Google (E-36, E-38, E-41, E-43; architecture 4.4
# п. 4–6, 2.5; J-2 S4, S6; урок 22; картка 28). J-2 у жіночому роді («Перенесла», «Змінила назву», «Видалила») — тут
# чоловічий рід
EVENT_MOVED = Text(
    "Переніс «{title}» на {to}.",
    "essence E-41; architecture 4.4 п. 5; " + _J2.format(state="S4 («Перенесла «…» на …»)") + "; " + _TY,
)
EVENT_MOVED_ONCE = Text("Переніс лише цього разу ({day}, {time}): «{title}» на {to}.", f"{EVENT_MOVED.source}; {_ONCE}")
EVENT_RENAMED = Text(
    "Змінив назву: «{title}».",
    "essence E-43 («Добре, я погоджуюсь з твоїми правками» [власник, 2026-12-01]); architecture 4.4 п. 5; "
    + _J2.format(state="S4, крок 19 («Змінила назву: «…».»)")
    + "; "
    + _TY,
)
EVENT_RENAMED_ONCE = Text(
    "Змінив назву лише цього разу ({day}, {time}): «{title}».", f"{EVENT_RENAMED.source}; {_ONCE}"
)
EVENT_DELETED = Text(
    "Видалив «{title}».",
    f"essence E-36, E-38; architecture 4.4 п. 4; {_J2.format(state='S4, S6 («Видалила «aSXSA».»)')}; {_EACH}; {_TY}",
)
EVENT_DELETED_ONCE = Text("Видалив лише цього разу ({day}, {time}): «{title}».", f"{EVENT_DELETED.source}; {_ONCE}")
LIST_DELETED = Text(
    "Видалив список «{list}».",
    f"{_LIST_DELETE_SAID}; architecture 2.6 («Видалити список»: підсумок «Видалив список «…».»); форма «Видалив "
    f"«…».» — essence E-36; {_TY}",
)
MOVED_TO_LIST = Text(
    "Переніс у список «{list}»: {titles}.",
    f"{_MOVE_SAID} (підсумок «Переніс у список «…»: «…», «…».» з перечитаного списку, куди, 2.5); форма «Переніс «…» "
    f"на …» — essence E-41; {_TY}",
)
MOVED_TO_TASKS = Text(
    "Переніс у список задач: {titles}.", f"{MOVED_TO_LIST.source}; «у списку задач» [власник, 2026-11-27]"
)
ALREADY_GONE = Text(
    "Вже немає «{title}».",
    "essence урок 22; architecture 4.4 п. 6; " + _J2.format(state="S2, S6, AC-37 («Вже немає «aSXSA».»)"),
)

# Підсумок змін, «виконано», видалення задачі й задачі на годину після «так» — з перечитаного з Google (E-37, E-42,
# E-44; architecture 4.4 п. 5–6, 2.5; J-2 S4, 3b; урок 22; картка 28а). Жіночий рід J-2 і E-37 («Позначила»,
# «попросіть») — у чоловічому роді й на «ти»; «Видалив «…».» і «Змінив назву: «…».» — з картки 28
TASK_COMPLETED = Text(
    "Позначив «{title}» виконаною.",
    "essence E-37 («Позначила «Купити ліки» виконаною.»; вибір власника 2026-11-15); architecture 4.4 п. 2; "
    + _J2.format(state="S4")
    + "; "
    + _TY,
)
DUE_SET = Text(
    "Поставив термін «{title}» — {day}.",
    "essence E-42 («Поставити термін «…» — <п'ятниця, дата>?»; «Так, давай, все так запускай.» [власник, "
    "2026-11-21]); " + _J2.format(state="S4") + "; " + _TY,
)
DUE_MOVED = Text(
    "Переніс термін «{title}» на {day}.",
    "essence E-42 («Перенести термін «…» з <було> на <день>?»; «Так, давай, все так запускай.» [власник, "
    "2026-11-21]); " + _J2.format(state="S4") + "; " + _TY,
)
TO_EVENT_DONE = Text(
    "Поставив «{title}» в календар на {to}.",
    "essence E-42 (подія на 60 хв, задача позначена виконаною, не видалена); architecture 2.5, 4.4 п. 5 («2б так» "
    "[власник, 2026-11-22]); " + _J2.format(state="S4") + "; " + _TY,
)
ALREADY_DONE = Text(
    "Вже виконано «{title}».",
    "essence E-37 («Уже виконано → «Вже виконано «…».»»), урок 22; architecture 4.4 п. 6",
)
NEXT_AFTER_DELETE = Text(
    "Це повторювана задача: Google поставив наступну — до {day}. Щоб прибрати зовсім, попроси допомогти вимкнути "
    "повтор у Google Tasks.",
    "essence E-44 (затв. 2026-11-19, на «ти» й у чоловічому роді — [власник, 2026-12-19]); architecture 4.4 п. 5; "
    + _J2.format(state="3b")
    + "; `NEXT_AFTER_DELETE` у `src/mamamemory/actions.py` гілки `backup/before-rewrite-2026-12-17`; "
    + _TY,
)
NEXT_AFTER_COMPLETE = Text(
    "Наступна — до {day}.",
    "essence E-44; architecture 4.4 п. 5; "
    + _J2.format(state="3b")
    + "; `NEXT_AFTER_COMPLETE` у `src/mamamemory/actions.py` гілки `backup/before-rewrite-2026-12-17`",
)
WHICH_EVENT = Text(
    "Котрий «{title}»?",
    "essence E-41 («Котрий «Лікар»: …?» з кнопками; «Всі, що в майбутньому показати.» [власник, 2026-11-15]); "
    "architecture 2.7 (`offer_choice`), 4.4 п. 3; " + _J2.format(state="S9") + " (дні — у рядках-кнопках)",
)
WHICH_TASK = Text(
    "Котра «{title}»?",
    "essence E-38 («Кілька однакових задач…» [власник, 2026-11-15]); architecture 2.7 (`offer_choice`); "
    + _J2.format(state="S9")
    + " (терміни — у рядках-кнопках)",
)
PICK = Text(
    "вибрати",
    "architecture «Хід і відповідь» («вибрати» в рядку однакових подій — натиск повертає вибір моделі), 2.7",
)

# Меню «Додати / Показати», коли не зрозумів (E-67; architecture 2.7 `offer_menu`, 2.12, 9.3 Є-18; картка 32).
# Тексти — з кроку 3 затвердженого J-6 («J-6 так» [власник, 2026-11-27]), «Не зрозуміла» → «Не зрозумів»
_J6 = "essence E-67; docs/journeys/J-6-ne-zrozumila-meniu.md {state}; «J-6 так» [власник, 2026-11-27]; " + _TY
MENU = Text("Не зрозумів, що зробити. Що треба?", _J6.format(state="S3, крок 2, AC-1"))
MENU_ADD = Text("Що додати?", _J6.format(state="S4, крок 3, AC-2"))
MENU_SHOW = Text("Що показати?", _J6.format(state="S5, 3a"))
ADD = Text("Додати", _J6.format(state="S3, крок 2"))
SHOW_MENU = Text("Показати", _J6.format(state="S3, крок 2"))
EVENT = Text("Подію", _J6.format(state="S4, крок 3"))
TASK = Text("Задачу", _J6.format(state="S4, крок 3"))
FILE = Text("Файл", _J6.format(state="S4, крок 3, 4b"))
PLAN = Text("План", _J6.format(state="S5, 3a"))
TASKS = Text("Задачі", _J6.format(state="S5, 3a"))
DOCUMENTS = Text("Документи", _J6.format(state="S5, 3a"))
NOTHING_DONE = Text("Добре, нічого не роблю.", _J6.format(state="S7, 3d, AC-11"))

# Сторінки входу (E-03, J-4; «Все так» [власник, 2026-11-19])
_J4 = "essence E-03; J-4 {step}, «Все так» [власник, 2026-11-19]; " + _TY
_AGAIN = "Увійти ще раз"
PAGE_SCOPES = Page(
    Text(
        "Без обох галочок я не бачу твого календаря й задач. Натисни «Увійти ще раз» і постав обидві галочки.",
        _J4.format(step="S3"),
    ),
    Text(_AGAIN, _J4.format(step="S3")),
)
PAGE_CANCELLED = Page(
    Text(
        "Вхід скасовано. Натисни «Увійти»; на попередженні Google — маленьке «Advanced», як в інструкції.",
        _J4.format(step="S4"),
    ),
    Text("Увійти", _J4.format(step="S4")),
)
PAGE_SLOW = Page(
    Text("Вхід тривав задовго. Натисни «Увійти ще раз».", _J4.format(step="S7")),
    Text(_AGAIN, _J4.format(step="S7")),
)
PAGE_FAILED = Page(
    Text("Вхід не вдався. Натисни «Увійти ще раз».", _J4.format(step="S8")),
    Text(_AGAIN, _J4.format(step="S8")),
)
PAGE_SIGNED_OUT = Page(
    Text("Ти вийшла.", "essence E-05; J-4 S6 («Ви вийшли.» на «ти»), «Все так» [власник, 2026-11-19]; " + _TY),
    Text("Увійти", "essence E-05; J-4 S6, «Все так» [власник, 2026-11-19]"),
)

# Списки слів — у нижньому регістрі, без розділових знаків
CONSENT_WORDS = Words(("так", "да", "записуй", "запиши"), "essence E-17 (розбіжність 1: що приймає викладений код)")
REFUSAL_WORDS = Words(("ні", "стоп", "не треба", "скасуй", "відміни"), "essence E-18; architecture 4.8 п. 1")
REPEAT_WORDS = Words(("повтори", "що", "яку саме", "зачекай"), "essence E-18; architecture 4.8 п. 2")

BANNED = Words(
    (
        "справа",
        "справи",
        "справу",
        "Без справи",
        "Натисніть",
        "Скажіть",
        "Спробуйте",
        "Попросіть",
        "увійдіть",
        "поставте",
        "вашого",
        "Ви вийшли",
        "Не почула",
        "Поклала",
        "Записала",
        "Видалила",
    ),
    "architecture «Спільні домовленості» (перевірки, «Хто що каже мамі»); essence E-22; старі тексти E-03, E-06, "
    f"E-21 і J-4; {_TY}",
)
"""Точний список заборонених старих рядків; `mm words` шукає їх у кожному тексті без різниці регістру."""


def all_texts() -> dict[str, Text]:
    """Кожен сталий текст за назвою; сторінка входу дає два: `НАЗВА.text` і `НАЗВА.button`, таблиця текстів —
    `НАЗВА.ключ`."""
    found: dict[str, Text] = {}
    for name, value in globals().items():
        if name.startswith("_"):
            continue
        if isinstance(value, Text):
            found[name] = value
        elif isinstance(value, Page):
            found[f"{name}.text"] = value.text
            found[f"{name}.button"] = value.button
        elif isinstance(value, dict):
            found.update({f"{name}.{key}": text for key, text in value.items() if isinstance(text, Text)})
    return found


def word_lists() -> dict[str, Words]:
    """Три списки слів і список заборонених за назвою."""
    return {name: value for name, value in globals().items() if isinstance(value, Words)}


def banned_in(text: str) -> list[str]:
    """Які рядки зі списку `BANNED` є в тексті, без різниці регістру."""
    lowered = text.casefold()
    return [line for line in BANNED.words if line.casefold() in lowered]
