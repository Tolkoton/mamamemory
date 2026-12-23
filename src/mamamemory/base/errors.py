"""П'ять видів збою. Код кидає одну з них; лише Сервер перетворює її на `{error: {kind, text}}`, телефон вирішує
про повтор за `kind`. Текстів для мами тут немає — вони в `texts.py`.

Джерело: docs/architecture.md — «Спільні домовленості» («Збій для мами»), 2.1 «Основа».
"""

BAD_FILE_REASONS = ("type", "empty", "too_big", "not_heard")
"""Причини `BadFile`: не той тип, порожній, понад межу розміру; запис голосу не почуто (картка 30)."""


class Failure(Exception):
    kind = "failure"


class SignInAgain(Failure):
    """Google відповів 401: щоб зробити `action`, треба увійти знову."""

    kind = "sign_in_again"

    def __init__(self, action: str) -> None:
        super().__init__(action)
        self.action = action


class GoogleFailed(Failure):
    kind = "google_failed"


class ModelFailed(Failure):
    kind = "model_failed"


class TooSlow(Failure):
    kind = "too_slow"


class BadFile(Failure):
    kind = "bad_file"

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason
