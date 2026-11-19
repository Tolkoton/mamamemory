# Slice google-writes — F6 S2, driven by /feature-architect f6-tools — planning artifact

## Goal
Методи `GoogleWork`, на яких S3 (confirm-actions) виконує зміни й видалення після «так» мами: знайти задачі й події за
назвою, видалити задачу, змінити назву чи дату задачі, позначити виконаною (є), перенести подію, видалити подію. Без
інструментів і без питань — лише REST Google (f6-tools S2). Вимірний сигнал: тести на підставному транспорті; S3 —
smoke на справжньому акаунті.

## Premise verified
- Google Tasks API v1: `tasks.delete` (`DELETE …/tasks/{id}`, 204), `tasks.patch` (`title`, `due` — RFC 3339, значуща
  лише дата); Calendar API v3: `events.patch` (`start`/`end` `dateTime`, `sendUpdates=none`), `events.delete`
  (`sendUpdates=none`; 410 — уже видалено), `events.list` з `q` (текстовий пошук) — документація
  (`docs/tools-research.md` §3); дозволи `tasks`, `calendar.events` уже є (P-SCOPES, verified).
- `GoogleWork._call` (таймаут, дедлайн, `allow`), `list_agenda`, `list_open_tasks` — код F1–F2, tasks-list.

## Out of scope (deliberately)
- інструменти й питання підтвердження (S3); показ (S4);
- повтори викликів понад наявне; зміна опису чи місця події; повторювані події як серія (лише окремий примірник —
  `singleEvents=true`).

## Seam (contract)
- `AgendaItem` дістає поля `id: str = ""` і `end: datetime | None = None` (кінець у UTC; на весь день — `None`);
  `list_agenda` їх заповнює. Решта полів і порядок — як було. Запечатані тести, що порівнюють `AgendaItem` цілком,
  `tests/test_show_schedule_agenda.py::test_list_agenda_timed_event_starts_in_utc_on_its_day_in_calendar_zone` і
  `…::test_seam2_list_agenda_all_day_event_has_no_start_and_its_date` — supersede tester (очікування дістають `id` /
  `end`).
- `find_tasks(text: str) -> list[TaskItem]` — відкриті задачі (`list_open_tasks`), назва яких містить `text` без
  урахування регістру й пробілів по краях; порожній `text` — `[]`; порядок — як у списку.
- `find_events(text: str, time_min: datetime, time_max: datetime) -> list[AgendaItem]` — `events.list` з `q=text`,
  `singleEvents=true`, `orderBy=startTime`, без скасованих, усі сторінки, і далі лише ті, чия назва містить `text` без
  урахування регістру (`q` шукає й в описі, місці, учасниках); порожній чи пробільний `text` — `[]` без виклику.
- `delete_task(task_id: str) -> bool` — `DELETE`; 204 → `True`; 404 → `False` (уже немає).
- `patch_task(task_id: str, *, title: str | None = None, due: date | None = None) -> bool` — `PATCH` лише названих
  полів (`due` — `YYYY-MM-DDT00:00:00.000Z`); жодного поля — `ValueError`; 404 → `False`; інакше `True`.
- `move_event(event_id: str, start: datetime, end: datetime) -> bool` — `PATCH` `start`/`end` `dateTime` (RFC 3339 UTC),
  `sendUpdates=none`; 404 / 410 → `False`; інакше `True`.
- `delete_event(event_id: str) -> bool` — `DELETE`, `sendUpdates=none`; 404 / 410 → `False`; інакше `True`.
- Інші помилки HTTP — виняток (`raise_for_status`), дедлайн — `DeadlinePassed`, як у наявних методах.
- Does NOT do: питань, підтверджень, інструментів, повторів; зміни назви події (S3, якщо знадобиться); переносу
  події на весь день (`move_event` лише з часом).

## Decisions (with WHY)
- Q1: Пошук задач — на нашому боці (`list_open_tasks` + підрядок), подій — `q` Calendar. Чому: Tasks API пошуку не має;
  Calendar має `q`. Rejected: модель обирає з повного списку — найсильніше за: гнучкість; але це S3, не REST-шар.
- Q2: «Уже немає» (404 / 410) — `False`, не виняток. Чому: S3 скаже мамі «вже немає», а не «не вдалося»; як
  `complete_task` і `get_event`. Rejected: окремий виняток `Gone` — найсильніше за: його не можна проігнорувати; але
  інший стиль, ніж у сусідніх методах.

## Hardest seams (test-confidence points — distinct from the contract Seam above)
- **Seam 1: запити** — підставний транспорт записує метод, URL, параметри, тіло: `delete_task` — `DELETE …/tasks/{id}`;
  `patch_task(due=…)` — тіло лише `{"due": "2026-11-20T00:00:00.000Z"}`; `move_event` — тіло `start`/`end` у UTC,
  `sendUpdates=none`; `delete_event` — `sendUpdates=none`; `find_events` — `q`, `singleEvents`, `orderBy`, друга сторінка.
- **Seam 2: «уже немає»** — 404 і 410 → `False`; 500 → виняток; дедлайн минув → `DeadlinePassed` без запиту.
- **Seam 3: `AgendaItem`** — подія з часом: `id`, `start`, `end` у UTC; на весь день — `end` `None`; старі виклики без
  `id`/`end` працюють.

## Invariants (rules that hold for every input in the stated domain)
- **I1** — `find_tasks(text)` для `text` з хоч одним непробільним символом повертає рівно ті відкриті задачі, назва
  яких містить `text.strip()` без урахування регістру, у порядку списку; для порожнього чи пробільного — `[]`;
  ніколи не пише.
  - Domain: будь-який `text` (порожній, лише пробіли, частина слова, інший регістр, кирилиця й латиниця), будь-який
    список задач (порожній, однакові назви).
  - Source: Seam (`find_tasks`).
  - Broken by: «aSXSA» не знаходиться за «asxsa»; запис у Tasks під час пошуку.

## Exit criterion
- `pytest` зелений: Seam 1–3, `test_I1_…`; запечатані — зелені, крім двох названих у Seam, що їх переписує supersede.
- Smoke: справжні виклики — у smoke S3 (потрібен вхід власника); тут — без викладки (код без виклику з застосунку).

## Deferred to later slices
- Справжні виклики Google на акаунті власника — S3 (trigger: smoke S3).

## Open items requiring human decision (if any)
- (немає)

## Critic notes (non-blocking)
- (порожньо)
