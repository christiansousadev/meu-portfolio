"""Staged and published portfolio media in the persistent data directory."""
import base64
import binascii
import io
import os
import re
import tempfile
import time
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException
from PIL import Image, UnidentifiedImageError

from core.config import settings
from core.svg import MAX_SVG_BYTES, static_svg
from schemas.portfolio import AllowedConfigFile
from services.config_repo import config_lock, read_current_locked


FOLDERS = {"resume": "resumes", "badge": "badges", "image": "images"}
MEDIA_TYPES = {
    ".pdf": "application/pdf", ".svg": "image/svg+xml", ".png": "image/png",
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
}
FORMATS = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}
MAX_UPLOAD_BYTES = 15 * 1024 * 1024
MAX_IMAGE_BYTES = 5 * 1024 * 1024
STAGING_SECONDS = 86400
_MANAGED = re.compile(r"[0-9a-f]{32}\.(?:pdf|png|webp|jpe?g|svg)\Z")


def media_path(folder, name):
    base = settings.data_dir / "uploads"
    directory = base / folder
    path = directory / name
    if (folder not in FOLDERS.values() or not re.fullmatch(r"[A-Za-z0-9_.-]{1,150}", name)
            or name.startswith(".") or path.suffix.lower() not in MEDIA_TYPES
            or base.is_symlink() or directory.is_symlink() or path.is_symlink()):
        raise HTTPException(404, "Arquivo não encontrado.")
    return path


def url_path(url):
    parts = url.removeprefix("/api/uploads/").split("/")
    if len(parts) != 2 or not url.startswith("/api/uploads/"):
        raise HTTPException(400, "URL de anexo inválida.")
    return media_path(*parts)


def references(doc):
    for lang in ("pt", "en"):
        content = doc.get(lang) or {}
        yield content.get("hero", {}).get("resumeUrl", "")
        for item in (content.get("cert") or {}).get("items", []):
            yield item.get("badge_url", "")
            yield item.get("credential_url", "")


def validate_media(doc):
    for url in references(doc):
        if url.startswith("/api/uploads/") and not url_path(url).is_file():
            raise HTTPException(422, "Anexo ausente. Reenvie o arquivo antes de publicar.")


def clean_staged_files():
    root = settings.data_dir / "uploads"
    cutoff = time.time() - STAGING_SECONDS
    with config_lock():
        live = set(references(read_current_locked(AllowedConfigFile.PORTFOLIO)))
        for folder in FOLDERS.values():
            for path in (root / folder).glob("*"):
                if (_MANAGED.fullmatch(path.name) and not path.is_symlink()
                        and f"/api/uploads/{folder}/{path.name}" not in live
                        and media_path(folder, path.name).is_file() and path.stat().st_mtime < cutoff):
                    path.unlink(missing_ok=True)


def discard(url):
    if not url.startswith("/api/uploads/"):
        return False
    with config_lock():
        if url in references(read_current_locked(AllowedConfigFile.PORTFOLIO)):
            raise HTTPException(409, "O arquivo está publicado. Remova a referência antes de excluí-lo.")
        path = url_path(url)
        if not path.is_file():
            return False
        path.unlink()
        return True


def stage_media(req):
    suffix = Path(req.filename).suffix.lower()
    is_pdf = req.category == "resume"
    if (is_pdf and suffix != ".pdf") or (not is_pdf and suffix not in {*FORMATS, ".svg"}):
        raise HTTPException(422, "Use PDF para currículo ou SVG estático, PNG, JPEG e WebP para imagens.")
    limit = MAX_UPLOAD_BYTES if is_pdf else MAX_IMAGE_BYTES
    if suffix == ".svg":
        limit = MAX_SVG_BYTES
    content = req.content_base64
    if content.startswith("data:"):
        _, sep, content = content.partition(",")
        if not sep:
            raise HTTPException(422, "Formato de upload inválido.")
    if len(content) > ((limit + 2) // 3) * 4:
        raise HTTPException(413, "Arquivo excede o tamanho permitido.")
    try:
        raw = base64.b64decode(content, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(422, "Conteúdo Base64 inválido.") from None
    if len(raw) > limit:
        raise HTTPException(413, "Arquivo excede o tamanho permitido.")
    if is_pdf:
        if not raw.startswith(b"%PDF-") or b"%%EOF" not in raw[-1024:]:
            raise HTTPException(422, "Envie um PDF válido.")
    elif suffix == ".svg":
        try:
            raw = static_svg(raw)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
    else:
        try:
            with Image.open(io.BytesIO(raw), formats=[FORMATS[suffix]]) as image:
                if image.width * image.height > 24_000_000:
                    raise HTTPException(422, "A resolução da imagem excede o limite.")
                image.verify()
        except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError, SyntaxError):
            raise HTTPException(422, "O conteúdo não corresponde ao formato de imagem.") from None

    folder = FOLDERS[req.category]
    name = f"{uuid4().hex}{suffix}"
    path = media_path(folder, name)
    path.parent.mkdir(mode=0o750, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            f.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        temp.chmod(0o640)
        os.replace(temp, path)
        if os.name == "posix":
            directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
    finally:
        temp.unlink(missing_ok=True)
    return {"status": "sucesso", "url": f"/api/uploads/{folder}/{name}",
            "filename": name, "size": len(raw), "replaced_previous": False}
