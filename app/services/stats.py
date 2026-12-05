"""Dashboard және статистика беттеріне арналған агрегаттар."""
from collections import OrderedDict
from datetime import timedelta, timezone

from flask import current_app
from sqlalchemy import func

from ..config import KZ_TZ
from ..extensions import db
from ..models import CheckStatus, CourseWork, utcnow


def _round(value, digits: int = 1):
    return round(float(value), digits) if value is not None else None


def summary() -> dict:
    low = current_app.config["ORIGINALITY_LOW_THRESHOLD"]
    total = db.session.scalar(db.select(func.count(CourseWork.id))) or 0
    checked = db.session.scalar(
        db.select(func.count(CourseWork.id)).where(CourseWork.originality.is_not(None))
    ) or 0
    avg = db.session.scalar(
        db.select(func.avg(CourseWork.originality)).where(CourseWork.originality.is_not(None))
    )
    low_count = db.session.scalar(
        db.select(func.count(CourseWork.id)).where(CourseWork.originality < low)
    ) or 0
    unchecked = total - checked
    return {
        "total": total,
        "checked": checked,
        "unchecked": unchecked,
        "avg_originality": _round(avg),
        "low_count": low_count,
        "low_threshold": low,
        "ok_threshold": current_app.config["ORIGINALITY_OK_THRESHOLD"],
    }


def by_status() -> list[dict]:
    rows = dict(
        db.session.execute(
            db.select(CourseWork.status, func.count(CourseWork.id)).group_by(CourseWork.status)
        ).all()
    )
    return [
        {"status": s, "label": CheckStatus.LABELS[s], "css": CheckStatus.CSS[s], "count": rows.get(s, 0)}
        for s in CheckStatus.ALL
    ]


def originality_histogram() -> list[dict]:
    buckets = OrderedDict((f"{i}–{i + 20}%", 0) for i in range(0, 100, 20))
    values = db.session.execute(
        db.select(CourseWork.originality).where(CourseWork.originality.is_not(None))
    ).scalars()
    for v in values:
        idx = min(int(v // 20), 4)
        buckets[list(buckets.keys())[idx]] += 1
    return [{"label": k, "count": c} for k, c in buckets.items()]


def by_group() -> list[dict]:
    rows = db.session.execute(
        db.select(
            CourseWork.group_name,
            func.count(CourseWork.id),
            func.avg(CourseWork.originality),
        )
        .group_by(CourseWork.group_name)
        .order_by(CourseWork.group_name)
    ).all()
    return [{"group": g, "count": c, "avg_originality": _round(a)} for g, c, a in rows]


def by_discipline() -> list[dict]:
    rows = db.session.execute(
        db.select(CourseWork.discipline, func.count(CourseWork.id))
        .group_by(CourseWork.discipline)
        .order_by(func.count(CourseWork.id).desc())
    ).all()
    return [{"discipline": d, "count": c} for d, c in rows]


def by_file_type() -> list[dict]:
    rows = db.session.execute(
        db.select(CourseWork.file_ext, func.count(CourseWork.id)).group_by(CourseWork.file_ext)
    ).all()
    return [{"ext": e.upper(), "count": c} for e, c in sorted(rows)]


def uploads_timeline(days: int = 14) -> list[dict]:
    today = utcnow().astimezone(KZ_TZ).date()
    start = today - timedelta(days=days - 1)
    counts = OrderedDict(((start + timedelta(days=i)).isoformat(), 0) for i in range(days))
    for (ts,) in db.session.execute(db.select(CourseWork.uploaded_at)).all():
        if ts.tzinfo is None:  # SQLite timezone сақтамайды
            ts = ts.replace(tzinfo=timezone.utc)
        key = ts.astimezone(KZ_TZ).date().isoformat()
        if key in counts:
            counts[key] += 1
    return [{"date": d, "count": c} for d, c in counts.items()]


def full_stats() -> dict:
    return {
        "summary": summary(),
        "by_status": by_status(),
        "originality_histogram": originality_histogram(),
        "by_group": by_group(),
        "by_discipline": by_discipline(),
        "by_file_type": by_file_type(),
        "timeline": uploads_timeline(),
    }
