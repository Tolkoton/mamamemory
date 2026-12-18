@AGENTS.md
@.engine/rules.md

# <project name>

<One sentence: what this project is and for whom.>

## Conventions every agent must know

- Stack and the commands that run it: `<install>`, `<test>`, `<lint>`, `<type-check>`.
- Source lives in `<src/>`; tests in `<tests/>`. `.claude/project.env` names them for the hooks.
- Paths that must never be edited by an agent beyond the engine's own list (migrations,
  generated code, vendored copies): add them to `.claude/hooks/protect-paths.sh`.
- Anything domain-specific every session should know by default goes here, briefly.
  Detail that is rarely needed goes in `docs/` and is read on demand.

- Задачі проєкту живуть на дошці Trello; посилання на неї — в `engine.toml`.
- Команди — з кореня проєкту: `python3 -m board --help`.
- Сесія з власником нічого не будує: кладе картки (`board add`) і править їх за його словами (`board edit`).
- Тестів і вигаданих сервісів (fake, mock, stub) не пиши, навіть якщо картка просить: про такий пункт скажи при здачі в `--note`.
