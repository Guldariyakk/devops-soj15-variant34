"""CourseCheck — Антиплагиат жүйесі. Flask қосымшасының фабрикасы."""
import os
import time

import click
from flask import Flask
from sqlalchemy.exc import OperationalError

from .config import Config
from .extensions import db

INSECURE_KEYS = {"", "dev-only-insecure-key", "change-me-to-a-long-random-string"}


def create_app(config_class=Config) -> Flask:
    app = Flask(__name__, instance_relative_config=False)
    app.config.from_object(config_class)

    if app.config["APP_ENV"] == "production" and app.config["SECRET_KEY"] in INSECURE_KEYS:
        raise RuntimeError("SECRET_KEY орнатылмаған: .env файлында кездейсоқ мән көрсетіңіз")

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    if app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite:///"):
        os.makedirs(os.path.dirname(app.config["SQLALCHEMY_DATABASE_URI"][10:]), exist_ok=True)

    db.init_app(app)
    from . import models  # noqa: F401  (модельдерді тіркеу)

    register_cli(app)
    return app


def init_database(app: Flask, retries: int = 30, delay: float = 2.0) -> None:
    """ДҚ дайын болғанша күтіп, кестелерді құру (идемпотентті)."""
    for attempt in range(1, retries + 1):
        try:
            with app.app_context():
                db.create_all()
            app.logger.info("Деректер қоры дайын (кестелер тексерілді)")
            return
        except OperationalError as exc:
            app.logger.warning("ДҚ әлі дайын емес (%s/%s): %s", attempt, retries, exc.orig)
            time.sleep(delay)
    raise RuntimeError("Деректер қорына қосылу мүмкін болмады")


def register_cli(app: Flask) -> None:
    @app.cli.command("init-db")
    @click.option("--retries", default=30, show_default=True)
    def init_db_command(retries: int) -> None:
        """Деректер қорының кестелерін құру."""
        init_database(app, retries=retries)
        click.echo("OK: кестелер құрылды")
