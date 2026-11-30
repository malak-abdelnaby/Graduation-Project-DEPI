"""Build small PDF and DOCX files in memory for tests, so no binary fixtures are committed."""

import io

from docx import Document

SAMPLE_CV_LINES = [
    "Ada Example",
    "ada@example.com",
    "Summary",
    "Backend developer who enjoys building reliable APIs.",
    "Experience",
    "Software Engineer at Acme Corp | Jan 2020 - Mar 2022",
    "- Built REST APIs in Python and FastAPI backed by PostgreSQL",
    "- Introduced Docker and CI/CD with GitHub Actions",
    "Junior Developer, Beta Ltd  2018 - 2020",
    "- Maintained a Django application and wrote unit tests with pytest",
    "Education",
    "BSc Computer Science, University of Somewhere, 2014 - 2018",
    "Projects",
    "Budget Tracker",
    "- A React and TypeScript app for tracking personal spending",
    "Skills",
    "Python, SQL, Redis, Git, Linux",
]


def make_docx(lines: list[str] = SAMPLE_CV_LINES) -> bytes:
    document = Document()
    for line in lines:
        document.add_paragraph(line)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_pdf(lines: list[str] = SAMPLE_CV_LINES) -> bytes:
    """A minimal, valid one-page PDF with one text line per entry (Helvetica)."""
    text_ops = " T* ".join(f"({_pdf_escape(line)}) Tj" for line in lines)
    stream = f"BT /F1 10 Tf 14 TL 50 780 Td {text_ops} ET".encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return bytes(out)
