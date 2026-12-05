"""Курстық жұмысты қосу, өрістерді тексеру, файл форматтары мен өлшемі."""
import io

import pytest

from app.extensions import db
from app.models import CheckStatus, CourseWork
from tests.conftest import KZ_TEXT_A, KZ_TEXT_B, form_data, make_docx, make_pdf, make_txt


def _only_work():
    works = db.session.execute(db.select(CourseWork)).scalars().all()
    assert len(works) == 1
    return works[0]


def test_add_course_work_success(upload, upload_root):
    resp = upload("Курстық жұмыс.txt", make_txt(KZ_TEXT_A))
    assert resp.status_code == 302
    work = _only_work()
    assert resp.headers["Location"].endswith(f"/works/{work.id}")
    assert work.student_name == "Нұрланов Арман Серікұлы"
    assert work.group_name == "АЖ-22-1"
    assert work.discipline == "DevOps қолданбалы аспектілері"
    assert work.uploaded_at is not None
    assert work.word_count > 10
    assert (upload_root / work.stored_filename).exists()
    assert work.original_filename == "Курстық жұмыс.txt"


@pytest.mark.parametrize("missing", ["student_name", "group_name", "topic", "discipline"])
def test_required_fields_validation(client, missing):
    data = form_data("work.txt", make_txt(KZ_TEXT_A), **{missing: "   "})
    resp = client.post("/upload", data=data, content_type="multipart/form-data")
    assert resp.status_code == 400
    assert "толтыру міндетті" in resp.get_data(as_text=True)
    assert db.session.scalar(db.select(db.func.count(CourseWork.id))) == 0


def test_file_is_required(client):
    data = form_data("work.txt", b"")
    data.pop("file")
    resp = client.post("/upload", data=data, content_type="multipart/form-data")
    assert resp.status_code == 400
    assert "файлын таңдаңыз" in resp.get_data(as_text=True)


@pytest.mark.parametrize(
    "filename, builder, text",
    [
        ("work.txt", make_txt, KZ_TEXT_A),
        ("work.docx", make_docx, KZ_TEXT_A),
        ("work.pdf", make_pdf, "Containers isolate applications and Docker Compose manages services "
                               "with named volumes for persistent data in DevOps pipelines."),
    ],
)
def test_allowed_formats_are_accepted_and_text_extracted(upload, filename, builder, text):
    resp = upload(filename, builder(text))
    assert resp.status_code == 302
    work = _only_work()
    assert work.file_ext == filename.rsplit(".", 1)[1]
    assert work.has_text
    assert work.word_count >= 10


@pytest.mark.parametrize("filename", ["virus.exe", "script.py", "archive.zip", "noextension", "photo.jpg"])
def test_disallowed_extensions_rejected(upload, filename):
    resp = upload(filename, b"MZ\x90\x00 binary payload")
    assert resp.status_code == 400
    assert "рұқсат жоқ" in resp.get_data(as_text=True)
    assert db.session.scalar(db.select(db.func.count(CourseWork.id))) == 0


def test_spoofed_pdf_content_rejected(upload):
    resp = upload("fake.pdf", make_txt("Бұл PDF емес, жай мәтін"))
    assert resp.status_code == 400
    assert "сәйкес келмейді" in resp.get_data(as_text=True)


def test_file_size_limit(client, app):
    limit = app.config["MAX_CONTENT_LENGTH"]
    big = b"a" * (limit + 1024)
    resp = client.post("/upload", data=form_data("big.txt", big), content_type="multipart/form-data")
    assert resp.status_code == 413
    assert "аспауы керек" in resp.get_data(as_text=True)
    assert db.session.scalar(db.select(db.func.count(CourseWork.id))) == 0


def test_pdf_without_extractable_text(upload):
    upload("first.txt", make_txt(KZ_TEXT_B))
    resp = upload("scan.pdf", make_pdf(None), topic="Сканерленген курстық жұмыс")
    assert resp.status_code == 302
    work = db.session.execute(db.select(CourseWork).where(CourseWork.file_ext == "pdf")).scalar_one()
    assert work.status == CheckStatus.NO_TEXT
    assert work.originality is None and work.similarity is None
    assert "мәтін алынбады" in work.check_message


def test_empty_text_file_has_no_text_status(upload):
    resp = upload("blank.txt", make_txt("   \n\n  "))
    assert resp.status_code == 302
    assert _only_work().status == CheckStatus.NO_TEXT


def test_first_work_has_no_reference_base(upload):
    upload("first.txt", make_txt(KZ_TEXT_A))
    work = _only_work()
    assert work.status == CheckStatus.NO_REFERENCE
    assert work.originality is None
    assert "Салыстыру базасында" in work.check_message


def test_csrf_token_required_when_enabled(app, client):
    app.config["WTF_CSRF_ENABLED"] = True
    resp = client.post(
        "/upload", data=form_data("work.txt", make_txt(KZ_TEXT_A)), content_type="multipart/form-data"
    )
    assert resp.status_code == 400
    assert "CSRF" in resp.get_data(as_text=True)
    assert db.session.scalar(db.select(db.func.count(CourseWork.id))) == 0


def test_invalid_group_characters_rejected(upload):
    resp = upload("work.txt", make_txt(KZ_TEXT_A), group_name="АЖ-22<script>")
    assert resp.status_code == 400
    assert "Оқу тобында" in resp.get_data(as_text=True)


def test_upload_via_drag_and_drop_form_markup(client):
    body = client.get("/upload").get_data(as_text=True)
    assert 'id="dropzone"' in body
    assert 'accept=".pdf,.docx,.txt"' in body
    assert 'enctype="multipart/form-data"' in body


def test_binary_txt_rejected(upload):
    resp = upload("data.txt", io.BytesIO(b"\x00\x01\x02binary").getvalue())
    assert resp.status_code == 400
