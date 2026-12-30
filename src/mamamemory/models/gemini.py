"""Gemini на Vertex AI `eu`: один крок розмови з інструментами, читання фото чи PDF з `gs://`, короткий опис,
простий текст за підказкою (`write_text` — опис папки, картка 18), повтор на 5xx, на обрив за часом і на зламаний
крок у межах дедлайну з рядком журналу `model_attempt` на кожну невдалу спробу (картка 36к); повідомлення людини з частиною-фото як `gs://` (`said`, картка 19); розпізнавання звуку (`transcribe`, картка 30).
Єдиний модуль, що імпортує `google-genai`.

Джерело: docs/architecture.md — 2.4 «Моделі» (усі химери Gemini — тут і лише тут), 2.8 (підказки читання й опису),
«Спільні домовленості» («Налаштування», «Інструмент для моделі», «Збій для мами», «Межа запуску», «Журнал» —
`model_attempt`), 9.2 П1 і П3; docs/essence.md — E-13, E-55, уроки 1–5, §4.10 (6 с на ще одну спробу — картка 36к); основа — старий `integrations/ai.py` (гілка
`backup/before-rewrite-2026-12-17`): `lead_step`, `run_tools`, `_malformed`, `_content_once_more_on_5xx`.

`Ctx` (картка 13) лежить тут, поруч із `Tool`, щоб модулі з інструментами не імпортували `talk`.

Не робить: не виконує інструментів і не веде цикл розмови (це Розмова); типу, розміру й підказки звуку не перевіряє
(це Голос, `voice/hear.py`); паралельних викликів моделі розмови немає.
"""

import functools
import json
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2
from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from mamamemory.base import config, log
from mamamemory.base.errors import ModelFailed
from mamamemory.store.account import Account

ATTEMPTS = 3
PAUSES_S = (2, 4)
"""Паузи перед другою й третьою спробою (урок 1)."""
RETRY_MIN_S = 6
"""Ще одна спроба — лише коли після паузи до дедлайну лишається щонайменше стільки секунд: p90 репліки Hydrogen
(docs/essence.md §4.10; 2.4, картка 36к)."""
MALFORMED = ("MALFORMED_RESPONSE", "MALFORMED_FUNCTION_CALL")
TIMEOUTS = (httpx2.TimeoutException,)
"""Таймаут HTTP-виклику: `google-genai` 3.x типово ходить через `httpx2` (його залежність у `uv.lock`); `httpx` в
образі немає; сам SDK без `retry_options` не повторює."""


@dataclass
class Ctx:
    """Що бачить інструмент під час ходу (модулі з інструментами не імпортують `talk`): акаунт, id розмови й
    ходу, номер виклику інструмента в ході з 1 (для id того, що пишеться одразу, — 3.1), «зараз» і пояс людини,
    дедлайн ходу й межа одного виклику моделі, елементи відповіді ходу `items`, які інструменти додають."""

    account: Account
    talk: str
    turn: str
    now: datetime
    zone: str
    turn_deadline: datetime
    call_s: int
    call: int = 0
    items: list[dict[str, Any]] = field(default_factory=list)

    def call_deadline(self) -> datetime:
        """Дедлайн одного виклику моделі: `call_s` від зараз, але не пізніше дедлайну ходу."""
        return min(datetime.now(UTC) + timedelta(seconds=self.call_s), self.turn_deadline)


@dataclass(frozen=True)
class Tool:
    """Інструмент для моделі: `parameters` — JSON schema аргументів; `run(ctx, args) -> dict`, помилка —
    `{"error": "…"}` моделі («Інструмент для моделі»)."""

    name: str
    description: str
    parameters: dict[str, Any]
    run: Callable[[Ctx, dict[str, Any]], dict[str, Any]]


@functools.cache
def client() -> genai.Client:
    """Один клієнт на процес: Vertex AI, location лише `eu` (його тримає `config.load`); кожен HTTP-виклик
    обмежено `CALL_TIMEOUT_S`."""
    settings = config.load()
    return genai.Client(
        vertexai=True,
        project=settings.gcp_project,
        location=settings.vertex_location,
        http_options=types.HttpOptions(timeout=settings.call_timeout_s * 1000),
    )


def _low() -> types.ThinkingConfig:
    return types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW)


def _finish(response: types.GenerateContentResponse) -> Any:
    finish = response.candidates[0].finish_reason if response.candidates else None
    # SDK будує `MALFORMED_RESPONSE` псевдочленом переліку — порівнюємо за значенням (старий `_malformed`)
    return getattr(finish, "value", finish)


def _broken(response: types.GenerateContentResponse) -> bool:
    """Зламаний крок: немає частин, а `finish_reason` — `MALFORMED_RESPONSE` чи `MALFORMED_FUNCTION_CALL`."""
    content = response.candidates[0].content if response.candidates else None
    parts = (content.parts or []) if content else []
    return not parts and _finish(response) in MALFORMED


