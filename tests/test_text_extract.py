"""PDF, DOCX, TXT файлдарынан мәтін алу."""
import pytest

from app.services.text_extract import ExtractionError, extract_text
from tests.conftest import KZ_TEXT_A, make_docx, make_pdf


def test_extract_txt_utf8_and_cp1251():
    assert "қосымшаны" in extract_text(KZ_TEXT_A.encode("utf-8"), "txt")
    assert "Привет" in extract_text("Привет, мир".encode("cp1251"), "txt")


def test_extract_txt_utf16_with_bom():
    assert "Docker" in extract_text("﻿Docker томдары".encode("utf-16"), "txt")


def test_extract_docx_paragraphs():
    text = extract_text(make_docx(KZ_TEXT_A), "docx")
    assert "Docker Compose" in text
    assert "қосымшаны" in text


def test_extract_pdf_text_layer():
    text = extract_text(make_pdf("Continuous integration runs automated tests on every push"), "pdf")
    assert "automated tests" in text


def test_pdf_without_text_returns_empty():
    assert extract_text(make_pdf(None), "pdf").strip() == ""


def test_corrupted_files_raise_extraction_error():
    with pytest.raises(ExtractionError):
        extract_text(b"%PDF-1.4 broken content", "pdf")
    with pytest.raises(ExtractionError):
        extract_text(b"PK\x03\x04 not a real docx", "docx")
    with pytest.raises(ExtractionError):
        extract_text(b"data", "exe")
