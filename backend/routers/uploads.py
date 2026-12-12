from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from core.media import MEDIA_TYPES, media_path

router = APIRouter(prefix="/api/uploads", tags=["uploads"])


@router.api_route("/{category}/{filename}", methods=["GET", "HEAD"])
def get_uploaded_file(category: str, filename: str):
    path = media_path(category, filename)
    if not path.is_file():
        raise HTTPException(404, "Arquivo não encontrado.")
    return FileResponse(path, media_type=MEDIA_TYPES[path.suffix.lower()], filename=filename,
                        content_disposition_type="inline",
                        headers={"Cache-Control": "no-cache", "Content-Security-Policy":
                                 "sandbox; default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'"})
