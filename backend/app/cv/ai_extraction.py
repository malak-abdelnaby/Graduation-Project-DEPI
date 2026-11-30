"""AI-assisted CV extraction, cross-checked against the CV text and the rule-based parser.

The local model reads the CV text (fenced as untrusted data) and returns structured fields.
Nothing is trusted blindly:

- skills are mapped to the curated taxonomy; anything else must literally appear in the
  CV text to be kept (as `other_skills`);
- titles, companies, institutions and certifications must appear in the CV text, or they
  are dropped (the model can't invent an employer);
- dates are normalised to YYYY or YYYY-MM; impossible ranges are dropped;
- every field gets a confidence level and a source (rules, ai or ai+rules), and the user
  reviews everything before it is used.

The CV text is only ever sent to the local model configured by the operator.
"""

import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from app.cv.parser import estimate_years
from app.cv.schemas import CvExtraction, EducationEntry, ExperienceEntry
from app.llm.safety import fence, quote_in_source
from app.llm.tasks import Task, TaskResult, run_task
from app.nlp.skills import get_catalog
from app.nlp.text import dedupe

MAX_CV_CHARS_FOR_AI = 14000


class AiExperience(BaseModel):
    title: str
    company: str | None = None
    start: str | None = Field(default=None, description="YYYY or YYYY-MM")
    end: str | None = Field(default=None, description="YYYY, YYYY-MM or 'present'")
    location: str | None = None
    description: str | None = Field(default=None, description="one or two sentences")


class AiEducation(BaseModel):
    degree: str
    institution: str | None = None
    field_of_study: str | None = None
    end_year: int | None = None


class AiCvOutput(BaseModel):
    full_name: str | None = None
    summary: str | None = Field(default=None, description="2-3 sentence professional summary")
    technical_skills: list[str] = Field(default_factory=list)
    soft_skills: list[str] = Field(default_factory=list)
    job_titles: list[str] = Field(default_factory=list)
    experience: list[AiExperience] = Field(default_factory=list)
    education: list[AiEducation] = Field(default_factory=list)
    projects: list[str] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list, description="e.g. 'Arabic (native)'")
    industries: list[str] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)
    career_interests: list[str] = Field(default_factory=list)
    preferred_locations: list[str] = Field(default_factory=list)
    remote_preference: Literal["remote", "hybrid", "onsite", "flexible"] | None = None
    seniority: Literal["intern", "junior", "mid", "senior", "lead"] | None = None
    years_experience: float | None = None


INSTRUCTIONS = (
    "You extract structured facts from a CV (résumé) for a career platform. "
    "Only report what the CV states. Leave a field empty or null when the CV doesn't say. "
    "Copy names of employers, job titles, institutions, certifications and skills exactly "
    "as written in the CV. Dates: use YYYY or YYYY-MM, and 'present' for current roles. "
    "Seniority: infer from titles and years only when it is clear. The summary is a neutral "
    "2-3 sentence description of the candidate's profile in the CV's own language."
)

CV_EXTRACTION: Task[str, AiCvOutput] = Task(
    name="cv_extraction",
    instructions=INSTRUCTIONS,
    output=AiCvOutput,
    build=lambda text: "CV text:\n" + fence("cv", text, MAX_CV_CHARS_FOR_AI),
    temperature=0.1,
)

_MONTHS = {
    name: i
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
        ],
        start=1,
    )
    for name in names
}
_PRESENT = re.compile(r"present|current|now|today|ongoing|حتى الآن|الآن|حاليا|حالياً", re.I)


def normalise_date(value: str | None) -> str | None:
    """'Mar 2021' → '2021-03', '2021/3' → '2021-03', 'Present' → 'present', junk → None."""
    if not value:
        return None
    text = value.strip()
    if _PRESENT.search(text):
        return "present"
    year = re.search(r"(19|20)\d{2}", text)
    if not year:
        return None
    y = int(year.group(0))
    if y > date.today().year + 1:
        return None
    month: int | None = None
    numeric = re.search(r"(?:(?:19|20)\d{2}[-/.](\d{1,2}))|(?:(\d{1,2})[-/.](?:19|20)\d{2})", text)
    if numeric:
        month = int(numeric.group(1) or numeric.group(2))
    else:
        word = re.search(r"[A-Za-z]{3,9}", text)
        if word:
            month = _MONTHS.get(word.group(0).lower())
    if month and 1 <= month <= 12:
        return f"{y}-{month:02d}"
    return str(y)


def _mostly_in_source(text: str, source: str, ratio: float = 0.6) -> bool:
    words = [w for w in re.findall(r"\w{3,}", text.lower())]
    if not words:
        return False
    lowered = source.lower()
    return sum(1 for w in words if w in lowered) / len(words) >= ratio


def _verified(items: list[str], source: str) -> list[str]:
    return [i for i in items if i and quote_in_source(i, source, min_chars=2)]


def _years_from_entries(entries: list[ExperienceEntry]) -> float | None:
    lines = []
    for e in entries:
        if e.start:
            start = e.start if "-" in e.start else f"{e.start}-01"
            end = "present" if e.end == "present" else (e.end or start)
            if "-" not in end and end != "present":
                end = f"{end}-12"
            end_text = end if end == "present" else f"{end[5:]}/{end[:4]}"
            lines.append(f"{start[5:]}/{start[:4]} - {end_text}")  # "03/2021 - present"
    return estimate_years(lines) if lines else None


