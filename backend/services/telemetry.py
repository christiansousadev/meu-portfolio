"""Métricas sem conteúdo das conversas, retenção e cotas compartilhadas."""

import hashlib
import hmac
import json
import logging
import math
import os
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from core.config import settings

RETENTION_DAYS = 90
_SOURCES = {
    "local_json", "local_fallback", "ai_gemini", "ai_ollama",
    "error_gemini", "error_ollama", "error_internal", "legacy",
}


@contextmanager
def _connection():
    path = settings.data_dir / "telemetry.sqlite3"
    db = sqlite3.connect(path, timeout=30)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA secure_delete=ON")
        with db:
            yield db
    finally:
        db.close()


def _iso(when):
    return when.astimezone(timezone.utc).isoformat(timespec="milliseconds")


def _trace(value):
    try:
        return str(UUID(str(value)))
    except ValueError:
        return str(uuid4())


def initialize():
    """Executado no lifespan, antes de qualquer worker aceitar requisições."""
    settings.data_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = settings.data_dir / "telemetry.sqlite3"
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    os.close(fd)
    os.chmod(path, 0o600)
    with _connection() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS chats (
                id INTEGER PRIMARY KEY, timestamp TEXT NOT NULL, trace_id TEXT NOT NULL,
                source TEXT NOT NULL, response_time_ms INTEGER NOT NULL
            );
            CREATE INDEX IF NOT EXISTS chats_time ON chats(timestamp, id);
            CREATE INDEX IF NOT EXISTS chats_latency ON chats(response_time_ms);
            CREATE TABLE IF NOT EXISTS views (
                id INTEGER PRIMARY KEY, timestamp TEXT NOT NULL, trace_id TEXT NOT NULL, page_path TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS views_time ON views(timestamp, id);
            CREATE TABLE IF NOT EXISTS totals (
                id INTEGER PRIMARY KEY CHECK(id = 1),
                chats INTEGER NOT NULL, latency INTEGER NOT NULL, views INTEGER NOT NULL
            );
            INSERT OR IGNORE INTO totals VALUES(1, 0, 0, 0);
            CREATE TRIGGER IF NOT EXISTS chats_added AFTER INSERT ON chats BEGIN
                UPDATE totals SET chats = chats + 1, latency = latency + NEW.response_time_ms;
            END;
            CREATE TRIGGER IF NOT EXISTS chats_removed AFTER DELETE ON chats BEGIN
                UPDATE totals SET chats = chats - 1, latency = latency - OLD.response_time_ms;
            END;
            CREATE TRIGGER IF NOT EXISTS views_added AFTER INSERT ON views BEGIN
                UPDATE totals SET views = views + 1;
            END;
            CREATE TRIGGER IF NOT EXISTS views_removed AFTER DELETE ON views BEGIN
                UPDATE totals SET views = views - 1;
            END;
            CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS requests (bucket BLOB NOT NULL, expires REAL NOT NULL);
            CREATE INDEX IF NOT EXISTS requests_bucket ON requests(bucket);
            CREATE INDEX IF NOT EXISTS requests_expire ON requests(expires);
        """)
    for filename in ("chat_logs.jsonl", "analytics.jsonl"):
        _migrate_legacy(filename)
    purge_if_due()


def _signature(stat):
    return f"{stat.st_dev}:{stat.st_ino}:{stat.st_size}:{stat.st_mtime_ns}"


def _migrate_legacy(filename):
    # O operador para a versão antiga antes do upgrade. Uma mudança no arquivo
    # interrompe a migração para que registros novos não sejam removidos.
    path = settings.data_dir / filename
    key = f"migration:{filename}"
    with _connection() as db:
        db.execute("BEGIN IMMEDIATE")
        if not path.exists():
            return
        signature = _signature(path.stat())
        previous = db.execute("SELECT value FROM metadata WHERE key=?", (key,)).fetchone()
        if previous and previous["value"] != signature:
            raise RuntimeError(f"Arquivo legado alterado após migração: {filename}")
        if not previous:
            cutoff = datetime.now(timezone.utc) - timedelta(days=RETENTION_DAYS)
            imported = 0
            discarded = 0
            with path.open("rb") as stream:
                for line in stream:
                    try:
                        record = json.loads(line)
                        if not isinstance(record, dict):
                            raise ValueError("registro")
                        stamp = datetime.fromisoformat(record["timestamp"])
                        if stamp.tzinfo is None:
                            raise ValueError("timezone")
                        if stamp < cutoff or stamp > datetime.now(timezone.utc):
                            discarded += 1
                            continue
                        if filename == "chat_logs.jsonl":
                            _add_chat(db, _iso(stamp), record.get("trace_id"), record.get("source"), record.get("response_time_ms", 0))
                        elif record.get("event_type") == "page_view":
                            _add_view(db, _iso(stamp), record.get("trace_id"), record.get("page_path"))
                        else:
                            discarded += 1
                            continue
                        imported += 1
                    except (ValueError, TypeError, KeyError, OverflowError):
                        discarded += 1
                if _signature(os.fstat(stream.fileno())) != signature:
                    raise RuntimeError(f"Escrita concorrente detectada em {filename}")
            db.execute("INSERT INTO metadata VALUES (?, ?)", (key, signature))
            logging.info("Migração de métricas %s: %d importadas, %d descartadas", filename, imported, discarded)

    # Somente remover a fonte após commit. Se o processo parar entre as fases,
    # o marcador impede duplicação e o próximo boot completa a remoção.
    with _connection() as db:
        db.execute("BEGIN IMMEDIATE")
        if path.exists():
            if _signature(path.stat()) != signature:
                raise RuntimeError(f"Arquivo legado mudou antes da limpeza: {filename}")
            path.unlink()


def _add_chat(db, stamp, trace, source, duration):
    duration = round(max(0, min(float(duration), 86_400_000)))
    db.execute(
        "INSERT INTO chats(timestamp,trace_id,source,response_time_ms) VALUES (?,?,?,?)",
        (stamp, _trace(trace), source if source in _SOURCES else "legacy", duration),
    )


def record_chat(trace, source, duration):
    with _connection() as db:
        _add_chat(db, _iso(datetime.now(timezone.utc)), trace, source, duration)


def _add_view(db, stamp, trace, path):
    db.execute(
        "INSERT INTO views(timestamp,trace_id,page_path) VALUES (?,?,?)",
        (stamp, _trace(trace), "/" if path == "/" else "/other"),
    )


def record_view(trace, path):
    with _connection() as db:
        _add_view(db, _iso(datetime.now(timezone.utc)), trace, path)


def recent_chats(limit=100, offset=0):
    with _connection() as db:
        rows = db.execute(
            """SELECT timestamp,trace_id,source,response_time_ms FROM chats
               ORDER BY timestamp DESC,id DESC LIMIT ? OFFSET ?""",
            (max(0, min(limit, 100)), max(offset, 0)),
        )
        return [dict(row) for row in rows]


def count_chats():
    with _connection() as db:
        return db.execute("SELECT chats FROM totals").fetchone()[0]


def dashboard_stats():
    with _connection() as db:
        db.execute("BEGIN")
        total = db.execute("SELECT chats,latency,views FROM totals").fetchone()
        count = total["chats"]
        percentile = db.execute(
            "SELECT response_time_ms FROM chats ORDER BY response_time_ms DESC LIMIT 1 OFFSET ?",
            (count - math.ceil(count * 0.95),),
        ).fetchone()
        events = db.execute(
            """SELECT timestamp,trace_id,page_path,'page_view' AS event_type FROM views
               ORDER BY timestamp DESC,id DESC LIMIT 10"""
        )
        last = db.execute("SELECT value FROM metadata WHERE key='last_purge_at'").fetchone()
        return {
            "total_chats": count, "total_views": total["views"],
            "avg_response_ms": round(total["latency"] / count, 2) if count else 0,
            "p95_response_ms": percentile[0] if percentile else 0,
            "recent_events": [dict(row) for row in events],
            "last_purge_at": last[0] if last else None,
        }


def purge(*, only_if_due=False):
    now = datetime.now(timezone.utc)
    cutoff = _iso(now - timedelta(days=RETENTION_DAYS))
    with _connection() as db:
        db.execute("BEGIN IMMEDIATE")
        if only_if_due:
            last = db.execute("SELECT value FROM metadata WHERE key='last_purge_at'").fetchone()
            if last and datetime.fromisoformat(last[0]) > now - timedelta(hours=1):
                return
        chats = db.execute("DELETE FROM chats WHERE timestamp < ?", (cutoff,)).rowcount
        views = db.execute("DELETE FROM views WHERE timestamp < ?", (cutoff,)).rowcount
        db.execute("DELETE FROM requests WHERE expires <= ?", (now.timestamp(),))
        db.execute("INSERT OR REPLACE INTO metadata VALUES ('last_purge_at', ?)", (_iso(now),))
    return {"chat_removed": chats, "analytics_removed": views}


def purge_if_due():
    return purge(only_if_due=True)


def rate_limit(path, client_ip, maximum, period):
    """Reserva uma vaga atomicamente, usando identificadores com expiração."""
    bucket = hmac.digest(settings.jwt_secret.encode(), f"{path}\0{client_ip}".encode(), hashlib.sha256)
    with _connection() as db:
        db.execute("BEGIN IMMEDIATE")
        now = time.time()
        db.execute("DELETE FROM requests WHERE expires <= ?", (now,))
        count = db.execute("SELECT COUNT(*) FROM requests WHERE bucket=?", (bucket,)).fetchone()[0]
        if count >= maximum:
            return False
        db.execute("INSERT INTO requests VALUES (?, ?)", (bucket, now + period))
        return True