def _generate(
    model: str, contents: Any, generation: types.GenerateContentConfig, deadline: datetime
) -> types.GenerateContentResponse:
    """Єдине місце повтору для всіх викликів модуля (2.4, картка 36к): `ServerError`, обрив за часом (`TIMEOUTS`) і
    зламаний крок — до `ATTEMPTS` спроб з паузами `PAUSES_S`, лише коли після паузи до `deadline` лишається
    щонайменше `RETRY_MIN_S`; перша спроба — з таймаутом `generation` (без нього — `CALL_TIMEOUT_S` клієнта), кожна
    наступна — до min(`CALL_TIMEOUT_S`, скільки лишилось до `deadline`). Інший `APIError` — без повтору. Кожна
    невдала спроба — рядок журналу `model_attempt` («Журнал»): модель, номер, секунди, причина без хвоста, чи буде
    ще спроба; змісту запиту й відповіді немає. Відповіді немає — `ModelFailed` з причиною й хвостом."""
    call_timeout_s = config.load().call_timeout_s
    timeout_ms = generation.http_options.timeout if generation.http_options else None
    if timeout_ms is None:
        timeout_ms = call_timeout_s * 1000
    attempt = 1
    while True:
        started = time.monotonic()
        retryable = True
        try:
            response = client().models.generate_content(model=model, contents=contents, config=generation)
        except genai_errors.ServerError as error:
            reason = f"ServerError {error.code}"
        except genai_errors.APIError as error:
            reason = f"{type(error).__name__} {error.code}"
            retryable = False
        except TIMEOUTS:
            reason = f"понад {_seconds_text(timeout_ms)} с"
        else:
            if not _broken(response):
                return response
            reason = f"зламаний крок {_finish(response)}"
        seconds = round(time.monotonic() - started, 3)
        if not retryable:
            _attempt_failed(model, attempt, seconds, reason, retry=False)
            raise ModelFailed(reason)
        if attempt >= ATTEMPTS:
            _attempt_failed(model, attempt, seconds, reason, retry=False)
            raise ModelFailed(f"{reason}; спроб {attempt}")
        pause = PAUSES_S[attempt - 1]
        if (deadline - datetime.now(UTC)).total_seconds() - pause < RETRY_MIN_S:
            _attempt_failed(model, attempt, seconds, reason, retry=False)
            raise ModelFailed(f"{reason}; до дедлайну лишилось замало на повтор")
        _attempt_failed(model, attempt, seconds, reason, retry=True)
        time.sleep(pause)
        left_s = (deadline - datetime.now(UTC)).total_seconds()
        timeout_ms = int(min(call_timeout_s, left_s) * 1000)
        generation = generation.model_copy(update={"http_options": types.HttpOptions(timeout=timeout_ms)})
        attempt += 1


def _attempt_failed(model: str, attempt: int, seconds: float, reason: str, *, retry: bool) -> None:
    """Рядок журналу `model_attempt` на невдалу спробу: лише назва моделі, номер, секунди, причина без хвоста й
    чи буде ще спроба («Журнал», картка 36к)."""
    log.event("model_attempt", model=model, attempt=attempt, seconds=seconds, reason=reason, retry=retry)


def _seconds_text(timeout_ms: int) -> str:
    """Таймаут спроби для причини «понад N с»: ціле — без дробу, інакше — з однією цифрою після коми-крапки."""
    seconds = round(timeout_ms / 1000, 1)
    return str(int(seconds)) if seconds == int(seconds) else str(seconds)


def step(
    contents: list[types.Content | types.ContentDict],
    system: str | None,
    tools: Sequence[Tool],
    deadline: datetime,
    call_deadline: datetime | None = None,
) -> types.GenerateContentResponse:
    """Один крок розмови моделлю `MODEL_TALK`: automatic function calling вимкнено, `thinking_level=low`, без
    `response_json_schema` і без `temperature`. `call_deadline` (дедлайн виклику з `Ctx`) — таймаут HTTP-виклику
    до нього, без нього — `CALL_TIMEOUT_S` клієнта. Повертає відповідь як є: `candidates[0].content` іде в
    історію без змін (урок 3)."""
    declarations = [
        types.FunctionDeclaration(name=tool.name, description=tool.description, parameters_json_schema=tool.parameters)
        for tool in tools
    ]
    generation = types.GenerateContentConfig(
        system_instruction=system,
        tools=[types.Tool(function_declarations=declarations)] if declarations else None,
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        thinking_config=_low(),
        http_options=_timeout(call_deadline),
    )
    return _generate(config.load().model_talk, contents, generation, deadline)


def said(text: str, file: tuple[str, str] | None = None) -> types.Content:
    """Повідомлення людини кроку розмови; `file` — `(gs_uri, mime)` фото, яке модель бачить у ході внесення: частина
    `Part.from_uri` перед текстом (файл моделі — лише як `gs://`, 2.4; картка 19)."""
    parts = [types.Part.from_uri(file_uri=file[0], mime_type=file[1])] if file else []
    return types.Content(role="user", parts=[*parts, types.Part(text=text)])


def _timeout(call_deadline: datetime | None) -> types.HttpOptions | None:
    if call_deadline is None:
        return None
    left_ms = int((call_deadline - datetime.now(UTC)).total_seconds() * 1000)
    return types.HttpOptions(timeout=max(left_ms, 1000))


