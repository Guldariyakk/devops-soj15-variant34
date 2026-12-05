"""Курстық жұмыстың түпнұсқалығын тексеру және нәтижені тіркеу."""
import logging

from flask import current_app

from ..extensions import db
from ..models import CheckMethod, CheckStatus, CourseWork, SimilarityMatch, utcnow
from .similarity import compare, has_enough_text

log = logging.getLogger(__name__)

TOP_MATCHES = 3


def _thresholds() -> tuple[int, int]:
    cfg = current_app.config
    return cfg["ORIGINALITY_LOW_THRESHOLD"], cfg["ORIGINALITY_OK_THRESHOLD"]


def run_check(work: CourseWork, only_earlier: bool = True) -> CourseWork:
    """Жұмысты ДҚ-дағы басқа жұмыстармен салыстыру.

    only_earlier=True — жүктеу кезінде тек бұрын жүктелген жұмыстармен салыстырады;
    False — «Қайта тексеру» кезінде ДҚ-дағы барлық басқа жұмыстармен салыстырады.
    Нәтиже кездейсоқ емес: мәтін немесе база болмаса, бұл анық көрсетіледі.
    """
    work.matches.clear()
    work.checked_at = utcnow()
    work.check_method = CheckMethod.AUTO
    work.result_source = CheckMethod.AUTO_SOURCE

    if not has_enough_text(work.text_content):
        work.originality = None
        work.similarity = None
        work.status = CheckStatus.NO_TEXT
        work.check_message = (
            "Құжаттан талдауға жарамды мәтін алынбады (мысалы, сканерленген PDF немесе бос файл). "
            "Түпнұсқалық пайызы есептелмеді."
        )
        return work

    query = db.select(CourseWork.id, CourseWork.text_content).where(CourseWork.id != work.id)
    if only_earlier and work.id is not None:
        query = query.where(CourseWork.id < work.id)
    corpus = {
        row.id: row.text_content
        for row in db.session.execute(query)
        if has_enough_text(row.text_content)
    }

    if not corpus:
        work.originality = None
        work.similarity = None
        work.status = CheckStatus.NO_REFERENCE
        work.check_message = (
            "Салыстыру базасында мәтіні бар басқа жұмыс жоқ. Түпнұсқалық пайызы есептелмеді — "
            "кейінірек «Қайта тексеру» батырмасын басыңыз."
        )
        return work

    matches = compare(work.text_content, corpus)
    best = matches[0].score if matches else 0.0
    work.similarity = round(best, 2)
    work.originality = round(100.0 - best, 2)
    low, ok = _thresholds()
    work.status = CheckStatus.from_originality(work.originality, low, ok)
    work.check_message = (
        f"{len(corpus)} жұмыспен салыстырылды (TF-IDF, 1–3 сөз n-грамы, косинустық ұқсастық). "
        "Оқу прототипінің нәтижесі."
    )

    top = [m for m in matches[:TOP_MATCHES] if m.score > 0]
    if top:
        sources = {
            w.id: w for w in db.session.execute(
                db.select(CourseWork).where(CourseWork.id.in_([m.doc_id for m in top]))
            ).scalars()
        }
        for m in top:
            src = sources[m.doc_id]
            work.matches.append(
                SimilarityMatch(
                    matched_work_id=src.id,
                    score=m.score,
                    matched_student=src.student_name,
                    matched_topic=src.topic,
                )
            )
    log.info(
        "originality_checked",
        extra={"work_id": work.id, "originality": work.originality, "compared": len(corpus)},
    )
    return work


def register_manual_result(work: CourseWork, originality: float, source: str) -> CourseWork:
    """Сыртқы жүйеден алынған түпнұсқалық пайызын қолмен тіркеу."""
    if not 0 <= originality <= 100:
        raise ValueError("Түпнұсқалық пайызы 0 мен 100 аралығында болуы керек")
    work.matches.clear()
    work.originality = round(originality, 2)
    work.similarity = round(100.0 - originality, 2)
    work.check_method = CheckMethod.MANUAL
    work.result_source = source.strip()[:150]
    work.checked_at = utcnow()
    low, ok = _thresholds()
    work.status = CheckStatus.from_originality(work.originality, low, ok)
    work.check_message = f"Нәтиже қолмен тіркелді. Көзі: {work.result_source}."
    log.info("manual_result_registered", extra={"work_id": work.id, "originality": work.originality})
    return work
