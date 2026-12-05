"""CourseCheck — Антиплагиат жүйесі. Flask қосымшасының фабрикасы."""
import logging
import os
import time
import uuid
from datetime import timezone

import click
from flask import Flask, g, jsonify, render_template, request
from flask_wtf.csrf import CSRFError
from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge

from .config import KZ_TZ, Config
from .extensions import csrf, db
from .logging_config import configure_logging

INSECURE_KEYS = {"", "dev-only-insecure-key", "change-me-to-a-long-random-string"}
log = logging.getLogger("coursecheck")

CSP = (
    "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
    "font-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; "
    "form-action 'self'; frame-ancestors 'none'"
)


@event.listens_for(Engine, "connect")
def _sqlite_foreign_keys(dbapi_connection, _record):
    """SQLite-та (тек тесттер) сыртқы кілттерді қосу; PostgreSQL-ге әсер етпейді."""
    if dbapi_connection.__class__.__module__.startswith("sqlite3"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def create_app(config_class=Config) -> Flask:
    app = Flask(__name__, instance_relative_config=False)
    app.config.from_object(config_class)
    configure_logging(app.config["LOG_LEVEL"])

    if app.config["APP_ENV"] == "production" and app.config["SECRET_KEY"] in INSECURE_KEYS:
        raise RuntimeError("SECRET_KEY орнатылмаған: .env файлында кездейсоқ мән көрсетіңіз")

    uri = app.config["SQLALCHEMY_DATABASE_URI"]
    if uri.startswith("postgresql"):
        app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
            "pool_pre_ping": True,
            "pool_recycle": 1800,
            "connect_args": {"connect_timeout": 3, "application_name": "coursecheck"},
        }
    elif uri.startswith("sqlite:///"):
        os.makedirs(os.path.dirname(uri[len("sqlite:///"):]), exist_ok=True)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    db.init_app(app)
    csrf.init_app(app)
    from . import models  # noqa: F401  (модельдерді тіркеу)
    from .routes import api, health, web

    app.register_blueprint(web.bp)
    app.register_blueprint(api.bp)
    app.register_blueprint(health.bp)

    register_request_hooks(app)
    register_error_handlers(app)
    register_template_helpers(app)
    register_cli(app)
    return app


def register_request_hooks(app: Flask) -> None:
    from .metrics import LATENCY, REQUESTS

    @app.before_request
    def start_timer():
        g.started = time.perf_counter()
        incoming = request.headers.get("X-Request-ID", "")
        g.request_id = incoming[:64] if incoming.isalnum() else uuid.uuid4().hex[:16]

    @app.after_request
    def finalize(response):
        duration = time.perf_counter() - g.get("started", time.perf_counter())
        endpoint = request.url_rule.rule if request.url_rule else "unmatched"
        if not request.path.startswith("/static"):
            REQUESTS.labels(request.method, endpoint, str(response.status_code)).inc()
            LATENCY.labels(endpoint).observe(duration)
            quiet = request.path in ("/health", "/health/live", "/metrics") and response.status_code < 400
            level = logging.DEBUG if quiet else (logging.WARNING if response.status_code >= 400 else logging.INFO)
            if response.status_code >= 500:
                level = logging.ERROR
            log.log(
                level,
                "http_request",
                extra={
                    "request_id": g.get("request_id"),
                    "method": request.method,
                    "path": request.path,
                    "status": response.status_code,
                    "duration_ms": round(duration * 1000, 2),
                    "remote_addr": request.headers.get("X-Forwarded-For", request.remote_addr),
                },
            )
        response.headers["X-Request-ID"] = g.get("request_id", "")
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        return response


def _wants_json() -> bool:
    return request.path.startswith("/api/") or request.path.startswith("/health")


