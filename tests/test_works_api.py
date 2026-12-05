"""Іздеу, сүзгі, REST API, жүктеп алу және жою."""
import io

from app.extensions import db
from app.models import CourseWork, SimilarityMatch
from tests.conftest import KZ_TEXT_A, KZ_TEXT_B, make_txt


def _seed(upload):
    upload("a.txt", make_txt(KZ_TEXT_A), student_name="Сейітқали Айгерім", group_name="АЖ-22-1",
           topic="Docker контейнерлерін қолдану")
    upload("b.txt", make_txt(KZ_TEXT_B), student_name="Омаров Ерлан", group_name="АҚ-21-2",
           topic="SQL-инъекциялардан қорғау")
    upload("c.txt", make_txt(KZ_TEXT_A), student_name="Жұмабек Дана", group_name="АЖ-22-1",
           topic="Контейнерлеу технологиялары")


def test_search_by_student(client, upload):
    _seed(upload)
    body = client.get("/works", query_string={"q": "Омаров"}).get_data(as_text=True)
    assert "Омаров Ерлан" in body
    assert "Сейітқали Айгерім" not in body


def test_search_by_topic_case_insensitive(client, upload):
    _seed(upload)
    data = client.get("/api/v1/works", query_string={"q": "docker"}).get_json()
    assert data["total"] == 1
    assert data["items"][0]["topic"] == "Docker контейнерлерін қолдану"


def test_filter_by_group(client, upload):
    _seed(upload)
    data = client.get("/api/v1/works", query_string={"group": "АЖ-22-1"}).get_json()
    assert data["total"] == 2
    assert {w["group_name"] for w in data["items"]} == {"АЖ-22-1"}


def test_filter_by_status(client, upload):
    _seed(upload)
    low = client.get("/api/v1/works", query_string={"status": "low"}).get_json()
    assert low["total"] == 1
    assert low["items"][0]["student_name"] == "Жұмабек Дана"
    html = client.get("/works", query_string={"status": "no_reference"}).get_data(as_text=True)
    assert "Сейітқали Айгерім" in html and "Жұмабек Дана" not in html


def test_api_get_work_details(client, upload):
    _seed(upload)
    work_id = db.session.execute(db.select(CourseWork.id).where(CourseWork.student_name == "Жұмабек Дана")).scalar()
    data = client.get(f"/api/v1/works/{work_id}").get_json()
    assert data["id"] == work_id
    assert data["status"] == "low"
    assert data["matches"][0]["matched_student"] == "Сейітқали Айгерім"
    assert data["download_url"].endswith(f"/works/{work_id}/download")


def test_api_stats(client, upload):
    _seed(upload)
    data = client.get("/api/v1/stats").get_json()
    assert data["summary"]["total"] == 3
    assert data["summary"]["checked"] == 2
    assert data["summary"]["low_count"] == 1
    assert sum(b["count"] for b in data["by_status"]) == 3


def test_api_create_requires_api_key(client):
    resp = client.post("/api/v1/works", data={"student_name": "X"}, content_type="multipart/form-data")
    assert resp.status_code == 401
    assert "X-API-Key" in resp.get_json()["error"]


def test_api_create_and_delete_with_key(client, api_headers, upload_root):
    resp = client.post(
        "/api/v1/works",
        headers=api_headers,
        data={
            "student_name": "Ахметова Әсел",
            "group_name": "БҚ-22-3",
            "topic": "REST API әзірлеу негіздері",
            "discipline": "Веб-бағдарламалау",
            "file": (io.BytesIO(make_txt(KZ_TEXT_B)), "api.txt"),
        },
        content_type="multipart/form-data",
    )
    assert resp.status_code == 201
    created = resp.get_json()
    assert resp.headers["Location"].endswith(f"/api/v1/works/{created['id']}")
    stored = db.session.get(CourseWork, created["id"]).stored_filename
    assert (upload_root / stored).exists()

    resp = client.delete(f"/api/v1/works/{created['id']}", headers=api_headers)
    assert resp.status_code == 200
    assert not (upload_root / stored).exists()


def test_api_validation_errors(client, api_headers):
    resp = client.post("/api/v1/works", headers=api_headers, data={}, content_type="multipart/form-data")
    assert resp.status_code == 400
    assert set(resp.get_json()["fields"]) >= {"student_name", "group_name", "topic", "discipline", "file"}


def test_download_file(client, upload):
    upload("Менің жұмысым.txt", make_txt(KZ_TEXT_A))
    work = db.session.execute(db.select(CourseWork)).scalar_one()
    resp = client.get(f"/works/{work.id}/download")
    assert resp.status_code == 200
    assert resp.data == make_txt(KZ_TEXT_A)
    disposition = resp.headers["Content-Disposition"]
    assert disposition.startswith("attachment")
    assert "filename*=UTF-8''" in disposition


def test_delete_record_with_confirmation(client, upload, upload_root):
    _seed(upload)
    target = db.session.execute(db.select(CourseWork).where(CourseWork.student_name == "Сейітқали Айгерім")).scalar_one()
    stored, target_id = target.stored_filename, target.id

    confirm = client.get(f"/works/{target_id}/delete")
    assert confirm.status_code == 200
    assert "Иә, жою" in confirm.get_data(as_text=True)

    resp = client.post(f"/works/{target_id}/delete")
    assert resp.status_code == 302
    db.session.expire_all()
    assert db.session.get(CourseWork, target_id) is None
    assert not (upload_root / stored).exists()
    # Жойылған жұмысқа сілтеме жасаған сәйкестік жазбалары сақталады, сілтеме NULL болады
    orphan = db.session.execute(db.select(SimilarityMatch).where(SimilarityMatch.matched_student == "Сейітқали Айгерім")).scalars().all()
    assert orphan and all(m.matched_work_id is None for m in orphan)


def test_delete_requires_post(client, upload):
    _seed(upload)
    count = db.session.scalar(db.select(db.func.count(CourseWork.id)))
    client.get("/works/1/delete")
    assert db.session.scalar(db.select(db.func.count(CourseWork.id))) == count


def test_nonexistent_record_returns_404(client, api_headers):
    assert client.get("/works/99999").status_code == 404
    assert client.get("/works/99999/download").status_code == 404
    assert client.post("/works/99999/delete").status_code == 404
    api = client.get("/api/v1/works/99999")
    assert api.status_code == 404
    assert "табылмады" in api.get_json()["error"]
    assert client.delete("/api/v1/works/99999", headers=api_headers).status_code == 404


def test_pagination_parameters(client, upload):
    _seed(upload)
    data = client.get("/api/v1/works", query_string={"per_page": 2, "page": 2}).get_json()
    assert data["page"] == 2 and data["per_page"] == 2 and len(data["items"]) == 1
