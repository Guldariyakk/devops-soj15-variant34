"""Мониторинг эндпоинттері: /health, /health/live, /metrics."""
import logging
import os
import platform
import socket
import time
from datetime import datetime, timezone

from flask import Blueprint, Response, current_app, jsonify
from sqlalchemy import text

from ..extensions import db
from ..metrics import metrics_payload
from ..services.storage import storage_status

bp = Blueprint("health", __name__)
log = logging.getLogger(__name__)
STARTED_AT = time.time()


def check_database() -> dict:
    started = time.perf_counter()
    try:
        db.session.execute(text("SELECT 1"))
        version = db.session.execute(text("SELECT version()")).scalar() if _is_pg() else "SQLite"
        db.session.rollback()
        return {
            "status": "ok",
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            "engine": db.engine.dialect.name,
            "version": str(version).split(" on ")[0],
        }
    except Exception as exc:  # ДҚ қолжетімсіз болса, қате мәтінін қайтару
        db.session.rollback()
        log.error("database_unavailable", extra={"error": str(exc).splitlines()[0]})
        return {
            "status": "error",
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            "engine": db.engine.dialect.name,
            "error": str(exc).splitlines()[0][:300],
        }


def _is_pg() -> bool:
    return db.engine.dialect.name == "postgresql"


def health_report() -> tuple[dict, int]:
    database = check_database()
    storage = storage_status()
    healthy = database["status"] == "ok" and storage["status"] == "ok"
    report = {
        "status": "ok" if healthy else "error",
        "service": current_app.config["APP_NAME"],
        "version": current_app.config["APP_VERSION"],
        "environment": current_app.config["APP_ENV"],
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "uptime_seconds": int(time.time() - STARTED_AT),
        "host": socket.gethostname(),
        "pid": os.getpid(),
        "python": platform.python_version(),
        "checks": {
            "application": {"status": "ok"},
            "database": database,
            "storage": {k: v for k, v in storage.items() if k != "path"},
        },
    }
    if not healthy:
        log.warning("health_check_failed", extra={"database": database["status"], "storage": storage["status"]})
    return report, 200 if healthy else 503


@bp.get("/health")
def health():
    report, code = health_report()
    resp = jsonify(report)
    resp.headers["Cache-Control"] = "no-store"
    return resp, code


@bp.get("/health/live")
def live():
    return jsonify({"status": "alive", "uptime_seconds": int(time.time() - STARTED_AT)})


@bp.get("/metrics")
def metrics():
    payload, content_type = metrics_payload()
    return Response(payload, mimetype=content_type.split(";")[0], headers={"Cache-Control": "no-store"})
