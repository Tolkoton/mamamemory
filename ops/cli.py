"""Пульт: команда `mm` — читає профіль (файл зі змінної `MM_PROFILE`, без неї `deploy/dev.toml`), ставить його
`[env]` і секрети `[secrets]` у змінні середовища й кличе продукт.

Джерело: docs/architecture.md — 2.13 «Пульт» (зокрема «Продукція»), 2.1 «Основа» («Справжній запуск»),
«Спільні домовленості» («Налаштування», «Вивід `mm`»), 3.5, 6.2, 9.2 П2 і П11, розділ 8, картки 01–08
(`mm call --signed` — абзаци 2.13 «Від чийого імені» і «Чому це не гачок для перевірки»; `mm signin probe` і
`mm whoami` — 2.3 «Справжній запуск», 2.13 «Доступ власника»; `mm model ask` і `mm model read` — 2.4
«Справжній запуск», картка 12; `mm open` і `--talk`, `--turn` у `mm call` — 2.7, 2.11 «Справжній запуск»,
картка 09; `mm say` — 2.7 «Справжній запуск», картка 13; `mm press` — 2.6 «Справжній запуск», 2.13 «Запобіжник
міток», картка 16; `no`, слово згоди в `mm say`, примітки моделі й хвилини від показу — картка 17; `mm file` — 2.8
«Справжній запуск», 9.2 П3 і П17, картка 19; рядки `d:…` у `mm say`, `mm press`, `mm call` — описи лише довжиною,
двійкове тіло `mm call` — тип і байти, `d:… show` у `mm press`, бакет у `mm store probe --clean` — картка 20;
`mm plans list` — 2.5 «Справжній запуск», 2.13 «Запобіжник міток», картка 23; `mm plans probe` — 2.5, 2.13,
«Межа запуску», 9.2 П6, П7, П8, картка 24; рядки карток планів у `mm say` і `mm call` — запис без мітки лише видом
і часом, текст моделі після інструментів планів — лише довжиною, «Вивід `mm`», картка 25).
`mm turns export` — 3.2 («Зміст ходів — особисті дані»), 6.5, 9.1 ризик 15, картка 35а. `--then` у `mm call` (другий
запит з тією самою cookie) і адреса власника в тілі як «АДРЕСА» — 2.12, «Вивід `mm`», картка 10. `--file` у `mm call`
(тіло — файл, як шле екран; вивід без змісту, як `mm file`) — 2.11, 4.5 крок 2, «Вивід `mm`», картка 22.
`mm speak` (голоси `uk-UA`, справжні OGG-частини й секунди) і заголовок `X-Parts` у виводі `mm call` — 2.10
«Справжній запуск», 9.2 П4, картка 29. `mm hear` (справжнє розпізнавання запису, текст і секунди), типи `.ogg`
і `.webm` у `mm call --file` і відповідь `POST /api/hear` як є — 2.10 «Справжній запуск», 9.2 П4, картка 30.
Значень секретів `mm` не друкує ніде; `mm about` без `--ready`, `mm inspect` і `mm turns export` секретів не читають.
Прапорця «на продукцію» немає: з профілем, що називає продукційну базу чи бакет, виконуються лише `mm inspect`
(лише читання форм) і `mm turns export` (лише читання однієї розмови), інша команда — відмова з кодом 1. Це
запобіжник від помилки, а не межа прав.
"""

import argparse
import base64
import contextlib
import functools
import hashlib
import html
import io
import json
import mimetypes
import os
import re
import secrets
import sys
import time
import tomllib
import urllib.parse
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import google.auth
from google.api_core import exceptions as api_exceptions
from google.auth import exceptions as auth_exceptions
from google.cloud import firestore_admin_v1, secretmanager

from mamamemory.api import app
from mamamemory.base import clock, config, errors, texts
from mamamemory.folders import listing
from mamamemory.gate import consent, questions
from mamamemory.plans import cards as plans_cards
from mamamemory.plans import read as plans_read
from mamamemory.signin import oauth, session
from mamamemory.store import files
from mamamemory.store.account import Account, account_ids, firestore_client
from mamamemory.talk import loop, turn
from mamamemory.voice import hear, speak
from ops import phrases, probes, smoke
from ops.inspect import NO_TALK, NOT_IN_GIT, export_target, export_turns, inspect, turns

PROFILE = Path(__file__).resolve().parent.parent / "deploy" / "dev.toml"
"""Профіль за замовчуванням; інший називає змінна `MM_PROFILE` (2.13 «Продукція»)."""
PROD_BUCKET = "pocket-lawyer-431614-mamamemory-files"
DATABASE_LOCATION = "europe-west3"
"""Де має бути база: «Firestore (названа база, Native, `europe-west3`)» (2.2)."""
GOOGLE_PATH = oauth.GOOGLE_PATH
"""Токени Google людини (3.1)."""

_SERVICE_ERRORS = (api_exceptions.GoogleAPICallError, auth_exceptions.GoogleAuthError)


def _profile() -> dict[str, Any]:
    path = Path(os.environ["MM_PROFILE"]) if os.environ.get("MM_PROFILE") else PROFILE
    with path.open("rb") as file:
        return tomllib.load(file)


def _is_production(profile: Mapping[str, Any]) -> bool:
    """Чи називає профіль продукційну базу чи бакет; без `FILES_BUCKET` бакет — продукційний (як у `config.load`)."""
    env = profile.get("env", {})
    project = str(env.get("GCP_PROJECT", ""))
    bucket = str(env.get("FILES_BUCKET") or config.prod_bucket(project))
    database = str(env.get("FIRESTORE_DATABASE", ""))
    return database == config.PROD_DATABASE or bucket in (PROD_BUCKET, config.prod_bucket(project))


def _apply_env(profile: Mapping[str, Any]) -> None:
    for name, value in profile.get("env", {}).items():
        os.environ[name] = str(value)


def _reason(error: Exception) -> str:
    if isinstance(error, api_exceptions.GoogleAPICallError):
        return f"{type(error).__name__} ({error.code}): {error.message}"
    return f"{type(error).__name__}: {error}"


@functools.cache
def _secret_client() -> secretmanager.SecretManagerServiceClient:
    credentials, _ = google.auth.default()
    return secretmanager.SecretManagerServiceClient(credentials=credentials)


def _read_secret(name: str) -> tuple[bytes | None, str | None]:
    """(значення, None) або (None, причина з відповіді Secret Manager)."""
    path = f"projects/{os.environ['GCP_PROJECT']}/secrets/{name}/versions/latest"
    try:
        response = _secret_client().access_secret_version(name=path)
    except _SERVICE_ERRORS as error:
        return None, _reason(error)
    return response.payload.data, None


def _apply_secrets(profile: Mapping[str, Any]) -> dict[str, str | None]:
    """Ставить секрети `[secrets]` у змінні середовища байт у байт, без `strip`; повертає назва секрету → причина
    (None — прочитано). Не прочитано — змінної немає, і `config.secret()` відмовить сам."""
    reasons: dict[str, str | None] = {}
    for variable, name in profile.get("secrets", {}).items():
        value, reason = _read_secret(name)
        if value is not None:
            try:
                os.environ[variable] = os.fsdecode(value)
            except ValueError:
                reason = "значення не ставиться у змінну середовища"
        if reason is not None:
            os.environ.pop(variable, None)
            print(f"секрет {variable} ({name}) не прочитано: {reason}", file=sys.stderr)
        reasons[name] = reason
    return reasons


def _about(args: argparse.Namespace) -> int:
    try:
        settings = config.load()
    except config.ConfigRefused as refused:
        print(f"налаштування не прийнято: {refused}")
        return 1
    print(f"база: {settings.firestore_database}")
    print(f"бакет: {settings.files_bucket}")
    print(f"регіон: {settings.region}")
    print(f"VERTEX_LOCATION: {settings.vertex_location}")
    print(f"TTS_ENDPOINT: {settings.tts_endpoint}")
    print(f"модель розмови: {settings.model_talk}")
    print(f"модель слуху: {settings.model_hear}")
    print(f"модель читання: {settings.model_read}")
    print(f"голос: {settings.voice}")

    variants = (
        ("продукційна база", {"FIRESTORE_DATABASE": "mamamemory"}),
        ("продукційний бакет", {"FILES_BUCKET": "pocket-lawyer-431614-mamamemory-files"}),
        ("неєвропейський регіон", {"REGION": "us-central1"}),
        ("порожня назва бази", {"FIRESTORE_DATABASE": ""}),
    )
    code = 0
    for label, change in variants:
        environ = {**os.environ, **change}
        try:
            config.load(environ)
        except config.ConfigRefused as refused:
            print(f"відмова: {label} — {refused}")
        else:
            print(f"НЕ відмовила: {label}")
            code = 1
    if args.ready and not _ready(settings, args.secrets, args.profile):
        code = 1
    return code


def _ready(settings: config.Settings, secrets: Mapping[str, str | None], profile: Mapping[str, Any]) -> bool:
    """Чи справжні dev-ресурси відповідають: база (назва й `locationId` із самого Firestore), бакет, секрети."""
    database_ok = _database_ready(settings)
    bucket_ok = _bucket_ready(settings)
    reasons = dict(secrets)
    account_secret = profile.get("ops", {}).get("account_secret")
    if account_secret:
        _, reasons[account_secret] = _read_secret(account_secret)
    else:
        print("секрет акаунта: у профілі немає [ops] account_secret")
    for name, reason in reasons.items():
        print(f"секрет {name}: {'читається' if reason is None else 'не читається — ' + reason}")
    secrets_ok = bool(account_secret) and all(reason is None for reason in reasons.values())
    return database_ok and bucket_ok and secrets_ok


def _database_ready(settings: config.Settings) -> bool:
    name = f"projects/{settings.gcp_project}/databases/{settings.firestore_database}"
    try:
        credentials, _ = google.auth.default()
        database = firestore_admin_v1.FirestoreAdminClient(credentials=credentials).get_database(name=name)
    except api_exceptions.NotFound:
        print(f"Firestore: бази {settings.firestore_database} немає")
        return False
    except _SERVICE_ERRORS as error:
        print(f"Firestore: базу не прочитано — {_reason(error)}")
        return False
    short = database.name.rsplit("/", 1)[-1]
    print(f"Firestore: база {short}, locationId {database.location_id}, тип {database.type_.name}")
    if short != settings.firestore_database or database.location_id != DATABASE_LOCATION:
        print(f"Firestore: база не та або не в {DATABASE_LOCATION}")
        return False
    return True


def _bucket_ready(settings: config.Settings) -> bool:
    try:
        location = files.bucket_location()
    except _SERVICE_ERRORS as error:
        print(f"Cloud Storage: бакет {settings.files_bucket} не прочитано — {_reason(error)}")
        return False
    if location is None:
        print(f"Cloud Storage: бакета {settings.files_bucket} немає")
        return False
    print(f"Cloud Storage: бакет {settings.files_bucket}, location {location}")
    return True


def _store_probe(args: argparse.Namespace) -> int:
    if args.file is not None:
        return probes.file_probe(args.file, args.keep)
    return probes.store_probe_clean() if args.clean else probes.store_probe()


def _model_ask(args: argparse.Namespace) -> int:
    try:
        return probes.model_ask(" ".join(args.phrase))
    except (config.ConfigRefused, errors.ModelFailed) as error:
        print(f"відмова: {type(error).__name__}: {error}")
        return 1


def _model_read(args: argparse.Namespace) -> int:
    try:
        return probes.model_read(args.file)
    except (config.ConfigRefused, errors.ModelFailed) as error:
        print(f"відмова: {type(error).__name__}: {error}")
        return 1
    except (OSError, *_SERVICE_ERRORS) as error:
        # повідомлення сервісу може нести зміст запиту — лише вид
        print(f"відмова: {type(error).__name__}")
        return 1


def _database(args: argparse.Namespace) -> tuple[str, str] | None:
    """(проєкт, база). З продукційним профілем — без `config.load()` (він відмовив би): з профілю; з dev-профілем —
    через `config.load()` з усіма його відмовами (None — не прийнято, причина надрукована)."""
    if args.production:
        env = args.profile.get("env", {})
        return str(env.get("GCP_PROJECT", "")), str(env.get("FIRESTORE_DATABASE", ""))
    try:
        settings = config.load()
    except config.ConfigRefused as refused:
        print(f"налаштування не прийнято: {refused}")
        return None
    return settings.gcp_project, settings.firestore_database


def _inspect(args: argparse.Namespace) -> int:
    """Форми даних без змісту; база — `_database`."""
    named = _database(args)
    if named is None:
        return 1
    project, database = named
    print(f"база: {database}")
    try:
        client = firestore_client(project, database)
        return turns(client) if args.turns else inspect(client)
    except config.ConfigRefused as refused:
        print(f"відмова: {refused}")
        return 1
    except _SERVICE_ERRORS as error:
        print(f"Firestore: не прочитано — {_reason(error)}")
        return 1


TURNS_EXPORT_HELP = (
    "зміст ходів однієї розмови у файл JSON для розбору скарги; на екран — лише «ходів: N» і шлях; лише читає. "
    "Власник: «Траси можеш читати. …» (2026-11-20); «Почитай трасу, встанови, чому так глючить, і давай подумаємо, "
    "що ми будемо зробити.» (2026-11-27). На продукції запускає Сонько за окремим запитом на конкретну скаргу "
    "(власника чи мами або збій у числах); файл — поза текою проєкту з правами 700; відповідь — лише «ходів: N» і "
    "шлях; файл читає головна сесія, якій власник приніс скаргу; зміст — ніколи в git, Trello, --note. У теці "
    "проєкту файл пишеться лише в .cache/"
)


