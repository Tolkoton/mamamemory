"""Gemini на Vertex AI (`integrations.ai`): структуровані відповіді для S3, `speech` — S2.

Клієнт `google-genai` будується один раз (ліниво, на перший виклик) і живе в цьому об'єкті.
Не робить: озвучення (F5), повторів понад один.
"""

import json
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

from google.genai import errors, types

from mamamemory import trace
from mamamemory.config import DEFAULT_MODELS, Config, ModelChoice
from mamamemory.errors import AudioRejected

_DEADLINE: ContextVar[datetime | None] = ContextVar("request_deadline", default=None)


@contextmanager
def request_deadline(deadline: datetime) -> Iterator[None]:
    """Дедлайн ланцюжка запиту для викликів `AI` (json-retry); відкриває HTTP-шар; без нього — немає."""
    token = _DEADLINE.set(deadline)
    try:
        yield
    finally:
        _DEADLINE.reset(token)


class AI:
    def __init__(self, client_factory: Callable[[], Any], config: Config) -> None:
        self._client_factory, self._client, self._config = client_factory, None, config

    def generate_json(self, task_type: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        """Модель і рівень роздумів — з `config.models[task_type]`."""
        return self._generate(task_type, prompt, schema)

    def generate_json_with_file(
        self, task_type: str, prompt: str, schema: dict[str, Any], gs_uri: str, mime: str
    ) -> dict[str, Any]:
        """Як `generate_json`, з файлом `gs://` (фото, PDF) перед текстом (F3 S2)."""
        return self._generate(
            task_type, [types.Part.from_uri(file_uri=gs_uri, mime_type=mime), prompt], schema
        )

    def run_tools(
        self,
        task_type: str,
        system: str,
        user_text: str,
        tools: list[Any],
        context: Any,
        *,
        max_steps: int = 4,
    ) -> Any:
        """Цикл інструментів (F6 S1): виклики по черзі; перший `ToolResult` з `reply` — відповідь; інакше
        відповіді функцій (з `id` і `name`) — наступний крок. Текст без виклику, невідома функція, аргументи
        не за схемою, вичерпані кроки, дедлайн, будь-який виняток — `None` (у журнал лише назва й тип, C1).
        Один повтор на весь виклик — після `ServerError` (tools-speed) чи зламаного кроку (tools-retry)."""
        by_name = {tool.name: tool for tool in tools}
        config = self._tools_config(task_type, system, tools)
        contents: list[Any] = [types.Content(role="user", parts=[types.Part(text=user_text)])]
        current = "model"
        retried = False
        try:
            steps = 0
            while steps < max_steps:
                if datetime.now(UTC) >= context.deadline:
                    return None
                current = "model"
                try:
                    response = self._model_step(task_type, contents, config)
                except errors.ServerError:
                    # tools-speed: один повтор на весь цикл, лише на 5xx Vertex і поки є час.
                    if retried or datetime.now(UTC) >= context.deadline:
                        raise
                    retried = True
                    response = self._model_step(task_type, contents, config)
                content = response.candidates[0].content if response.candidates else None
                parts = (content.parts or []) if content else []
                if not parts and _malformed(response):
                    # tools-retry: той самий один повтор — зламаний крок ще раз з тими самими `contents`.
                    again = not retried and datetime.now(UTC) < context.deadline
                    _log_malformed(response, again)
                    if not again:
                        return None
                    retried = True
                    continue
                steps += 1
                calls = [part.function_call for part in parts if part.function_call]
                if not calls:
                    return None
                answers: list[Any] = []
                for call in calls:
                    tool = by_name.get(call.name or "")
                    args = dict(call.args or {})
                    if tool is None or not _valid(args, tool.parameters_json_schema):
                        return None
                    current = tool.name
                    trace.tool(tool.name, args)
                    result = tool.run(context, args)
                    if result.reply is not None:
                        return result.reply
                    answers.append(
                        types.Part(
                            function_response=types.FunctionResponse(
                                id=call.id, name=call.name, response={"result": result.summary}
                            )
                        )
                    )
                contents += [content, types.Content(role="user", parts=answers)]
            return None
        except Exception as exc:
            failed = {"event": "error", "kind": "ToolFailed", "tool": current, "error": type(exc).__name__}
            print(json.dumps(failed))
            return None

    def lead_step(self, contents: list[Any], system: str, declarations: list[Any]) -> Any:
        """Один крок розмови, яку веде модель (model-leads): `generate_content` моделі `models["lead"]` з
        оголошеними функціями, `automatic_function_calling` вимкнено; повторів тут немає — їх тримає
        `lead`."""
        choice = self._config.models["lead"]
        config = types.GenerateContentConfig(
            system_instruction=system,
            tools=[types.Tool(function_declarations=declarations)],
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            thinking_config=_thinking(choice),
        )
        return self._traced("lead", choice.model, contents, config)

    def _model_step(self, task_type: str, contents: list[Any], config: Any) -> Any:
        model = self._config.models[task_type].model
        return self._traced(task_type, model, contents, config)

    def _traced(self, task_type: str, model: str, contents: Any, config: Any) -> Any:
        """Один `generate_content`, записаний у трасу запиту (turn-trace): тип, модель, секунди, підсумок."""
        started = time.monotonic()
        try:
            response = self._client_instance().models.generate_content(
                model=model, contents=contents, config=config
            )
        except Exception as exc:
            trace.call(task_type, model, time.monotonic() - started, type(exc).__name__)
            raise
        trace.call(task_type, model, time.monotonic() - started, "ok")
        return response

    def _tools_config(self, task_type: str, system: str, tools: list[Any]) -> Any:
        """Оголошення інструментів, режим `AUTO`, automatic function calling вимкнено, без схеми відповіді."""
        choice = self._config.models[task_type]
        declarations = [
            types.FunctionDeclaration(
                name=tool.name,
                description=tool.description,
                parameters_json_schema=tool.parameters_json_schema,
            )
            for tool in tools
        ]
        return types.GenerateContentConfig(
            system_instruction=system,
            tools=[types.Tool(function_declarations=declarations)],
            tool_config=types.ToolConfig(
                function_calling_config=types.FunctionCallingConfig(mode=types.FunctionCallingConfigMode.AUTO)
            ),
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            thinking_config=(
                types.ThinkingConfig(thinking_level=types.ThinkingLevel(choice.thinking_level))
                if choice.thinking_level
                else None
            ),
        )

    def _generate(self, task_type: str, contents: Any, schema: dict[str, Any]) -> dict[str, Any]:
        choice = self._config.models[task_type]
        thinking = (
            types.ThinkingConfig(thinking_level=types.ThinkingLevel(choice.thinking_level))
            if (choice.thinking_level)
            else None
        )
        config = types.GenerateContentConfig(
            temperature=0,
            response_mime_type="application/json",
            response_json_schema=schema,
            thinking_config=thinking,
        )
        response = self._content_once_more_on_5xx(task_type, choice.model, contents, config)
        answer = json.loads(response.text or "{}")
        return answer if isinstance(answer, dict) else {}

    def _content_once_more_on_5xx(self, task_type: str, model: str, contents: Any, config: Any) -> Any:
        """json-retry: 5xx Vertex — ще один той самий виклик, поки дедлайн запиту не минув."""
        try:
            return self._traced(task_type, model, contents, config)
        except errors.ServerError:
            deadline = _DEADLINE.get()
            if deadline is not None and datetime.now(UTC) >= deadline:
                raise
            print(json.dumps({"event": "model", "kind": "retried", "task_type": task_type}), flush=True)
            return self._traced(task_type, model, contents, config)

    def client(self) -> Any:
        """Клієнт `google-genai`, збудований один раз; `speech` (S2) бере його звідси."""
        return self._client_instance()

    def _client_instance(self) -> Any:
        if self._client is None:
            self._client = self._client_factory()
        return self._client


ALLOWED_AUDIO = ("audio/webm", "audio/ogg")


def speech(
    audio: bytes, mime: str, *, language: str, deadline: datetime, client: Any, config: Config | None = None
) -> str:
    """Розпізнаний текст звуку (S2): Gemini з `models["transcribe"]`, звук вбудованим вмістом.

    `mime` з параметрами (`;codecs=opus`) зрізається; тип поза `ALLOWED_AUDIO` чи порожній результат —
    `AudioRejected`. Без `config` — моделі за замовчуванням (`DEFAULT_MODELS`)."""
    """Flow: тип → виклик моделі (один повтор, якщо дедлайн дозволяє) → непорожній текст."""
    kind = _audio_type(mime)
    choice = (config.models if config is not None else DEFAULT_MODELS)["transcribe"]
    request = types.GenerateContentConfig(temperature=0, thinking_config=_thinking(choice))
    contents = [types.Part.from_bytes(data=audio, mime_type=kind), _speech_prompt(language)]
    for attempt in (1, 2):
        _check_deadline(deadline)
        try:
            response = client.models.generate_content(model=choice.model, contents=contents, config=request)
            break
        except Exception:
            if attempt == 2:
                raise
    text = (response.text or "").strip()
    if not text:
        raise AudioRejected("the model heard nothing")
    return text


class DeadlinePassed(Exception):
    """Дедлайн запиту минув до виклику моделі."""


def _audio_type(mime: str) -> str:
    kind = mime.split(";", 1)[0].strip().lower()
    if kind not in ALLOWED_AUDIO:
        raise AudioRejected(f"audio type {kind!r} is not allowed")
    return kind


def _check_deadline(deadline: datetime) -> None:
    if datetime.now(UTC) >= deadline:
        raise DeadlinePassed("no time left for the model call")


def _speech_prompt(language: str) -> str:
    return (
        f"Перепиши дослівно, що сказано в записі. Мова — {language}; імена людей, назви ліків "
        "і медичні терміни можуть бути німецькими — пиши їх так, як їх пишуть. Лише текст, без коментарів."
    )


def _thinking(choice: ModelChoice) -> types.ThinkingConfig | None:
    if not choice.thinking_level:
        return None
    return types.ThinkingConfig(thinking_level=types.ThinkingLevel(choice.thinking_level))


MALFORMED = ("MALFORMED_RESPONSE", "MALFORMED_FUNCTION_CALL")


def _malformed(response: Any) -> bool:
    """Крок зламаний (tools-retry): `finish_reason` за значенням — `MALFORMED_RESPONSE` SDK будує
    псевдочленом переліку."""
    return _finish(response) in MALFORMED


def _finish(response: Any) -> Any:
    finish = response.candidates[0].finish_reason if response.candidates else None
    return getattr(finish, "value", finish)


def _log_malformed(response: Any, retried: bool) -> None:
    """Рядок журналу зламаного кроку — без назв і текстів (C1)."""
    print(
        json.dumps({"event": "tools", "kind": "Malformed", "finish": _finish(response), "retried": retried})
    )


def _valid(args: dict[str, Any], schema: dict[str, Any]) -> bool:
    """Аргументи за схемою інструмента: обов'язкові є, значення enum — з переліку, зайвих немає."""
    properties = schema.get("properties", {})
    if any(name not in args for name in schema.get("required", [])):
        return False
    for name, value in args.items():
        spec = properties.get(name)
        if spec is None or ("enum" in spec and value not in spec["enum"]):
            return False
    return True
