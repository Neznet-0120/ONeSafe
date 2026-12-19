"""Unified error format: {"error": {"code": ..., "message": ...}}.

FastAPI's default {"detail": ...} must never reach the frontend, so every
exception path (our own, validation, Starlette HTTP, unexpected) is handled here.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("onesafe.errors")

LANGS = ("tg", "ru", "en")

MESSAGES: dict[str, dict[str, str]] = {
    "bad_request": {
        "ru": "Неверные данные запроса",
        "tg": "Маълумоти дархост нодуруст аст",
        "en": "Invalid request data",
    },
    "empty_input": {
        "ru": "Добавьте текст, ссылку или скриншот",
        "tg": "Матн, пайванд ё скриншот илова кунед",
        "en": "Add text, a link or a screenshot",
    },
    "unauthorized": {
        "ru": "Требуется вход",
        "tg": "Ворид шудан лозим аст",
        "en": "Authorization required",
    },
    "wrong_password": {
        "ru": "Неверный пароль",
        "tg": "Рамз нодуруст аст",
        "en": "Wrong password",
    },
    "not_found": {
        "ru": "Не найдено",
        "tg": "Ёфт нашуд",
        "en": "Not found",
    },
    "too_large": {
        "ru": "Файл слишком большой",
        "tg": "Файл хеле калон аст",
        "en": "File is too large",
    },
    "unsupported_file": {
        "ru": "Этот тип файла не поддерживается",
        "tg": "Ин навъи файл дастгирӣ намешавад",
        "en": "This file type is not supported",
    },
    "rate_limited": {
        "ru": "Слишком много запросов. Подождите минуту",
        "tg": "Дархостҳо хеле зиёданд. Як дақиқа интизор шавед",
        "en": "Too many requests. Please wait a minute",
    },
    "session_finished": {
        "ru": "Тренировка уже завершена",
        "tg": "Машқ аллакай анҷом ёфтааст",
        "en": "This training session is already finished",
    },
    "invalid_identifier": {
        "ru": "Введите номер телефона, карты, @username или ссылку",
        "tg": "Рақами телефон, корт, @username ё пайвандро ворид кунед",
        "en": "Enter a phone number, card number, @username or link",
    },
    "empty_pay_check": {
        "ru": "Введите номер карты или телефона или ответьте хотя бы на один вопрос",
        "tg": "Рақами корт ё телефонро ворид кунед ё ақаллан ба як савол ҷавоб диҳед",
        "en": "Enter a card or phone number, or answer at least one question",
    },
    "ai_unavailable": {
        "ru": "Сервис временно недоступен. Попробуйте вставить текст",
        "tg": "Хизмат муваққатан дастрас нест. Матнро гузоред",
        "en": "Service temporarily unavailable. Try pasting the text instead",
    },
    "server_error": {
        "ru": "Ошибка сервера. Попробуйте ещё раз",
        "tg": "Хатои сервер. Бори дигар кӯшиш кунед",
        "en": "Server error. Please try again",
    },
}

STATUS_TO_CODE = {
    400: "bad_request",
    401: "unauthorized",
    404: "not_found",
    405: "bad_request",
    413: "too_large",
    429: "rate_limited",
    503: "ai_unavailable",
}


def msg(key: str, lang: str | None) -> str:
    table = MESSAGES.get(key) or MESSAGES["server_error"]
    return table.get(lang or "ru") or table["ru"]


class ApiError(Exception):
    """Raise anywhere: ApiError(404, "not_found"). message defaults to a localized text.

    `code` is what goes on the wire; `message_key` picks a more specific message
    (e.g. code=bad_request, message_key=empty_input).
    """

    def __init__(
        self,
        status: int,
        code: str,
        message: str | None = None,
        *,
        lang: str | None = None,
        message_key: str | None = None,
    ):
        super().__init__(code)
        self.status = status
        self.code = code
        self.message = message
        self.lang = lang
        self.message_key = message_key or code


def request_lang(request: Request) -> str:
    """Language of the request: ?lang=, then cookie, then Accept-Language. Default ru for errors."""
    lang = request.query_params.get("lang") or request.cookies.get("lang")
    if lang in LANGS:
        return lang
    accept = (request.headers.get("accept-language") or "").lower()
    for code in ("tg", "ru", "en"):
        if accept.startswith(code):
            return code
    return "ru"


def error_response(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def api_error_handler(request: Request, exc: ApiError):
        lang = exc.lang or request_lang(request)
        return error_response(exc.status, exc.code, exc.message or msg(exc.message_key, lang))

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError):
        return error_response(400, "bad_request", msg("bad_request", request_lang(request)))

    @app.exception_handler(StarletteHTTPException)
    async def http_handler(request: Request, exc: StarletteHTTPException):
        code = STATUS_TO_CODE.get(exc.status_code, "server_error" if exc.status_code >= 500 else "bad_request")
        return error_response(exc.status_code, code, msg(code, request_lang(request)))

    @app.exception_handler(Exception)
    async def unhandled_handler(request: Request, exc: Exception):
        log.exception("Unhandled error on %s %s", request.method, request.url.path)
        return error_response(500, "server_error", msg("server_error", request_lang(request)))