def answers(calls: Sequence[types.FunctionCall], results: Sequence[dict[str, Any]]) -> types.Content:
    """Усі відповіді функцій кроку одним `Content(role="user")` у порядку викликів, кожна з `id` і `name`
    виклику (урок 4)."""
    if len(calls) != len(results):
        raise ValueError(f"викликів {len(calls)}, відповідей {len(results)}")
    parts = [
        types.Part(function_response=types.FunctionResponse(id=call.id, name=call.name, response=result))
        for call, result in zip(calls, results, strict=True)
    ]
    return types.Content(role="user", parts=parts)


# Підказка й схема читання — дослівно зі старого `cases/__init__.py` (`READ_PROMPT`, `READ_SCHEMA`, гілка
# `backup/before-rewrite-2026-12-17`).
READ_PROMPT = (
    "Перепиши дослівно весь текст із цього фото чи документа (назви, значення, дати, імена), без коментарів. "
    "Якщо тексту немає — коротко опиши, що на фото."
)
READ_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"text": {"type": "string"}},
    "required": ["text"],
}

# Схема, межа слів і підказка опису — дослівно зі старого `cases/__init__.py` (`SUMMARY_SCHEMA`, `SUMMARY_WORDS`,
# функція `summarize`, гілка `backup/before-rewrite-2026-12-17`).
SUMMARY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"summary": {"type": "string", "description": "що це за документ, один рядок"}},
    "required": ["summary"],
}
SUMMARY_WORDS = 400


def _summary_prompt(words: str, kind: str, mime: str) -> str:
    return (
        f"Вид: {kind}; тип: {mime or '-'}.\n"
        f"Розпізнаний вміст:\n{words}\n"
        "Напиши один рядок українською до 15 слів: що це за документ, про кого чи що, дата документа, якщо є "
        "(наприклад «Резюме, AI-інженер, англійською», «Аналіз крові, 13 листопада»)."
    )


def _json_field(response: types.GenerateContentResponse, field: str) -> str:
    try:
        answer = json.loads(response.text or "{}")
    except ValueError:
        raise ModelFailed("відповідь не JSON") from None
    value = answer.get(field) if isinstance(answer, dict) else None
    return value if isinstance(value, str) else ""


def _read_config(schema: dict[str, Any]) -> types.GenerateContentConfig:
    return types.GenerateContentConfig(
        response_mime_type="application/json", response_json_schema=schema, thinking_config=_low()
    )


def read_file(gs_uri: str, mime: str, deadline: datetime) -> str:
    """Текст фото чи PDF моделлю `MODEL_READ`; файл — лише як `gs://` (урок 5). Порожньо — порожній рядок."""
    contents = [types.Part.from_uri(file_uri=gs_uri, mime_type=mime), READ_PROMPT]
    response = _generate(config.load().model_read, contents, _read_config(READ_SCHEMA), deadline)
    return _json_field(response, "text").strip()


def write_text(prompt: str, deadline: datetime) -> str:
    """Простий текст за підказкою моделлю `MODEL_READ` (опис папки, картка 18): `thinking_level=low`, без схеми;
    кожна спроба — до `deadline`, але не довше за `CALL_TIMEOUT_S`. Порожньо — порожній рядок."""
    call_until = min(deadline, datetime.now(UTC) + timedelta(seconds=config.load().call_timeout_s))
    generation = types.GenerateContentConfig(thinking_config=_low(), http_options=_timeout(call_until))
    response = _generate(config.load().model_read, prompt, generation, deadline)
    return " ".join((response.text or "").split())


def summarize(text: str, kind: str, mime: str, deadline: datetime) -> str:
    """Опис ≈ 15 слів моделлю `MODEL_READ` з перших `SUMMARY_WORDS` слів тексту; `kind` — «фото» чи «файл»."""
    words = " ".join(text.split()[:SUMMARY_WORDS])
    prompt = _summary_prompt(words, kind, mime)
    response = _generate(config.load().model_read, prompt, _read_config(SUMMARY_SCHEMA), deadline)
    return " ".join(_json_field(response, "summary").split())


def transcribe(audio: bytes, mime: str, prompt: str, deadline: datetime) -> str:
    """Текст звуку моделлю `MODEL_HEAR` (картка 30; 2.4 «звук ≤ 6 MB вбудовано», 2.10): звук — вбудованим
    `Part.from_bytes` з `mime`, за ним підказка `prompt`; `thinking_level=low`, `temperature=0`; кожна спроба — до
    `deadline`, але не довше за `CALL_TIMEOUT_S`, повтори — `_generate`. Основа — `speech` старого
    `integrations/ai.py`. Порожньо — порожній рядок."""
    call_until = min(deadline, datetime.now(UTC) + timedelta(seconds=config.load().call_timeout_s))
    generation = types.GenerateContentConfig(temperature=0, thinking_config=_low(), http_options=_timeout(call_until))
    contents = [types.Part.from_bytes(data=audio, mime_type=mime), prompt]
    response = _generate(config.load().model_hear, contents, generation, deadline)
    return (response.text or "").strip()
