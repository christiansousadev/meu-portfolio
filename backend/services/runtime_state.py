"""Seleção dos provedores implementados e configurados nesta instalação."""

import json
import logging

from core.config import settings
from services.config_repo import atomic_write, config_lock


def available_providers() -> list[str]:
    providers = ["json_only"]
    if settings.gemini_api_key and settings.gemini_model:
        providers.append("gemini")
    if settings.ollama_url and settings.ollama_model:
        providers.append("ollama")
    return providers


def get_active_interpreter() -> str:
    provider = settings.active_interpreter_default
    try:
        raw = json.loads((settings.data_dir / "runtime_state.json").read_bytes())
        if isinstance(raw, dict):
            provider = raw.get("active_interpreter", provider)
    except FileNotFoundError:
        pass
    except (ValueError, OSError):
        logging.warning("Estado do provedor indisponível. Aplicando configuração padrão.")
    return provider if provider in available_providers() else "json_only"


def set_active_interpreter(provider: str) -> str:
    if provider not in available_providers():
        raise ValueError("Provedor indisponível ou com configuração incompleta.")
    with config_lock():
        payload = json.dumps({"active_interpreter": provider}).encode()
        atomic_write(settings.data_dir / "runtime_state.json", payload)
    return provider
