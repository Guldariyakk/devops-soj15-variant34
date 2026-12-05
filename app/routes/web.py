"""Веб-беттер (қазақ тіліндегі интерфейс)."""
import logging

from flask import Blueprint, abort, flash, redirect, render_template, request, send_file, url_for

from ..extensions import db
from ..forms import ActionForm, ManualResultForm, UploadForm
from ..models import CheckStatus, CourseWork, SimilarityMatch
from ..services import stats
from ..services.checker import register_manual_result, run_check
from ..services.storage import UploadError, safe_path
from ..services.works import (
    create_work,
    delete_work,
    distinct_values,
    filtered_query,
    per_page,
    validate_fields,
)
from .health import health_report

bp = Blueprint("web", __name__)
log = logging.getLogger(__name__)

MIME = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "txt": "text/plain; charset=utf-8",
}


def get_work_or_404(work_id: int) -> CourseWork:
    work = db.session.get(CourseWork, work_id)
    if work is None:
        abort(404, description=f"Курстық жұмыс табылмады (№{work_id})")
    return work


@bp.get("/")
def index():
    recent = db.session.execute(
        db.select(CourseWork).order_by(CourseWork.uploaded_at.desc(), CourseWork.id.desc()).limit(6)
    ).scalars().all()
    health, _ = health_report()
    return render_template(
        "index.html", summary=stats.summary(), recent=recent, health=health, active="index"
    )


@bp.route("/upload", methods=["GET", "POST"])
def upload():
    form = UploadForm()
    errors = {}
    if request.method == "POST":
        if not form.validate_on_submit():  # CSRF тексерісі
            errors["form"] = "Форма уақыты өтіп кетті немесе CSRF токені жарамсыз. Бетті жаңартыңыз."
        fields, field_errors = validate_fields(request.form)
        errors.update(field_errors)
        upload_file = request.files.get("file")
        if upload_file is None or not upload_file.filename:
            errors["file"] = "Курстық жұмыс файлын таңдаңыз (PDF, DOCX немесе TXT)"
        if not errors:
            try:
                work = create_work(fields, upload_file.filename, upload_file.read())
            except UploadError as exc:
                errors["file"] = str(exc)
            else:
                flash(
                    f"Курстық жұмыс сәтті тіркелді: «{work.topic}». Мәртебе: {work.status_label}.",
                    "success",
                )
                return redirect(url_for("web.work_detail", work_id=work.id))
        flash("Форманы тексеріңіз: кейбір өрістерде қате бар.", "error")
        return render_template("upload.html", form=form, errors=errors, active="upload", **_choices()), 400
    return render_template("upload.html", form=form, errors=errors, active="upload", **_choices())


def _choices() -> dict:
    return {
        "groups": distinct_values(CourseWork.group_name),
        "disciplines": distinct_values(CourseWork.discipline),
    }


@bp.get("/works")
def works():
    args = {
        "q": request.args.get("q", "").strip(),
        "group": request.args.get("group", ""),
        "status": request.args.get("status", ""),
        "discipline": request.args.get("discipline", ""),
        "sort": request.args.get("sort", "newest"),
    }
    page = request.args.get("page", 1, type=int)
    pagination = db.paginate(filtered_query(**args), page=page, per_page=per_page(), error_out=False)
    return render_template(
        "works.html",
        pagination=pagination,
        works=pagination.items,
        args=args,
        statuses=CheckStatus.LABELS,
        action_form=ActionForm(),
        active="works",
        **_choices(),
    )


@bp.get("/works/<int:work_id>")
def work_detail(work_id: int):
    work = get_work_or_404(work_id)
    manual_form = ManualResultForm()
    return render_template(
        "work_detail.html",
        work=work,
        manual_form=manual_form,
        action_form=ActionForm(),
        active="works",
    )


@bp.get("/works/<int:work_id>/download")
def download(work_id: int):
    work = get_work_or_404(work_id)
    try:
        path = safe_path(work.stored_filename)
    except ValueError:
        abort(404)
    log.info("work_downloaded", extra={"work_id": work.id})
    try:
        return send_file(
            path,
            mimetype=MIME.get(work.file_ext, "application/octet-stream"),
            as_attachment=True,
            download_name=work.original_filename,
            max_age=0,
        )
    except FileNotFoundError:
        abort(404, description="Файл қоймадан табылмады")


@bp.route("/works/<int:work_id>/delete", methods=["GET", "POST"])
def delete(work_id: int):
    work = get_work_or_404(work_id)
    form = ActionForm()
    if request.method == "POST":
        if not form.validate_on_submit():
            flash("Жою расталмады: CSRF токені жарамсыз.", "error")
            return redirect(url_for("web.work_detail", work_id=work_id))
        topic = work.topic
        delete_work(work)
        flash(f"Курстық жұмыс жойылды: «{topic}».", "success")
        return redirect(url_for("web.works"))
    return render_template("confirm_delete.html", work=work, form=form, active="works")


@bp.post("/works/<int:work_id>/recheck")
def recheck(work_id: int):
    work = get_work_or_404(work_id)
    if not ActionForm().validate_on_submit():
        flash("Әрекет расталмады: CSRF токені жарамсыз.", "error")
        return redirect(url_for("web.work_detail", work_id=work_id))
    run_check(work, only_earlier=False)
    db.session.commit()
    flash(f"Қайта тексеру аяқталды. Мәртебе: {work.status_label}.", "success")
    return redirect(url_for("web.work_detail", work_id=work_id))


@bp.post("/works/<int:work_id>/manual")
def manual_result(work_id: int):
    work = get_work_or_404(work_id)
    form = ManualResultForm()
    if form.validate_on_submit():
        register_manual_result(work, float(form.originality.data), form.source.data)
        db.session.commit()
        flash(f"Қолмен енгізілген нәтиже тіркелді: {work.originality}% ({work.result_source}).", "success")
        return redirect(url_for("web.work_detail", work_id=work_id))
    for field_errors in form.errors.values():
        for message in field_errors:
            flash(message, "error")
    return render_template(
        "work_detail.html", work=work, manual_form=form, action_form=ActionForm(), active="works"
    ), 400


@bp.get("/results")
def results():
    status = request.args.get("status", "")
    if status not in CheckStatus.CHECKED:
        status = ""
    stmt = filtered_query(status=status, sort="orig_asc").where(CourseWork.originality.is_not(None))
    checked = db.session.execute(stmt).scalars().all()
    unchecked = db.session.execute(
        db.select(CourseWork)
        .where(CourseWork.originality.is_(None))
        .order_by(CourseWork.uploaded_at.desc())
    ).scalars().all()
    pairs = db.session.execute(
        db.select(SimilarityMatch).order_by(SimilarityMatch.score.desc()).limit(10)
    ).scalars().all()
    return render_template(
        "results.html",
        checked=checked,
        unchecked=unchecked,
        pairs=pairs,
        by_status=stats.by_status(),
        status=status,
        summary=stats.summary(),
        active="results",
    )


@bp.get("/statistics")
def statistics():
    return render_template("statistics.html", data=stats.full_stats(), active="statistics")


@bp.get("/monitoring")
def monitoring():
    report, code = health_report()
    return render_template(
        "monitoring.html", health=report, http_code=code, summary=_safe_summary(report), active="monitoring"
    )


def _safe_summary(report: dict):
    if report["checks"]["database"]["status"] != "ok":
        return None
    return stats.summary()