def _turns_export(args: argparse.Namespace) -> int:
    """Вивантаження ходів розмови `--talk` у `--out` (`ops/inspect.py`, `export_turns`); база — `_database`.
    Ні змісту, ні id акаунта, ні повідомлень помилок не друкує: лише вид і код."""
    if export_target(args.out) is None:
        print(f"відмова: {NOT_IN_GIT}")
        return 1
    if not turn.ID.fullmatch(args.talk):
        print(NO_TALK)
        return 1
    named = _database(args)
    if named is None:
        return 1
    try:
        return export_turns(firestore_client(*named), args.talk, args.out)
    except config.ConfigRefused as refused:
        print(f"відмова: {refused}")
        return 1
    except api_exceptions.GoogleAPICallError as error:
        print(f"Firestore: {type(error).__name__} ({error.code})")
        return 1
    except auth_exceptions.GoogleAuthError as error:
        print(f"облікові дані: {type(error).__name__}")
        return 1
    except OSError as error:
        print(f"файл не записано: {type(error).__name__}")
        return 1


def _one_line(text: str) -> str:
    """Текст в один рядок: перенос — `\\n`."""
    return text.replace("\n", "\\n")


def _words(args: argparse.Namespace) -> int:
    """Тексти для мами проти списку заборонених; з `--list` — ще й усі тексти й списки слів з джерелами, з `--out` —
    той самий перелік у файл (картка 34)."""
    all_texts = texts.all_texts()
    if args.out is not None and not args.list:
        print("--out лише разом з --list")
        return 1
    if args.list:
        # перенос рядка в тексті — `\n`, щоб кожен рядок переліку мав своє джерело
        lines = [f"{name}: «{_one_line(text.text)}» — {text.source}" for name, text in all_texts.items()]
        lines += [
            f"{name}: {', '.join('«' + word + '»' for word in words.words)} — {words.source}"
            for name, words in texts.word_lists().items()
        ]
        if args.out is None:
            for line in lines:
                print(line)
        else:
            try:
                args.out.parent.mkdir(parents=True, exist_ok=True)
                args.out.write_text("\n".join(lines) + "\n", encoding="utf-8")
            except OSError as error:
                print(f"файл не записано: {type(error).__name__}")
                return 1
            print(f"записано {args.out}: {len(all_texts)} текстів, {len(texts.word_lists())} списків слів")
    found = [(name, line) for name, text in all_texts.items() for line in texts.banned_in(text.text)]
    for name, line in found:
        print(f"заборонений рядок «{line}» у {name}")
    if found:
        return 1
    print(f"заборонених рядків немає: {len(all_texts)} текстів")
    return 0


def _clock(args: argparse.Namespace) -> int:
    """«Зараз» і таблиця днів у поясі `clock.DEFAULT_ZONE` — тому самому, що бере розмова без `talks/{talk}.zone`
    (картка 13); `[ops] zone` профілю — лише примітка."""
    zone = clock.DEFAULT_ZONE
    print(f"пояс: {zone}")
    print(f"зараз: {clock.now(zone).isoformat(timespec='seconds')}")
    utc = clock.utc_now()
    local = clock.to_local(utc, zone)
    print(f"зараз UTC: {utc} → місцевий {local} → назад у UTC {clock.to_utc(local, zone)}")
    for name, day in clock.days(zone):
        print(f"{name} — {day.isoformat()}")
    return 0


SIGNIN_REFUSALS = {session.SIGNATURE: "підпис", session.AGE: "вік", session.SIGNED_OUT: "вихід"}


def _signin_accepts(args: argparse.Namespace) -> int:
    """Чи прийняв би вхід cookie сесії на dev-ключі й dev-базі; ні cookie, ні адреси, ні id акаунта не друкує.
    Код 0 — команда відповіла (і «приймаю», і «відмова»); 1 — перевірити не вдалося (ключ, налаштування чи база)."""
    try:
        result = session.check_session(args.cookie, datetime.now(UTC))
    except config.ConfigRefused as refused:
        print(f"не перевірено: {refused}")
        return 1
    except api_exceptions.GoogleAPICallError as error:
        # повідомлення Firestore може містити шлях документа з id акаунта — лише вид і код
        print(f"не перевірено: Firestore — {type(error).__name__} ({error.code})")
        return 1
    except auth_exceptions.GoogleAuthError as error:
        print(f"не перевірено: облікові дані — {type(error).__name__}")
        return 1
    if isinstance(result, session.SessionClaims):
        print("приймаю")
    else:
        print(f"відмова: {SIGNIN_REFUSALS[result]}")
    return 0


def _signin_probe(args: argparse.Namespace) -> int:
    """Справжній сервер у цьому процесі: `/auth/login`, тоді `/auth/callback` з кодом, якого Google не видавав
    (справжній `oauth2.googleapis.com/token` відповідає), і з чужим `state` (до Google не йде). Друкує коди,
    тексти сторінок і що відповів Google — з рядка `error` сервера; cookie, `state` і коду не друкує."""
    try:
        with smoke.local_server() as base_url:
            return _probe_login(base_url)
    except config.ConfigRefused as refused:
        print(f"відмова: {refused}")
        return 1
    except smoke.NoAnswer as error:
        print(f"сервер не відповів: {error}")
        return 1


def _probe_login(base_url: str) -> int:
    started = smoke.fetch(base_url, "GET", "/auth/login")
    location = urllib.parse.urlsplit(started.header("Location"))
    query = urllib.parse.parse_qs(location.query)
    state = query.get("state", [""])[0]
    login_cookie = _set_cookie_value(started, session.LOGIN_COOKIE)
    print(
        f"GET /auth/login: {started.status}; Location: {location.scheme}://{location.netloc}{location.path}; "
        f"prompt {query.get('prompt', ['—'])[0]!r}; state {'є' if state else 'немає'}; "
        f"mm_login {'є' if login_cookie else 'немає'}"
    )
    if started.status != 302 or not state or not login_cookie:
        print("вхід не почався")
        return 1
    unissued = {"code": "probe-" + secrets.token_urlsafe(24), "state": state}
    foreign = {"code": "probe-" + secrets.token_urlsafe(24), "state": secrets.token_urlsafe(32)}
    code = 0
    for label, params, kind, expected_google in (
        ("невиданий код, свій state", unissued, "GoogleRefused", oauth.INVALID_GRANT),
        ("чужий state", foreign, "OAuthStateMismatch", None),
    ):
        path = "/auth/callback?" + urllib.parse.urlencode(params)
        request = functools.partial(smoke.fetch, base_url, "GET", path, login_cookie=login_cookie)
        answer, logged = _with_server_log(request)
        text, button, href = _page_parts(answer.body)
        kept = "знято" if _set_cookie_value(answer, session.LOGIN_COOKIE) == "" else "не знято"
        print(f"GET /auth/callback ({label}): {answer.status}; сторінка «{text}»; кнопка «{button}» → {href}")
        print(f"  mm_login: {kept}; Cache-Control: {answer.header('Cache-Control')}")
        errors_logged = [line for line in logged if line.get("event") == "error"]
        for line in errors_logged:
            answered = line.get("google")
            print(f"  рядок error сервера: kind {line.get('kind')}; Google відповів: {answered or '—'}")
        if not errors_logged:
            print("  рядка error сервер не написав")
        if kind == "OAuthStateMismatch" and all("google" not in line for line in errors_logged):
            print("  запиту до Google не було")
        ok = (
            answer.status == 200
            and text == texts.PAGE_FAILED.text.text
            and len(errors_logged) == 1
            and errors_logged[0].get("kind") == kind
            and errors_logged[0].get("google") == expected_google
        )
        print(
            f"  {'так' if ok else 'НЕ ТАК'}: чекали «{texts.PAGE_FAILED.text.text}», kind {kind}, "
            f"Google {expected_google or '—'}"
        )
        if not ok:
            code = 1
    return code


def _with_server_log(call: Callable[[], smoke.Answer]) -> tuple[smoke.Answer, list[dict[str, Any]]]:
    """Виконує запит, перехоплюючи рядки журналу сервера (він пише в stdout цього ж процесу)."""
    captured = io.StringIO()
    with contextlib.redirect_stdout(captured):
        answer = call()
    return answer, _parse_log(captured.getvalue())


def _parse_log(text: str) -> list[dict[str, Any]]:
    """Рядки журналу (JSON-об'єкти) з перехопленого stdout."""
    lines: list[dict[str, Any]] = []
    for raw in text.splitlines():
        try:
            record = json.loads(raw)
        except ValueError:
            continue
        if isinstance(record, dict):
            lines.append(record)
    return lines


def _set_cookie_value(answer: smoke.Answer, name: str) -> str | None:
    """Значення cookie з `Set-Cookie` відповіді; знято (`Max-Age=0`) — порожній рядок; немає — None."""
    for line in answer.headers.get_all("Set-Cookie") or []:
        found, _, rest = line.partition("=")
        if found.strip() == name:
            value, *attributes = rest.split(";")
            if any(attribute.strip().lower() == "max-age=0" for attribute in attributes):
                return ""
            return value.strip().strip('"')
    return None


def _page_parts(body: bytes) -> tuple[str, str, str]:
    """(текст, напис кнопки, куди вона веде) сторінки входу."""
    page = body.decode("utf-8", errors="replace")
    text = re.search(r"<p>(.*?)</p>", page, re.DOTALL)
    link = re.search(r'<a href="([^"]*)">(.*?)</a>', page, re.DOTALL)
    return (
        html.unescape(text.group(1)) if text else "—",
        html.unescape(link.group(2)) if link else "—",
        html.unescape(link.group(1)) if link else "—",
    )


def _whoami(args: argparse.Namespace) -> int:
    """Акаунт власника в dev-базі і справжнє оновлення його доступу Google; без адрес, id і токенів."""
    try:
        found = dev_account(args.profile)
        if isinstance(found, str):
            print(f"відмова: {found}")
            return 1
        oauth.google_session(Account(found[0]))
    except errors.SignInAgain:
        print("доступ у dev згас")
        return 1
    except errors.GoogleFailed as failed:
        print(f"Google не оновив доступ: {failed}")
        return 1
    except config.ConfigRefused as refused:
        print(f"відмова: {refused}")
        return 1
    except api_exceptions.GoogleAPICallError as error:
        # повідомлення Firestore може містити шлях документа з id акаунта — лише вид і код
        print(f"Firestore: {type(error).__name__} ({error.code})")
        return 1
    except auth_exceptions.GoogleAuthError as error:
        print(f"облікові дані: {type(error).__name__}")
        return 1
    print("діє за акаунт власника")
    return 0


def _smoke(args: argparse.Namespace) -> int:
    """Відповіді без входу: `--local` — свій сервер у цьому процесі; `--at dev` — `BASE_URL` профілю; `--at` шле
    токен ідентичності облікових даних сервера (audience — `BASE_URL`), токена не друкує."""
    if args.at is None:
        try:
            with smoke.local_server() as base_url:
                print("сервер: локальний, у цьому процесі")
                return smoke.smoke(base_url)
        except (config.ConfigRefused, smoke.NoAnswer) as error:
            print(f"сервер не піднявся: {error}")
            return 1
    audience = str(args.profile.get("env", {}).get("BASE_URL", ""))
    base_url = audience if args.at == "dev" else args.at
    if not audience:
        print("у профілі немає BASE_URL")
        return 1
    print(f"сервер: {'dev' if args.at == 'dev' else 'названа адреса'}")
    try:
        bearer = smoke.identity_token(audience)
    except smoke.NoAnswer as error:
        print(error)
        return 1
    print("токен ідентичності: є (audience — BASE_URL профілю)")
    return smoke.smoke(base_url, bearer=bearer)


NO_OWNER = "немає акаунта власника в dev-базі"
SOMEONE_ELSE = "токени Google має ще хтось"


def dev_account(profile: Mapping[str, Any]) -> tuple[str, str] | str:
    """Акаунт власника, скопійований Соньком з живої бази в dev-базу 2026-12-19: (id, адреса з його `id_token`) або
    причина відмови. Рівно один акаунт dev-бази має `private/google`, і id його документа дорівнює значенню секрету
    `[ops] account_secret`. Ні id, ні адреси не друкує; акаунтів не створює."""
    secret_name = profile.get("ops", {}).get("account_secret")
    if not secret_name:
        return "у профілі немає [ops] account_secret"
    value, reason = _read_secret(secret_name)
    if value is None:
        return f"секрет акаунта не прочитано: {reason}"
    owner = value.decode("utf-8", errors="replace").strip()
    settings = config.load()
    client = firestore_client(settings.gcp_project, settings.firestore_database)
    with_google = [sub for sub in account_ids(client) if Account(sub).get(GOOGLE_PATH) is not None]
    if owner not in with_google:
        return NO_OWNER
    if len(with_google) != 1:
        return SOMEONE_ELSE
    email = _email(Account(owner).get(GOOGLE_PATH) or {})
    if email is None:
        return "у токені входу власника немає адреси"
    return owner, email


def _email(google: Mapping[str, Any]) -> str | None:
    """Адреса з `id_token`, розібраного без перевірки підпису (його вже перевірив вхід, коли клав токен)."""
    token = google.get("id_token")
    if not isinstance(token, str) or token.count(".") != 2:
        return None
    middle = token.split(".")[1]
    try:
        claims = json.loads(base64.urlsafe_b64decode(middle + "=" * (-len(middle) % 4)))
    except ValueError:
        return None
    email = claims.get("email") if isinstance(claims, dict) else None
    return email if isinstance(email, str) and email else None


