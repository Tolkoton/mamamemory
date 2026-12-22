# Образ сервера для Cloud Run: лише продукт (`src/`) і його залежності; Пульта (`ops/`) і груп `dev`, `ops` тут немає.
# Джерело: docs/architecture.md — «Спільні домовленості» («Розклад»), 2.11, 2.13 («Чому це не гачок для перевірки»);
# рецепт живої ревізії — git show backup/before-rewrite-2026-12-17:Dockerfile.
# Сам проєкт не встановлюється (pyproject.toml пакує й `ops/`, якого тут немає): код — з `src/` через PYTHONPATH.
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.10.12 /uv /bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1 PYTHONPATH=/app/src
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-default-groups --no-install-project
COPY src ./src
# Та сама фабрика, яку піднімає `uv run mm smoke --local`.
CMD ["/app/.venv/bin/uvicorn", "mamamemory.api.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8080", "--proxy-headers", "--forwarded-allow-ips", "*"]