def merge_ai_extraction(
    rules: CvExtraction, ai: AiCvOutput, cv_text: str, provider: str
) -> CvExtraction:
    """Combine the parser's result with verified AI output. Pure function (unit-tested)."""
    catalog = get_catalog()
    notes = list(rules.notes)
    confidence = dict(rules.field_confidence)
    sources = dict(rules.field_sources)

    def mark(field: str, value: object, level: str, source: str) -> None:
        if value:
            confidence[field] = level  # type: ignore[assignment]
            sources[field] = source  # type: ignore[assignment]

    # Skills: taxonomy matches are comparable with job requirements; others are free text.
    ai_known, ai_other = [], []
    for skill in ai.technical_skills:
        canonical = catalog.canonical(skill)
        if canonical:
            ai_known.append(canonical)
        elif quote_in_source(skill, cv_text, min_chars=2):
            ai_other.append(skill)
    skills = dedupe(rules.skills + ai_known, limit=80)
    mark("skills", skills, "high", "ai+rules" if ai_known else "rules")
    other_skills = dedupe(ai_other, limit=40)
    mark("other_skills", other_skills, "medium", "ai")

    # Experience entries: the title must appear in the CV; the company too, if given.
    experience: list[ExperienceEntry] = []
    dropped = 0
    for item in ai.experience[:15]:
        if not quote_in_source(item.title, cv_text, min_chars=2):
            dropped += 1
            continue
        company = (
            item.company if item.company and quote_in_source(item.company, cv_text, 2) else None
        )
        start, end = normalise_date(item.start), normalise_date(item.end)
        if start and end and end != "present" and end < start:
            start, end = None, None
        try:
            experience.append(
                ExperienceEntry(
                    title=item.title,
                    company=company,
                    start=start if start != "present" else None,
                    end=end,
                    location=item.location,
                    description=item.description,
                )
            )
        except ValueError:
            dropped += 1
    if dropped:
        notes.append(
            f"{dropped} AI-suggested job entr{'y was' if dropped == 1 else 'ies were'} left out "
            "because they couldn't be found in the CV text."
        )
    mark("experience", experience, "medium", "ai")

    education_details: list[EducationEntry] = []
    for edu in ai.education[:10]:
        if not _mostly_in_source(edu.degree, cv_text, 0.5):
            continue
        institution = (
            edu.institution
            if edu.institution and quote_in_source(edu.institution, cv_text, 2)
            else None
        )
        try:
            education_details.append(
                EducationEntry(
                    degree=edu.degree,
                    institution=institution,
                    field_of_study=edu.field_of_study,
                    end_year=edu.end_year,
                )
            )
        except ValueError:
            continue
    mark("education_details", education_details, "medium", "ai")

    job_titles = dedupe(
        _verified(ai.job_titles, cv_text) + [e.title for e in experience] + rules.job_titles, 15
    )
    mark(
        "job_titles",
        job_titles,
        "high" if rules.job_titles and ai.job_titles else "medium",
        "ai+rules",
    )

    education = dedupe(
        [", ".join(p for p in (e.degree, e.institution) if p) for e in education_details]
        + rules.education,
        10,
    )
    mark("education", education, "medium", "ai+rules" if education_details else "rules")

    years = rules.years_experience
    years_method = rules.years_experience_method
    if years is None:
        years = _years_from_entries(experience) or ai.years_experience
        years_method = "ai_dates" if years is not None else None
        mark("years_experience", years, "low", "ai")
    elif ai.years_experience is not None and abs(ai.years_experience - years) <= 1.5:
        confidence["years_experience"] = "high"
        sources["years_experience"] = "ai+rules"

    certifications = dedupe(_verified(ai.certifications, cv_text) + rules.certifications, 15)
    mark("certifications", certifications, "medium", "ai+rules")
    languages = dedupe(ai.languages + rules.languages, 10)
    mark("languages", languages, "medium", "ai+rules")
    projects = dedupe(
        rules.projects + [p for p in ai.projects if _mostly_in_source(p, cv_text, 0.5)], 10
    )
    mark("projects", projects, "medium", "ai+rules")
    achievements = [a for a in ai.achievements if _mostly_in_source(a, cv_text, 0.5)][:10]
    mark("achievements", achievements, "low", "ai")
    soft_skills = [s for s in ai.soft_skills if s][:20]
    mark("soft_skills", soft_skills, "low", "ai")
    full_name = (
        ai.full_name
        if ai.full_name and quote_in_source(ai.full_name, cv_text, 2)
        else rules.full_name
    )
    mark(
        "full_name",
        full_name,
        "high" if full_name == rules.full_name and full_name else "medium",
        "ai" if full_name != rules.full_name else "ai+rules",
    )
    summary = ai.summary or rules.summary
    mark("summary", summary, "medium", "ai" if ai.summary else "rules")
    for field, value in (
        ("industries", ai.industries),
        ("career_interests", ai.career_interests),
        ("preferred_locations", ai.preferred_locations),
        ("remote_preference", ai.remote_preference),
        ("seniority", ai.seniority),
    ):
        mark(field, value, "low", "ai")

    return CvExtraction(
        skills=skills,
        other_skills=other_skills,
        job_titles=job_titles,
        education=education,
        projects=projects,
        years_experience=years,
        years_experience_method=years_method,
        full_name=full_name,
        summary=summary,
        soft_skills=soft_skills,
        experience=experience,
        education_details=education_details,
        certifications=certifications,
        languages=languages,
        industries=ai.industries[:10],
        achievements=achievements,
        career_interests=ai.career_interests[:10],
        preferred_locations=ai.preferred_locations[:10],
        remote_preference=ai.remote_preference,
        seniority=ai.seniority,
        sections_found=rules.sections_found,
        notes=notes,
        field_confidence=confidence,  # type: ignore[arg-type]
        field_sources=sources,  # type: ignore[arg-type]
        analysis_status="ai_completed",
        ai_provider=provider,
    )


def run_ai_extraction(cv_text: str) -> TaskResult[AiCvOutput]:
    return run_task(CV_EXTRACTION, cv_text)
