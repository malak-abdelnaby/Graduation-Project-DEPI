"""Turn an uploaded PDF or DOCX into plain text, safely.

Parsing files from strangers is risky: a crafted PDF can make a parser loop for minutes
or eat all memory. So parsing happens in a separate **child process** that:
  - has a memory cap (RLIMIT_AS), so a memory bomb kills only the child;
  - has a time limit: the parent waits at most EXTRACTION_TIMEOUT_SECONDS, then kills it.
The web server process stays healthy whatever the file does.

The extracted text is only ever *read as data*. Nothing in a CV is executed or followed.
"""

import io
import multiprocessing
import resource
from multiprocessing.connection import Connection

from app.core.errors import AppError

EXTRACTION_TIMEOUT_SECONDS = 15
CHILD_MEMORY_LIMIT_BYTES = 768 * 1024 * 1024
MAX_PDF_PAGES = 20
MAX_TEXT_CHARS = 200_000
MIN_TEXT_CHARS = 80  # less than this usually means a scanned (image-only) document

# "forkserver" starts one clean helper process and forks children from it. Plain "fork"
# from a multi-threaded web server can deadlock, and "spawn" is slow.
_context = multiprocessing.get_context("forkserver")


def _extract_pdf(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted:
        raise ValueError("encrypted")
    if len(reader.pages) > MAX_PDF_PAGES:
        raise ValueError("too_many_pages")
    parts: list[str] = []
    for page in reader.pages:
        parts.append(page.extract_text() or "")
        if sum(len(p) for p in parts) > MAX_TEXT_CHARS:
            break
    return "\n".join(parts)


def _extract_docx(data: bytes) -> str:
    from docx import Document

    document = Document(io.BytesIO(data))
    parts = [p.text for p in document.paragraphs]
    for table in document.tables:  # many CV templates put content in tables
        for row in table.rows:
            parts.append(" | ".join(cell.text for cell in row.cells))
    return "\n".join(parts)


def _child(data: bytes, file_type: str, conn: Connection) -> None:
    """Runs in the child process. Sends ("ok", text) or ("error", reason) back."""
    try:
        resource.setrlimit(resource.RLIMIT_AS, (CHILD_MEMORY_LIMIT_BYTES, CHILD_MEMORY_LIMIT_BYTES))
        text = _extract_pdf(data) if file_type == "pdf" else _extract_docx(data)
        conn.send(("ok", text[:MAX_TEXT_CHARS]))
    except ValueError as exc:
        conn.send(("error", str(exc) if str(exc) in {"encrypted", "too_many_pages"} else "parse"))
    except Exception:  # noqa: BLE001 - any parser failure is reported as "unreadable"
        conn.send(("error", "parse"))
    finally:
        conn.close()


_MESSAGES = {
    "encrypted": "This PDF is password-protected. Please upload an unprotected copy.",
    "too_many_pages": f"This PDF has more than {MAX_PDF_PAGES} pages. CVs are usually 1–3.",
    "parse": "We couldn't read this file. Try saving it again as PDF or .docx.",
    "timeout": "This file took too long to read. Try a simpler PDF or a .docx version.",
    "scanned": (
        "We couldn't find any text in this file. It may be a scanned image. "
        "Please upload a PDF or .docx with selectable text."
    ),
}


def extract_text(data: bytes, file_type: str) -> str:
    parent_conn, child_conn = _context.Pipe(duplex=False)
    process = _context.Process(target=_child, args=(data, file_type, child_conn), daemon=True)
    process.start()
    child_conn.close()
    try:
        if not parent_conn.poll(EXTRACTION_TIMEOUT_SECONDS):
            raise AppError(422, "cv_unreadable", _MESSAGES["timeout"])
        try:
            status, payload = parent_conn.recv()
        except EOFError:  # the child died, e.g. it hit the memory limit
            raise AppError(422, "cv_unreadable", _MESSAGES["parse"]) from None
    finally:
        if process.is_alive():
            process.kill()
        process.join(timeout=2)
        parent_conn.close()

    if status != "ok":
        raise AppError(422, "cv_unreadable", _MESSAGES.get(payload, _MESSAGES["parse"]))
    if len(payload.strip()) < MIN_TEXT_CHARS:
        raise AppError(422, "cv_no_text", _MESSAGES["scanned"])
    return str(payload)
