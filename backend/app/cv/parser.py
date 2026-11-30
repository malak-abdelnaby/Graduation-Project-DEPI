"""Turn CV text into structured fields (skills, titles, education, projects, experience).

Everything here is a transparent rule, not a trained model. CVs vary wildly, so the
results are a *starting point*: the user reviews and corrects them before they're used.
The `notes` list tells the user what we couldn't detect or had to estimate.
"""

import re
from datetime import date

from app.cv.schemas import CvExtraction
from app.nlp.skills import get_catalog
from app.nlp.text import clean_snippet, dedupe, is_bullet, normalize_text, split_sections

EXTRACTION_VERSION = "cv-rules-2"

CV_HEADINGS = {
    "summary": [
        "summary",
        "profile",
        "professional summary",
        "about me",
        "objective",
        "about",
        "نبذة",
        "الملخص",
        "ملخص",
        "الهدف الوظيفي",
    ],
    "experience": [
        "experience",
        "work experience",
        "professional experience",
        "employment",
        "employment history",
        "work history",
        "career history",
        "relevant experience",
        "internships",
        "الخبرات",
        "الخبرة",
        "الخبرات العملية",
        "الخبرة العملية",
    ],
    "education": [
        "education",
        "academic background",
        "education and training",
        "academics",
        "التعليم",
        "المؤهلات",
        "المؤهل الدراسي",
    ],
    "skills": [
        "skills",
        "technical skills",
        "core skills",
        "key skills",
        "technologies",
        "tech stack",
        "tools",
        "skills & tools",
        "skills and tools",
        "competencies",
        "المهارات",
        "المهارات التقنية",
    ],
    "projects": [
        "projects",
        "personal projects",
        "selected projects",
        "key projects",
        "academic projects",
        "side projects",
        "المشاريع",
        "المشروعات",
    ],
    "certifications": [
        "certifications",
        "certificates",
        "licenses & certifications",
        "licenses and certifications",
        "courses",
        "الشهادات",
        "الدورات",
    ],
    "languages": ["languages", "language skills", "اللغات"],
}

TITLE_WORDS = (
    "engineer|developer|programmer|analyst|scientist|manager|designer|architect|consultant|"
    "administrator|specialist|intern|researcher|director|officer|coordinator|lead|"
    "technician|tester|owner|associate"
)
_TITLE_LINE = re.compile(rf"\b({TITLE_WORDS})\b", re.IGNORECASE)
_TITLE_SPLIT = re.compile(r"\s+(?:at|@|-|–|—|\|)\s+|,|\(|\s{2,}|\t")
_DEGREE = re.compile(
    r"\b(bachelor|master|b\.?sc|m\.?sc|b\.?eng|m\.?eng|b\.?a\b|m\.?a\b|ph\.?d|doctorate|"
    r"diploma|mba|associate degree|bootcamp)",
    re.IGNORECASE,
)

_MONTHS = {
    m: i + 1
    for i, names in enumerate(
        [
            ("jan", "january"),
            ("feb", "february"),
            ("mar", "march"),
            ("apr", "april"),
            ("may",),
            ("jun", "june"),
            ("jul", "july"),
            ("aug", "august"),
            ("sep", "sept", "september"),
            ("oct", "october"),
            ("nov", "november"),
            ("dec", "december"),
        ]
    )
    for m in names
}
_DATE = r"(?:(?P<{p}m>[A-Za-z]{{3,9}})\.?\s+|(?P<{p}n>\d{{1,2}})/)?(?P<{p}y>(?:19|20)\d{{2}})"
_RANGE = re.compile(
    _DATE.format(p="s")
    + r"\s*(?:-|–|—|to|until)\s*"
    + r"(?:(?P<present>present|current|now|today|ongoing)|"
    + _DATE.format(p="e")
    + ")",
    re.IGNORECASE,
)
_EXPLICIT_YEARS = re.compile(
    r"(\d{1,2})\+?\s*years?(?:\s+of)?\s+(?:professional\s+)?experience", re.IGNORECASE
)


def _month(name: str | None, number: str | None) -> int:
    if number:
        return min(max(int(number), 1), 12)
    if name:
        return _MONTHS.get(name.lower().rstrip("."), 1)
    return 1


def estimate_years(lines: list[str], today: date | None = None) -> float | None:
    """Add up the date ranges in the experience section, merging overlaps.

    "Jan 2020 – Mar 2022" and "2021 - Present" overlap in 2021–2022, which is only counted
    once. Ranges without a month are assumed to start in January.
    """
    today = today or date.today()
    intervals: list[tuple[int, int]] = []  # months since year 0
    for match in _RANGE.finditer("\n".join(lines)):
        start = int(match["sy"]) * 12 + _month(match["sm"], match["sn"]) - 1
        if match["present"]:
            end = today.year * 12 + today.month - 1
        else:
            end = int(match["ey"]) * 12 + _month(match["em"], match["en"]) - 1
        if 0 <= end - start <= 50 * 12:
            intervals.append((start, end))
    if not intervals:
        return None
    intervals.sort()
    total, (cur_start, cur_end) = 0, intervals[0]
    for start, end in intervals[1:]:
        if start <= cur_end:
            cur_end = max(cur_end, end)
        else:
            total += cur_end - cur_start
            cur_start, cur_end = start, end
    total += cur_end - cur_start
    return round(total / 12, 1)


