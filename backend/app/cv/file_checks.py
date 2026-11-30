"""Checks that run on an uploaded file *before* any parser touches it.

Never trust the file name or the browser's Content-Type: both are chosen by the client.
We look at the actual bytes ("magic numbers") to decide what a file really is.
"""

import io
import zipfile

from app.core.errors import AppError

MAX_CV_BYTES = 5 * 1024 * 1024  # 5 MB
# A DOCX is a ZIP archive. Its unpacked size can be far larger than the upload, so a
# "zip bomb" (a tiny file that unpacks to gigabytes) is rejected before parsing.
MAX_DOCX_UNCOMPRESSED_BYTES = 50 * 1024 * 1024

PDF_MAGIC = b"%PDF-"
ZIP_MAGIC = b"PK\x03\x04"


def detect_file_type(filename: str, data: bytes) -> str:
    """Return "pdf" or "docx", or raise a user-friendly error."""
    name = filename.lower()
    if not data:
        raise AppError(422, "empty_file", "The file is empty.")
    if len(data) > MAX_CV_BYTES:
        raise AppError(413, "file_too_large", "The file is larger than 5 MB.")

    if name.endswith(".pdf"):
        if not data.startswith(PDF_MAGIC):
            raise AppError(422, "invalid_file", "This file isn't a valid PDF.")
        return "pdf"
    if name.endswith(".docx"):
        if not data.startswith(ZIP_MAGIC):
            raise AppError(422, "invalid_file", "This file isn't a valid Word (.docx) document.")
        _check_docx_archive(data)
        return "docx"
    if name.endswith(".doc"):
        raise AppError(
            415,
            "unsupported_file_type",
            "Old Word (.doc) files aren't supported. Save it as .docx or PDF and try again.",
        )
    raise AppError(415, "unsupported_file_type", "Please upload a PDF or Word (.docx) file.")


def _check_docx_archive(data: bytes) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            infos = archive.infolist()
            names = {info.filename for info in infos}
            total = sum(info.file_size for info in infos)
    except zipfile.BadZipFile:
        raise AppError(422, "invalid_file", "This Word document is damaged.") from None
    if "word/document.xml" not in names:
        raise AppError(422, "invalid_file", "This file isn't a valid Word (.docx) document.")
    if total > MAX_DOCX_UNCOMPRESSED_BYTES or len(infos) > 2000:
        raise AppError(422, "invalid_file", "This Word document is too large to process.")