def _new_id(prefix: str) -> str:
    """Новий випадковий id розмови чи ходу (`[A-Za-z0-9_-]{1,64}`)."""
    return f"{prefix}-{secrets.token_urlsafe(12)}"


def _print_log(lines: list[dict[str, Any]]) -> None:
    """Рядки журналу сервера без id акаунта (2.13 «Вивід `mm`»)."""
    for line in lines:
        shown = {key: ("…" if key == "account" else value) for key, value in line.items()}
        print("журнал: " + json.dumps(shown, ensure_ascii=False, default=str))


def _open(args: argparse.Namespace) -> int:
    """Хід `open` нової розмови для акаунта власника в dev-базі — та сама функція, що в `GET /api/open`; друкує
    вид, стан і перший рядок кожного елемента, `live`, секунди й рядок журналу `turn` (без id акаунта)."""
    talk, turn_id = _new_id("open"), _new_id("open")
    try:
        found = dev_account(args.profile)
        if isinstance(found, str):
            print(f"відмова: {found}")
            return 1
        account = Account(found[0])
        started = datetime.now(UTC)
        captured = io.StringIO()
        try:
            with contextlib.redirect_stdout(captured):
                answer = turn.open_talk(account, talk, turn_id)
        finally:
            seconds = (datetime.now(UTC) - started).total_seconds()
            logged = _parse_log(captured.getvalue())
    except turn.Busy:
        print("ще записую (busy)")
        return 1
    except config.ConfigRefused as refused:
        print(f"відмова: {refused}")
        return 1
    except api_exceptions.GoogleAPICallError as error:
        # повідомлення Firestore може містити шлях документа з id акаунта — лише вид і код
        print(f"Firestore: {type(error).__name__} ({error.code})")
        return 1
    except auth_exceptions.GoogleAuthError as error:
        print(f"облікові дані: {type(error).__name__}")
        return 1
    print(f"розмова: {talk}; хід: {turn_id}")
    items = answer.get("items") or []
    for item in items:
        lines = str(item.get("text", "")).split("\n")
        item_id = str(item.get("id") or "")
        if item_id.startswith(questions.MATERIAL):
            # питання про папку для внесеного: назву папки друкує лише з міткою запуску (2.13 «Вивід `mm`»)
            labeled = _unlabeled_material(account, item_id.removeprefix(questions.MATERIAL)) is None
            shown = (
                " / ".join(lines)
                if labeled
                else f"(папка без мітки запуску; {len(lines[0])} знаків) / " + (" / ".join(lines[1:]))
            )
            actions = ", ".join(str(action.get("label")) for action in item.get("actions") or []) or "—"
            print(f"елемент: id {item_id}; kind {item.get('kind')}; state {item.get('state')}; дії {actions}")
            print(f"  текст: {shown}")
            continue
        print(f"елемент: kind {item.get('kind')}; state {item.get('state')}; перший рядок «{lines[0]}»")
    if not items:
        print("елементів немає: порожня розмова")
    print(f"live: {answer.get('live')}")
    print(f"секунди: {seconds:.2f}")
    _print_log(logged)
    return 0


def _say(args: argparse.Namespace) -> int:
    """Хід `say` для акаунта власника в dev-базі — та сама функція, що в `POST /api/say`, з дедлайнами Сервера:
    id розмови й ходу, кроки з викликами інструментів, секунди, токени і кожен елемент; повтор того самого ходу —
    «зі збереженої, моделі не кликали». Рядок журналу — без id акаунта. `--shown П` чи `none` і `--step N` — те, що
    шле екран, який живого питання не дістав; без них — живе питання розмови і його крок (`_say_shown`, картка 36и),
    рядок «показано: …». `--call-s N` і `--turn-s N` — замість `call_s` і `turn_s` з `app.deadlines` у цьому
    запуску (картка 36к, 2.4 «Справжній запуск»): повтори `_generate` беруть `CALL_TIMEOUT_S` з налаштувань, тож
    `--call-s 1` обриває лише першу спробу кожного кроку."""
    talk = args.talk or _new_id("say")
    turn_id = args.turn or _new_id("say")
    print(f"розмова: {talk}; хід: {turn_id}")
    try:
        found = dev_account(args.profile)
        if isinstance(found, str):
            print(f"відмова: {found}")
            return 1
        account = Account(found[0])
        phrase = " ".join(args.phrase)
        refused = _consent_refused(account, talk, phrase)
        if refused:
            print(f"відмова: слово згоди під живим питанням, {refused}, нічого не надіслано")
            return 1
        shown, shown_line = _say_shown(account, talk, args.shown, args.step)
        print(shown_line)
        limits = app.deadlines(config.load())
        call_s = args.call_s or limits.call_s
        turn_s = args.turn_s or limits.turn_s
        started = datetime.now(UTC)
        captured = io.StringIO()
        try:
            with contextlib.redirect_stdout(captured):
                answer = loop.say(account, talk, turn_id, phrase, call_s, turn_s, shown)
        finally:
            seconds = (datetime.now(UTC) - started).total_seconds()
            logged = _parse_log(captured.getvalue())
        notes = _notes_given(account, talk, turn_id)
    except turn.Busy:
        print("ще записую (busy)")
        return 1
    except errors.Failure as failure:
        print(f"збій: {type(failure).__name__}: {failure}")
        _print_turn(logged)
        return 1
    except config.ConfigRefused as refused:
        print(f"відмова: {refused}")
        return 1
    except api_exceptions.GoogleAPICallError as error:
        # повідомлення Firestore може містити шлях документа з id акаунта — лише вид і код
        print(f"Firestore: {type(error).__name__} ({error.code})")
        return 1
    except auth_exceptions.GoogleAuthError as error:
        print(f"облікові дані: {type(error).__name__}")
        return 1
    stored = any(line.get("event") == "turn" and line.get("stored") for line in logged)
    if stored:
        print("зі збереженої, моделі не кликали")
    elif not any(line.get("event") == "turn" and line.get("calls") for line in logged):
        print("моделі не кликали: хід Згоди")
    _print_turn(logged)
    print(f"приміток, які дістала модель: {len(notes)}")
    for note in notes:
        print(f"  примітка: {note}")
    for line in _tool_answers(account, talk, turn_id):
        print(line)
    used = {str(name) for line in logged if line.get("event") == "turn" for name in line.get("tools") or []}
    talk_tools, spoke = _talk_seen(account, talk, turn_id)
    _print_items(
        answer.get("items") or [],
        turn_id,
        model_text_hidden=bool((used | talk_tools) & (FILE_TOOLS | PLANS_TOOLS)),
        quotes_masked="propose_changes" in used,
        model_spoke=spoke,
    )
    print(f"live: {answer.get('live')}")
    print(f"секунди команди: {seconds:.2f}")
    return 0


def _consent_refused(account: Account, talk: str, phrase: str) -> str | None:
    """Причина відмови для фрази, що цілком є словом згоди (`consent.word`) під живим питанням розмови: рядок без
    мітки (`_unlabeled`, `_unlabeled_material`); None — фраза не слово згоди, живого питання немає чи кожен рядок з
    міткою (`mm say`, `mm call POST /api/say` — картка 36г)."""
    if not turn.ID.fullmatch(talk) or consent.word(phrase) != questions.YES["id"]:
        return None
    live_material = consent.live_material(account, talk)
    if live_material is not None:
        return _unlabeled_material(account, live_material)
    live = consent.live_question(account, talk)
    if live is None:
        return None
    question = account.get(f"{questions.QUESTIONS}/{live}")
    return _unlabeled(question) or _list_refused(account, question)


def _press_refused(account: Account, item: str) -> str | None:
    """Причина відмови «yes» на питання `item`: `_unlabeled_material` для `m:…`, інакше `_unlabeled` і
    `_list_refused` (`mm press`, `mm call POST /api/press` — картки 36г, 36є); None — кожен рядок з міткою."""
    if item.startswith(questions.MATERIAL):
        return _unlabeled_material(account, item.removeprefix(questions.MATERIAL))
    question = account.get(f"{questions.QUESTIONS}/{item}") if turn.ID.fullmatch(item) else None
    return _unlabeled(question) or _list_refused(account, question)


LIST_CHECK_DEADLINE_S = 30
"""Дедлайн читання задач списку перед «Так» на його видалення (`_list_refused`, картка 36є)."""


def _list_refused(account: Account, question: Mapping[str, Any] | None) -> str | None:
    """Причина відмови «так» на видалення списку (architecture 2.13 «Запобіжник міток», картка 36є): питання ще може
    записати (`questions.effective` — `shown`), а в поточному кроці рядок `list_delete` без `result` — задачі цього
    списку читаються разом з виконаними й прихованими, як у `--clean` (`_clean_list` у `ops/probes.py`); бодай одна
    без мітки — відмова числом. Читання не вдалося (`errors.Failure`) — списки перечитуються: цього id серед них
    немає — не відмова (видаляти нічого, застосунок скаже «Вже немає «…».»), інакше — відмова з видом збою. Назв не
    друкує; винятків назовні не пускає. None — не відмова."""
    if question is None or questions.effective(dict(question), datetime.now(UTC)) != questions.SHOWN:
        return None
    steps = question.get("steps") or []
    cursor = int(question.get("cursor") or 0)
    ops = (steps[cursor].get("ops") or []) if 0 <= cursor < len(steps) else []
    deadline = time.monotonic() + LIST_CHECK_DEADLINE_S
    for op in ops:
        if op.get("op") != questions.LIST_DELETE or op.get("result") is not None:
            continue
        list_id = str(op.get("id") or "")
        try:
            inside = plans_read.read_tasks(account, deadline, completed=True, list_id=list_id)
        except errors.Failure as failure:
            try:
                lists = plans_read.read_lists(account, deadline)
            except Exception as again:  # noqa: BLE001 — запобіжник відмовляє, а не падає
                return f"задачі списку не прочитались ({type(failure).__name__}), списки теж ({type(again).__name__})"
            if all(one.id != list_id for one in lists):
                continue
            return f"задачі списку не прочитались ({type(failure).__name__})"
        except Exception as error:  # noqa: BLE001 — запобіжник відмовляє, а не падає
            return f"задачі списку не прочитались ({type(error).__name__})"
        unlabeled = sum(1 for task in inside if LABEL.match(task.title) is None)
        if unlabeled:
            return f"у списку задач без мітки запуску {unlabeled} з {len(inside)}"
    return None


LABEL = re.compile(r"mm[0-9a-f]{6}")
"""Мітка запуску на початку назви — `mm` і 6 знаків hex (2.13 «Запобіжник міток», картка 24)."""
NOTE_LINE = re.compile(r"\[(.*)\]")


PLANS_DEADLINE_S = 30
"""Дедлайн `mm plans list` від запуску (картка 23)."""


def _plans_list(args: argparse.Namespace) -> int:
    """Пояс календаря, дата `private/google.updated_at`, події від сьогоднішньої півночі в поясі на `--days` днів і
    відкриті задачі власника — тими самими функціями `plans/read.py`, що й розмова, від імені того самого акаунта,
    що `mm say` (2.5 «Справжній запуск», 2.13). Id і назва — лише в записах з міткою запуску; решта — рядком без
    назви й id; наприкінці числа (2.13 «Запобіжник міток», «Вивід `mm`»). Нічого не пише."""
    if args.days < 1:
        print("відмова: --days має бути 1 або більше")
        return 1
    deadline = time.monotonic() + PLANS_DEADLINE_S
    try:
        found = dev_account(args.profile)
        if isinstance(found, str):
            print(f"відмова: {found}")
            return 1
        account = Account(found[0])
        updated = str((account.get(GOOGLE_PATH) or {}).get("updated_at") or "")
        zone = plans_read.read_zone(account, deadline)
        today = clock.now(zone).date()
        tz = ZoneInfo(zone)
        end_day = today + timedelta(days=args.days)
        start = datetime(today.year, today.month, today.day, tzinfo=tz)
        end = datetime(end_day.year, end_day.month, end_day.day, tzinfo=tz)
        plans = plans_read.read_plans(account, start, end, deadline)
    except errors.SignInAgain:
        print("доступ у dev згас")
        return 1
    except errors.GoogleFailed as failed:
        print(f"Google не відповів: {failed}")
        return 1
    except config.ConfigRefused as refused:
        print(f"відмова: {refused}")
        return 1
    except api_exceptions.GoogleAPICallError as error:
        # повідомлення Firestore може містити шлях документа з id акаунта — лише вид і код
        print(f"Firestore: {type(error).__name__} ({error.code})")
        return 1
    except auth_exceptions.GoogleAuthError as error:
        print(f"облікові дані: {type(error).__name__}")
        return 1
    print(f"пояс календаря: {zone}" + (" (той самий, що DEFAULT_ZONE)" if zone == clock.DEFAULT_ZONE else ""))
    print(f"доступ Google оновлено в базі: {updated[:10] or 'немає дати'}")
    print(f"події: від {start:%Y-%m-%d %H:%M} до {end:%Y-%m-%d %H:%M} ({zone}), днів {args.days}")
    busy_ids = {id(event) for event in plans_read.busy(plans.events)}
    labeled = 0
    for event in plans.events:
        local_start, local_end = event.start.astimezone(tz), event.end.astimezone(tz)
        when = (
            f"{local_start:%Y-%m-%d}–{local_end:%Y-%m-%d} весь день"
            if event.all_day
            else f"{local_start:%Y-%m-%d %H:%M}–{local_end:%Y-%m-%d %H:%M}"
        )
        why = [name for name, flag in (("прозора", event.transparent), ("скасована", event.cancelled)) if flag]
        taken = "зайнято" if id(event) in busy_ids else "не зайнято" + (f" ({', '.join(why)})" if why else "")
        if LABEL.match(event.title):
            labeled += 1
            print(f"  подія {event.id} «{event.title}»: {when}; {taken}")
        else:
            no_title = "; без назви" if event.title == texts.NO_TITLE.text else ""
            print(f"  подія без мітки: {when}; {taken}{no_title}")
    if plans.events_failed:
        print("  календар не відповів: подій не прочитано")
    print("відкриті задачі:")
    for task in plans.tasks:
        due = task.due.isoformat() if task.due else "без терміну"
        if LABEL.match(task.title):
            labeled += 1
            print(f"  задача {task.id} «{task.title}»: термін {due}; parent {task.parent or '—'}")
        else:
            sub = "підзадача" if task.parent else "не підзадача"
            no_title = "; без назви" if task.title == texts.NO_TITLE.text else ""
            print(f"  задача без мітки: термін {due}; {sub}{no_title}")
    if plans.tasks_failed:
        print("  список задач не відповів: задач не прочитано")
    titles = [event.title for event in plans.events] + [task.title for task in plans.tasks]
    untitled = titles.count(texts.NO_TITLE.text)
    print(
        f"подій: {len(plans.events)}; задач: {len(plans.tasks)}; з міткою: {labeled}; "
        f"«не зайнято»: {len(plans.events) - len(busy_ids)}"
    )
    print(
        f"з них: на весь день {sum(event.all_day for event in plans.events)}; "
        f"прозорих {sum(event.transparent for event in plans.events)}; "
        f"скасованих {sum(event.cancelled for event in plans.events)}; "
        f"підзадач {sum(task.parent is not None for task in plans.tasks)}; без назви {untitled}"
    )
    if plans.events_failed or plans.tasks_failed:
        print(f"один запит не відповів: {'календар' if plans.events_failed else 'список задач'}")
    return 0


