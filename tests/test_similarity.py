"""TF-IDF ұқсастық алгоритмі (unit) және тексеру нәтижелерінің интеграциясы."""
import itertools

import pytest

from app.extensions import db
from app.models import CheckStatus, CourseWork
from app.services.similarity import compare, similarity_percent, tokenize
from tests.conftest import KZ_TEXT_A, KZ_TEXT_B, make_docx, make_txt

TEXT_C = (
    "Машиналық оқыту әдістері спам хаттарды автоматты түрде жіктеуге мүмкіндік береді. "
    "Байес классификаторы мен логистикалық регрессия мәтіндік белгілерді талдайды. "
    "Модельдің дәлдігін бағалау үшін оқыту және тест жиындары қолданылады."
)


def test_tokenizer_keeps_kazakh_letters():
    tokens = tokenize("Құжаттағы ӘРІПТЕР: ғылым, үйрену, ұстаз, қауіпсіздік, өнім, һижра — 2024!")
    assert "құжаттағы" in tokens
    assert "әріптер" in tokens
    assert "қауіпсіздік" in tokens
    assert "2024" in tokens
    assert all(len(t) >= 2 for t in tokens)


def test_identical_texts_are_fully_similar():
    assert similarity_percent(KZ_TEXT_A, KZ_TEXT_A) == pytest.approx(100.0)


def test_different_texts_have_low_similarity():
    assert similarity_percent(KZ_TEXT_A, KZ_TEXT_B) < 15.0
    assert similarity_percent(KZ_TEXT_A, TEXT_C) < 15.0


def test_partial_copy_is_between_extremes():
    half = KZ_TEXT_A.split(". ")[:2]
    partial = ". ".join(half) + ". " + TEXT_C
    score = similarity_percent(partial, KZ_TEXT_A)
    assert 25.0 < score < 90.0


def test_similarity_range_is_valid_for_all_pairs():
    texts = [KZ_TEXT_A, KZ_TEXT_B, TEXT_C, KZ_TEXT_A + " " + TEXT_C, "қысқа"]
    for a, b in itertools.product(texts, repeat=2):
        score = similarity_percent(a, b)
        assert 0.0 <= score <= 100.0


def test_compare_orders_matches_and_ignores_empty_documents():
    matches = compare(KZ_TEXT_A, {1: KZ_TEXT_B, 2: KZ_TEXT_A, 3: "", 4: TEXT_C})
    assert [m.doc_id for m in matches][0] == 2
    assert 3 not in [m.doc_id for m in matches]
    assert matches == sorted(matches, key=lambda m: m.score, reverse=True)


def test_empty_query_returns_no_matches():
    assert compare("", {1: KZ_TEXT_A}) == []
    assert similarity_percent("", KZ_TEXT_A) == 0.0


def test_identical_upload_gets_low_originality(upload):
    upload("original.txt", make_txt(KZ_TEXT_A), student_name="Сейітқали Айгерім")
    upload("copy.docx", make_docx(KZ_TEXT_A), student_name="Омаров Ерлан")
    copy = db.session.execute(db.select(CourseWork).where(CourseWork.file_ext == "docx")).scalar_one()
    assert copy.similarity >= 95.0
    assert copy.originality <= 5.0
    assert copy.status == CheckStatus.LOW
    assert copy.matches[0].matched_student == "Сейітқали Айгерім"


def test_different_upload_gets_high_originality(upload):
    upload("a.txt", make_txt(KZ_TEXT_A))
    upload("b.txt", make_txt(KZ_TEXT_B), topic="SQL-инъекциялардан қорғау әдістері")
    work = db.session.execute(db.select(CourseWork).order_by(CourseWork.id.desc())).scalars().first()
    assert work.originality >= 85.0
    assert work.status == CheckStatus.ACCEPTED
    assert 0.0 <= work.originality <= 100.0
    assert work.originality + work.similarity == pytest.approx(100.0)


def test_recheck_compares_with_later_works(client, upload):
    upload("a.txt", make_txt(KZ_TEXT_A))
    upload("b.txt", make_txt(KZ_TEXT_A), student_name="Басқа Студент")
    first = db.session.execute(db.select(CourseWork).order_by(CourseWork.id)).scalars().first()
    assert first.status == CheckStatus.NO_REFERENCE
    resp = client.post(f"/works/{first.id}/recheck")
    assert resp.status_code == 302
    db.session.expire_all()
    first = db.session.get(CourseWork, first.id)
    assert first.status == CheckStatus.LOW
    assert first.similarity >= 95.0


def test_manual_result_registration(client, upload):
    upload("a.txt", make_txt(KZ_TEXT_A))
    work = db.session.execute(db.select(CourseWork)).scalar_one()
    resp = client.post(
        f"/works/{work.id}/manual", data={"originality": "82.5", "source": "Университеттің антиплагиат жүйесі"}
    )
    assert resp.status_code == 302
    db.session.expire_all()
    work = db.session.get(CourseWork, work.id)
    assert work.originality == 82.5
    assert work.check_method == "manual"
    assert work.result_source == "Университеттің антиплагиат жүйесі"
    assert work.status == CheckStatus.ACCEPTED


@pytest.mark.parametrize("value", ["-1", "100.5", "abc"])
def test_manual_result_rejects_out_of_range(client, upload, value):
    upload("a.txt", make_txt(KZ_TEXT_A))
    work = db.session.execute(db.select(CourseWork)).scalar_one()
    resp = client.post(f"/works/{work.id}/manual", data={"originality": value, "source": "Тест"})
    assert resp.status_code == 400
    db.session.expire_all()
    assert db.session.get(CourseWork, work.id).check_method == "auto_tfidf"
