"""Aplicação FastAPI: API + PWA da rouparia."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .config import config
from .db import migrar
from .routers import auth, cadastro, dashboard, movimentacoes, qr
from .vision import descrever_provedor

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("uniformes")

ESTATICOS = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    config.preparar_diretorios()
    migrar()
    logger.info("Banco em %s | visão: %s", config.banco, descrever_provedor())
    yield


aplicacao = FastAPI(
    title="Controle de Uniformes Hospitalares",
    description=(
        "Entrega e devolução de uniformes com evidência fotográfica, conferência "
        "por IA, rastreabilidade por QR Code e auditoria encadeada por hash — sem RFID."
    ),
    version=__version__,
    lifespan=ciclo_de_vida,
)

for modulo in (auth, cadastro, movimentacoes, dashboard, qr):
    aplicacao.include_router(modulo.roteador)


@aplicacao.exception_handler(Exception)
async def erro_inesperado(request: Request, erro: Exception) -> JSONResponse:
    logger.exception("Falha não tratada em %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Erro interno. Consulte os logs do servidor."})


@aplicacao.get("/api/saude", tags=["infra"])
def saude() -> dict[str, Any]:
    return {"status": "ok", "versao": __version__, "visao": descrever_provedor()}


aplicacao.mount("/app", StaticFiles(directory=ESTATICOS, html=True), name="pwa")


@aplicacao.get("/", include_in_schema=False)
def raiz() -> FileResponse:
    return FileResponse(ESTATICOS / "index.html")


@aplicacao.get("/sw.js", include_in_schema=False)
def serviceworker() -> FileResponse:
    # O service worker precisa ficar na raiz para controlar todo o escopo do site.
    return FileResponse(ESTATICOS / "sw.js", media_type="application/javascript")


@aplicacao.get("/manifest.webmanifest", include_in_schema=False)
def manifesto() -> FileResponse:
    return FileResponse(ESTATICOS / "manifest.webmanifest", media_type="application/manifest+json")
