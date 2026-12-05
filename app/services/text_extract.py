"""PDF, DOCX және TXT файлдарынан мәтін алу."""
import io
import logging
import zipfile

from docx import Document
from pypdf import PdfReader
from pypdf.errors import PdfReadError

log = logging.getLogger(__name__)

MAX_TEXT_CHARS = 500_000  # өте үлкен мәтіндерден қорғау


class ExtractionError(Exception):
    """Файл бүлінген немесе оқылмайды."""


def _clean(text: str) -> str:
    text = text.replace("\x00", " ")
    lines = [" ".join(line.split()) for line in text.splitlines()]
    return "\n".join(line for line in lines if line)[:MAX_TEXT_CHARS]


def extract_txt(data: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-16", "cp1251"):
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            continue
        if encoding == "utf-16" and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
            continue
        return _clean(text)
    raise ExtractionError("TXT файлының кодтауы анықталмады")


def extract_pdf(data: bytes) -> str:
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ExtractionError("PDF файлы құпия сөзбен қорғалған")
        parts = [(page.extract_text() or "") for page in reader.pages]
    except (PdfReadError, ValueError, KeyError) as exc:
        raise ExtractionError(f"PDF файлы оқылмады: {exc}") from exc
    return _clean("\n".join(parts))


def extract_docx(data: bytes) -> str:
    try:
        document = Document(io.BytesIO(data))
    except (zipfile.BadZipFile, KeyError, ValueError) as exc:
        raise ExtractionError(f"DOCX файлы оқылмады: {exc}") from exc
    parts = [p.text for p in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            parts.append(" ".join(cell.text for cell in row.cells))
    return _clean("\n".join(parts))


EXTRACTORS = {"txt": extract_txt, "pdf": extract_pdf, "docx": extract_docx}


def extract_text(data: bytes, ext: str) -> str:
    """Кеңейтім бойынша мәтінді алу. Мәтін жоқ болса бос жол қайтарылады."""
    extractor = EXTRACTORS.get(ext.lower())
    if extractor is None:
        raise ExtractionError(f"Қолдау көрсетілмейтін формат: {ext}")
    text = extractor(data)
    log.info("text_extracted", extra={"ext": ext, "chars": len(text)})
    return text