def _plans_probe(args: argparse.Namespace) -> int:
    """Проби П6, П7, П8 у календарі й задачах власника записами з міткою запуску (`ops/probes.py`); `--keep` лишає
    записане, `--clean МІТКА` прибирає записи цієї мітки, `--sweep` — будь-якої мітки цього формату (2.13
    «Запобіжник міток», «Межа запуску», картка 24)."""
    if args.clean is not None and args.sweep:
        print("відмова: --clean і --sweep разом не вживаються")
        return 1
    for given in (args.mark, args.clean):
        if given is not None and not probes.is_mark(given):
            print("відмова: мітка — mm і 6 знаків hex")
            return 1
    try:
        found = dev_account(args.profile)
        if isinstance(found, str):
            print(f"відмова: {found}")
            return 1
        account = Account(found[0])
        if args.sweep:
            return probes.plans_clean(account, None)
        if args.clean is not None:
            return probes.plans_clean(account, args.clean.lower())
        return probes.plans_probe(account, (args.mark or probes.new_mark()).lower(), args.keep)
    except errors.SignInAgain:
        print("доступ у dev згас")
        return 1
    except errors.GoogleFailed as failed:
        print(f"Google не відповів: {failed}")
        return 1
    except config.ConfigRefused as refused:
        print(f"відмова: {refused}")
        return 1
    except api_exceptions.GoogleAPICallError as error:
        print(f"Firestore: {type(error).__name__} ({error.code})")
        return 1
    except auth_exceptions.GoogleAuthError as error:
        print(f"облікові дані: {type(error).__name__}")
        return 1


def _unlabeled(question: Mapping[str, Any] | None) -> str | None:
    """Причина відмови «так»: питання немає або хоч один його рядок (назва в `steps[].ops[]` і, для запису з id,
    його назва в Google зараз — `was`, картка 26а; для задачі в список за назвою — і назва списку `list_title`,
    картка 36б, architecture 2.13) не починається міткою запуску; None — кожен рядок з міткою."""
    if question is None:
        return "такого питання немає"
    ops = [op for step in question.get("steps") or [] for op in step.get("ops") or []]
    titles = [str(op.get("title") or "") for op in ops] + [str(op["was"] or "") for op in ops if "was" in op]
    titles += [str(op["list_title"] or "") for op in ops if "list_title" in op]
    unlabeled = sum(1 for title in titles if LABEL.match(title) is None)
    if not titles or unlabeled:
        return f"рядків без мітки запуску {unlabeled} з {len(titles)}"
    return None


def _unlabeled_material(account: Account, material_id: str | None) -> str | None:
    """Причина відмови «так» на питання `m:…`: матеріалу немає або назва папки, про яку він питає
    (`pending_case`; для вже покладеного — назва його папки), не починається міткою запуску; None — з міткою."""
    found = questions.material(account, material_id or "")
    if found is None:
        return "такого матеріалу немає"
    name = found.pending_case
    if name is None and found.case_id and "/" not in found.case_id:
        name = str((account.get(f"cases/{found.case_id}") or {}).get("name") or "")
    if not name or LABEL.match(name) is None:
        return "назва папки без мітки запуску"
    return None


def _notes_given(account: Account, talk: str, turn_id: str) -> list[str]:
    """Примітки застосунку, які дістала модель у цьому ході: рядки `[…]` на початку збереженої фрази ходу
    (`talks/{talk}/turns/{turn}.contents[0]`, dev-акаунт власника)."""
    record = account.get(f"{turn.TALKS}/{talk}/{turn.TURNS}/{turn_id}") or {}
    contents = record.get("contents") or []
    parts = (contents[0].get("parts") or []) if contents and isinstance(contents[0], dict) else []
    text = str(parts[0].get("text") or "") if parts and isinstance(parts[0], dict) else ""
    notes = []
    for line in text.split("\n")[:-1]:
        matched = NOTE_LINE.fullmatch(line)
        if matched is None:
            break
        notes.append(matched.group(1))
    return notes


SHOWN_KEYS = ("shown_to_user", "error", "descriptions", "question")
"""Поля відповіді інструмента, які `mm say` друкує як є; решту — лише числом (картка 18): у dev-базі під акаунтом
власника лежать і його записи без мітки, їхніх назв і текстів вивід не несе («Вивід `mm`»)."""


FILE_TOOLS = frozenset({"folder_list", "documents_list", "document_show", "offer_choice"})
"""Інструменти, після яких текст моделі може переказувати описи файлів власника: такий текст `mm say` друкує лише
довжиною (картка 20, «Вивід `mm`»)."""
PLANS_TOOLS = frozenset({"calendar_list", "tasks_list", "show_schedule", "show_tasks"})
"""Інструменти, після яких текст моделі може переказувати назви записів власника без мітки: такий текст `mm say`
друкує лише довжиною (картка 25, «Вивід `mm`»)."""
PLAIN_WORDS = frozenset(
    {texts.NO_FOLDER.text, texts.NO_FOLDER_WORD.text, texts.NOTES_ONLY.text, *(t.text for t in texts.KIND.values())}
)


def _folder_shown(name: str) -> str:
    """Назва папки: з міткою запуску чи слово застосунку («Без папки», «лише записи») — як є; інша — довжиною."""
    if LABEL.match(name) or name in PLAIN_WORDS:
        return name
    return f"(папка без мітки запуску; {len(name)} знаків)"


def _row_shown(row: Mapping[str, Any], kind: str) -> str:
    """Рядок картки чи вибору: у рядку файла `d:…` опис — лише довжиною (це прочитане з файлів власника), «фото» /
    «файл» і дата — як є; у виборі перша частина — папка; заголовок папки — `_folder_shown`."""
    row_id, text = str(row.get("id") or ""), str(row.get("text") or "")
    if not row_id.startswith(listing.DOCUMENT_ROW):
        return _folder_shown(text)
    parts = text.split(" · ")
    folder = _folder_shown(parts[0]) + " · " if kind == "choice" and len(parts) > 2 else ""
    middle = " · ".join(parts[1 if folder else 0 : -1])
    described = middle if middle in PLAIN_WORDS else f"опис {len(middle)} знаків"
    return f"{folder}{described} · {parts[-1]}"


def _document_shown(text: str) -> str:
    """Підпис документа «папка · дата»: назва папки — `_folder_shown`."""
    folder, _, day = text.rpartition(" · ")
    return f"{_folder_shown(folder)} · {day}" if folder else _folder_shown(text)


MASKED = "«(назва без мітки)»"


def _quotes_shown(text: str) -> str:
    """Назви в лапках «…»: з міткою запуску на початку — як є, інша — «(назва без мітки)» цілком, від першої « до
    парної їй », разом з лапками всередині («Ремонт «Дача»» — одна назва; картка 36г); лапка без пари — до кінця
    тексту. Так рядок «У цей час уже є «…».» пропозиції (і текст моделі після неї) не несе назв записів власника без
    мітки (картка 26, «Вивід `mm`»)."""
    shown: list[str] = []
    depth, start = 0, 0
    for at, char in enumerate(text):
        if char == "«":
            if depth == 0:
                start = at
            depth += 1
        elif char == "»" and depth:
            depth -= 1
            if depth == 0:
                quoted = text[start : at + 1]
                shown.append(quoted if LABEL.match(quoted[1:-1]) else MASKED)
        elif depth == 0:
            shown.append(char)
    if depth:
        quoted = text[start:]
        shown.append(quoted if LABEL.match(quoted[1:]) else MASKED)
    return "".join(shown)


def _talk_seen(account: Account, talk: str, turn_id: str) -> tuple[set[str], bool]:
    """З `talks/{talk}/turns/*.contents` dev-бази — лише назви викликів функцій моделі в усіх ходах розмови (картка
    36г: після `FILE_TOOLS` чи `PLANS_TOOLS` у будь-якому ході текст моделі — лише довжиною і в наступних) і чи
    говорила модель у ході `turn_id` (запис з `role` `model`; без нього елемент `text` з id ходу — текст застосунку
    з `texts.py`, як підсумок «так»). Змісту не друкує."""
    names: set[str] = set()
    spoke = False
    for found_id, record in account.list(f"{turn.TALKS}/{talk}/{turn.TURNS}"):
        for content in record.get("contents") or []:
            if not isinstance(content, dict) or content.get("role") != "model":
                continue
            spoke = spoke or found_id == turn_id
            for part in content.get("parts") or []:
                called = part.get("function_call") if isinstance(part, dict) else None
                if isinstance(called, dict) and called.get("name"):
                    names.add(str(called["name"]))
    return names, spoke


