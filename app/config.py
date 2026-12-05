"""CourseCheck конфигурациясы.

Барлық құпиялар мен баптаулар орта айнымалыларынан (.env → docker compose) оқылады.
"""
import os
from datetime import timedelta, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
# Қазақстан уақыты (2024 жылдан бастап бірыңғай UTC+5)
KZ_TZ = timezone(timedelta(hours=5), "UTC+5")


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def normalize_db_url(url: str) -> str:
    """postgres:// және postgresql:// жолдарын psycopg 3 драйверіне бағыттау."""
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


def _database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if url:
        return normalize_db_url(url)
    return f"sqlite:///{BASE_DIR / 'instance' / 'coursecheck.db'}"


class Config:
    APP_NAME = "CourseCheck"
    APP_VERSION = os.environ.get("APP_VERSION", "1.0.0")
    APP_ENV = os.environ.get("APP_ENV", "development")

    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-insecure-key")
    API_TOKEN = os.environ.get("API_TOKEN", "")

    SQLALCHEMY_DATABASE_URI = _database_url()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER", str(BASE_DIR / "uploads"))
    MAX_UPLOAD_MB = _int("MAX_UPLOAD_MB", 10)
    MAX_CONTENT_LENGTH = MAX_UPLOAD_MB * 1024 * 1024
    ALLOWED_EXTENSIONS = ("pdf", "docx", "txt")

    ORIGINALITY_LOW_THRESHOLD = _int("ORIGINALITY_LOW_THRESHOLD", 50)
    ORIGINALITY_OK_THRESHOLD = _int("ORIGINALITY_OK_THRESHOLD", 70)

    WORKS_PER_PAGE = 15
    LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO")

    # CSRF және cookie қауіпсіздігі
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = None
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"


class TestConfig(Config):
    TESTING = True
    APP_ENV = "testing"
    SECRET_KEY = "test-secret-key"
    API_TOKEN = "test-api-token"
    WTF_CSRF_ENABLED = False
    MAX_UPLOAD_MB = 1
    MAX_CONTENT_LENGTH = 1 * 1024 * 1024
    SQLALCHEMY_DATABASE_URI = normalize_db_url(
        os.environ.get("TEST_DATABASE_URL") or "sqlite://"
    )
