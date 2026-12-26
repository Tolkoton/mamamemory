"""Запити сторінок: `GET /`, `/manifest.webmanifest`, `/static/{name}`, `/privacy`; вхід і вихід —
`GET /auth/login`, `/auth/callback`, `/auth/signed-out`, `POST /auth/logout`; хід відкриття — `GET /api/open`
(картка 09: 2.7, 4.1 крок 3, 4.9 пункт 1); сказане — `POST /api/say` (картка 13: 2.7, 2.11 «Запити»); натиск — `POST /api/press` (картка 16: 2.6, 2.11
«Запити»); фото чи файл — `POST /api/file` (картка 19: 2.11 «Запити», «Химери Cloud Run» — тіло ≤ 32 MiB, 4.5;
основа — `_upload`, `_body_at_most` у `src/mamamemory/http/app.py` гілки `backup/before-rewrite-2026-12-17`);
оригінал файла — `GET /api/files/{id}` і чинний стан елемента — `GET /api/card` (картка 20: 2.11 «Запити», 4.7
кроки 2–3, «Хід і відповідь»; docs/essence.md — E-59, E-60); `GET /api/card?id=sign_out` — питання вікна «Вийти»
з адресою з cookie (картка 10: 2.12, J-4 S5); звук частини тексту — `POST /api/speak` (картка 29: 2.10, 2.11);
текст запису голосу — `POST /api/hear` (картка 30: 2.10, 2.11; основа — `_transcribe`, `_body_up_to`). Крок
натиснутого питання `step` і останнє живе питання на екрані `shown` (картка 36и: 2.11 «Запити», 4.2 кроки 2 і 5, 4.9
п. 1, 9.1 ризик 23).

Джерело: docs/architecture.md — 2.11 «Сервер» («Запити»), 2.3 «Вхід — `signin`», 3.1 (`private/sign_out`, абзац
«Cookie»), 4.1 (кроки 1–2, 4), «Спільні домовленості» («Журнал»), 9.1 ризик 21; docs/essence.md — E-01…E-06,
урок 33; docs/journeys/J-4-uviity-i-vyity.md (S2–S4, S6–S8, відхилення 2a–2c, 3a); основа — `_shell`,
`_renew_session`, `_set_cookie`, `_manifest`, `_privacy`, `_login`, `_callback`, `_logout`, `_signed_out`,
`_sign_in_failed` у `src/mamamemory/http/app.py` гілки `backup/before-rewrite-2026-12-17`. Manifest і значки — ті
самі файли й адреси, що в живій ревізії (значок на маминому телефоні). Вихід токена в Google не відкликає.

Сесію перевіряє middleware ще до маршрутизації і кладе в `request.state.session` (`SessionClaims` або причина
відмови).
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse

from mamamemory.base import log, texts
from mamamemory.base.config import Settings
from mamamemory.folders import intake, listing
from mamamemory.gate import consent
from mamamemory.signin import oauth, pages, session
from mamamemory.store.account import Account
from mamamemory.talk import loop, turn
from mamamemory.voice import hear, speak

WEB = Path(__file__).resolve().parents[1] / "web"
WEB_STATIC = WEB / "static"
TO_LOGIN = pages.TO_LOGIN
SIGNED_OUT = "/auth/signed-out"
LOGIN_COOKIE_S = 34560000
"""Межа браузера 400 днів для `mm_login`: «задовго» видно будь-коли, вік входу перевіряє сервер (як у живій
ревізії)."""
_FROM_WEB = (".js", ".css")
_TYPES = {".js": "text/javascript", ".css": "text/css"}
SIGN_OUT_ID = "sign_out"
"""Id питання вікна «Вийти» в `GET /api/card` (картка 10)."""

router = APIRouter()


@router.get("/")
def screen(request: Request) -> Response:
    """Без сесії — 302 на вхід; із сесією — Екран і, якщо cookie старша за добу, вона ж наново."""
    claims = request.state.session
    if not isinstance(claims, session.SessionClaims):
        return RedirectResponse(TO_LOGIN, status_code=302)
    response = FileResponse(WEB / "index.html", media_type="text/html")
    renewed = session.renew_session(claims, datetime.now(UTC))
    if renewed is not None:
        settings: Settings = request.app.state.settings
        _set_cookie(response, session.SESSION_COOKIE, renewed, settings.session_max_age_s)
    return response


@router.get("/auth/login")
def login(request: Request) -> Response:
    """302 на Google; `mm_login` несе `state`, `verifier` і чи це вхід після виходу (`again=1`)."""
    again = request.query_params.get("again") == "1"
    url, state, verifier = oauth.login_url(again)
    response = RedirectResponse(url, status_code=302)
    value = session.issue_login(state, verifier, datetime.now(UTC), again)
    _set_cookie(response, session.LOGIN_COOKIE, value, LOGIN_COOKIE_S)
    return response


@router.get("/auth/callback")
def callback(request: Request) -> Response:
    """Повернення з Google, перший рядок згори: скасовано; помилка Google чи без коду; немає `mm_login` (чинна
    сесія — на головну); задовго; чужий `state` (без запиту до Google); обмін і перевірки. Вдалося — `mm_session`,
    `mm_login` знято, 302 на `/`. `mm_login` з `state` іншої спроби лишається."""
    params = request.query_params
    now = datetime.now(UTC)
    login_claims = session.read_login(request.cookies.get(session.LOGIN_COOKIE))
    another_attempt = login_claims is not None and login_claims.state != params.get("state")
    if params.get("error") == "access_denied":
        return _sign_in_failed(
            request, pages.CANCELLED, "SignInCancelled", keep_login=another_attempt, google="access_denied"
        )
    if params.get("error") or not params.get("code"):
        return _sign_in_failed(
            request, pages.FAILED, "SignInError", keep_login=another_attempt, google=params.get("error")
        )
    if login_claims is None:
        if isinstance(request.state.session, session.SessionClaims):
            return RedirectResponse("/", status_code=302)
        return _sign_in_failed(request, pages.FAILED, "NotSignedIn")
    if login_claims.too_old(now):
        return _sign_in_failed(request, pages.SLOW, "LoginTooSlow")
    if params.get("state") != login_claims.state:
        return _sign_in_failed(request, pages.FAILED, "OAuthStateMismatch", keep_login=True)
    try:
        sub, email = oauth.finish_login(params["code"], login_claims.verifier)
    except oauth.MissingScopes:
        return _sign_in_failed(request, pages.SCOPES, "MissingScopes")
    except oauth.GoogleRefused as refused:
        return _sign_in_failed(request, pages.FAILED, "GoogleRefused", google=refused.error)
    except oauth.LoginFailed as failed:
        return _sign_in_failed(request, pages.FAILED, failed.kind)
    response = RedirectResponse("/", status_code=302)
    settings: Settings = request.app.state.settings
    _set_cookie(response, session.SESSION_COOKIE, session.issue_session(sub, email, now), settings.session_max_age_s)
    _delete_cookie(response, session.LOGIN_COOKIE)
    return response


@router.post("/auth/logout")
def logout(request: Request) -> Response:
    """Чинна сесія — час виходу акаунта (гасить усі раніше видані cookie); cookie сесії знято, коли запит її
    приніс; 303 на сторінку після виходу. Токена в Google не відкликає."""
    response = RedirectResponse(SIGNED_OUT, status_code=303)
    if request.cookies.get(session.SESSION_COOKIE) is None:
        return response
    claims = request.state.session
    if isinstance(claims, session.SessionClaims):
        session.sign_out(Account(claims.sub), datetime.now(UTC))
    _delete_cookie(response, session.SESSION_COOKIE)
    return response


@router.get("/auth/signed-out")
def signed_out() -> Response:
    return HTMLResponse(pages.signed_out_page(), headers=pages.HEADERS)


@router.get("/api/open")
def open_talk(request: Request) -> Response:
    """Хід `open` для акаунта сесії: `{items, live}`; інший хід цієї розмови ще йде — 409 і `{"busy": true}`;
    id розмови чи ходу не той — 400 без тіла."""
    claims: session.SessionClaims = request.state.session
    params = request.query_params
    try:
        answer = turn.open_talk(Account(claims.sub), params.get("talk") or "", params.get("turn") or "")
    except turn.BadId as bad:
        log.event("error", kind="BadId", path=request.url.path, status=400, field=str(bad))
        return Response(status_code=400)
    except turn.Busy:
        return JSONResponse({"busy": True}, status_code=409)
    return JSONResponse(answer)


@router.post("/api/say")
async def say(request: Request) -> Response:
    """Хід `say` для акаунта сесії: тіло `{talk, turn, text}` → `{items, live}`; інший хід цієї розмови ще йде —
    409 і `{"busy": true}`; id не той, тіло не JSON-об'єкт чи порожній текст — 400 без тіла. Дедлайни виклику
    моделі й ходу — з `Deadlines` застосунку (картка 13). `shown` — останнє живе питання на екрані (картка 36и;
    2.11 «Запити»): немає чи `null` — як досі; `{question: рядок чи null, step: ціле ≥ 0 чи null}` — до Згоди;
    інший вид — 400 `BadBody`."""
    claims: session.SessionClaims = request.state.session
    try:
        body = await request.json()
    except ValueError:
        body = None
    text = body.get("text") if isinstance(body, dict) else None
    shown_ok, shown = _shown(body.get("shown")) if isinstance(body, dict) else (False, None)
    if not isinstance(body, dict) or not isinstance(text, str) or not text.strip() or not shown_ok:
        log.event("error", kind="BadBody", path=request.url.path, status=400)
        return Response(status_code=400)
    deadlines = request.app.state.deadlines
    try:
        answer = await run_in_threadpool(
            loop.say,
            Account(claims.sub),
            str(body.get("talk") or ""),
            str(body.get("turn") or ""),
            text,
            deadlines.call_s,
            deadlines.turn_s,
            shown,
        )
    except turn.BadId as bad:
        log.event("error", kind="BadId", path=request.url.path, status=400, field=str(bad))
        return Response(status_code=400)
    except turn.Busy:
        return JSONResponse({"busy": True}, status_code=409)
    return JSONResponse(answer)


@router.post("/api/press")
async def press(request: Request) -> Response:
    """Хід `press` для акаунта сесії: тіло `{talk, turn, item, action}` → `{items, live}`; інший хід цієї розмови
    ще йде — 409 і `{"busy": true}`; id не той, тіло не JSON-об'єкт чи дії Згода ще не приймає — 400 без тіла;
    такого питання в цій розмові немає — 404 без тіла (картка 16). Натиск «вибрати» на рядку однакових подій чи
    задач кличе модель з дедлайнами `Deadlines` застосунку (картка 26а, `loop.press`). `step` — крок натиснутого
    питання (картка 36и; 2.11 «Запити»): немає чи `null` — як досі; ціле ≥ 0 (не bool) — до Згоди; інший вид — 400
    `BadBody`."""
    claims: session.SessionClaims = request.state.session
    try:
        body = await request.json()
    except ValueError:
        body = None
    step_ok, step = _step(body.get("step")) if isinstance(body, dict) else (False, None)
    if not isinstance(body, dict) or not step_ok:
        log.event("error", kind="BadBody", path=request.url.path, status=400)
        return Response(status_code=400)
    deadlines = request.app.state.deadlines
    try:
        answer = await run_in_threadpool(
            loop.press,
            Account(claims.sub),
            str(body.get("talk") or ""),
            str(body.get("turn") or ""),
            str(body.get("item") or ""),
            str(body.get("action") or ""),
            deadlines.call_s,
            deadlines.turn_s,
            step,
        )
    except turn.BadId as bad:
        log.event("error", kind="BadId", path=request.url.path, status=400, field=str(bad))
        return Response(status_code=400)
    except turn.Busy:
        return JSONResponse({"busy": True}, status_code=409)
    except consent.NotYet:
        log.event("error", kind="NotYet", path=request.url.path, status=400)
        return Response(status_code=400)
    except consent.NotHere:
        log.event("error", kind="NotHere", path=request.url.path, status=404)
        return Response(status_code=404)
    return JSONResponse(answer)


def _step(value: Any) -> tuple[bool, int | None]:
    """`step` з тіла (картка 36и): (чи прийнято, крок). `None` — (True, None); ціле ≥ 0, не bool — (True, крок);
    інше — (False, None)."""
    if value is None:
        return True, None
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return True, value
    return False, None


def _shown(value: Any) -> tuple[bool, dict[str, Any] | None]:
    """`shown` з тіла (картка 36и): (чи прийнято, `{question, step}`). `None` — (True, None); об'єкт лише з ключами
    `question` (рядок чи `null`) і `step` (`_step`) — (True, він); інше — (False, None)."""
    if value is None:
        return True, None
    if not isinstance(value, dict) or not set(value) <= {"question", "step"}:
        return False, None
    question = value.get("question")
    step_ok, step = _step(value.get("step"))
    if not step_ok or not (question is None or isinstance(question, str)):
        return False, None
    return True, {"question": question, "step": step}


@router.post("/api/file")
async def upload(request: Request) -> Response:
    """Хід `file` для акаунта сесії (картка 19; 2.11 «Запити», 4.5 крок 2): тіло — сам файл, `Content-Type` = MIME,
    `talk` і `turn` (id ходу = id матеріалу) — параметри адреси → `{items, live}`. Тіло понад 20 MB далі межі не
    читається; тип, порожній, завеликий — `BadFile` (400 зі словами від `api/app.py`), нічого не записано. Інший хід
    цієї розмови ще йде — 409 і `{"busy": true}`; id не той — 400 без тіла."""
    claims: session.SessionClaims = request.state.session
    params = request.query_params
    data = await _body_at_most(request, intake.MAX_BYTES + 1)
    deadlines = request.app.state.deadlines
    try:
        answer = await run_in_threadpool(
            loop.file,
            Account(claims.sub),
            params.get("talk") or "",
            params.get("turn") or "",
            data,
            request.headers.get("content-type"),
            deadlines.call_s,
            deadlines.turn_s,
        )
    except turn.BadId as bad:
        log.event("error", kind="BadId", path=request.url.path, status=400, field=str(bad))
        return Response(status_code=400)
    except turn.Busy:
        return JSONResponse({"busy": True}, status_code=409)
    return JSONResponse(answer)


@router.post("/api/speak")
async def speak_part(request: Request) -> Response:
    """Звук частини `part` тексту `text` (картка 29; 2.10, 2.11 «Запити», 4.7 крок 4): тіло `{text, part}` → 200
    `audio/ogg` з `X-Parts` (кількість частин); тіло не JSON-об'єкт, текст порожній чи номера частини немає — 400 без
    тіла; збій сервісу — спільне перетворення `api/app.py` (у журнал лише вид). Звук ніде не зберігається. Основа —
    `_speak`, `_speak_parts` у `src/mamamemory/http/app.py` гілки `backup/before-rewrite-2026-12-17`."""
    try:
        body = await request.json()
    except ValueError:
        body = None
    text = body.get("text") if isinstance(body, dict) else None
    part = body.get("part") if isinstance(body, dict) else None
    if not isinstance(text, str) or type(part) is not int:
        log.event("error", kind="BadBody", path=request.url.path, status=400)
        return Response(status_code=400)
    try:
        audio, count = await run_in_threadpool(speak.speak, text, part, request.state.deadline)
    except speak.BadPart:
        log.event("error", kind="BadPart", path=request.url.path, status=400)
        return Response(status_code=400)
    return Response(audio, media_type="audio/ogg", headers={"X-Parts": str(count)})


@router.post("/api/hear")
async def hear_record(request: Request) -> Response:
    """Текст запису голосу (картка 30; 2.10, 2.11 «Запити»): тіло — сирі байти запису, `Content-Type` — його тип
    (`audio/webm` чи `audio/ogg`, з `;codecs=opus` чи без) → 200 `{text}`. Тіло понад 6 MB далі межі не читається;
    не той тип, порожній, завеликий чи нічого не почуто — `BadFile` (400 «Не почув…» від `api/app.py`); збій моделі —
    те саме спільне перетворення. Звук ніде не зберігається."""
    data = await _body_at_most(request, hear.MAX_BYTES + 1)
    mime = request.headers.get("content-type") or ""
    text = await run_in_threadpool(hear.hear, data, mime, request.state.deadline)
    return JSONResponse({"text": text})


@router.get("/api/files/{material_id}")
def file(request: Request, material_id: str) -> Response:
    """Оригінал фото чи файла (картка 20; 2.11, 4.7 крок 2, E-60): байти з бакета й `Content-Type` лише для
    матеріалу акаунта сесії з оригіналом; чужий, неіснуючий чи нотатка — та сама відмова 404 без тіла."""
    claims: session.SessionClaims = request.state.session
    found = listing.file_of(Account(claims.sub), material_id)
    if found is None:
        log.event("error", kind="NotFound", path="/api/files", status=404)
        return Response(status_code=404)
    data, content_type = found
    return Response(content=data, media_type=content_type)


@router.get("/api/card")
def card(request: Request) -> Response:
    """Чинний стан елемента за id (картка 20; 2.11, «Хід і відповідь»): `?id=` (і `talk` — для поясу дат) →
    елемент; `sign_out` — питання вікна «Вийти» (картка 10), `guide` — «Що я вмію», той самий `guide_item`, що в
    ході `open`; такого немає — 404 без тіла. Дедлайн опису файлів без опису — дедлайн ходу застосунку."""
    claims: session.SessionClaims = request.state.session
    params = request.query_params
    if params.get("id") == SIGN_OUT_ID:
        return JSONResponse(sign_out_item(claims.email))
    deadline = datetime.now(UTC) + timedelta(seconds=request.app.state.deadlines.turn_s)
    found = turn.card(Account(claims.sub), params.get("id") or "", params.get("talk"), deadline)
    if found is None:
        log.event("error", kind="NotFound", path=request.url.path, status=404)
        return Response(status_code=404)
    return JSONResponse(found)


def sign_out_item(email: str) -> dict[str, Any]:
    """Питання вікна «Вийти» (картка 10; J-4 S5): адреса — з cookie сесії; «так» несе дієслово «Виходжу…», «ні» —
    без дієслова. Відповідає Екран сам — `POST /auth/logout` формою; ходу й запису в базі немає."""
    text = texts.SIGN_OUT_ASK.text.format(email=email)
    return {
        "id": SIGN_OUT_ID,
        "kind": "notice",
        "state": "live",
        "text": text,
        "actions": [
            {"id": "yes", "label": texts.SIGN_OUT_YES.text, "verb": texts.LEAVING.text},
            {"id": "no", "label": texts.SIGN_OUT_NO.text, "verb": ""},
        ],
        "speech": text,
    }


async def _body_at_most(request: Request, limit: int) -> bytes:
    """Тіло в пам'ять, але не більше `limit` байтів — решту не читає (старий `_body_at_most`)."""
    received = bytearray()
    async for chunk in request.stream():
        received += chunk
        if len(received) >= limit:
            break
    return bytes(received)


