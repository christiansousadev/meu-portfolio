"""Authenticated editorial, monitoring and media endpoints."""
import hmac
import logging
from urllib.parse import urlsplit

import bcrypt
import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from pydantic import ValidationError

from core.config import settings
from core.logging_config import audit_logger
from core.media import discard, stage_media, validate_media
from core.proxy import get_client_ip
from core.security import SESSION_COOKIE_NAME, create_access_token, revoke_session, verify_token
from schemas.portfolio import (
    AllowedConfigFile, ConfigUpdateRequest, DeleteFileRequest, InterpreterRequest,
    LoginRequest, UploadFileRequest, validate_payload,
)
from services import telemetry
from services.config_repo import read_versioned, write_config
from services.runtime_state import available_providers, get_active_interpreter, set_active_interpreter

router = APIRouter(prefix="/api/admin")
_COOKIE_PATH = "/api/admin"


@router.get("/turnstile-key")
def turnstile_key():
    return {"site_key": settings.turnstile_site_key or "", "required": bool(settings.turnstile_secret_key)}


def verify_turnstile_token(token, remote_ip):
    if not settings.turnstile_secret_key:
        return not settings.is_production
    if not token.strip():
        return False
    payload = {"secret": settings.turnstile_secret_key, "response": token}
    if remote_ip != "unknown":
        payload["remoteip"] = remote_ip
    try:
        res = httpx.post("https://challenges.cloudflare.com/turnstile/v0/siteverify",
                         data=payload, timeout=httpx.Timeout(6, connect=3), follow_redirects=False)
        res.raise_for_status()
        result = res.json()
    except (httpx.HTTPError, ValueError):
        raise HTTPException(503, "Verificação de segurança indisponível. Tente novamente.") from None
    allowed_hosts = {urlsplit(origin).hostname for origin in settings.allowed_origins}
    return result.get("success") is True and (not settings.is_production or result.get("hostname") in allowed_hosts)


@router.post("/login")
def admin_login(req: LoginRequest, request: Request, response: Response):
    if not verify_turnstile_token(req.turnstile_token, get_client_ip(request)):
        raise HTTPException(400, "Conclua novamente a verificação de segurança.")
    if not settings.admin_user or not settings.admin_password_hash:
        raise HTTPException(503, "Autenticação indisponível.")
    password = req.password.encode()
    # Always do the expensive comparison even when the user or password length is incorrect.
    password_ok = bcrypt.checkpw(password[:72], settings.admin_password_hash.encode())
    user_ok = hmac.compare_digest(req.username.encode(), settings.admin_user.encode())
    if not (user_ok and password_ok and len(password) <= 72):
        audit_logger.warning("Login recusado", extra={"event": "auth_failed"})
        raise HTTPException(401, "Credenciais inválidas.")
    response.set_cookie(SESSION_COOKIE_NAME, create_access_token(settings.admin_user),
                        max_age=settings.jwt_expiration_minutes * 60, httponly=True,
                        secure=settings.is_production, samesite="lax", path=_COOKIE_PATH)
    audit_logger.info("Login administrativo", extra={"event": "auth_success"})
    return {"status": "sucesso"}


@router.post("/logout")
def logout(request: Request, response: Response):
    revoke_session(request.cookies.get(SESSION_COOKIE_NAME))
    response.delete_cookie(SESSION_COOKIE_NAME, httponly=True, secure=settings.is_production,
                           samesite="lax", path=_COOKIE_PATH)
    return {"status": "sucesso"}


@router.get("/logs")
def logs(limit: int = Query(100, ge=1, le=100), offset: int = Query(0, ge=0),
         admin: str = Depends(verify_token)):
    return {"logs": telemetry.recent_chats(limit, offset), "limit": limit, "offset": offset,
            "total": telemetry.count_chats()}


@router.get("/stats")
def stats(admin: str = Depends(verify_token)):
    return {**telemetry.dashboard_stats(), "active_interpreter": get_active_interpreter(),
            "available_providers": available_providers()}


@router.get("/interpreter")
def interpreter(admin: str = Depends(verify_token)):
    return {"active": get_active_interpreter(), "available": available_providers()}


@router.post("/interpreter")
def update_interpreter(req: InterpreterRequest, admin: str = Depends(verify_token)):
    if req.provider not in available_providers():
        raise HTTPException(422, "Provedor indisponível neste ambiente.")
    active = set_active_interpreter(req.provider)
    audit_logger.info("Motor de resposta atualizado", extra={"event": "config_change", "actor": admin, "value": active})
    return {"status": "sucesso", "active": active}


@router.get("/config")
def get_config(filename: AllowedConfigFile, response: Response, admin: str = Depends(verify_token)):
    content, revision = read_versioned(filename)
    response.headers["ETag"] = f'"{revision}"'
    response.headers["Cache-Control"] = "no-store, no-transform"
    return content


@router.post("/config")
def update_config(req: ConfigUpdateRequest, response: Response,
                  if_match: str | None = Header(None), admin: str = Depends(verify_token)):
    try:
        content = validate_payload(req.filename, req.content)
    except ValidationError as exc:
        problems = exc.errors(include_input=False, include_context=False, include_url=False)
        logging.info("Configuração rejeitada", extra={"event": "invalid_config", "file_name": req.filename.value})
        raise HTTPException(422, problems) from None
    written, revision = write_config(req.filename, content, admin, if_match.strip('"') if if_match else None,
                                     before_publish=validate_media if req.filename == AllowedConfigFile.PORTFOLIO else None)
    response.headers["ETag"] = f'"{revision}"'
    response.headers["Cache-Control"] = "no-store, no-transform"
    return {"status": "sucesso", "bytes_written": written}


@router.post("/retention/purge")
def purge(admin: str = Depends(verify_token)):
    counts = telemetry.purge()
    audit_logger.info("Retenção executada", extra={"event": "data_retention_triggered", **counts})
    return {"status": "sucesso", "actor": admin, "retention_days": 90,
            "chat_logs_deleted": counts["chat_removed"], "analytics_deleted": counts["analytics_removed"]}


@router.post("/upload-file")
def upload(req: UploadFileRequest, admin: str = Depends(verify_token)):
    result = stage_media(req)
    audit_logger.info("Anexo recebido", extra={"event": "admin_file_uploaded", "actor": admin,
                                               "category": req.category, "size": result["size"]})
    return result


@router.post("/delete-file")
def delete(req: DeleteFileRequest, admin: str = Depends(verify_token)):
    removed = discard(req.url)
    if removed:
        audit_logger.info("Anexo removido", extra={"event": "admin_file_deleted", "actor": admin})
    return {"status": "sucesso" if removed else "ignorado"}
