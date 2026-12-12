"""Documentos de conteúdo, publicação atômica e revisões de edição."""

import hashlib
import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Callable

from fastapi import HTTPException
from pydantic import ValidationError

from core.config import settings
from core.logging_config import audit_file_write
from schemas.portfolio import AllowedConfigFile, validate_payload


def resolve_path(filename: AllowedConfigFile) -> Path:
    root = settings.data_dir.resolve()
    path = (root / filename.value).resolve()
    if path.parent != root:
        raise HTTPException(400, "Arquivo não permitido.")
    return path


@contextmanager
def config_lock():
    """Lock liberado pelo SO mesmo se o processo morrer durante a publicação."""
    settings.data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = settings.data_dir / ".publish.lock"
    with os.fdopen(os.open(path, os.O_CREAT | os.O_RDWR, 0o600), "r+b") as lock:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            yield
        finally:
            if os.name == "nt":
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(lock, fcntl.LOCK_UN)


def atomic_write(path: Path, content: bytes):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", delete=False) as stream:
            temp = Path(stream.name)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
        if os.name == "posix":
            directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def _decode(filename, raw):
    try:
        return validate_payload(filename, json.loads(raw))
    except (ValidationError, KeyError, ValueError, TypeError) as exc:
        raise HTTPException(503, f"Conteúdo indisponível: {filename.value}.") from exc


def _read_bytes_locked(filename):
    path = resolve_path(filename)
    if not path.exists():
        candidates = (path.with_name(f"{path.name}.example"), settings.template_dir / f"{path.name}.example")
        example = next((file for file in candidates if file.is_file()), None)
        if example is None:
            raise HTTPException(503, f"Template ausente: {filename.value}.")
        raw = example.read_bytes()
        _decode(filename, raw)
        atomic_write(path, raw)
        return raw
    return path.read_bytes()


def read_current_locked(filename):
    return _decode(filename, _read_bytes_locked(filename))


def read_versioned(filename: AllowedConfigFile) -> tuple[dict, str]:
    try:
        raw = resolve_path(filename).read_bytes()
    except FileNotFoundError:
        with config_lock():
            raw = _read_bytes_locked(filename)
    return _decode(filename, raw), hashlib.sha256(raw).hexdigest()


def read_config(filename: AllowedConfigFile) -> dict:
    return read_versioned(filename)[0]


def write_config(
    filename: AllowedConfigFile, payload: dict, actor: str, expected_revision: str | None,
    before_publish: Callable[[dict], None] | None = None,
) -> tuple[int, str]:
    if not expected_revision:
        raise HTTPException(428, "Informe a revisão do documento antes de salvar.")
    path = resolve_path(filename)
    raw = json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False).encode("utf-8")
    try:
        with config_lock():
            current = _read_bytes_locked(filename)
            if hashlib.sha256(current).hexdigest() != expected_revision:
                raise HTTPException(412, "O documento foi alterado em outra sessão.")
            if before_publish:
                before_publish(payload)
            atomic_write(path, raw)
    except (OSError, HTTPException) as exc:
        audit_file_write(filename=filename.value, resource_path=str(path), actor=actor,
                         bytes_written=0, action="update", status="failure", error=type(exc).__name__)
        raise
    audit_file_write(filename=filename.value, resource_path=str(path), actor=actor,
                     bytes_written=len(raw), action="update", status="success")
    return len(raw), hashlib.sha256(raw).hexdigest()
