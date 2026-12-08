"""Aplicação FastAPI: `uvicorn app.api.main:app --reload`."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.routes import router
from app.core.exceptions import (
    ATError,
    ConfigError,
    ExternalServiceError,
    InvalidInputError,
    MatchNotFoundError,
    PlayerNotFoundError,
)

app = FastAPI(
    title="AT: Análise de Partidas de Futebol",
    description="Perfis de jogadores, sumarização e narração de partidas (StatsBomb + LLM via Groq).",
    version="1.0.0",
)
app.include_router(router)

HTTP_STATUS: dict[type[ATError], int] = {
    MatchNotFoundError: 404,
    PlayerNotFoundError: 404,
    InvalidInputError: 422,
    ExternalServiceError: 503,
    ConfigError: 503,
}


@app.exception_handler(ATError)
async def _domain_error(_: Request, exc: ATError) -> JSONResponse:
    return JSONResponse(
        status_code=HTTP_STATUS.get(type(exc), 500),
        content={"detail": str(exc), "suggestions": getattr(exc, "suggestions", [])},
    )


@app.exception_handler(RequestValidationError)
async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    """Validação do Pydantic no mesmo formato `ErrorResponse` dos erros de domínio."""
    problems = [f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": "; ".join(problems), "suggestions": []})
