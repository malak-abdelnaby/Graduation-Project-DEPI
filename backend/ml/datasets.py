"""Read the downloaded zip files into tidy tables (pandas DataFrames).

Both loaders read straight from the zip archives (nothing is extracted to disk) and parse
XML with the standard library. The files are treated purely as data.

SemEval rows:  corpus, split, question_id, question, references, answer, label_5way, label
Mohler rows:   question_id, question, reference, answer, score_avg, score_grader1, score_grader2
"""

import html
import re
import xml.etree.ElementTree as ET  # noqa: S405 - trusted, checksum-verified archive
import zipfile

import pandas as pd

from app.ml.labels import SEMEVAL_5WAY_TO_3
from ml.config import MOHLER, RAW_DIR, SEMEVAL

SEMEVAL_SPLITS = ("train", "test-unseen-answers", "test-unseen-questions", "test-unseen-domains")
CORPORA = ("beetle", "sciEntsBank")


def _clean(text: str | None) -> str:
    return re.sub(r"\s+", " ", html.unescape(text or "")).strip()


def load_semeval() -> pd.DataFrame:
    rows = []
    with zipfile.ZipFile(RAW_DIR / SEMEVAL.filename) as archive:
        for name in sorted(archive.namelist()):
            parts = name.split("/")
            # Only the official "Core" files: <corpus>/<split>/Core/<question>.xml
            if len(parts) != 4 or parts[2] != "Core" or not name.endswith(".xml"):
                continue
            corpus, split = parts[0], parts[1]
            if corpus not in CORPORA or split not in SEMEVAL_SPLITS:
                continue
            root = ET.fromstring(archive.read(name))  # noqa: S314
            question_id = f"{corpus}:{root.get('id')}"
            question = _clean(root.findtext("questionText"))
            references = tuple(
                _clean(r.text) for r in root.iter("referenceAnswer") if _clean(r.text)
            )
            for answer in root.iter("studentAnswer"):
                label_5way = answer.get("accuracy", "")
                rows.append(
                    {
                        "corpus": corpus,
                        "split": split,
                        "question_id": question_id,
                        "question": question,
                        "references": references,
                        "answer": _clean(answer.text),
                        "label_5way": label_5way,
                        "label": SEMEVAL_5WAY_TO_3.get(label_5way),
                    }
                )
    return pd.DataFrame(rows)


def _numbered_lines(text: str) -> dict[str, str]:
    """Parse lines like '1.1 What is ...' into {'1.1': 'What is ...'}."""
    result: dict[str, str] = {}
    for line in text.splitlines():
        match = re.match(r"^(\d+\.\d+)\s+(.*)$", line.strip())
        if match:
            result[match.group(1)] = _clean(re.sub(r"<br\s*/?>", " ", match.group(2)))
    return result


def load_mohler() -> pd.DataFrame:
    rows = []
    with zipfile.ZipFile(RAW_DIR / MOHLER.filename) as archive:
        read = lambda path: archive.read(path).decode("utf-8", errors="replace")  # noqa: E731
        question_ids = [
            line.strip()
            for line in read("data/docs/files").splitlines()
            # Lines starting with '#' are selection/ordering questions that the authors
            # excluded from their own experiments; we exclude them too.
            if line.strip() and not line.startswith("#")
        ]
        questions = _numbered_lines(read("data/raw/questions"))
        references = _numbered_lines(read("data/raw/answers"))
        for qid in question_ids:
            answers = [
                _clean(re.sub(r"<br\s*/?>", " ", re.sub(rf"^{re.escape(qid)}\s+", "", line)))
                for line in read(f"data/raw/{qid}").splitlines()
                if line.strip()
            ]

            def scores(kind: str, qid: str = qid) -> list[float]:
                return [float(v) for v in read(f"data/scores/{qid}/{kind}").split()]

            avg, grader1, grader2 = scores("ave"), scores("other"), scores("me")
            # Assignments 11 and 12 were graded out of 10; 'ave' is already normalised.
            scale = 2.0 if qid.split(".")[0] in {"11", "12"} else 1.0
            if not (len(answers) == len(avg) == len(grader1) == len(grader2)):
                raise ValueError(f"Mohler {qid}: answer and score counts differ")
            for answer, a, g1, g2 in zip(answers, avg, grader1, grader2, strict=True):
                rows.append(
                    {
                        "question_id": f"mohler:{qid}",
                        "question": questions[qid],
                        "reference": references[qid],
                        "answer": answer,
                        "score_avg": a,
                        "score_grader1": g1 / scale,
                        "score_grader2": g2 / scale,
                    }
                )
    return pd.DataFrame(rows)
