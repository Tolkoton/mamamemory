"""Корпус маминих фраз і підрахунок прогону моделей циклу й маршрутизатора (eval-switch, F6 S8).

Корпус — рядок на кожен намір `ROUTE_SCHEMA` і кожен інструмент `tools.TOOLS`; прогін на справжніх моделях —
`scripts/eval_tools.py` (оператор). Сервер цей модуль не імпортує; числа — для рішення власника (картка 776).
"""

import math
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class Case:
    phrase: str
    intent: str | None
    tool: str | None
    reply_to: str | None = None
    titles: tuple[str, ...] = ()
    asked: str = ""


@dataclass(frozen=True)
class Run:
    case: Case
    kind: Literal["loop", "route"]
    model: str
    got: str | None
    seconds: float
    timed_out: bool


@dataclass(frozen=True)
class Score:
    kind: str
    model: str
    runs: int
    right: int
    total: int
    plain_right: int
    plain_total: int
    timeouts: int
    p50_s: float
    p90_s: float


CORPUS: tuple[Case, ...] = ()
"""Порожній: усі рядки були фразами, які агент вигадав сам; власник 2026-12-03 «всі тест-кейси, які він
придумав сам. Їх не має бути в датасеті» (задача 501). Справжній набір — `evals/local/real/`
(`scripts/real_eval.py`)."""


def timed_out(got: str | None, seconds: float, limit_s: float) -> bool:
    """Виклик обірвано межею клієнта: нічого не повернуто, а час дійшов до межі (сервер іде у фолбек)."""
    return got is None and seconds >= limit_s


def scores(runs: Iterable[Run]) -> list[Score]:
    """Рахунок по `(kind, model)` у порядку першої появи; рядки циклу з `reply_to` не рахуються."""
    groups: dict[tuple[str, str], list[Run]] = {}
    for run in runs:
        groups.setdefault((run.kind, run.model), []).append(run)
    return [_score(kind, model, group) for (kind, model), group in groups.items()]


def _score(kind: str, model: str, group: list[Run]) -> Score:
    counted = [run for run in group if kind == "route" or run.case.reply_to is None]
    right = [run for run in counted if _right(run)]
    plain = [run for run in counted if run.case.reply_to is None]
    seconds = sorted(run.seconds for run in counted)
    return Score(
        kind=kind,
        model=model,
        runs=len(counted),
        right=len(right),
        total=len(counted),
        plain_right=sum(1 for run in plain if _right(run)),
        plain_total=len(plain),
        timeouts=sum(1 for run in counted if run.timed_out),
        p50_s=_percentile(seconds, 50),
        p90_s=_percentile(seconds, 90),
    )


def _right(run: Run) -> bool:
    if run.kind == "route":
        return run.case.intent is not None and run.got == run.case.intent
    return run.got == run.case.tool and not run.timed_out


def _percentile(ordered: list[float], percent: int) -> float:
    """Найближчий ранг: ⌈P/100·N⌉-й з упорядкованих; немає замірів — 0.0."""
    if not ordered:
        return 0.0
    return ordered[max(1, math.ceil(percent / 100 * len(ordered))) - 1]


def report(scores: list[Score]) -> str:
    """Рядок на `Score` з рахованими рядками: вид, модель, правильні, ті самі фрази, обриви, p50, p90."""
    return "\n".join(
        f"{score.kind:5} {score.model}  {score.right}/{score.total}  same phrases {score.plain_right}/"
        f"{score.plain_total}  timeouts {score.timeouts}  p50 {score.p50_s:.1f}s  p90 {score.p90_s:.1f}s"
        for score in scores
        if score.runs
    )
