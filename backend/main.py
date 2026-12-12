"""Same-origin portfolio API."""
import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from core.config import settings
from core.logging_config import configure_logging
from core.media import clean_staged_files
from core.rate_limit import RateLimitMiddleware
from core.security import initialize_sessions
from core.security_headers import SecurityHeadersMiddleware
from core.trace_middleware import TRACE_HEADER, TraceIdMiddleware
from routers import admin, chat, uploads
from schemas.portfolio import AllowedConfigFile
from services import telemetry
from services.config_repo import read_config

configure_logging()


def maintain_data():
    telemetry.purge_if_due()
    clean_staged_files()


async def maintenance_loop():
    while True:
        await asyncio.sleep(3600)
        try:
            await run_in_threadpool(maintain_data)
        except Exception:
            logging.exception("Falha na manutenção periódica")


@asynccontextmanager
async def lifespan(app):
    settings.data_dir.mkdir(mode=0o750, parents=True, exist_ok=True)
    for filename in AllowedConfigFile:
        await run_in_threadpool(read_config, filename)
    await run_in_threadpool(initialize_sessions)
    await run_in_threadpool(telemetry.initialize)
    task = asyncio.create_task(maintenance_loop())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="Portfolio API", lifespan=lifespan,
              docs_url=None if settings.is_production else "/docs",
              redoc_url=None if settings.is_production else "/redoc",
              openapi_url=None if settings.is_production else "/openapi.json")


class RequestPolicyMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST":
            return await self.app(scope, receive, send)
        req = Request(scope)
        path = scope["path"].rstrip("/")
        if path.startswith("/api/admin/"):
            origin = req.headers.get("origin")
            if ((origin is not None and origin not in settings.allowed_origins)
                    or (origin is None and req.headers.get("sec-fetch-site") == "cross-site")):
                return await JSONResponse({"detail": "Origem não autorizada."}, 403)(scope, receive, send)
        if path == "/api/admin/upload-file":
            limit = 21 * 1024 * 1024
        elif path == "/api/admin/config":
            limit = 2 * 1024 * 1024
        else:
            limit = 32 * 1024
        try:
            length = int(req.headers.get("content-length", 0))
        except ValueError:
            return await JSONResponse({"detail": "Tamanho de corpo inválido."}, 400)(scope, receive, send)
        if length > limit:
            return await JSONResponse({"detail": "Requisição muito grande."}, 413)(scope, receive, send)
        total = 0
        async def limited_receive():
            nonlocal total
            message = await receive()
            total += len(message.get("body", b""))
            if total > limit:
                raise HTTPException(413, "Requisição muito grande.")
            return message
        return await self.app(scope, limited_receive, send)


app.add_middleware(RequestPolicyMiddleware)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origins, allow_credentials=True,
                   allow_methods=["GET", "HEAD", "POST", "OPTIONS"], allow_headers=["Content-Type", "If-Match"],
                   expose_headers=["ETag", TRACE_HEADER])
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(TraceIdMiddleware)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    issues = [{"loc": err["loc"], "msg": err["msg"], "type": err["type"]} for err in exc.errors()]
    return JSONResponse({"detail": issues}, 422)


@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc: Exception):
    logging.error("Erro interno em %s (%s)", request.url.path, type(exc).__name__)
    return JSONResponse({"detail": "Erro interno do servidor."}, 500,
                        headers={"Cache-Control": "no-store"})


@app.get("/api/health/live")
def live():
    return {"status": "ok"}


@app.get("/api/health/ready")
def ready():
    try:
        for filename in AllowedConfigFile:
            read_config(filename)
        telemetry.count_chats()
    except Exception as exc:
        logging.error("Falha de prontidão (%s)", type(exc).__name__)
        raise HTTPException(503, "Dados indisponíveis.") from None
    return {"status": "ready"}


app.include_router(chat.router)
app.include_router(admin.router)
app.include_router(uploads.router)
