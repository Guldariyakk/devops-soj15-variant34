"""REST API /api/v1.

GET сұраулары ашық; деректерді өзгертетін сұраулар (POST, DELETE) `X-API-Key` тақырыбын талап етеді.
Тақырыпқа негізделген аутентификация браузерлік CSRF шабуылдарынан қорғайды.
"""
import hmac
from functools import wraps

from flask import Blueprint, current_app, jsonify, request, url_for

from ..extensions import csrf, db
from ..models import CourseWork
from ..services import stats
from ..services.checker import run_check
from ..services.storage import UploadError
from ..services.works import create_work, delete_work, distinct_values, filtered_query, validate_fields

bp = Blueprint("api", __name__, url_prefix="/api/v1")
csrf.exempt(bp)


def api_error(message: str, code: int, **extra):
    return jsonify({"error": message, "status": code, **extra}), code


def require_api_key(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        token = current_app.config.get("API_TOKEN") or ""
        if not token:
            return api_error("API жазу операциялары өшірілген (API_TOKEN орнатылмаған)", 403)
        provided = request.headers.get("X-API-Key", "")
        if not hmac.compare_digest(provided.encode(), token.encode()):
            return api_error("Жарамсыз немесе жоқ X-API-Key", 401)
        return view(*args, **kwargs)

    return wrapper


def _get_work_or_404(work_id: int):
    return db.session.get(CourseWork, work_id)


@bp.get("/works")
def list_works():
    page = request.args.get("page", 1, type=int)
    size = min(max(request.args.get("per_page", 20, type=int), 1), 100)
    stmt = filtered_query(
        q=request.args.get("q", ""),
        group=request.args.get("group", ""),
        status=request.args.get("status", ""),
        discipline=request.args.get("discipline", ""),
        sort=request.args.get("sort", "newest"),
    )
    pagination = db.paginate(stmt, page=page, per_page=size, error_out=False)
    return jsonify(
        {
            "items": [w.to_dict() for w in pagination.items],
            "page": pagination.page,
            "pages": pagination.pages,
            "per_page": size,
            "total": pagination.total,
        }
    )


@bp.get("/works/<int:work_id>")
def get_work(work_id: int):
    work = _get_work_or_404(work_id)
    if work is None:
        return api_error(f"Жұмыс табылмады (id={work_id})", 404)
    data = work.to_dict(include_matches=True)
    data["download_url"] = url_for("web.download", work_id=work.id)
    return jsonify(data)


@bp.post("/works")
@require_api_key
def create():
    fields, errors = validate_fields(request.form)
    upload = request.files.get("file")
    if upload is None or not upload.filename:
        errors["file"] = "Файл таңдалмаған"
    if errors:
        return api_error("Деректер тексеруден өтпеді", 400, fields=errors)
    try:
        work = create_work(fields, upload.filename, upload.read())
    except UploadError as exc:
        return api_error(str(exc), 400, fields={"file": str(exc)})
    resp = jsonify(work.to_dict(include_matches=True))
    resp.headers["Location"] = url_for("api.get_work", work_id=work.id)
    return resp, 201


@bp.delete("/works/<int:work_id>")
@require_api_key
def delete(work_id: int):
    work = _get_work_or_404(work_id)
    if work is None:
        return api_error(f"Жұмыс табылмады (id={work_id})", 404)
    delete_work(work)
    return jsonify({"deleted": work_id})


@bp.post("/works/<int:work_id>/recheck")
@require_api_key
def recheck(work_id: int):
    work = _get_work_or_404(work_id)
    if work is None:
        return api_error(f"Жұмыс табылмады (id={work_id})", 404)
    run_check(work, only_earlier=False)
    db.session.commit()
    return jsonify(work.to_dict(include_matches=True))


@bp.get("/stats")
def get_stats():
    return jsonify(stats.full_stats())


@bp.get("/groups")
def groups():
    return jsonify({"groups": distinct_values(CourseWork.group_name)})