def _print_items(
    items: list[Any],
    turn_id: str | None,
    model_text_hidden: bool,
    quotes_masked: bool = False,
    model_spoke: bool = True,
) -> None:
    """Елементи відповіді: id, вид, стан, дії й текст; рядки картки чи вибору — `_row_shown` (з відбитком рядків, щоб
    звірити ту саму картку з різних запусків), документ — `_document_shown`, адреса й тип. Текст моделі — елемент
    `text` з id ходу `turn_id` (`talk/loop.py`; коли id ходу невідомий — кожен елемент `text`, крім карток
    застосунку, і він лише довжиною; `model_spoke` False — у ході модель не говорила, і такий елемент — текст
    застосунку): після `FILE_TOOLS` чи `PLANS_TOOLS` (`model_text_hidden`) — лише довжиною, хоч би з чого він
    починався; у тексті питання і, після `propose_changes` (`quotes_masked`), у тексті моделі назви в лапках —
    `_quotes_shown`. Елемент застосунку «Не знайшов «…».» (`gate/questions.py`, id `{хід}-{виклик}`) — завжди
    `_quotes_shown`; його розпізнає id, а не початок тексту (картка 36г). Текст застосунку в ході, де модель не
    говорила (`model_spoke` False: підсумок «так», «Добре, «…» лишаю.» на «Ні» кнопкою чи словом), — так само, як
    текст питання, `_quotes_shown`: назва в лапках без мітки маскується (architecture «Вивід `mm`», 2.13, картка
    36є). Коли у відповіді є живе питання (`kind` `question`, `state` `live`), під рядком тексту моделі — лише числа
    `phrases.shared_words`: «слів тексту моделі: N, з них є в питанні: M, з них не слова застосунку: J», без самих
    слів (architecture «Вивід `mm`», картка 36ї)."""
    found_ids = re.compile(re.escape(turn_id) + r"-\d+") if turn_id else None
    live_texts = [
        str(item.get("text", ""))
        for item in items
        if isinstance(item, dict) and item.get("kind") == "question" and item.get("state") == "live"
    ]
    for item in items:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("kind"))
        text = str(item.get("text", ""))
        item_id = str(item.get("id"))
        actions = ", ".join(str(action.get("label")) for action in item.get("actions") or []) or "—"
        print(f"елемент: id {item.get('id')}; kind {kind}; state {item.get('state')}; дії {actions}{_step_shown(item)}")
        model_text = (
            kind == "text" and not _app_item(item_id) and model_spoke and (turn_id is None or item_id == turn_id)
        )
        not_found = (
            kind == "text" and found_ids is not None and found_ids.fullmatch(item_id) is not None and _not_found(text)
        )
        app_text = kind == "text" and not model_spoke and not _app_item(item_id)
        if kind == "document":
            print(f"  текст: {_document_shown(text)}; file {item.get('file')}; mime {item.get('mime')}")
        elif model_text and (model_text_hidden or turn_id is None):
            print(f"  довжина тексту моделі: {len(text)}")
        elif (
            kind == "question"
            or not_found
            or app_text
            or (kind == "text" and quotes_masked and not _app_item(item_id))
        ):
            print(f"  текст: {_quotes_shown(text).replace(chr(10), ' / ')}")
        elif _named_list(str(item.get("id"))):
            print(f"  текст: {_list_title_shown(text)}")
        else:
            print(f"  текст: {text.replace(chr(10), ' / ')}")
        if model_text and live_texts:
            total, shared, own = phrases.shared_words(text, live_texts)
            print(f"  слів тексту моделі: {total}, з них є в питанні: {shared}, з них не слова застосунку: {own}")
        rows = [row for row in item.get("rows") or [] if isinstance(row, dict)]
        if not rows:
            continue
        if str(item.get("id")).startswith((plans_cards.SCHEDULE, plans_cards.TASKS)):
            _print_plans_rows(rows, str(item.get("id")).startswith(plans_cards.TASKS))
            continue
        files_rows = [row for row in rows if str(row.get("id") or "").startswith(listing.DOCUMENT_ROW)]
        plain = sum(1 for row in files_rows if _row_shown(row, kind).split(" · ")[-2] in PLAIN_WORDS)
        mark = hashlib.sha256(json.dumps(rows, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]
        print(f"  рядків {len(rows)}, з них файлів {len(files_rows)}, файлів без опису {plain}; відбиток {mark}")
        for row in rows:
            row_actions = ", ".join(str(action.get("label")) for action in row.get("actions") or []) or "—"
            print(f"  рядок: id {row.get('id')}; дії {row_actions}; {_row_shown(row, kind)}")


def _step_shown(item: Mapping[str, Any]) -> str:
    """Крок елемента питання для рядка `елемент:` (architecture «Вивід `mm`», картка 36и): «; крок N»; у `m:…` —
    «; відбиток» без числа (його рахують з назви папки); без `step` — порожньо."""
    step = item.get("step")
    if not isinstance(step, int) or isinstance(step, bool):
        return ""
    return "; відбиток" if str(item.get("id")).startswith(questions.MATERIAL) else f"; крок {step}"


def _not_found(text: str) -> bool:
    """Текст, що починається як елемент застосунку «Не знайшов «…».» (`propose_changes`, картка 26а); `_print_items`
    питає це лише в елемента з id `{хід}-{виклик}` — текст моделі (id ходу) так не розпізнається (картка 36г)."""
    return text.startswith(texts.NOT_FOUND.text.split("{", 1)[0])


def _app_item(item_id: str) -> bool:
    """Елемент застосунку з текстом із `texts.py` (картка файлів чи планів), не текст моделі. У картці названого
    списку (`tasks:{хід}:{id списку}`, картка 36а) заголовок — назва списку з Google: її друкує `_list_title_shown`."""
    return item_id == listing.FILES or item_id.startswith((plans_cards.SCHEDULE, plans_cards.TASKS))


def _named_list(item_id: str) -> bool:
    """Картка названого списку задач `tasks:{хід}:{id списку}` (картка 36а)."""
    return item_id.startswith(plans_cards.TASKS) and ":" in item_id.removeprefix(plans_cards.TASKS)


TASKS_APP_TEXTS = frozenset({texts.TASKS_TITLE.text, texts.NO_OPEN_TASKS.text, texts.TASKS_FAILED.text})


def _list_title_shown(title: str) -> str:
    """Назва списку задач: з міткою запуску на початку чи текст застосунку («Задачі в списку», «Відкритих задач
    немає.», «Не вдалося прочитати задачі…») — як є; інша — лише довжиною (2.13 «Запобіжник міток», картка 36а)."""
    if LABEL.match(title) or title in TASKS_APP_TEXTS:
        return title
    return f"(назва списку без мітки запуску; {len(title)} знаків)"


def _print_plans_rows(rows: list[dict[str, Any]], tasks_card: bool) -> None:
    """Рядки картки планів: рядки застосунку (`p:…`) і записи з міткою запуску — як є; запис без мітки — лише вид
    і час («подія без мітки · 10:00», «задача без мітки · до 21 листопада»), без назви й id (картка 25)."""
    mark = hashlib.sha256(json.dumps(rows, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]
    labeled = 0
    in_tasks = tasks_card
    for row in rows:
        row_id, text = str(row.get("id") or ""), str(row.get("text") or "")
        row_actions = ", ".join(str(action.get("label")) for action in row.get("actions") or []) or "—"
        if row_id.startswith(plans_cards.APP_ROW):
            in_tasks = in_tasks or row_id == plans_cards.DUE_ROW
            print(f"  рядок: id {row_id}; дії {row_actions}; {text}")
            continue
        if in_tasks:
            title, dash, due = text.rpartition(" — ")
            if not dash:
                title, due = text, ""
            when = due if due.startswith(texts.DUE.text.format(day="")) else "без терміну"
            kind = "задача"
        else:
            all_day = texts.ALL_DAY.text + " "
            if text.startswith(all_day):
                when, title = texts.ALL_DAY.text, text.removeprefix(all_day)
            else:
                when, _, title = text.partition(" ")
            kind = "подія"
        if LABEL.match(title):
            labeled += 1
            print(f"  рядок: id {row_id}; дії {row_actions}; {text}")
        else:
            print(f"  рядок: {kind} без мітки; дії {row_actions}; {when}")
    print(f"  рядків {len(rows)}, з них з міткою запуску {labeled}; відбиток {mark}")


def _tool_answers(account: Account, talk: str, turn_id: str) -> list[str]:
    """Рядки «відповідь інструмента» з `talks/{talk}/turns/{turn}.contents` (як їх дістала модель, обрізані до
    `history.CUT_RESULT_CHARS`): `shown_to_user`, `error`, `descriptions`, `question` — як є (`shown_to_user`
    `show_tasks` — `_list_title_shown`, картка 36а); список (і `lists`, назви списків задач) — кількістю, рядок
    (і `list`) — довжиною, словник — переліком ключів."""
    record = account.get(f"{turn.TALKS}/{talk}/{turn.TURNS}/{turn_id}") or {}
    lines = []
    for content in record.get("contents") or []:
        for part in (content.get("parts") or []) if isinstance(content, dict) else []:
            response = part.get("function_response") if isinstance(part, dict) else None
            if not isinstance(response, dict):
                continue
            fields = []
            for key, value in (response.get("response") or {}).items():
                if key == "shown_to_user" and response.get("name") == "document_show":
                    fields.append(f"{key} {json.dumps(_document_shown(str(value)), ensure_ascii=False)}")
                elif key == "shown_to_user" and response.get("name") == "show_tasks":
                    fields.append(f"{key} {json.dumps(_list_title_shown(str(value)), ensure_ascii=False)}")
                elif key in SHOWN_KEYS and not isinstance(value, list):
                    fields.append(f"{key} {json.dumps(value, ensure_ascii=False)}")
                elif isinstance(value, list):
                    fields.append(f"{key}: {len(value)} шт.")
                elif isinstance(value, str):
                    fields.append(f"{key}: {len(value)} знаків")
                elif isinstance(value, dict):
                    fields.append(f"{key}: ключі {', '.join(value)}")
                else:
                    fields.append(f"{key} {json.dumps(value)}")
            lines.append(f"відповідь інструмента {response.get('name')}: {'; '.join(fields) or '—'}")
    return lines


def _press(args: argparse.Namespace) -> int:
    """Хід `press` для акаунта власника в dev-базі — та сама функція, що в `POST /api/press`. `yes` — лише коли
    кожен рядок питання (назва в `steps[].ops[]`) починається міткою запуску, інакше відмова (код 1, нічого не
    надіслано). Друкує, скільки хвилин минуло від `shown_at` (картка 17), елементи відповіді, `live`, секунди й
    рядок журналу (без id акаунта). `--step N` — крок, який шле екран зі старим кроком; без нього — нинішній
    (`_press_step`, картка 36и); «крок N» чи «відбиток» — у першому рядку."""
    talk = args.talk or _new_id("press")
    turn_id = args.turn or _new_id("press")
    first = f"розмова: {talk}; хід: {turn_id}; питання: {args.item}; дія: {args.action}"
    try:
        found = dev_account(args.profile)
        if isinstance(found, str):
            print(first)
            print(f"відмова: {found}")
            return 1
        account = Account(found[0])
        question = account.get(f"{questions.QUESTIONS}/{args.item}") if turn.ID.fullmatch(args.item) else None
        step, step_line = _press_step(account, args.item, question, args.step)
        print(first + step_line)
        if args.action == "yes":
            refused = _press_refused(account, args.item)
            if refused:
                print(f"відмова: {refused}, нічого не надіслано")
                return 1
        minutes = questions.minutes_since_shown(question, datetime.now(UTC)) if question else None
        print("хвилин від shown_at: " + ("—" if minutes is None else f"{minutes:.1f}"))
        limits = app.deadlines(config.load())
        started = datetime.now(UTC)
        captured = io.StringIO()
        try:
            with contextlib.redirect_stdout(captured):
                answer = loop.press(
                    account, talk, turn_id, args.item, args.action, limits.call_s, limits.turn_s, step
                )
        finally:
            seconds = (datetime.now(UTC) - started).total_seconds()
            logged = _parse_log(captured.getvalue())
    except turn.BadId as bad:
        print(f"відмова: неприйнятний id ({bad})")
        return 1
    except turn.Busy:
        print("ще записую (busy)")
        return 1
    except consent.NotHere:
        print("відмова: такого питання в цій розмові немає")
        _print_log(logged)
        return 1
    except consent.NotYet:
        print(
            "відмова: цієї дії Згода не приймає (yes і no; для m:… — ще skip; для events:… і tasks:… — pick; для "
            "рядка задачі — done і delete)"
        )
        _print_log(logged)
        return 1
    except errors.Failure as failure:
        print(f"збій: {type(failure).__name__}: {failure}")
        _print_turn(logged)
        return 1
    except config.ConfigRefused as refused:
        print(f"відмова: {refused}")
        return 1
    except api_exceptions.GoogleAPICallError as error:
        # повідомлення Firestore може містити шлях документа з id акаунта — лише вид і код
        print(f"Firestore: {type(error).__name__} ({error.code})")
        return 1
    except auth_exceptions.GoogleAuthError as error:
        print(f"облікові дані: {type(error).__name__}")
        return 1
    turn_lines = [line for line in logged if line.get("event") == "turn"]
    if any(line.get("stored") for line in turn_lines):
        print("зі збереженої відповіді")
    elif not any(line.get("calls") for line in turn_lines):
        print("моделі не кликали")
    for logged_turn in turn_lines:
        # хід натиску (✓ ✗ у рядку задачі — картка 28б): секунди ходу й кількість викликів моделі
        calls = len(logged_turn.get("calls") or [])
        print(f"секунди ходу: {logged_turn.get('seconds')}; викликів моделі: {calls}")
    picked = turn.is_pick(args.item)
    if picked:
        # натиск «вибрати» (картка 26а) кличе модель: кроки, токени й відповіді інструментів — як у `mm say`
        _print_turn(logged)
        for line in _tool_answers(account, talk, turn_id):
            print(line)
    used = {str(name) for line in logged if line.get("event") == "turn" for name in line.get("tools") or []}
    talk_tools, spoke = _talk_seen(account, talk, turn_id)
    _print_items(
        answer.get("items") or [],
        turn_id,
        model_text_hidden=bool((used | talk_tools) & (FILE_TOOLS | PLANS_TOOLS)),
        # «Вже немає «…».» / «Вже виконано «…».» на ✓ ✗ — назва без мітки не друкується (картка 28б)
        quotes_masked=picked or args.action in turn.MARKS,
        model_spoke=spoke,
    )
    print(f"live: {answer.get('live')}")
    print(f"секунди команди: {seconds:.2f}")
    if not picked:
        _print_log(logged)
    return 0


def _press_step(
    account: Account, item: str, question: Mapping[str, Any] | None, given: int | None
) -> tuple[int | None, str]:
    """Крок, який шле `mm press` (картка 36и; architecture 2.6 «Справжній запуск», «Вивід `mm`»), і хвіст першого
    рядка: `--step N` — він («; крок N»); без нього — `cursor` питання, як екран, що дістав кожну відповідь, а для
    `m:…` — відбиток (`questions.material_step`, «; відбиток» без числа); рядки й `d:…` — без кроку."""
    if given is not None:
        return given, f"; крок {given}"
    if item.startswith(questions.MATERIAL):
        found = questions.material(account, item.removeprefix(questions.MATERIAL))
        if found is None or found.state != questions.PENDING:
            return None, ""
        return questions.material_step(found), "; відбиток"
    if question is None:
        return None, ""
    cursor = int(question.get("cursor") or 0)
    return cursor, f"; крок {cursor}"


def _say_shown(account: Account, talk: str, given: str | None, step: int | None) -> tuple[dict[str, Any] | None, str]:
    """`shown`, який шле `mm say` (картка 36и), і рядок «показано: …»: `--shown none` — `{question: null, step:
    --step чи null}` (екран живого питання не показав); `--shown П` — П і `--step`, а без нього — нинішній крок П
    (`cursor`; для `m:…` — відбиток); без `--shown` — живе питання розмови (`talks/{talk}.live`) і так само його крок,
    як екран, що дістав кожну відповідь; живого питання немає — без `shown`, як досі."""
    if given == "none":
        return {"question": None, "step": step}, f"показано: none, крок {'null' if step is None else step}"
    named = given
    if named is None and turn.ID.fullmatch(talk):
        live = (account.get(f"{turn.TALKS}/{talk}") or {}).get("live")
        named = live if isinstance(live, str) and live else None
    if named is None:
        return None, "показано: — (без shown)"
    if step is not None:
        return {"question": named, "step": step}, f"показано: {named}, крок {step}"
    seen, tail = _press_step(account, named, _question_of(account, named), None)
    shown_tail = tail.removeprefix("; ") if tail else "крок null"
    return {"question": named, "step": seen}, f"показано: {named}, {shown_tail}"


def _step_arg(value: str) -> int:
    """`--step N`: ціле ≥ 0 (картка 36и)."""
    step = int(value)
    if step < 0:
        raise argparse.ArgumentTypeError("крок — ціле ≥ 0")
    return step


def _seconds_arg(value: str) -> int:
    """`--call-s N`, `--turn-s N`: ціле ≥ 1 (картка 36к)."""
    seconds = int(value)
    if seconds < 1:
        raise argparse.ArgumentTypeError("секунди — ціле ≥ 1")
    return seconds


def _question_of(account: Account, item: str) -> Mapping[str, Any] | None:
    return account.get(f"{questions.QUESTIONS}/{item}") if turn.ID.fullmatch(item) else None


AUDIO_TYPES = {".ogg": "audio/ogg", ".webm": "audio/webm"}
"""Типи записів голосу за розширенням (картка 30): `mimetypes` дає `.webm` як `video/webm`."""
EXTRA_TYPES = {".heic": "image/heic", ".webp": "image/webp", **AUDIO_TYPES}
"""MIME за розширенням, яких `mimetypes` цієї версії Python може не знати."""
HEAR_PATH = "/api/hear"
"""`mm call --file` на цей шлях друкує відповідь як є — `{text}` чи `{error}` (картка 30): матеріалу запис не дає."""
REQUEST_LIMIT_S = 60
"""Дедлайн запиту, проти якого міряється хід внесення (2.11, П17)."""


def _file(args: argparse.Namespace) -> int:
    """Хід `file` для акаунта власника в dev-базі — та сама функція, що в `POST /api/file`, з дедлайнами Сервера;
    MIME — за розширенням. Розмова без `--talk` — `file-` + id ходу: та сама команда вдруге — той самий хід. Друкує
    id, вид, розмір, довжини тексту, опису й назви папки, папка чи питання (так/ні), виклики інструментів, види
    елементів, секунди ходу проти 60 с, чи відповідь збережена, копії. Текст, опис, назви й тексти елементів — лише
    для файлів з `poc/out/` (вигадані дані); з інших — лише довжини («Вивід `mm`»)."""
    path: Path = args.file
    mime = _mime_of(path)
    turn_id = args.turn or _new_id("file")
    talk = args.talk or f"file-{turn_id}"[:64]
    shown = path.resolve().is_relative_to(probes.FICTIONAL)
    print(f"розмова: {talk}; хід (id матеріалу): {turn_id}")
    try:
        data = path.read_bytes()
    except OSError as error:
        print(f"відмова: файл не прочитано ({type(error).__name__})")
        return 1
    print(f"файл: {path.name}; байтів {len(data)}; тип {mime}; вигадані дані — {'так' if shown else 'ні'}")
    logged: list[dict[str, Any]] = []
    try:
        found = dev_account(args.profile)
        if isinstance(found, str):
            print(f"відмова: {found}")
            return 1
        account = Account(found[0])
        settings = config.load()
        material_path = f"materials/{turn_id}" if turn.ID.fullmatch(turn_id) else None
        before = len(account.list("materials"))
        generation = _generation(account, turn_id)
        limits = app.deadlines(settings)
        started = datetime.now(UTC)
        captured = io.StringIO()
        try:
            with contextlib.redirect_stdout(captured):
                answer = loop.file(account, talk, turn_id, data, mime, limits.call_s, limits.turn_s)
        finally:
            seconds = (datetime.now(UTC) - started).total_seconds()
            logged = _parse_log(captured.getvalue())
    except errors.BadFile as bad:
        text = texts.BAD_FILE.get(bad.reason, texts.FAILED).text
        print(f"відмова: BadFile {bad.reason} — «{text}»")
        wrote = [
            what
            for what, there in (
                ("матеріал", material_path is not None and account.get(material_path) is not None),
                ("об'єкт у бакеті", _generation(account, turn_id) is not None),
                ("розмова", turn.ID.fullmatch(talk) is not None and account.get(f"{turn.TALKS}/{talk}") is not None),
            )
            if there
        ]
        print("нічого не записано — " + ("так" if not wrote else "ні: є " + ", ".join(wrote)))
        return 0 if not wrote else 1
    except turn.BadId as bad:
        print(f"відмова: неприйнятний id ({bad})")
        return 1
    except turn.Busy:
        print("ще записую (busy)")
        return 1
    except errors.Failure as failure:
        print(f"збій: {type(failure).__name__}")
        _print_turn(logged)
        return 1
    except config.ConfigRefused as refused:
        print(f"відмова: {refused}")
        return 1
    except api_exceptions.GoogleAPICallError as error:
        # повідомлення Firestore може містити шлях документа з id акаунта — лише вид і код
        print(f"Firestore чи Cloud Storage: {type(error).__name__} ({error.code})")
        return 1
    except auth_exceptions.GoogleAuthError as error:
        print(f"облікові дані: {type(error).__name__}")
        return 1
    stored = any(line.get("event") == "turn" and line.get("stored") for line in logged)
    if stored:
        print("зі збереженої, моделі не кликали")
    material = questions.material(account, turn_id)
    if material is None:
        print("матеріалу немає")
        return 1
    print(
        f"матеріал: id {material.material_id}; вид {material.kind}; mime {material.mime}; state {material.state}; "
        f"asked {material.asked}; довжина тексту {len(material.text)}; довжина опису {len(material.summary or '')}"
    )
    if shown:
        print(f"текст (перші {probes.SHOWN_CHARS} знаків, вигадані дані): {material.text[: probes.SHOWN_CHARS]}")
        print(f"опис (вигадані дані): {material.summary}")
    folder = None
    if material.case_id and "/" not in material.case_id:
        folder = str((account.get(f"cases/{material.case_id}") or {}).get("name") or "")
    name = folder if folder is not None else material.pending_case
    print(
        f"папка: {'так' if folder is not None else 'ні'}; питання про нову папку: "
        f"{'так' if material.state == 'pending' else 'ні'}; довжина назви папки {len(name or '')}"
        + (f"; назва (вигадані дані): {name}" if shown and name else "")
    )
    after = len(account.list("materials"))
    regenerated = _generation(account, turn_id)
    print(
        f"матеріалів у dev-базі: до {before}, після {after}; об'єкт у бакеті є — "
        f"{'так' if regenerated is not None else 'ні'}"
        + (
            ""
            if generation is None
            else f"; той самий, не переписаний — {'так' if regenerated == generation else 'ні'}"
        )
    )
    _print_turn(logged)
    for line in _tool_answers(account, talk, turn_id) if shown else _tool_lengths(account, talk, turn_id):
        print(line)
    for item in answer.get("items") or []:
        text = str(item.get("text", ""))
        actions = ", ".join(str(action.get("label")) for action in item.get("actions") or []) or "—"
        print(f"елемент: id {item.get('id')}; kind {item.get('kind')}; state {item.get('state')}; дії {actions}")
        print(f"  текст: {text.replace(chr(10), ' / ')}" if shown else f"  довжина тексту: {len(text)}")
    print(f"live: {answer.get('live')}")
    record = account.get(f"{turn.TALKS}/{talk}/{turn.TURNS}/{turn_id}") or {}
    saved = record.get("state") == turn.DONE and record.get("response") == answer
    turn_seconds = next((line.get("seconds") for line in logged if line.get("event") == "turn"), None)
    print(f"секунди ходу: {turn_seconds} проти {REQUEST_LIMIT_S} с; секунди команди: {seconds:.2f}")
    print(f"відповідь збережена — {'так' if saved else 'ні'}")
    return 0


def _mime_of(path: Path) -> str:
    """MIME файла за розширенням (`EXTRA_TYPES`, тоді `mimetypes`); невідоме — `application/octet-stream`."""
    return EXTRA_TYPES.get(path.suffix.lower()) or mimetypes.guess_type(path.name)[0] or "application/octet-stream"


def _material_shown(account: Account, material_id: str) -> None:
    """Матеріал файла, як друкує `mm file`, без тексту, опису й назви папки: id, вид, MIME, стан, чи є папка, чи є
    питання про нову папку (картка 22)."""
    material = questions.material(account, material_id)
    if material is None:
        print("матеріалу немає")
        return
    in_folder = bool(material.case_id) and "/" not in (material.case_id or "")
    folder = in_folder and account.get(f"cases/{material.case_id}") is not None
    print(
        f"матеріал: id {material.material_id}; вид {material.kind}; mime {material.mime}; state {material.state}; "
        f"asked {material.asked}"
    )
    print(
        f"папка: {'так' if folder else 'ні'}; питання про нову папку: {'так' if material.state == 'pending' else 'ні'}"
    )


def _generation(account: Account, material_id: str) -> int | None:
    """Покоління об'єкта `{sub}/{material_id}` у dev-бакеті (None — об'єкта немає чи id не сегмент)."""
    try:
        name = files.object_name(account.sub, material_id)
    except ValueError:
        return None
    blob = files.storage_client().bucket(config.load().files_bucket).get_blob(name)
    return None if blob is None else int(blob.generation)


def _tool_lengths(account: Account, talk: str, turn_id: str) -> list[str]:
    """Відповіді інструментів ходу без змісту: назва, ключі й довжини рядків (для файлів власника)."""
    record = account.get(f"{turn.TALKS}/{talk}/{turn.TURNS}/{turn_id}") or {}
    lines = []
    for content in record.get("contents") or []:
        for part in (content.get("parts") or []) if isinstance(content, dict) else []:
            response = part.get("function_response") if isinstance(part, dict) else None
            if not isinstance(response, dict):
                continue
            fields = []
            for key, value in (response.get("response") or {}).items():
                if isinstance(value, str):
                    fields.append(f"{key}: {len(value)} знаків")
                elif isinstance(value, list | dict):
                    fields.append(f"{key}: {len(value)} шт.")
                else:
                    fields.append(f"{key} {json.dumps(value)}")
            lines.append(f"відповідь інструмента {response.get('name')}: {'; '.join(fields) or '—'}")
    return lines


def _print_turn(logged: list[dict[str, Any]]) -> None:
    """Кроки ходу з рядка журналу `turn`: секунди й токени кожного виклику моделі й викликані інструменти."""
    for line in logged:
        if line.get("event") != "turn":
            continue
        calls = line.get("calls") or []
        for number, call in enumerate(calls, start=1):
            print(
                f"крок {number}: секунд {call.get('seconds')}; токени вхід {call.get('tokens_in')}, вихід "
                f"{call.get('tokens_out')}, роздуми {call.get('tokens_thought')}; інструменти "
                f"{', '.join(call.get('tools') or []) or '—'}"
            )
        total_in = sum(int(call.get("tokens_in") or 0) for call in calls)
        total_out = sum(int(call.get("tokens_out") or 0) for call in calls)
        total_thought = sum(int(call.get("tokens_thought") or 0) for call in calls)
        print(f"кроків: {len(calls)}; токени разом: вхід {total_in}, вихід {total_out}, роздуми {total_thought}")
        print(f"секунди ходу: {line.get('seconds')}")
    _print_log(logged)


def _with_turn_ids(args: argparse.Namespace, path: str, body: Any) -> tuple[str, Any, str, str]:
    """Id розмови й ходу (`--talk`, `--turn`, без них — нові випадкові): у GET і з `--file` — параметрами запиту, як
    шле екран (картка 22), у POST — полями тіла (якщо тіло — JSON-об'єкт або його немає). Повертає й самі id."""
    talk = args.talk or _new_id("call")
    turn_id = args.turn or _new_id("call")
    print(f"розмова: {talk}; хід: {turn_id}")
    if args.method.upper() == "GET" or args.file is not None:
        parts = urllib.parse.urlsplit(path)
        query = urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
        query = [(key, value) for key, value in query if key not in ("talk", "turn")]
        query += [("talk", talk), ("turn", turn_id)]
        return urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(query))), body, talk, turn_id
    if body is None:
        body = {}
    if isinstance(body, dict):
        body = {**body, "talk": talk, "turn": turn_id}
    return path, body, talk, turn_id


