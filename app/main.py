"""Ponto de entrada da API: cria o app, registra as rotas e o tratamento centralizado de erros.

Executar: uvicorn app.main:app  ->  Swagger em http://127.0.0.1:8000/docs
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

from app.api import router
from app.business import BusinessError
from app.database import init_db

logger = logging.getLogger("agendafacil")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="AgendaFácil API",
    version="1.0.0",
    description=(
        "API REST para agendamento de serviços. Horários no fuso America/Sao_Paulo; "
        "expediente das 08:00 às 18:00."
    ),
    lifespan=lifespan,
)
app.include_router(router)


def error(status_code: int, code: str, detail: str, **extra) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"code": code, "detail": detail, **extra})


@app.exception_handler(BusinessError)
async def business_error_handler(_request: Request, exc: BusinessError):
    return error(exc.status_code, exc.code, exc.message)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_request: Request, exc: RequestValidationError):
    fields = [
        {"field": ".".join(str(part) for part in e["loc"][1:]), "message": e["msg"]}
        for e in exc.errors()
    ]
    return error(422, "VALIDATION_ERROR", "Dados inválidos na requisição.", errors=fields)


@app.exception_handler(OperationalError)
async def database_error_handler(request: Request, exc: OperationalError):
    # Falha transitória de infraestrutura (banco travado, indisponível, erro de E/S).
    # O detalhe técnico vai só para o log do servidor; o cliente recebe uma mensagem genérica.
    logger.error("Falha de banco em %s %s: %s", request.method, request.url.path, exc)
    return JSONResponse(
        status_code=503,
        content={"code": "DATABASE_UNAVAILABLE", "detail": "Serviço temporariamente indisponível. Tente novamente em instantes."},
        headers={"Retry-After": "5"},
    )


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception):
    logger.error("Erro inesperado em %s %s", request.method, request.url.path, exc_info=exc)
    return error(500, "INTERNAL_ERROR", "Erro interno inesperado. A operação não foi concluída.")