def _job_titles(lines: list[str]) -> list[str]:
    titles = []
    for line in lines:
        if len(line) > 90 or is_bullet(line) or not _TITLE_LINE.search(line):
            continue
        for part in _TITLE_SPLIT.split(line):
            if part and _TITLE_LINE.search(part) and len(part.split()) <= 6:
                titles.append(clean_snippet(re.sub(_RANGE, "", part), 80))
                break
    return dedupe([t for t in titles if t], limit=10)


def _projects(lines: list[str]) -> list[str]:
    names = [line for line in lines if not is_bullet(line) and len(line) <= 90]
    if not names:  # every line is a bullet: use the bullets themselves
        names = lines
    return dedupe([clean_snippet(n, 100) for n in names], limit=8)


def parse_cv(raw_text: str) -> CvExtraction:
    text = normalize_text(raw_text)
    sections = split_sections(text, CV_HEADINGS)
    found = [name for name in CV_HEADINGS if name in sections]
    notes: list[str] = []
    all_lines = [line for lines in sections.values() for line in lines]

    experience = sections.get("experience")
    if experience is None:
        notes.append(
            "No 'Experience' heading found, so job titles were searched in the "
            "whole document. Please check them."
        )
    titles = _job_titles(experience if experience is not None else all_lines)

    if "education" in sections:
        education = dedupe(
            [
                clean_snippet(line, 150)
                for line in sections["education"]
                if not _RANGE.fullmatch(line.strip())
            ],
            limit=8,
        )
    else:
        education = dedupe(
            [clean_snippet(line, 150) for line in all_lines if _DEGREE.search(line)], limit=8
        )
        if not education:
            notes.append("No education details found.")

    projects = _projects(sections["projects"]) if "projects" in sections else []

    years = estimate_years(experience) if experience else None
    method: str | None = "date_ranges" if years is not None else None
    if years is None:
        explicit = [int(m.group(1)) for m in _EXPLICIT_YEARS.finditer(text)]
        if explicit:
            years, method = float(max(explicit)), "stated_in_cv"
        else:
            notes.append("Couldn't estimate years of experience. You can enter it yourself.")

    skills = get_catalog().find(text)
    if not skills:
        notes.append("No skills from our list were recognised. You can add them yourself.")

    certifications = (
        dedupe([clean_snippet(line, 120) for line in sections["certifications"]], limit=12)
        if "certifications" in sections
        else []
    )
    languages = (
        dedupe(
            [
                clean_snippet(part, 60)
                for line in sections["languages"]
                for part in re.split(r"[,|•·]", line)
            ],
            limit=8,
        )
        if "languages" in sections
        else []
    )
    summary = (
        clean_snippet(" ".join(sections["summary"]), 1000) if sections.get("summary") else None
    )
    full_name = _guess_name(sections.get("_preamble", []))

    confidence: dict[str, str] = {}
    sources: dict[str, str] = {}
    for name, value, level in (
        ("skills", skills, "high"),  # exact matches against the curated taxonomy
        ("job_titles", titles, "medium"),
        ("education", education, "medium"),
        ("projects", projects, "low"),
        ("years_experience", years, "medium" if method == "date_ranges" else "low"),
        ("certifications", certifications, "medium"),
        ("languages", languages, "medium"),
        ("summary", summary, "medium"),
        ("full_name", full_name, "low"),
    ):
        if value:
            confidence[name] = level
            sources[name] = "rules"

    return CvExtraction(
        skills=skills,
        job_titles=titles,
        education=education,
        projects=projects,
        years_experience=years,
        years_experience_method=method,
        sections_found=[s for s in found if s != "languages" or languages],
        notes=notes,
        certifications=certifications,
        languages=languages,
        summary=summary,
        full_name=full_name,
        field_confidence=confidence,  # type: ignore[arg-type]
        field_sources=sources,  # type: ignore[arg-type]
    )


_NAME = re.compile(r"^[A-Za-zء-ي][A-Za-zء-ي'.-]*(?: [A-Za-zء-ي][A-Za-zء-ي'.-]*){1,3}$")


def _guess_name(preamble: list[str]) -> str | None:
    """The first short line of letters only, before any heading, is often the name."""
    for line in preamble[:3]:
        candidate = line.strip()
        if _NAME.match(candidate) and not _TITLE_LINE.search(candidate):
            return candidate
    return None
