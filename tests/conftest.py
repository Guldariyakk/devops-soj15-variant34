"""Pytest фикстуралары.

Тесттер оқшауланған ортада орындалады:
  * TEST_DATABASE_URL орнатылса — бөлек PostgreSQL тест ДҚ (CI және scripts/test.sh);
  * әйтпесе — жадтағы SQLite (жылдам локалды тексеру);
  * жүктелген файлдар әр сессияда уақытша папкаға сақталады.
"""
import io
import shutil

import pytest
from docx import Document
from fpdf import FPDF

from app import create_app
from app.config import TestConfig
from app.extensions import db as _db

KZ_TEXT_A = (
    "Docker контейнерлері қосымшаны оқшауланған ортада іске қосуға мүмкіндік береді. "
    "Docker Compose бірнеше сервисті бір файл арқылы басқарады, ал томдар деректерді тұрақты сақтайды. "
    "Контейнерлеу әзірлеу, тестілеу және өндірістік орта арасындағы айырмашылықты азайтады. "
    "Бұл тәсіл DevOps мәдениетінің негізгі құралдарының бірі болып саналады."
)
KZ_TEXT_B = (
    "Ақпараттық қауіпсіздікте SQL-инъекция шабуылдары деректер қорына рұқсатсыз қол жеткізуге әкеледі. "
    "Параметрленген сұраулар мен ORM кітапханалары пайдаланушы енгізген мәліметті кодтан бөледі. "
    "Сонымен қатар кіріс деректерін тексеру және ең аз артықшылық қағидасы тәуекелді төмендетеді. "
    "Веб-қосымшаларды жүйелі түрде аудиттен өткізу осалдықтарды ерте анықтауға көмектеседі."
)


class PytestConfig(TestConfig):
    UPLOAD_FOLDER = None  # app фикстурасында уақытша папкамен ауыстырылады


@pytest.fixture(scope="session")
def upload_root(tmp_path_factory):
    path = tmp_path_factory.mktemp("uploads")
    yield path
    shutil.rmtree(path, ignore_errors=True)


@pytest.fixture(scope="session")
def app(upload_root):
    PytestConfig.UPLOAD_FOLDER = str(upload_root)
    application = create_app(PytestConfig)
    with application.app_context():
        _db.drop_all()
        _db.create_all()
    yield application
    with application.app_context():
        _db.session.remove()
        _db.drop_all()
        _db.engine.dispose()


@pytest.fixture(autouse=True)
def clean_state(app, upload_root):
    """Әр тесттен кейін кестелер мен жүктелген файлдарды тазалау (тесттер бір-біріне тәуелсіз)."""
    with app.app_context():
        yield
        _db.session.rollback()
        for table in reversed(_db.metadata.sorted_tables):
            _db.session.execute(table.delete())
        _db.session.commit()
        _db.session.remove()
    for item in upload_root.iterdir():
        if item.is_file():
            item.unlink()
    app.config["WTF_CSRF_ENABLED"] = False


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def api_headers(app):
    return {"X-API-Key": app.config["API_TOKEN"]}


# ---------- Тесттік құжаттар ----------
def make_txt(text: str) -> bytes:
    return text.encode("utf-8")


def make_docx(text: str) -> bytes:
    doc = Document()
    for paragraph in text.split(". "):
        doc.add_paragraph(paragraph)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def make_pdf(text: str | None) -> bytes:
    """text=None болса, мәтіндік қабаты жоқ PDF (сканерленген құжатқа ұқсас) жасалады."""
    pdf = FPDF()
    pdf.add_page()
    if text:
        pdf.set_font("Helvetica", size=12)
        pdf.multi_cell(0, 8, text)
    else:
        pdf.rect(20, 20, 100, 60, style="F")  # тек графика, мәтін жоқ
    return bytes(pdf.output())


def form_data(filename: str, content: bytes, **overrides) -> dict:
    data = {
        "student_name": "Нұрланов Арман Серікұлы",
        "group_name": "АЖ-22-1",
        "topic": "Docker контейнерлері арқылы веб-қосымшаны өрістету",
        "discipline": "DevOps қолданбалы аспектілері",
        "file": (io.BytesIO(content), filename),
    }
    data.update(overrides)
    return data


@pytest.fixture
def upload(client):
    """Веб-форма арқылы жұмыс жүктеу көмекшісі."""

    def _upload(filename="work.txt", content=None, **fields):
        content = make_txt(KZ_TEXT_A) if content is None else content
        return client.post(
            "/upload", data=form_data(filename, content, **fields), content_type="multipart/form-data"
        )

    return _upload
