"""Validated process configuration, loaded once at startup."""
import os
import re
import secrets
from dataclasses import dataclass
from ipaddress import ip_network
from pathlib import Path
from urllib.parse import urlsplit

import bcrypt
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
if not os.environ.get("PORTFOLIO_DATA_DIR") and os.getenv("ENV", "development") == "development":
    load_dotenv(BASE_DIR / ".env")

DATA_DIR = Path(os.getenv("PORTFOLIO_DATA_DIR") or BASE_DIR / "data").resolve()
PORTFOLIO_DATA_PATH = DATA_DIR / "portfolio_data.json"


def sanitize_bcrypt_hash(value):
    value = (value or "").strip().strip("\"'").replace("$$", "$")
    return value if re.fullmatch(r"\$2[aby]\$(?:0[4-9]|[12][0-9]|3[01])\$[./A-Za-z0-9]{53}", value) else ""


@dataclass(frozen=True)
class Settings:
    env: str
    is_production: bool
    jwt_secret: str
    jwt_algorithm: str
    jwt_expiration_minutes: int
    allowed_origins: list[str]
    gemini_api_key: str | None
    gemini_model: str | None
    ollama_url: str | None
    ollama_model: str
    active_interpreter_default: str
    admin_user: str | None
    admin_password_hash: str | None
    turnstile_secret_key: str | None
    turnstile_site_key: str | None
    trusted_proxies: list[str]
    base_dir: Path = BASE_DIR
    data_dir: Path = DATA_DIR
    template_dir: Path = BASE_DIR / "templates" if (BASE_DIR / "templates").is_dir() else BASE_DIR / "data"
    portfolio_data_path: Path = PORTFOLIO_DATA_PATH


def _load_settings() -> Settings:
    env = os.getenv("ENV", "development").strip().lower()
    if env not in {"development", "production", "test"}:
        raise RuntimeError("ENV deve ser development, test ou production.")
    prod = env == "production"
    secret = os.getenv("JWT_SECRET", "")
    if prod and len(secret.encode()) < 32:
        raise RuntimeError("JWT_SECRET deve ter ao menos 32 bytes em produção.")
    ttl = int(os.getenv("JWT_EXPIRATION_MINUTES", "60"))
    if not 1 <= ttl <= 1440:
        raise RuntimeError("JWT_EXPIRATION_MINUTES deve estar entre 1 e 1440.")
    origins = [s.strip().rstrip("/") for s in os.getenv("ALLOWED_ORIGINS", "").split(",") if s.strip()]
    if prod and not origins:
        raise RuntimeError("ALLOWED_ORIGINS é obrigatório em produção.")
    for origin in origins:
        parts = urlsplit(origin)
        if (parts.scheme not in ({"https"} if prod else {"http", "https"}) or not parts.hostname
                or "*" in origin or parts.username or parts.password or parts.path or parts.query or parts.fragment):
            raise RuntimeError("Origem inválida em ALLOWED_ORIGINS.")
    proxies = [s.strip() for s in os.getenv("TRUSTED_PROXIES", "").split(",") if s.strip()]
    for proxy in proxies:
        if ip_network(proxy, strict=False).prefixlen == 0:
            raise RuntimeError("TRUSTED_PROXIES não aceita a rede inteira.")
    site_key = os.getenv("TURNSTILE_SITE_KEY") or None
    challenge_secret = os.getenv("TURNSTILE_SECRET_KEY") or None
    if bool(site_key) != bool(challenge_secret) or (prod and not site_key):
        raise RuntimeError("Configure o par TURNSTILE_SITE_KEY e TURNSTILE_SECRET_KEY.")
    user = os.getenv("ADMIN_USER") or None
    raw_hash = os.getenv("ADMIN_PASSWORD_HASH")
    password_hash = sanitize_bcrypt_hash(raw_hash)
    if raw_hash and not password_hash:
        raise RuntimeError("ADMIN_PASSWORD_HASH deve conter um hash bcrypt válido.")
    if prod and (not user or not password_hash or os.getenv("ADMIN_PASSWORD")):
        raise RuntimeError("Configure ADMIN_USER e ADMIN_PASSWORD_HASH em produção. Remova ADMIN_PASSWORD.")
    if not prod and not password_hash and os.getenv("ADMIN_PASSWORD"):
        raw = os.environ["ADMIN_PASSWORD"].encode()
        if len(raw) > 72:
            raise RuntimeError("ADMIN_PASSWORD excede o limite bcrypt de 72 bytes.")
        password_hash = bcrypt.hashpw(raw, bcrypt.gensalt()).decode()
    return Settings(
        env=env, is_production=prod, jwt_algorithm="HS256",
        jwt_secret=secret or secrets.token_urlsafe(48), jwt_expiration_minutes=ttl,
        allowed_origins=origins or ["http://localhost:5173", "http://127.0.0.1:5173"],
        gemini_api_key=os.getenv("GEMINI_API_KEY") or None,
        gemini_model=os.getenv("GEMINI_MODEL") or None, ollama_url=os.getenv("OLLAMA_URL") or None,
        ollama_model=os.getenv("OLLAMA_MODEL") or "llama3",
        active_interpreter_default=os.getenv("ACTIVE_INTERPRETER") or "json_only",
        admin_user=user, admin_password_hash=password_hash or None,
        turnstile_secret_key=challenge_secret, turnstile_site_key=site_key, trusted_proxies=proxies,
    )


settings = _load_settings()
