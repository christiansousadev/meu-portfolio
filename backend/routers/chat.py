"""Consulta pública de conteúdo, assistente e métricas mínimas."""

import logging
import sqlite3
import time

from fastapi import APIRouter, BackgroundTasks, HTTPException
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from core.trace_context import get_trace_id
from schemas.portfolio import AllowedConfigFile, AnalyticsEvent, ChatRequest
from services import telemetry
from services.config_repo import read_config
from services.llm import ProviderUnavailable, fallback, local_answer, provider_answer
from services.runtime_state import get_active_interpreter

router = APIRouter()


@router.get("/api/portfolio")
def get_portfolio():
    return read_config(AllowedConfigFile.PORTFOLIO)


def _record_completion(trace, source, started):
    # Executa depois do envio da resposta, inclusive em fallback do provedor.
    try:
        telemetry.record_chat(trace, source, (time.perf_counter() - started) * 1000)
    except (OSError, sqlite3.Error):
        logging.error("Falha ao registrar a métrica de chat.")


@router.post("/api/chat")
async def chat_endpoint(req: ChatRequest, background: BackgroundTasks):
    started = time.perf_counter()
    portfolio = await run_in_threadpool(read_config, AllowedConfigFile.PORTFOLIO)
    reply = local_answer(req.message, portfolio, req.lang)
    source = "local_json"
    status = 200
    if reply is None:
        provider = await run_in_threadpool(get_active_interpreter)
        if provider == "json_only":
            reply = fallback(req.lang)
            source = "local_fallback"
        else:
            factual = await run_in_threadpool(read_config, AllowedConfigFile.PORTFOLIO_DATA)
            try:
                reply = await provider_answer(provider, req.message, portfolio, factual, req.lang)
                source = f"ai_{provider}"
            except ProviderUnavailable:
                status = 503
                reply = fallback(req.lang, failed=True)
                source = f"error_{provider}"

    background.add_task(_record_completion, get_trace_id(), source, started)
    return JSONResponse({"reply": reply, "source": source}, status_code=status)


@router.post("/api/analytics/track")
def track_event(payload: AnalyticsEvent):
    if payload.event != "page_view":
        raise HTTPException(422, "Evento não reconhecido.")
    try:
        telemetry.record_view(get_trace_id(), payload.path)
    except (OSError, sqlite3.Error) as exc:
        logging.error("Falha ao registrar métrica de visita.")
        raise HTTPException(503, "Telemetria temporariamente indisponível.") from exc
    return {"status": "tracked"}
