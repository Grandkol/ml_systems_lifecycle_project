import json
import logging
import os
import time
from threading import Lock
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

logger = logging.getLogger("uvicorn.error")


class Answer(BaseModel):
    answer: str
    version: str
    request_id: str


def create_app(rag, version: str | None = None) -> FastAPI:
    version = version or os.environ["RAG_VERSION"]
    limit = int(os.getenv("MAX_QUESTION_LENGTH", "2000"))
    if limit < 1 or not version.strip():
        raise ValueError("Проверь RAG_VERSION и MAX_QUESTION_LENGTH")

    class Question(BaseModel):
        model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
        question: str = Field(strict=True, min_length=1, max_length=limit)

    app = FastAPI(title="ML Interview Assistant", version=version)
    model_lock = Lock()

    @app.middleware("http")
    async def log_request(request: Request, call_next):
        started = time.perf_counter()
        request.state.request_id = uuid4().hex
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers["X-Request-ID"] = request.state.request_id
            return response
        finally:
            logger.info(
                json.dumps(
                    {
                        "request_id": request.state.request_id,
                        "method": request.method,
                        "route": getattr(request.scope.get("route"), "path", "unknown"),
                        "status": status,
                        "version": version,
                        "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                    }
                )
            )

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request: Request, exc: RequestValidationError):
        messages = {
            "string_too_short": "Вопрос не может быть пустым.",
            "string_type": "Поле question должно быть строкой.",
            "string_too_long": f"Максимальная длина вопроса — {limit} символов.",
            "missing": "Укажите поле question.",
        }
        error_type = exc.errors()[0]["type"]
        reason = messages.get(error_type, "Проверьте формат JSON и поле question.")
        return JSONResponse(
            status_code=422,
            content={
                "detail": reason,
                "request_id": request.state.request_id,
                "version": version,
            },
        )

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/version")
    def get_version():
        return {"version": version}

    @app.post("/ask", response_model=Answer)
    def ask(payload: Question, request: Request):
        request_id = request.state.request_id
        try:
            with model_lock:
                result = rag.generate(payload.question)
            return Answer(
                answer=result["answer"], version=version, request_id=request_id
            )
        except Exception as error:
            logger.error(
                "request_id=%s error_type=%s", request_id, type(error).__name__
            )
            return JSONResponse(
                status_code=500,
                content={
                    "detail": "Ошибка генерации ответа.",
                    "version": version,
                    "request_id": request_id,
                },
            )

    return app