def _call(args: argparse.Namespace) -> int:
    """Справжній сервер у цьому процесі й один справжній HTTP-запит без переходу за 302; з `--signed` — з cookie
    акаунта власника. Id розмови й ходу — з `--talk` і `--turn` або нові. Код 0 — сервер відповів будь-яким
    кодом. Рядки журналу сервера друкуються без id акаунта. З `--file` (картка 22) тіло — байти файла, `Content-Type`
    — за розширенням, `talk` і `turn` — параметри адреси, як шле екран; друкує, як `mm file`: id, вид, розмір, папка
    чи питання (так/ні), без тексту, опису й назви папки."""
    parsed: Any = None
    if args.body is not None and args.file is not None:
        print("відмова: ТІЛО і --file разом не вживаються")
        return 1
    if args.body is not None:
        try:
            parsed = json.loads(args.body)
        except ValueError:
            print("ТІЛО не JSON")
            return 1
    if args.file is not None and not args.turn:
        args.turn = _new_id("call")
    path, parsed, talk, turn_id = _with_turn_ids(args, args.path, parsed)
    body = None if parsed is None else json.dumps(parsed, ensure_ascii=False).encode("utf-8")
    content_type = "application/json"
    if args.file is not None:
        try:
            body = args.file.read_bytes()
        except OSError as error:
            print(f"відмова: файл не прочитано ({type(error).__name__})")
            return 1
        content_type = _mime_of(args.file)
        print(f"файл: {args.file.name}; байтів {len(body)}; тип {content_type}")
    cookie = None
    email = None
    sub = None
    then: tuple[smoke.Answer, list[dict[str, Any]]] | None = None
    try:
        if args.signed:
            found = dev_account(args.profile)
            if isinstance(found, str):
                print(f"відмова: {found}")
                return 1
            sub, email = found
            refused = _call_refused(Account(sub), args.method.upper(), path, body)
            if refused:
                print(f"відмова: {refused}, нічого не надіслано")
                return 1
            cookie = session.issue_session(sub, email, datetime.now(UTC))
            print("cookie: акаунт власника в dev-базі (значення не друкується)")
        with smoke.local_server() as base_url:
            request = functools.partial(
                smoke.fetch, base_url, args.method.upper(), path, body=body, cookie=cookie, content_type=content_type
            )
            answer, logged = _with_server_log(request)
            if args.then is not None:
                then_method, then_path = args.then
                then_request = functools.partial(smoke.fetch, base_url, then_method.upper(), then_path, cookie=cookie)
                then = _with_server_log(then_request)
            if args.file is not None and urllib.parse.urlsplit(path).path != HEAR_PATH:
                _print_file_answer(answer, logged, None if sub is None else Account(sub), args.turn)
                return 0
        talk_tools, spoke = _talk_seen(Account(sub), talk, turn_id) if sub is not None else (set(), True)
    except config.ConfigRefused as refused:
        print(f"відмова: {refused}")
        return 1
    except api_exceptions.GoogleAPICallError as error:
        # повідомлення Firestore може містити шлях документа з id акаунта — лише вид і код
        print(f"Firestore: {type(error).__name__} ({error.code})")
        return 1
    except auth_exceptions.GoogleAuthError as error:
        print(f"облікові дані: {type(error).__name__}")
        return 1
    except smoke.NoAnswer as error:
        print(f"сервер не відповів: {error}")
        return 1
    _print_answer(answer, logged, email, turn_id, talk_tools, spoke)
    if then is not None:
        print(f"далі: {args.then[0].upper()} {args.then[1]} з тією самою cookie")
        then_query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(args.then[1]).query))
        _print_answer(*then, email, then_query.get("turn"), talk_tools)
    return 0


