"""`mm smoke`: відповіді сервера без входу — локально (`create_app` під uvicorn у тому ж процесі) чи на адресі; і
спільне для `mm call`: справжній сервер і справжній HTTP-запит без переходу за 302.

Джерело: docs/architecture.md — 2.11 «Сервер», 2.13 «Пульт», 6.1, 6.2, розділ 8 («Справжній запуск», «Екран»);
docs/essence.md — E-01, E-04, урок 33.
Лише читає: запити без cookie (у `mm call --signed` cookie дає `ops/cli.py`); значень cookie не друкує.
`--at` шле `Authorization: Bearer` з токеном ідентичності облікових даних сервера (dev-сервіс закритий для анонімних
запитів, 6.2); токена не друкує.
"""

import http.client
import json
import socket
import threading
import time
import urllib.parse
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

import uvicorn
from google.auth import exceptions as auth_exceptions
from google.auth.transport.requests import Request
from google.oauth2 import id_token as google_id_token

from mamamemory.api.app import create_app

START_WAIT_S = 20
REQUEST_WAIT_S = 70
"""Довше за `REQUEST_TIMEOUT_S` (60 с): відповідь сервера, а не обрив клієнта."""


@dataclass(frozen=True)
class Answer:
    status: int
    headers: http.client.HTTPMessage
    body: bytes

    def header(self, name: str) -> str:
        return self.headers.get(name) or "—"


class NoAnswer(Exception):
    """Сервер не відповів; у тексті — вид збою, без адрес і cookie."""


def fetch(
    base_url: str,
    method: str,
    path: str,
    body: bytes | None = None,
    cookie: str | None = None,
    login_cookie: str | None = None,
    bearer: str | None = None,
    content_type: str = "application/json",
) -> Answer:
    """Один справжній HTTP-запит; за `Location` не йде. `cookie` — `mm_session`, `login_cookie` — `mm_login`,
    `bearer` — токен ідентичності для закритого сервісу, `content_type` — тип тіла (файл у `mm call --file`)."""
    parts = urllib.parse.urlsplit(base_url)
    connection_class = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
    if parts.hostname is None:
        raise NoAnswer("адреса без хоста")
    connection = connection_class(parts.hostname, parts.port, timeout=REQUEST_WAIT_S)
    headers = {}
    if body is not None:
        headers["Content-Type"] = content_type
    cookies = [f"{name}={value}" for name, value in (("mm_session", cookie), ("mm_login", login_cookie)) if value]
    if cookies:
        headers["Cookie"] = "; ".join(cookies)
    if bearer:
        headers["Authorization"] = f"Bearer {bearer}"
    try:
        connection.request(method, parts.path.rstrip("/") + path, body=body, headers=headers)
        response = connection.getresponse()
        return Answer(response.status, response.headers, response.read())
    except (OSError, http.client.HTTPException) as error:
        raise NoAnswer(type(error).__name__) from None
    finally:
        connection.close()


def identity_token(audience: str) -> str:
    """Токен ідентичності облікових даних сервера для `audience`; у збої — `NoAnswer` з видом, без змісту."""
    try:
        token = google_id_token.fetch_id_token(Request(), audience)
    except auth_exceptions.GoogleAuthError as error:
        raise NoAnswer(f"токена ідентичності немає: {type(error).__name__}") from None
    return str(token)


@contextmanager
def local_server() -> Iterator[str]:
    """`create_app` під uvicorn на вільному порту localhost у цьому процесі; дає адресу, після — зупиняє."""
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(("127.0.0.1", 0))
    port = listener.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(), log_level="warning", access_log=False))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    started = time.monotonic()
    while not server.started:
        if not thread.is_alive() or time.monotonic() - started > START_WAIT_S:
            raise NoAnswer("сервер не піднявся")
        time.sleep(0.05)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=START_WAIT_S)
        listener.close()


PAGES = (
    ("/", 302),
    ("/api/open", 401),
    ("/manifest.webmanifest", 200),
    ("/static/app.js", 200),
    ("/static/items.js", 200),
    ("/static/plus.js", 200),
    ("/static/speak.js", 200),
    ("/static/mic.js", 200),
    ("/static/app.css", 200),
    ("/privacy", 200),
    ("/docs", 404),
    ("/redoc", 404),
    ("/openapi.json", 404),
)
ICON_STATUS = 200


def smoke(base_url: str, bearer: str | None = None) -> int:
    """Друкує код, `Location`, `Cache-Control` і тип кожної відповіді, з manifest — `start_url`; 1 — сервер не
    відповів чи код не той. `bearer` — токен ідентичності для закритого сервісу (не друкується)."""
    code = 0
    icons: list[str] = []
    checks = list(PAGES)
    index = 0
    while index < len(checks):
        path, expected = checks[index]
        index += 1
        try:
            answer = fetch(base_url, "GET", path, bearer=bearer)
        except NoAnswer as error:
            print(f"GET {path}: не відповів — {error}")
            code = 1
            continue
        mark = "так" if answer.status == expected else f"НЕ ТАК (чекали {expected})"
        print(
            f"GET {path}: {answer.status} {mark}; Location: {answer.header('Location')}; "
            f"Cache-Control: {answer.header('Cache-Control')}; тип: {answer.header('Content-Type')}"
        )
        if answer.status != expected:
            code = 1
        if path == "/manifest.webmanifest" and answer.status == 200:
            try:
                manifest = json.loads(answer.body)
            except ValueError:
                print("manifest: не JSON")
                code = 1
                continue
            print(f"manifest: start_url {manifest.get('start_url')!r}")
            icons = [str(icon.get("src")) for icon in manifest.get("icons", [])]
            print(f"manifest: значків {len(icons)}")
            checks[index:index] = [(src, ICON_STATUS) for src in icons]
    if not icons:
        print("значків з manifest не перевірено")
        code = 1
    print("усі коди ті, що чекали" if code == 0 else "є відповіді не ті, що чекали")
    return code
