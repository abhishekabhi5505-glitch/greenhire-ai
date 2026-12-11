"""CV upload validation, private storage and text extraction."""
import hashlib
import io
import re
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path

import pymupdf
from docx import Document

from app.core.config import get_settings

ALLOWED = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
}
MAX_PAGES = 20
MAX_TEXT_CHARS = 120_000
DB_PREFIX = "db:"  # storage_path of a CV whose bytes are in the database


class CVFileError(ValueError):
    pass


@dataclass
class StoredFile:
    path: Path
    sha256: str
    size: int
    mime: str
    ext: str


def safe_filename(name: str) -> str:
    base = Path(name or "cv").name
    base = re.sub(r"[^A-Za-z0-9._ -]+", "_", base).strip(" .") or "cv"
    return base[:200]


def detect_type(filename: str, data: bytes) -> str:
    """Trust the bytes, not the extension or the browser's content type."""
    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED:
        raise CVFileError("Only PDF, DOCX and TXT files are accepted.")
    if ext == ".pdf":
        if not data.startswith(b"%PDF-"):
            raise CVFileError("This file is not a valid PDF.")
    elif ext == ".docx":
        if not data.startswith(b"PK\x03\x04"):
            raise CVFileError("This file is not a valid DOCX document.")
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                names = set(z.namelist())
                if "word/document.xml" not in names:
                    raise CVFileError("This file is not a valid DOCX document.")
                if any(n.lower().endswith("vbaproject.bin") for n in names):
                    raise CVFileError("Documents containing macros are not accepted.")
                if sum(i.file_size for i in z.infolist()) > 50 * 1024 * 1024:
                    raise CVFileError("This document expands to an unsafe size.")
        except zipfile.BadZipFile as exc:
            raise CVFileError("This file is not a valid DOCX document.") from exc
    else:
        if b"\x00" in data[:4096]:
            raise CVFileError("This text file contains binary data.")
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise CVFileError("Text files must be UTF-8 encoded.") from exc
    return ext


def store(user_id: uuid.UUID, filename: str, data: bytes) -> StoredFile:
    s = get_settings()
    if not data:
        raise CVFileError("The file is empty.")
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise CVFileError(f"Files must be {s.max_upload_mb} MB or smaller.")
    ext = detect_type(filename, data)
    digest = hashlib.sha256(data).hexdigest()
    if s.cv_in_database:  # serverless: no lasting disk, so the caller keeps the bytes in cv_documents.file_data
        return StoredFile(path=Path(f"{DB_PREFIX}{uuid.uuid4().hex}{ext}"), sha256=digest, size=len(data),
                          mime=ALLOWED[ext], ext=ext)
    folder = Path(s.upload_dir) / str(user_id)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = folder / f"{uuid.uuid4().hex}{ext}"  # never use the user's filename on disk
    path.write_bytes(data)
    path.chmod(0o600)
    return StoredFile(path=path, sha256=digest, size=len(data), mime=ALLOWED[ext], ext=ext)


def in_database(storage_path: str | None) -> bool:
    return bool(storage_path) and storage_path.startswith(DB_PREFIX)


def cv_text(cv) -> str:
    """Text of a stored CV, wherever its file is kept."""
    if in_database(cv.storage_path):
        if not cv.file_data:
            raise CVFileError("The stored file is missing. Please upload the CV again.")
        return extract_text_from(cv.file_data, Path(cv.storage_path).suffix.lower())
    return extract_text(Path(cv.storage_path))


def extract_text(path: Path) -> str:
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise CVFileError("The stored file is missing. Please upload the CV again.") from exc
    return extract_text_from(data, path.suffix.lower())


def extract_text_from(data: bytes, ext: str) -> str:
    if ext == ".pdf":
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            if doc.needs_pass:
                raise CVFileError("Password-protected PDFs can't be read. Please upload an unlocked copy.")
            text = "\n".join(page.get_text("text") for page in list(doc)[:MAX_PAGES])
        if len(text.strip()) < 30:
            raise CVFileError("No selectable text found. This looks like a scanned PDF; please upload a text-based "
                              "PDF or a DOCX.")
    elif ext == ".docx":
        doc = Document(io.BytesIO(data))
        parts = [p.text for p in doc.paragraphs]
        for table in doc.tables:
            for row in table.rows:
                parts.append(" | ".join(dict.fromkeys(c.text.strip() for c in row.cells if c.text.strip())))
        text = "\n".join(parts)
    else:
        text = data.decode("utf-8")
    text = text.replace("\r\n", "\n").replace(" ", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text[:MAX_TEXT_CHARS]


def delete_file(path: str | None) -> None:
    if not path or in_database(path):  # database copies go with their row
        return
    p = Path(path)
    root = Path(get_settings().upload_dir).resolve()
    try:
        if p.resolve().is_relative_to(root):
            p.unlink(missing_ok=True)
    except OSError:
        pass
