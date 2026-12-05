"""Қауіпсіздік: файл атаулары, path traversal, XSS, SQL-инъекция, HTTP тақырыптары."""
import os

import pytest

from app.extensions import db
from app.models import CourseWork
from app.services.storage import safe_path, sanitize_filename
from tests.conftest import KZ_TEXT_A, make_txt


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("../../etc/passwd.txt", "passwd.txt"),
        ("..\\..\\windows\\system32\\evil.txt", "evil.txt"),
        ("Курстық жұмыс №1.docx", "Курстық жұмыс _1.docx"),
        ("a<script>alert(1)</script>.pdf", "script_.pdf"),  # "/" жол бөлгіші ретінде кесіледі
        ("a<b>c|d?.pdf", "a_b_c_d_.pdf"),
        ("name\x00with\x07control.txt", "namewithcontrol.txt"),
        ("....txt", "txt"),
        ("", "file"),
    ],
)
def test_sanitize_filename(raw, expected):
    assert sanitize_filename(raw) == expected


def test_unsafe_filename_upload_is_stored_safely(upload, upload_root):
    resp = upload("../../../../tmp/evil.txt", make_txt(KZ_TEXT_A))
    assert resp.status_code == 302
    work = db.session.execute(db.select(CourseWork)).scalar_one()
    assert work.original_filename == "evil.txt"
    assert "/" not in work.stored_filename and ".." not in work.stored_filename
    stored = upload_root / work.stored_filename
    assert stored.exists()
    assert os.path.commonpath([str(upload_root), str(stored.resolve())]) == str(upload_root.resolve())
    assert not os.path.exists("/tmp/evil.txt") or os.path.getsize("/tmp/evil.txt") != len(make_txt(KZ_TEXT_A))


@pytest.mark.parametrize("name", ["../secret.txt", "/etc/passwd", "abc.txt", "0" * 32 + ".exe", "..%2f..%2fx.pdf"])
def test_safe_path_blocks_traversal(app, name):
    with pytest.raises(ValueError):
        safe_path(name)


def test_xss_payload_is_escaped(client, upload):
    payload = "<script>alert('xss')</script>"
    upload("x.txt", make_txt(KZ_TEXT_A), student_name=f"Тест {payload}", topic=f"Тақырып {payload} тексеру")
    work = db.session.execute(db.select(CourseWork)).scalar_one()
    for path in ("/works", f"/works/{work.id}", "/"):
        body = client.get(path).get_data(as_text=True)
        assert payload not in body
        assert "&lt;script&gt;" in body


def test_sql_injection_in_search_is_harmless(client, upload):
    upload("x.txt", make_txt(KZ_TEXT_A))
    for attack in ["' OR '1'='1", "%' OR 1=1 --", "'; DROP TABLE course_works; --", "_%"]:
        resp = client.get("/api/v1/works", query_string={"q": attack})
        assert resp.status_code == 200
        assert resp.get_json()["total"] == 0
    assert db.session.scalar(db.select(db.func.count(CourseWork.id))) == 1


def test_security_headers_present(client):
    resp = client.get("/")
    assert "default-src 'self'" in resp.headers["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in resp.headers["Content-Security-Policy"]
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert resp.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert resp.headers.get("X-Request-ID")


def test_api_key_wrong_value_rejected(client):
    resp = client.delete("/api/v1/works/1", headers={"X-API-Key": "wrong-key"})
    assert resp.status_code == 401


def test_production_requires_secret_key(monkeypatch):
    from app import create_app
    from app.config import Config

    class Prod(Config):
        APP_ENV = "production"
        SECRET_KEY = "dev-only-insecure-key"
        SQLALCHEMY_DATABASE_URI = "sqlite://"

    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app(Prod)
