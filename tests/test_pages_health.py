"""Беттердің ашылуы, /health және ДҚ байланысы."""
import pytest
from sqlalchemy import text

from app.extensions import db


def test_home_page_opens(client):
    resp = client.get("/")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "CourseCheck" in body
    assert "Барлық жұмыстар" in body
    assert "Орташа түпнұсқалық" in body
    assert "Тексерілген құжаттар" in body
    assert "Түпнұсқалығы төмен" in body


@pytest.mark.parametrize(
    "path, marker",
    [
        ("/upload", "Курстық жұмысты жүктеу"),
        ("/works", "Курстық жұмыстар"),
        ("/results", "Тексеру нәтижелері"),
        ("/statistics", "Статистика"),
        ("/monitoring", "Жүйе мониторингі"),
    ],
)
def test_navigation_pages_open(client, path, marker):
    resp = client.get(path)
    assert resp.status_code == 200
    assert marker in resp.get_data(as_text=True)


def test_health_endpoint_ok(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["status"] == "ok"
    assert data["checks"]["database"]["status"] == "ok"
    assert data["checks"]["storage"]["status"] == "ok"
    assert data["checks"]["storage"]["writable"] is True


def test_health_reports_database_failure(client, monkeypatch):
    def broken_execute(*_args, **_kwargs):
        raise RuntimeError("connection refused")

    monkeypatch.setattr(db.session, "execute", broken_execute)
    resp = client.get("/health")
    assert resp.status_code == 503
    data = resp.get_json()
    assert data["status"] == "error"
    assert data["checks"]["database"]["status"] == "error"
    assert "connection refused" in data["checks"]["database"]["error"]


def test_liveness_endpoint(client):
    resp = client.get("/health/live")
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "alive"


def test_database_connection(app):
    with app.app_context():
        assert db.session.execute(text("SELECT 1")).scalar() == 1
        tables = set(db.inspect(db.engine).get_table_names())
        assert {"course_works", "similarity_matches"} <= tables


def test_metrics_endpoint_exposes_prometheus_format(client):
    client.get("/")
    resp = client.get("/metrics")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "coursecheck_http_requests_total" in body
    assert "coursecheck_database_up 1.0" in body
    assert "coursecheck_works_total" in body
