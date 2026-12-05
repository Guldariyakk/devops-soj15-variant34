"""Курстық жұмыстарды тіркеу, іздеу және жою (веб-беттер мен REST API үшін ортақ)."""
import logging
import re

from flask import current_app
from sqlalchemy import or_

from ..extensions import db
from ..metrics import UPLOADS
from ..models import CheckStatus, CourseWork
from .checker import run_check
from .similarity import tokenize
from .storage import UploadError, delete_file, save_upload
from .text_extract import ExtractionError, extract_text

log = logging.getLogger(__name__)

FIELD_LIMITS = {
    "student_name": ("Студенттің аты-жөні", 3, 150),
    "group_name": ("Оқу тобы", 2, 50),
    "topic": ("Курстық жұмыстың тақырыбы", 5, 255),
    "discipline": ("Пән", 2, 150),
}
GROUP_RE = re.compile(r"^[\w\s\-./]+$", re.UNICODE)
SORTS = {
    "newest": CourseWork.uploaded_at.desc(),
    "oldest": CourseWork.uploaded_at.asc(),
    "orig_asc": CourseWork.originality.asc().nulls_last(),
    "orig_desc": CourseWork.originality.desc().nulls_last(),
    "student": CourseWork.student_name.asc(),
}


def validate_fields(raw: dict) -> tuple[dict, dict]:
    """Міндетті өрістерді тексеру. (таза_мәндер, қателер) қайтарады."""
    clean, errors = {}, {}
    for field, (label, min_len, max_len) in FIELD_LIMITS.items():
        value = " ".join(str(raw.get(field) or "").split())
        if not value:
            errors[field] = f"«{label}» өрісін толтыру міндетті"
        elif len(value) < min_len:
            errors[field] = f"«{label}» кемінде {min_len} таңбадан тұруы керек"
        elif len(value) > max_len:
            errors[field] = f"«{label}» {max_len} таңбадан аспауы керек"
        clean[field] = value
    if "group_name" not in errors and not GROUP_RE.match(clean["group_name"]):
        errors["group_name"] = "Оқу тобында тек әріп, сан, сызықша және нүкте болуы мүмкін"
    return clean, errors


def create_work(fields: dict, filename: str, data: bytes) -> CourseWork:
    """Файлды сақтау, мәтінді алу, түпнұсқалықты тексеру және ДҚ-ға жазу."""
    try:
        stored = save_upload(filename, data)
    except UploadError:
        UPLOADS.labels(result="rejected").inc()
        raise

    try:
        extraction_error = None
        try:
            text = extract_text(stored.data, stored.ext)
        except ExtractionError as exc:
            text, extraction_error = "", str(exc)

        work = CourseWork(
            **fields,
            original_filename=stored.original_filename,
            stored_filename=stored.stored_filename,
            file_ext=stored.ext,
            file_size=stored.size,
            file_sha256=stored.sha256,
            text_content=text,
            word_count=len(tokenize(text)),
        )
        db.session.add(work)
        db.session.flush()  # id алу (тек бұрынғы жұмыстармен салыстыру үшін)
        run_check(work, only_earlier=True)
        if extraction_error:
            work.check_message = f"{extraction_error}. {work.check_message}"[:500]
        db.session.commit()
    except Exception:
        db.session.rollback()
        delete_file(stored.stored_filename)
        UPLOADS.labels(result="error").inc()
        log.exception("work_create_failed")
        raise

    UPLOADS.labels(result="accepted").inc()
    log.info(
        "work_created",
        extra={"work_id": work.id, "ext": work.file_ext, "size": work.file_size, "status": work.status},
    )
    return work


def delete_work(work: CourseWork) -> None:
    stored = work.stored_filename
    work_id = work.id
    db.session.delete(work)
    db.session.commit()
    removed = delete_file(stored)
    log.info("work_deleted", extra={"work_id": work_id, "file_removed": removed})


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def filtered_query(q: str = "", group: str = "", status: str = "", discipline: str = "", sort: str = "newest"):
    """Іздеу және сүзгі (барлық мәндер ORM арқылы параметрленеді — SQL-инъекция мүмкін емес)."""
    stmt = db.select(CourseWork)
    q = (q or "").strip()
    if q:
        pattern = f"%{_escape_like(q)}%"
        stmt = stmt.where(
            or_(
                CourseWork.student_name.ilike(pattern, escape="\\"),
                CourseWork.topic.ilike(pattern, escape="\\"),
            )
        )
    if group:
        stmt = stmt.where(CourseWork.group_name == group)
    if status and status in CheckStatus.ALL:
        stmt = stmt.where(CourseWork.status == status)
    if discipline:
        stmt = stmt.where(CourseWork.discipline == discipline)
    stmt = stmt.order_by(SORTS.get(sort, SORTS["newest"]), CourseWork.id.desc())
    return stmt


def distinct_values(column) -> list[str]:
    return list(db.session.execute(db.select(column).distinct().order_by(column)).scalars())


def per_page() -> int:
    return current_app.config["WORKS_PER_PAGE"]