PRESS_PATH = "/api/press"
SAY_PATH = "/api/say"


def _call_refused(account: Account, method: str, path: str, body: bytes | None) -> str | None:
    """Причина відмови `mm call` до запиту (картка 36г, 2.13 «Запобіжник міток»): `POST /api/press` з `"action":
    "yes"` — `_press_refused` за `item`; `POST /api/say`, чий `text` цілком є словом згоди під живим питанням
    розмови `talk`, — `_consent_refused`, як у `mm say`. Тіло — те, що піде на сервер (і з `--file`)."""
    route = urllib.parse.urlsplit(path).path
    if method != "POST" or route not in (PRESS_PATH, SAY_PATH) or not body:
        return None
    try:
        sent = json.loads(body)
    except ValueError:
        return None
    if not isinstance(sent, dict):
        return None
    if route == PRESS_PATH and sent.get("action") == "yes":
        return _press_refused(account, str(sent.get("item") or ""))
    if route == SAY_PATH and isinstance(sent.get("text"), str):
        refused = _consent_refused(account, str(sent.get("talk") or ""), sent["text"])
        return None if refused is None else f"слово згоди під живим питанням, {refused}"
    return None


def _print_answer(
    answer: smoke.Answer,
    logged: list[dict[str, Any]],
    email: str | None,
    turn_id: str | None,
    talk_tools: set[str],
    model_spoke: bool = True,
) -> None:
    """Код, `Location`, `Cache-Control`, `Set-Cookie` без значень, тіло й журнал сервера. Адреса акаунта власника
    в тілі (питання «Вийти з акаунта …?», картка 10) друкується як «АДРЕСА». `turn_id`, `talk_tools`, `model_spoke`
    — для тексту моделі в `_print_json` (картка 36г)."""
    print(f"код: {answer.status}")
    print(f"Location: {answer.header('Location')}")
    print(f"Cache-Control: {answer.header('Cache-Control')}")
    if answer.headers.get("X-Parts") is not None:
        print(f"X-Parts: {answer.headers.get('X-Parts')}")
    for line in answer.headers.get_all("Set-Cookie") or []:
        name, _, rest = line.partition("=")
        attributes = [part.strip() for part in rest.split(";")[1:]]
        print(f"Set-Cookie: {name.strip()}; {'; '.join(attributes)}")
    content_type = answer.header("Content-Type")
    plain = content_type.split(";", 1)[0].strip().lower()
    body = answer.body
    if email and plain in ("application/json", "text/html", "text/plain"):
        body = body.replace(email.encode("utf-8"), "АДРЕСА".encode())
    if plain == "application/json":
        used = {str(name) for line in logged if line.get("event") == "turn" for name in line.get("tools") or []}
        _print_json(body, used, turn_id, talk_tools, model_spoke)
    elif plain.startswith("text/") or not body:
        print("тіло:")
        print(body.decode("utf-8", errors="replace"))
    else:
        # двійкове тіло (оригінал файла, картка 20) — лише тип і кількість байтів, не вміст
        print(f"тіло: двійкове; Content-Type {content_type}; байтів {len(body)}")
    _print_log(logged)


def _print_file_answer(
    answer: smoke.Answer, logged: list[dict[str, Any]], account: Account | None, material_id: str
) -> None:
    """Відповідь `mm call --file` без змісту: код; відповідь ходу — id, вид, стан, дії й довжина тексту кожного
    елемента (у ньому назва папки чи слова моделі про файл власника), `live`; збій — вид і довжина тексту; з
    `--signed` — матеріал, як друкує `mm file` (`_material_shown`); журнал сервера без id акаунта."""
    print(f"код: {answer.status}")
    try:
        parsed = json.loads(answer.body) if answer.body else None
    except ValueError:
        parsed = None
    if isinstance(parsed, dict) and isinstance(parsed.get("items"), list):
        print("тіло: відповідь ходу")
        for item in parsed["items"]:
            if not isinstance(item, dict):
                continue
            actions = ", ".join(str(action.get("label")) for action in item.get("actions") or []) or "—"
            print(f"елемент: id {item.get('id')}; kind {item.get('kind')}; state {item.get('state')}; дії {actions}")
            print(f"  довжина тексту: {len(str(item.get('text', '')))}")
        print(f"live: {parsed.get('live')}")
    elif isinstance(parsed, dict) and isinstance(parsed.get("error"), dict):
        error = parsed["error"]
        print(f"тіло: збій {error.get('kind')}; довжина тексту {len(str(error.get('text', '')))}")
    elif isinstance(parsed, dict) and parsed.get("busy"):
        print("тіло: ще записую (busy)")
    else:
        print(f"тіло: тип {answer.header('Content-Type')}; байтів {len(answer.body)}")
    if account is not None:
        _material_shown(account, material_id)
    _print_log(logged)


def _print_json(
    body: bytes, used: set[str], turn_id: str | None, talk_tools: set[str], model_spoke: bool = True
) -> None:
    """JSON-тіло: відповідь ходу `{items, live}` чи один елемент (`GET /api/card`) — через `_print_items` (описи
    файлів у рядках `d:…` лише довжиною); інше — як є. `used` — інструменти ходу з рядків `turn` перехопленого
    журналу сервера, як у `_say` (картка 36в), `talk_tools` — виклики моделі в усіх ходах розмови з dev-бази
    (картка 36г): текст моделі (елемент з id ходу `turn_id`) — лише довжиною поруч з карткою, вибором чи документом
    або після `FILE_TOOLS` чи `PLANS_TOOLS` у цьому чи раніших ходах; після `propose_changes` назви в лапках —
    `_quotes_shown`."""
    try:
        parsed = json.loads(body)
    except ValueError:
        print("тіло: не JSON")
        return
    if isinstance(parsed, dict) and isinstance(parsed.get("items"), list):
        print("тіло: відповідь ходу")
        kinds = {str(item.get("kind")) for item in parsed["items"] if isinstance(item, dict)}
        _print_items(
            parsed["items"],
            turn_id,
            model_text_hidden=bool(kinds & {"card", "choice", "document"})
            or bool((used | talk_tools) & (FILE_TOOLS | PLANS_TOOLS)),
            quotes_masked="propose_changes" in used,
            model_spoke=model_spoke,
        )
        print(f"live: {parsed.get('live')}")
    elif isinstance(parsed, dict) and "kind" in parsed:
        print("тіло: елемент")
        _print_items([parsed], None, model_text_hidden=True)
    else:
        print("тіло:")
        print(json.dumps(parsed, ensure_ascii=False))


def _phrases(args: argparse.Namespace) -> int:
    """`mm phrases`: без `--talk` — лише K, скільки розмов у наборі; з `--talk N` — прогін розмови N за акаунт
    власника в dev-базі (картка 14а). Ні фраз, ні відповідей не друкує."""
    try:
        talks = phrases.load()
    except FileNotFoundError:
        print("набору справжніх розмов немає")
        return 1
    except phrases.BadDataset as bad:
        print(f"набір не тієї форми: {bad}")
        return 1
    if args.talk is None:
        print(len(talks))
        return 0
    if args.talk < 1 or args.talk > len(talks):
        print(f"розмови {args.talk} немає, усього {len(talks)}")
        return 1
    try:
        found = dev_account(args.profile)
        if isinstance(found, str):
            print(f"відмова: {found}")
            return 1
        return phrases.run(Account(found[0]), args.talk, talks[args.talk - 1])
    except config.ConfigRefused as refused:
        print(f"відмова: {refused}")
        return 1
    except api_exceptions.GoogleAPICallError as error:
        # повідомлення Firestore може містити шлях документа з id акаунта — лише вид і код
        print(f"Firestore: {type(error).__name__} ({error.code})")
        return 1
    except auth_exceptions.GoogleAuthError as error:
        print(f"облікові дані: {type(error).__name__}")
        return 1


def _speak(args: argparse.Namespace) -> int:
    """`mm speak` (картка 29; 2.10 «Справжній запуск», 9.2 П4): першим рядком — скільки голосів `uk-UA` дає
    `list_voices` цього endpoint і чи є серед них голос налаштувань; далі функціями `voice/speak.py` пише
    `ТЕКА/part-1.ogg`, `part-2.ogg`… і на частину друкує знаки, байти, секунди відповіді сервісу й секунди звуку."""
    try:
        settings = config.load()
        listed = speak.client().list_voices(language_code=speak.LANGUAGE, timeout=settings.call_timeout_s)
    except config.ConfigRefused as refused:
        print(f"відмова: {refused}")
        return 1
    except (api_exceptions.GoogleAPICallError, api_exceptions.RetryError, auth_exceptions.GoogleAuthError) as error:
        print(f"list_voices: {type(error).__name__}")
        return 1
    names = [voice.name for voice in listed.voices]
    has_voice = any(name == settings.voice or name.endswith(f"-{settings.voice}") for name in names)
    print(
        f"голосів {speak.LANGUAGE} на {settings.tts_endpoint}: {len(names)}; "
        f"голос {settings.voice}: {'є' if has_voice else 'немає'}"
    )
    found = speak.parts(" ".join(args.text))
    print(f"частин: {len(found)}; модель {config.MODEL_SPEAK}; OGG_OPUS")
    args.out.mkdir(parents=True, exist_ok=True)
    for index, part in enumerate(found):
        deadline = datetime.now(UTC) + timedelta(seconds=settings.request_timeout_s)
        started = time.monotonic()
        try:
            audio, count = speak.speak(" ".join(args.text), index, deadline)
        except errors.Failure as failure:
            print(f"частина {index + 1}: збій {type(failure).__name__} ({failure})")
            return 1
        took = time.monotonic() - started
        target = args.out / f"part-{index + 1}.ogg"
        target.write_bytes(audio)
        print(
            f"частина {index + 1}/{count}: знаків {len(part)}; байтів {len(audio)}; відповідь {took:.1f} с; "
            f"звук {_ogg_seconds(audio):.1f} с; {target}"
        )
    return 0


def _hear(args: argparse.Namespace) -> int:
    """`mm hear ФАЙЛ` (картка 30; 2.10 «Справжній запуск», 9.2 П4): тип — за розширенням (`.ogg` — `audio/ogg`,
    `.webm` — `audio/webm`, інше — `application/octet-stream`); функцією `voice/hear.py`, що й `POST /api/hear`,
    друкує розпізнаний текст і секунди. Відмова `BadFile` — її причина, секунди й чи кликали модель (перед моделлю
    стоїть лише `hear.accepted`). Записи — синтезовані (`mm speak`, `poc/out/`)."""
    try:
        audio = args.file.read_bytes()
    except OSError as error:
        print(f"відмова: файл не прочитано ({type(error).__name__})")
        return 1
    mime = AUDIO_TYPES.get(args.file.suffix.lower(), "application/octet-stream")
    print(f"файл: {args.file.name}; байтів {len(audio)}; тип {mime}")
    started = time.monotonic()
    try:
        settings = config.load()
        print(f"модель: {settings.model_hear}; thinking_level low; temperature 0")
        deadline = datetime.now(UTC) + timedelta(seconds=settings.request_timeout_s)
        started = time.monotonic()
        text = hear.hear(audio, mime, deadline)
    except config.ConfigRefused as refused:
        print(f"відмова: {refused}")
        return 1
    except errors.BadFile as bad:
        took = time.monotonic() - started
        try:
            hear.accepted(audio, mime)
            called = "кликали — модель нічого не почула"
        except errors.BadFile:
            called = "не кликали"
        print(f"відмова: BadFile {bad.reason}; моделі {called}; секунди {took:.2f}")
        return 1
    except errors.Failure as failure:
        print(f"збій: {type(failure).__name__} ({failure}); секунди {time.monotonic() - started:.2f}")
        return 1
    took = time.monotonic() - started
    print(f"текст ({len(text)} знаків): {text}")
    print(f"секунди розпізнавання: {took:.2f}")
    return 0


