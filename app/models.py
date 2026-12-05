"""CourseCheck деректер моделі (SQLAlchemy ORM).

Барлық сұраулар ORM арқылы параметрленіп орындалады — бұл SQL-инъекциядан қорғайды.
"""
from datetime import datetime, timezone

from .extensions import db


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CheckStatus:
    """Тексеру мәртебелері және олардың қазақша атаулары."""

    ACCEPTED = "accepted"
    REVIEW = "review"
    LOW = "low"
    NO_TEXT = "no_text"
    NO_REFERENCE = "no_reference"

    LABELS = {
        ACCEPTED: "Қабылданды",
        REVIEW: "Қосымша тексеру",
        LOW: "Түпнұсқалығы төмен",
        NO_TEXT: "Мәтін алынбады",
        NO_REFERENCE: "Салыстыру базасы жоқ",
    }
    CSS = {
        ACCEPTED: "success",
        REVIEW: "warning",
        LOW: "danger",
        NO_TEXT: "muted",
        NO_REFERENCE: "info",
    }
    ALL = tuple(LABELS.keys())
    CHECKED = (ACCEPTED, REVIEW, LOW)

    @classmethod
    def from_originality(cls, originality: float, low: int, ok: int) -> str:
        if originality >= ok:
            return cls.ACCEPTED
        if originality >= low:
            return cls.REVIEW
        return cls.LOW


class CheckMethod:
    AUTO = "auto_tfidf"
    MANUAL = "manual"
    AUTO_SOURCE = "CourseCheck TF-IDF (оқу прототипі)"


class CourseWork(db.Model):
    __tablename__ = "course_works"

    id = db.Column(db.Integer, primary_key=True)
    student_name = db.Column(db.String(150), nullable=False, index=True)
    group_name = db.Column(db.String(50), nullable=False, index=True)
    topic = db.Column(db.String(255), nullable=False)
    discipline = db.Column(db.String(150), nullable=False)

    original_filename = db.Column(db.String(255), nullable=False)
    stored_filename = db.Column(db.String(64), nullable=False, unique=True)
    file_ext = db.Column(db.String(10), nullable=False)
    file_size = db.Column(db.Integer, nullable=False)
    file_sha256 = db.Column(db.String(64), nullable=False, index=True)

    text_content = db.Column(db.Text, nullable=False, default="")
    word_count = db.Column(db.Integer, nullable=False, default=0)

    uploaded_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)
    checked_at = db.Column(db.DateTime(timezone=True), nullable=True)

    originality = db.Column(db.Float, nullable=True)
    similarity = db.Column(db.Float, nullable=True)
    status = db.Column(db.String(30), nullable=False, default=CheckStatus.NO_REFERENCE, index=True)
    check_method = db.Column(db.String(30), nullable=False, default=CheckMethod.AUTO)
    result_source = db.Column(db.String(150), nullable=False, default=CheckMethod.AUTO_SOURCE)
    check_message = db.Column(db.String(500), nullable=False, default="")

    matches = db.relationship(
        "SimilarityMatch",
        foreign_keys="SimilarityMatch.work_id",
        back_populates="work",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="SimilarityMatch.score.desc()",
    )

    __table_args__ = (
        db.CheckConstraint(
            "originality IS NULL OR (originality >= 0 AND originality <= 100)",
            name="ck_originality_range",
        ),
        db.CheckConstraint(
            "similarity IS NULL OR (similarity >= 0 AND similarity <= 100)",
            name="ck_similarity_range",
        ),
    )

    @property
    def status_label(self) -> str:
        return CheckStatus.LABELS.get(self.status, self.status)

    @property
    def status_css(self) -> str:
        return CheckStatus.CSS.get(self.status, "muted")

    @property
    def is_checked(self) -> bool:
        return self.originality is not None

    @property
    def has_text(self) -> bool:
        return bool(self.text_content and self.text_content.strip())

    def to_dict(self, include_matches: bool = False) -> dict:
        data = {
            "id": self.id,
            "student_name": self.student_name,
            "group_name": self.group_name,
            "topic": self.topic,
            "discipline": self.discipline,
            "original_filename": self.original_filename,
            "file_ext": self.file_ext,
            "file_size": self.file_size,
            "file_sha256": self.file_sha256,
            "word_count": self.word_count,
            "uploaded_at": self.uploaded_at.isoformat() if self.uploaded_at else None,
            "checked_at": self.checked_at.isoformat() if self.checked_at else None,
            "originality": self.originality,
            "similarity": self.similarity,
            "status": self.status,
            "status_label": self.status_label,
            "check_method": self.check_method,
            "result_source": self.result_source,
            "check_message": self.check_message,
        }
        if include_matches:
            data["matches"] = [m.to_dict() for m in self.matches]
        return data


class SimilarityMatch(db.Model):
    """Жұмыс пен бұрын жүктелген жұмыс арасындағы ұқсастық нәтижесі."""

    __tablename__ = "similarity_matches"

    id = db.Column(db.Integer, primary_key=True)
    work_id = db.Column(
        db.Integer, db.ForeignKey("course_works.id", ondelete="CASCADE"), nullable=False, index=True
    )
    matched_work_id = db.Column(
        db.Integer, db.ForeignKey("course_works.id", ondelete="SET NULL"), nullable=True, index=True
    )
    score = db.Column(db.Float, nullable=False)
    matched_student = db.Column(db.String(150), nullable=False)
    matched_topic = db.Column(db.String(255), nullable=False)

    work = db.relationship("CourseWork", foreign_keys=[work_id], back_populates="matches")
    matched_work = db.relationship("CourseWork", foreign_keys=[matched_work_id])

    __table_args__ = (
        db.CheckConstraint("score >= 0 AND score <= 100", name="ck_match_score_range"),
    )

    def to_dict(self) -> dict:
        return {
            "matched_work_id": self.matched_work_id,
            "score": self.score,
            "matched_student": self.matched_student,
            "matched_topic": self.matched_topic,
            "source_deleted": self.matched_work_id is None,
        }