@router.get("/manifest.webmanifest")
def manifest() -> Response:
    return FileResponse(WEB / "manifest.webmanifest", media_type="application/manifest+json")


@router.get("/static/{name}")
def static(name: str) -> Response:
    """Файл з `web/static/`; немає там — `.js` чи `.css` з `web/` (без підтек); решта — 404."""
    found = _plain_file(WEB_STATIC, name)
    if found is None and name.endswith(_FROM_WEB):
        found = _plain_file(WEB, name)
    if found is None:
        return Response(status_code=404)
    return FileResponse(found, media_type=_TYPES.get(found.suffix))


@router.get("/privacy")
def privacy() -> Response:
    return FileResponse(WEB / "privacy.html", media_type="text/html")


def _sign_in_failed(
    request: Request, reason: str, kind: str, *, keep_login: bool = False, google: str | None = None
) -> Response:
    """Сторінка невдачі з кнопкою на вхід і рядок журналу `error` (вид і `error` Google); `mm_login` знято, крім
    іншої спроби."""
    fields = {"google": google} if google else {}
    log.event("error", kind=kind, path=request.url.path, status=200, **fields)
    login_claims = session.read_login(request.cookies.get(session.LOGIN_COOKIE))
    again = login_claims is not None and login_claims.again
    response = HTMLResponse(pages.failed_page(reason, again), headers=pages.HEADERS)
    if not keep_login:
        _delete_cookie(response, session.LOGIN_COOKIE)
    return response


def _set_cookie(response: Response, name: str, value: str, max_age_s: int) -> None:
    response.set_cookie(name, value, max_age=max_age_s, secure=True, httponly=True, samesite="lax")


def _delete_cookie(response: Response, name: str) -> None:
    response.delete_cookie(name, secure=True, httponly=True, samesite="lax")


def _plain_file(folder: Path, name: str) -> Path | None:
    """Файл саме в цій теці (не в підтеці й не поза нею) або None."""
    if name in ("", ".", "..") or "/" in name or "\\" in name:
        return None
    candidate = folder / name
    return candidate if candidate.parent == folder and candidate.is_file() else None
