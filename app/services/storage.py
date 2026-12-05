"""Жүктелген файлдарды тексеру және қауіпсіз сақтау.

Қауіпсіздік шаралары:
  * рұқсат етілген кеңейтімдер тізімі (pdf, docx, txt) + файл сигнатурасын (magic bytes) тексеру;
  * өлшем шектеуі (MAX_CONTENT_LENGTH + қосымша тексеру);
  * дискіде файл тек UUID атауымен сақталады — path traversal мүмкін емес;
  * пайдаланушы берген атау тек көрсету үшін тазартылады.
"""
import hashlib
import io
import os
import re
import unicodedata
import uuid
import zipfile
from dataclasses import dataclass

from flask import current_app

FILENAME_ALLOWED_RE = re.compile(r"[^\w\s.\-()]+", re.UNICODE)


class UploadError(ValueError):
    """Файл тексеруден өтпеді (пайдаланушыға көрсетілетін хабарлама)."""


@dataclass
class StoredFile:
    original_filename: str
    stored_filename: str
    ext: str
    size: int
    sha256: str
    data: bytes


def sanitize_filename(filename: str, max_len: int = 120) -> str:
    """Пайдаланушы берген файл атауын көрсету үшін тазарту (Unicode атауларын сақтайды)."""
    name = unicodedata.normalize("NFC", filename or "")
    name = name.replace("\\", "/").split("/")[-1]  # жол компоненттерін алып тастау
    name = "".join(ch for ch in name if unicodedata.category(ch)[0] != "C")
    name = FILENAME_ALLOWED_RE.sub("_", name)
    name = re.sub(r"\s+", " ", name).strip(" ._")
    while ".." in name:
        name = name.replace("..", ".")
    if not name:
        name = "file"
    if len(name) > max_len:
        stem, dot, ext = name.rpartition(".")
        name = (stem[: max_len - len(ext) - 1] + "." + ext) if dot else name[:max_len]
    return name


def file_extension(filename: str) -> str:
    _, dot, ext = (filename or "").rpartition(".")
    return ext.lower() if dot else ""


def _signature_ok(data: bytes, ext: str) -> bool:
    if ext == "pdf":
        return data[:1024].lstrip().startswith(b"%PDF-")
    if ext == "docx":
        if not data.startswith(b"PK\x03\x04"):
            return False
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                return "word/document.xml" in zf.namelist()
        except zipfile.BadZipFile:
            return False
    if ext == "txt":
        return b"\x00" not in data[:8192] or data.startswith((b"\xff\xfe", b"\xfe\xff"))
    return False


def validate_upload(filename: str, data: bytes) -> tuple[str, str]:
    """Файлды тексеру. (таза_атау, кеңейтім) қайтарады немесе UploadError лақтырады."""
    if not filename:
        raise UploadError("Файл таңдалмаған")
    clean_name = sanitize_filename(filename)
    ext = file_extension(clean_name)
    allowed = current_app.config["ALLOWED_EXTENSIONS"]
    if ext not in allowed:
        raise UploadError(
            f"«.{ext or '?'}» форматына рұқсат жоқ. Тек {', '.join(a.upper() for a in allowed)}"
        )
    if not data:
        raise UploadError("Файл бос (0 байт)")
    max_bytes = current_app.config["MAX_CONTENT_LENGTH"]
    if len(data) > max_bytes:
        raise UploadError(f"Файл өлшемі {max_bytes // (1024 * 1024)} МБ-тан аспауы керек")
    if not _signature_ok(data, ext):
        raise UploadError(f"Файл мазмұны .{ext} форматына сәйкес келмейді")
    return clean_name, ext


def upload_dir() -> str:
    return os.path.realpath(current_app.config["UPLOAD_FOLDER"])


def safe_path(stored_filename: str) -> str:
    """Сақталған файлдың толық жолы; қойма папкасынан тыс жол болса ValueError."""
    if not re.fullmatch(r"[0-9a-f]{32}\.(pdf|docx|txt)", stored_filename or ""):
        raise ValueError("Жарамсыз файл атауы")
    base = upload_dir()
    path = os.path.realpath(os.path.join(base, stored_filename))
    if os.path.commonpath([base, path]) != base:
        raise ValueError("Path traversal әрекеті")
    return path


def save_upload(filename: str, data: bytes) -> StoredFile:
    clean_name, ext = validate_upload(filename, data)
    stored = f"{uuid.uuid4().hex}.{ext}"
    path = safe_path(stored)
    with open(path, "xb") as fh:  # "x" — бар файлды ешқашан қайта жазбайды
        fh.write(data)
    os.chmod(path, 0o640)
    return StoredFile(
        original_filename=clean_name,
        stored_filename=stored,
        ext=ext,
        size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        data=data,
    )


def delete_file(stored_filename: str) -> bool:
    try:
        os.remove(safe_path(stored_filename))
        return True
    except (FileNotFoundError, ValueError):
        return False


def storage_status() -> dict:
    """Файл қоймасының қолжетімділігі (мониторинг үшін)."""
    base = upload_dir()
    info = {"path": base, "exists": os.path.isdir(base)}
    if not info["exists"]:
        return {**info, "status": "error", "writable": False, "error": "Папка жоқ"}
    probe = os.path.join(base, f".healthcheck-{uuid.uuid4().hex}")
    try:
        with open(probe, "wb") as fh:
            fh.write(b"ok")
        os.remove(probe)
        writable = True
    except OSError as exc:
        return {**info, "status": "error", "writable": False, "error": str(exc)}
    st = os.statvfs(base)
    files = [f for f in os.listdir(base) if not f.startswith(".")]
    return {
        **info,
        "status": "ok",
        "writable": writable,
        "files": len(files),
        "free_mb": round(st.f_bavail * st.f_frsize / (1024 * 1024), 1),
        "total_mb": round(st.f_blocks * st.f_frsize / (1024 * 1024), 1),
    }