def register_error_handlers(app: Flask) -> None:
    def render_error(code: int, title: str, message: str):
        if _wants_json():
            return jsonify({"error": message, "status": code}), code
        return render_template("errors/error.html", code=code, title=title, message=message), code

    @app.errorhandler(404)
    def not_found(exc):
        message = exc.description if isinstance(exc, HTTPException) and "табылмады" in str(exc.description) \
            else "Сұралған бет немесе жазба табылмады."
        return render_error(404, "Табылмады", message)

    @app.errorhandler(RequestEntityTooLarge)
    def too_large(_exc):
        mb = app.config["MAX_CONTENT_LENGTH"] // (1024 * 1024)
        log.warning("upload_too_large", extra={"path": request.path, "limit_mb": mb})
        return render_error(413, "Файл тым үлкен", f"Файл өлшемі {mb} МБ-тан аспауы керек.")

    @app.errorhandler(CSRFError)
    def csrf_error(exc):
        log.warning("csrf_rejected", extra={"path": request.path, "reason": exc.description})
        return render_error(400, "Сұрау расталмады", "CSRF токені жоқ немесе жарамсыз. Бетті жаңартып, қайталаңыз.")

    @app.errorhandler(405)
    def method_not_allowed(_exc):
        return render_error(405, "Әдіс рұқсат етілмеген", "Бұл әрекетке HTTP әдісі сәйкес емес.")

    @app.errorhandler(OperationalError)
    def database_down(exc):
        db.session.rollback()
        log.error("database_operational_error", extra={"error": str(exc.orig).splitlines()[0][:300]})
        return render_error(503, "Деректер қоры қолжетімсіз",
                            "PostgreSQL уақытша қолжетімсіз. Жүйе мониторингі бетін тексеріңіз.")

    @app.errorhandler(500)
    def server_error(_exc):
        log.exception("internal_server_error")
        return render_error(500, "Сервер қатесі", "Ішкі қате орын алды. Әкімшіге хабарлаңыз.")


def register_template_helpers(app: Flask) -> None:
    from .models import CheckStatus

    @app.template_filter("kzdate")
    def kzdate(value, fmt: str = "%d.%m.%Y %H:%M"):
        if value is None:
            return "—"
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(KZ_TZ).strftime(fmt)

    @app.template_filter("filesize")
    def filesize(num) -> str:
        num = float(num or 0)
        for unit in ("Б", "КБ", "МБ"):
            if num < 1024:
                return f"{num:.0f} {unit}" if unit == "Б" else f"{num:.1f} {unit}"
            num /= 1024
        return f"{num:.1f} ГБ"

    @app.template_filter("pct")
    def pct(value) -> str:
        return "—" if value is None else f"{value:.1f}%"

    @app.context_processor
    def inject_globals():
        return {
            "APP_NAME": app.config["APP_NAME"],
            "APP_VERSION": app.config["APP_VERSION"],
            "STATUS_LABELS": CheckStatus.LABELS,
            "STATUS_CSS": CheckStatus.CSS,
            "LOW_THRESHOLD": app.config["ORIGINALITY_LOW_THRESHOLD"],
            "OK_THRESHOLD": app.config["ORIGINALITY_OK_THRESHOLD"],
            "MAX_UPLOAD_MB": app.config["MAX_CONTENT_LENGTH"] // (1024 * 1024),
            "ALLOWED_EXTENSIONS": app.config["ALLOWED_EXTENSIONS"],
        }


def init_database(app: Flask, retries: int = 30, delay: float = 2.0) -> None:
    """ДҚ дайын болғанша күтіп, кестелерді құру (идемпотентті)."""
    for attempt in range(1, retries + 1):
        try:
            with app.app_context():
                db.create_all()
            log.info("database_ready")
            return
        except OperationalError as exc:
            log.warning("database_not_ready", extra={"attempt": attempt, "error": str(exc.orig).splitlines()[0]})
            time.sleep(delay)
    raise RuntimeError("Деректер қорына қосылу мүмкін болмады")


def register_cli(app: Flask) -> None:
    @app.cli.command("init-db")
    @click.option("--retries", default=30, show_default=True)
    def init_db_command(retries: int) -> None:
        """Деректер қорының кестелерін құру."""
        init_database(app, retries=retries)
        click.echo("OK: кестелер құрылды")