def _ogg_seconds(audio: bytes) -> float:
    """Тривалість OGG Opus: позиція останньої сторінки мінус pre-skip з `OpusHead`, на 48 кГц; не OGG — 0."""
    last = audio.rfind(b"OggS")
    head = audio.find(b"OpusHead")
    if last < 0 or head < 0 or len(audio) < last + 14 or len(audio) < head + 12:
        return 0.0
    granule = int.from_bytes(audio[last + 6 : last + 14], "little")
    pre_skip = int.from_bytes(audio[head + 10 : head + 12], "little")
    return max(granule - pre_skip, 0) / 48000


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="mm", description="Пульт «Маминої пам'яті»: профіль зі змінної MM_PROFILE, без неї deploy/dev.toml"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    about = commands.add_parser("about", help="чинні назви (база, бакет, регіон, моделі, голос) і чотири відмови")
    about.add_argument(
        "--ready", action="store_true", help="ще й чи справжні dev-база, бакет і секрети відповідають (без значень)"
    )
    about.set_defaults(run=_about)
    store = commands.add_parser("store", help="Сховище: проби справжнього Firestore і dev-бакета")
    store_commands = store.add_subparsers(dest="store_command", required=True)
    probe = store_commands.add_parser(
        "probe", help="запис, читання, транзакція й видалення під accounts/probe-МІТКА/ у dev-базі"
    )
    probe.add_argument("--clean", action="store_true", help="видалити все під accounts/probe-* і сказати, скільки")
    probe.add_argument(
        "--file", type=Path, help="справжній файл у dev-бакеті під probe-МІТКА/: put, open_own, дві відмови, прибрати"
    )
    probe.add_argument("--keep", action="store_true", help="з --file: лишити файл і надрукувати його id і gs_uri")
    probe.set_defaults(run=_store_probe)
    model = commands.add_parser("model", help="Моделі: справжній Gemini у Vertex AI eu")
    model_commands = model.add_subparsers(dest="model_command", required=True)
    ask = model_commands.add_parser(
        "ask", help="один крок моделі розмови з однією фразою: модель, секунди, токени, текст відповіді"
    )
    ask.add_argument("phrase", metavar="ФРАЗА", nargs="+", help="власна фраза з міткою запуску; слова — через пробіл")
    ask.set_defaults(run=_model_ask)
    read = model_commands.add_parser(
        "read",
        help="файл у dev-бакет під probe-МІТКА/, читання й опис моделлю читання, прибрати; текст і опис — "
        "лише для файлів з poc/out/",
    )
    read.add_argument("file", type=Path, metavar="ФАЙЛ")
    read.set_defaults(run=_model_read)
    inspect_command = commands.add_parser(
        "inspect", help="форми даних: числа, назви полів, типи, значення з нинішнього набору — без змісту; лише читає"
    )
    inspect_command.add_argument(
        "--turns",
        action="store_true",
        help="замість форм — числа ходів: види, секунди p50 і p90, стани, збої за видом, виклики й токени, "
        "рядок на день, прострочені expire_at; лише читає, без змісту",
    )
    inspect_command.set_defaults(run=_inspect)
    turns_command = commands.add_parser("turns", help="Ходи розмов: вивантаження однієї розмови для розбору скарги")
    turns_commands = turns_command.add_subparsers(dest="turns_command", required=True)
    turns_export = turns_commands.add_parser("export", help=TURNS_EXPORT_HELP, description=TURNS_EXPORT_HELP)
    turns_export.add_argument("--talk", metavar="Т", required=True, help="id розмови")
    turns_export.add_argument(
        "--out", metavar="ФАЙЛ", type=Path, required=True, help="куди писати: поза текою проєкту або в .cache/"
    )
    turns_export.set_defaults(run=_turns_export)
    words = commands.add_parser("words", help="чи немає в текстах для мами жодного рядка зі списку заборонених")
    words.add_argument("--list", action="store_true", help="ще й усі тексти й списки слів з джерелами")
    words.add_argument(
        "--out", metavar="ФАЙЛ", type=Path, help="з `--list`: перелік текстів із джерелами — у файл, а не на екран"
    )
    words.set_defaults(run=_words)
    clock_command = commands.add_parser("clock", help="«зараз» і таблиця днів на 8 днів у поясі [ops] zone профілю")
    clock_command.set_defaults(run=_clock)
    signin = commands.add_parser("signin", help="Вхід: перевірка cookie на dev-ключі й dev-базі, проба повернення")
    signin_commands = signin.add_subparsers(dest="signin_command", required=True)
    accepts = signin_commands.add_parser(
        "accepts", help="«приймаю» чи «відмова: підпис / вік / вихід» для значення cookie mm_session"
    )
    accepts.add_argument("cookie", metavar="КУКА", help="значення cookie mm_session (не друкується)")
    accepts.set_defaults(run=_signin_accepts)
    signin_probe = signin_commands.add_parser(
        "probe",
        help="справжній сервер: /auth/login, тоді /auth/callback з невиданим кодом (відповідає справжній Google) "
        "і з чужим state; коди, тексти сторінок, відповідь Google",
    )
    signin_probe.set_defaults(run=_signin_probe)
    whoami = commands.add_parser(
        "whoami", help="«діє за акаунт власника» — акаунт у dev-базі й справжнє оновлення доступу Google; або причина"
    )
    whoami.set_defaults(run=_whoami)
    smoke_command = commands.add_parser("smoke", help="відповіді сервера без входу: коди, Location, кеш, тип")
    where = smoke_command.add_mutually_exclusive_group(required=True)
    where.add_argument("--local", action="store_true", help="свій сервер на вільному порту localhost у цьому процесі")
    where.add_argument("--at", metavar="АДРЕСА", help="викладена адреса; dev — BASE_URL профілю")
    smoke_command.set_defaults(run=_smoke)
    call = commands.add_parser(
        "call", help="справжній сервер у цьому процесі й один HTTP-запит без переходу за 302; cookie не друкує"
    )
    call.add_argument("method", metavar="МЕТОД")
    call.add_argument("path", metavar="ШЛЯХ")
    call.add_argument("body", metavar="ТІЛО", nargs="?", help="JSON")
    call.add_argument("--signed", action="store_true", help="з cookie акаунта власника в dev-базі")
    call.add_argument("--talk", metavar="Т", help="id розмови; без нього — новий випадковий")
    call.add_argument("--turn", metavar="ХІД", help="id ходу; без нього — новий випадковий")
    call.add_argument(
        "--then",
        nargs=2,
        metavar=("МЕТОД", "ШЛЯХ"),
        help="другий запит до того самого сервера з тією самою cookie (картка 10: вихід, тоді GET /)",
    )
    call.add_argument(
        "--file",
        type=Path,
        metavar="ФАЙЛ",
        help="тіло — байти файла, Content-Type за розширенням, talk і turn — параметри адреси, як шле екран "
        "(картка 22); друкує id, вид, розмір, папка чи питання — без тексту, опису й назви папки",
    )
    call.set_defaults(run=_call)
    open_command = commands.add_parser(
        "open",
        help="хід open нової розмови для акаунта власника в dev-базі: вид, стан, перший рядок, live, секунди",
    )
    open_command.set_defaults(run=_open)
    say_command = commands.add_parser(
        "say",
        help="хід say для акаунта власника в dev-базі: справжня модель, кроки, інструменти, секунди, токени, елементи",
    )
    say_command.add_argument(
        "phrase", metavar="ФРАЗА", nargs="+", help="власна фраза з міткою запуску; слова — через пробіл"
    )
    say_command.add_argument("--talk", metavar="Т", help="id розмови; без нього — нова розмова")
    say_command.add_argument("--turn", metavar="Т1", help="id ходу; без нього — новий випадковий")
    say_command.add_argument(
        "--shown",
        metavar="П",
        help="останнє живе питання на екрані (id чи m:…), none — екран живого питання не показав; без нього — живе "
        "питання розмови",
    )
    say_command.add_argument(
        "--step",
        type=_step_arg,
        metavar="N",
        help="крок питання, який бачив екран; без нього — нинішній крок (для m:… — відбиток)",
    )
    say_command.add_argument(
        "--call-s",
        type=_seconds_arg,
        metavar="N",
        help="межа першої спроби кожного виклику моделі, с (ціле ≥ 1); без нього — CALL_TIMEOUT_S",
    )
    say_command.add_argument(
        "--turn-s", type=_seconds_arg, metavar="N", help="дедлайн ходу, с (ціле ≥ 1); без нього — як у Сервера"
    )
    say_command.set_defaults(run=_say)
    press_command = commands.add_parser(
        "press",
        help="хід press для акаунта власника в dev-базі: натиск кнопки питання; yes — лише коли кожен рядок питання "
        "з міткою запуску",
    )
    press_command.add_argument(
        "item",
        metavar="П",
        help="id питання з виводу mm say чи mm open (і m:…), рядка файла d:… або рядка задачі з картки «Задачі в "
        "списку»",
    )
    press_command.add_argument(
        "action",
        metavar="ДІЯ",
        help="yes чи no; для m:… — ще skip; для d:… — show; для рядка задачі — done (✓) чи delete (✗): лише питання",
    )
    press_command.add_argument(
        "--talk",
        metavar="Т",
        help="id розмови, у якій показано питання; без нього — нова розмова (питання m:… до розмови не прив'язане)",
    )
    press_command.add_argument("--turn", metavar="ХІД", help="id ходу; без нього — новий випадковий")
    press_command.add_argument(
        "--step",
        type=_step_arg,
        metavar="N",
        help="крок намальованого питання, як шле екран; без нього — нинішній крок (для m:… — відбиток)",
    )
    press_command.set_defaults(run=_press)
    file_command = commands.add_parser(
        "file",
        help="хід file для акаунта власника в dev-базі: внесення фото чи файла, справжня модель; текст і опис — лише "
        "для файлів з poc/out/",
    )
    file_command.add_argument("file", type=Path, metavar="ФАЙЛ")
    file_command.add_argument("--talk", metavar="Т", help="id розмови; без нього — file-<id ходу>")
    file_command.add_argument("--turn", metavar="Т1", help="id ходу (він же id матеріалу); без нього — новий")
    file_command.set_defaults(run=_file)
    plans_command = commands.add_parser(
        "plans", help="Календар і задачі власника: читання; проби запису лише записами з міткою запуску"
    )
    plans_commands = plans_command.add_subparsers(dest="plans_command", required=True)
    plans_list = plans_commands.add_parser(
        "list",
        help="пояс календаря, події від сьогоднішньої півночі на N днів і відкриті задачі власника; назви й id — "
        "лише з міткою запуску, решта — рядком і числом",
    )
    plans_list.add_argument("--days", type=int, default=7, metavar="N", help="скільки днів подій; без нього — 7")
    plans_list.set_defaults(run=_plans_list)
    plans_probe = plans_commands.add_parser(
        "probe",
        help="справжні відповіді Google на запис, повтор, зміну, видалення події, входження серії, задачі й списку "
        "задач з міткою запуску (П19 — лише коди, довжини, так/ні й числа); прибирає за собою",
    )
    plans_probe.add_argument("--mark", metavar="МІТКА", help="мітка запуску (mm і 6 hex); без неї — випадкова")
    plans_probe.add_argument(
        "--keep",
        action="store_true",
        help="лишити подію, задачу, серію і список «МІТКА проба» з двома задачами; id і час",
    )
    plans_probe.add_argument(
        "--clean",
        metavar="МІТКА",
        help="видалити події, серії й задачі з цією міткою в назві і списки, чия назва нею починається",
    )
    plans_probe.add_argument("--sweep", action="store_true", help="те саме для будь-якої мітки формату mm і 6 hex")
    plans_probe.set_defaults(run=_plans_probe)
    phrases_command = commands.add_parser(
        "phrases",
        help="справжні розмови набору: без --talk — лише скільки їх; з --talk N — фрази розмови N по одній у нову "
        "розмову акаунта власника в dev-базі, лише числа; «Так» не натискає, прибирає за собою",
    )
    phrases_command.add_argument("--talk", type=int, metavar="N", help="номер розмови в наборі, з 1")
    phrases_command.set_defaults(run=_phrases)
    speak_command = commands.add_parser(
        "speak",
        help="Голос: голоси uk-UA на endpoint налаштувань, тоді справжній звук тексту частинами в ТЕКА/part-N.ogg; "
        "знаки, байти, секунди на частину",
    )
    speak_command.add_argument("text", metavar="ТЕКСТ", nargs="+", help="власний текст з міткою; слова — через пробіл")
    speak_command.add_argument("--out", type=Path, required=True, metavar="ТЕКА", help="куди писати частини")
    speak_command.set_defaults(run=_speak)
    hear_command = commands.add_parser(
        "hear",
        help="Голос: справжнє розпізнавання запису (.ogg чи .webm) тією самою функцією, що POST /api/hear; текст і "
        "секунди",
    )
    hear_command.add_argument("file", type=Path, metavar="ФАЙЛ", help="запис: власний (mm speak) чи з poc/out/")
    hear_command.set_defaults(run=_hear)
    args = parser.parse_args()
    profile = _profile()
    args.profile = profile
    args.production = _is_production(profile)
    args.secrets = {}
    if args.production:
        if args.command not in ("inspect", "turns"):
            print("відмова: продукційний профіль — лише mm inspect і mm turns export")
            sys.exit(1)
        sys.exit(args.run(args))
    _apply_env(profile)
    if args.command not in ("inspect", "turns", "words", "clock", "speak", "hear") and not (
        args.command == "about" and not args.ready
    ):
        args.secrets = _apply_secrets(profile)
    sys.exit(args.run(args))
