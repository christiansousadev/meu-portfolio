"""Copy a stopped portfolio's persistent content to a verifiable directory."""
import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
from pathlib import Path
from contextlib import closing
from urllib.parse import unquote, urlsplit


CONFIG_FILES = ("portfolio.json", "portfolio_data.json", "runtime_state.json")
DATABASE = "telemetry.sqlite3"
MANIFEST = "manifest.json"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def entries(root):
    for name in (*CONFIG_FILES, DATABASE):
        path = root / name
        if path.is_symlink():
            raise ValueError(f"Link simbólico inesperado: {name}")
        if path.is_file():
            yield path
    uploads = root / "uploads"
    if uploads.is_symlink():
        raise ValueError("Diretório de uploads é um link simbólico")
    for path in sorted(uploads.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"Link simbólico inesperado: {path.name}")
        if path.is_file():
            yield path


def validate(root):
    files = list(entries(root))
    for name in CONFIG_FILES:
        path = root / name
        if path.is_file() or name != "runtime_state.json":
            document = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(document, dict):
                raise ValueError(f"Configuração inválida: {name}")
            if name == "portfolio.json":
                check_published_media(root, document)
    db = root / DATABASE
    if db.exists():
        with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as conn:
            if conn.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise ValueError("Banco de métricas inconsistente")
    return {path.relative_to(root).as_posix(): digest(path) for path in files}


def check_published_media(root, document):
    for language in ("pt", "en"):
        locale = document.get(language, {})
        urls = [locale.get("hero", {}).get("resumeUrl")]
        for cert in (locale.get("cert") or {}).get("items", []):
            urls.extend((cert.get("badge_url"), cert.get("credential_url")))
        for url in urls:
            if not url:
                continue
            parsed = urlsplit(url)
            if parsed.netloc or not parsed.path.startswith("/api/uploads/"):
                continue
            relative = unquote(parsed.path.removeprefix("/api/"))
            path = (root / relative).resolve()
            if not path.is_relative_to(root / "uploads") or not path.is_file():
                raise ValueError(f"Anexo publicado ausente na cópia: {relative}")


def transfer(action, source, target):
    source = source.resolve(strict=True)
    target = target.absolute()
    if not source.is_dir() or target.exists() or target.is_symlink():
        raise ValueError("Use uma origem existente e um destino novo")
    if target.resolve().is_relative_to(source):
        raise ValueError("Use um destino fora da origem")
    target.parent.mkdir(parents=True, exist_ok=True)
    if action == "restore":
        manifest = json.loads((source / MANIFEST).read_text(encoding="utf-8"))
        if manifest.get("version") != 1 or validate(source) != manifest.get("files"):
            raise ValueError("A verificação de integridade da cópia falhou")
    elif any(source.glob("*.jsonl")):
        raise ValueError("Finalize a migração dos JSONL antes de usar este backup operacional")

    with tempfile.TemporaryDirectory(prefix=".portfolio-backup-", dir=target.parent) as workspace:
        staging = Path(workspace) / "data"
        staging.mkdir(mode=0o700)
        for path in entries(source):
            destination = staging / path.relative_to(source)
            destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            if path.name == DATABASE and path.parent == source and action == "create":
                with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as src:
                    with closing(sqlite3.connect(destination)) as dst:
                        src.backup(dst)
                        dst.execute("PRAGMA journal_mode=DELETE")
                        if dst.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='requests'").fetchone():
                            dst.execute("PRAGMA secure_delete=ON")
                            dst.execute("DELETE FROM requests")
                            dst.commit()
                            dst.execute("VACUUM")
            else:
                shutil.copyfile(path, destination)
            destination.chmod(0o600)
        # An empty installation may have no uploaded files yet.
        for folder in ("badges", "images", "resumes"):
            (staging / "uploads" / folder).mkdir(mode=0o700, parents=True, exist_ok=True)
        hashes = validate(staging)
        if action == "create":
            (staging / MANIFEST).write_text(
                json.dumps({"version": 1, "files": hashes}, indent=2) + "\n", encoding="utf-8"
            )
        elif hashes != manifest["files"]:
            raise ValueError("Conteúdo restaurado diverge do manifesto")
        staging.rename(target)
    return len(hashes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["create", "restore"])
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    count = transfer(args.action, args.source, args.destination)
    print(f"{count} arquivos verificados em {args.destination}")
