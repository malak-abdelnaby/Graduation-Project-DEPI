"""Fixed settings for the training pipeline. Changing anything here changes the experiment,
so record why in docs/ML_METHODOLOGY.md."""

from dataclasses import dataclass
from pathlib import Path

ML_DIR = Path(__file__).resolve().parent
DATA_DIR = ML_DIR / "data"  # git-ignored: datasets are downloaded, never committed
RAW_DIR = DATA_DIR / "raw"
REPORTS_DIR = ML_DIR / "reports"
ARTIFACTS_DIR = ML_DIR / "artifacts" / "answer_correctness"

RANDOM_SEED = 42
CV_FOLDS = 5


@dataclass(frozen=True)
class DatasetSource:
    name: str
    url: str
    filename: str
    sha256: str  # measured on 2026-10-16; a different file stops the pipeline
    licence: str
    citation: str


SEMEVAL = DatasetSource(
    name="SemEval-2013 Task 7 (5-way)",
    url="https://github.com/myrosia/semeval-2013-task7/raw/main/semeval-5way.zip",
    filename="semeval-5way.zip",
    sha256="57c14e5c260d8cfd774f3fb954985d94bcfa3407029bfe585179650b907dbf9b",
    licence="CC BY-SA 3.0",
    citation=(
        "Dzikovska, M. O. et al. (2013). SemEval-2013 Task 7: The Joint Student Response "
        "Analysis and 8th Recognizing Textual Entailment Challenge. SemEval 2013."
    ),
)

MOHLER = DatasetSource(
    name="Mohler et al. 2011 short answer grading (v2.0)",
    url="https://web.eecs.umich.edu/~mihalcea/downloads/ShortAnswerGrading_v2.0.zip",
    filename="ShortAnswerGrading_v2.0.zip",
    sha256="5abee7ee804a2c5ae802b226230fb14c5bdb894f0f33bab6e20b4e7f1ed89247",
    licence="GNU GPL (stated on the authors' download page); used for evaluation only",
    citation=(
        "Mohler, M., Bunescu, R., Mihalcea, R. (2011). Learning to Grade Short Answer "
        "Questions using Semantic Similarity Measures and Dependency Graph Alignments. ACL."
    ),
)

SOURCES = (SEMEVAL, MOHLER)
