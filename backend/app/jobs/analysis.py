"""Understand a job description with transparent rules.

Steps:
1. Split the text into sections using common headings ("Requirements", "Nice to have"...).
2. Find skills line by line with the skills matcher (app/nlp/skills.py).
3. Decide how important each skill is from the section it's in, or from cue words on
   the same line ("required", "a plus"...).
4. Detect seniority and minimum years, map wording to competencies, and pick the closest
   predefined role.

Every decision is a readable rule, which makes the result explainable, but it can be wrong
for unusual wording. The UI shows the result for the candidate to check.
"""

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

from app.jobs.schemas import JobAnalysis, Seniority
from app.nlp.skills import get_catalog
from app.nlp.text import clean_snippet, dedupe, normalize_text, split_sections, strip_bullet
from app.questions.competencies import COMPETENCY_CUES

ANALYSIS_VERSION = "job-rules-1"
ROLES_FILE = Path(__file__).parent / "data" / "roles.yaml"

JOB_HEADINGS = {
    "required": [
        "requirements",
        "qualifications",
        "what you'll need",
        "what you will need",
        "what we're looking for",
        "what we are looking for",
        "must have",
        "must haves",
        "you have",
        "about you",
        "minimum qualifications",
        "basic qualifications",
        "required qualifications",
        "required skills",
        "skills and experience",
        "who you are",
        "your profile",
        "experience",
        "skills",
        "technical skills",
    ],
    "preferred": [
        "nice to have",
        "nice to haves",
        "preferred",
        "preferred qualifications",
        "bonus",
        "bonus points",
        "pluses",
        "desirable",
        "it would be great if",
        "extra credit",
    ],
    "responsibilities": [
        "responsibilities",
        "key responsibilities",
        "what you'll do",
        "what you will do",
        "the role",
        "your role",
        "duties",
        "day to day",
        "in this role",
        "your impact",
        "what you'll be doing",
        "role description",
    ],
}

_PREFERRED_CUE = re.compile(
    r"\b(nice to have|preferred|a plus|is a plus|bonus|desirable|ideally|advantage)\b", re.I
)
_REQUIRED_CUE = re.compile(
    r"\b(required|must|essential|proficien\w*|strong|solid|expert\w*|experience (?:with|in))\b",
    re.I,
)
_SENIORITY_WORDS: list[tuple[Seniority, re.Pattern[str]]] = [
    ("intern", re.compile(r"\b(intern|internship)\b", re.I)),
    ("lead", re.compile(r"\b(lead|principal|staff|head of)\b", re.I)),
    ("senior", re.compile(r"\b(senior|sr\.?)\b", re.I)),
    ("junior", re.compile(r"\b(junior|jr\.?|entry[- ]level|graduate)\b", re.I)),
    ("mid", re.compile(r"\b(mid[- ]level|intermediate)\b", re.I)),
]
_MIN_YEARS = re.compile(r"(\d{1,2})\s*\+?\s*(?:-|–|to)?\s*(?:\d{1,2})?\s*\+?\s*years?", re.I)


@dataclass(frozen=True)
class Role:
    key: str
    title: str
    summary: str
    required_skills: list[str]
    preferred_skills: list[str]
    competencies: list[str]
    responsibilities: list[str]


@lru_cache
def get_roles() -> dict[str, Role]:
    raw = yaml.safe_load(ROLES_FILE.read_text(encoding="utf-8"))
    return {item["key"]: Role(**item) for item in raw}


def _years_to_seniority(years: int) -> Seniority:
    if years < 2:
        return "junior"
    if years < 5:
        return "mid"
    if years < 8:
        return "senior"
    return "lead"


def _detect_seniority(title: str, text: str) -> tuple[Seniority | None, str | None, int | None]:
    min_years = None
    for line in text.split("\n"):
        if "experience" in line.lower():
            match = _MIN_YEARS.search(line)
            if match and int(match.group(1)) <= 30:
                min_years = int(match.group(1))
                break
    for source, label in ((title, "job title"), (text[:400], "description")):
        for level, pattern in _SENIORITY_WORDS:
            if label == "description" and level == "lead":
                continue  # in body text "lead" is usually a verb ("you will lead projects")
            match = pattern.search(source)
            if match:
                return level, f'The {label} says "{match.group(0)}".', min_years
    if min_years is not None:
        return (
            _years_to_seniority(min_years),
            f"Asks for {min_years}+ years of experience.",
            min_years,
        )
    return None, None, None


def _closest_role(skills: list[str], title: str) -> tuple[str | None, str | None]:
    best_key, best_score, best_shared = None, 0.0, 0
    for role in get_roles().values():
        role_skills = set(role.required_skills + role.preferred_skills)
        if not role_skills:
            continue
        shared = len(role_skills & set(skills))
        # Overlap relative to the role's size, plus a small bonus for a matching title word.
        score = shared / len(role_skills)
        title_words = {w for w in re.findall(r"[a-z]+", role.title.lower()) if len(w) > 3}
        if title_words & set(re.findall(r"[a-z]+", title.lower())):
            score += 0.15
        if score > best_score:
            best_key, best_score, best_shared = role.key, score, shared
    if best_key is None or best_score < 0.2:
        return (
            "general",
            "Few skills matched a specific predefined role, so general questions are used.",
        )
    role = get_roles()[best_key]
    return best_key, f"{best_shared} skills in common with the predefined role '{role.title}'."


def analyse_description(title: str, description: str) -> JobAnalysis:
    text = normalize_text(description)
    sections = split_sections(text, JOB_HEADINGS)
    catalog = get_catalog()
    importance: dict[str, str] = {}
    rank = {"required": 3, "preferred": 2, "mentioned": 1}

    for section, lines in sections.items():
        for line in lines:
            skills = catalog.find(line)
            if not skills:
                continue
            if section == "preferred" or _PREFERRED_CUE.search(line):
                level = "preferred"
            elif section == "required" or _REQUIRED_CUE.search(line):
                level = "required"
            else:
                level = "mentioned"
            for skill in skills:
                if rank[level] > rank.get(importance.get(skill, ""), 0):
                    importance[skill] = level

    ordered = list(importance)
    notes: list[str] = []
    if not any(name in sections for name in JOB_HEADINGS):
        notes.append(
            "No standard section headings found (like 'Requirements' or 'Nice to "
            "have'), so skill importance comes from wording only."
        )
    if not ordered:
        notes.append("No skills from our list were recognised in this description.")

    responsibilities = [
        clean_snippet(strip_bullet(line), 160) for line in sections.get("responsibilities", [])
    ]
    seniority, evidence, min_years = _detect_seniority(title, text)
    lowered = text.lower()
    competencies = ["technical_knowledge"] if ordered else []
    # Cues match at the start of a word: "present" matches "presentation", not "represent".
    competencies += [
        key
        for key, cues in COMPETENCY_CUES.items()
        if any(re.search(rf"(?<![a-z0-9]){re.escape(cue)}", lowered) for cue in cues)
    ]
    role_key, role_reason = _closest_role(ordered, title)

    return JobAnalysis(
        required_skills=[s for s in ordered if importance[s] == "required"],
        preferred_skills=[s for s in ordered if importance[s] == "preferred"],
        mentioned_skills=[s for s in ordered if importance[s] == "mentioned"],
        responsibilities=dedupe([r for r in responsibilities if len(r) > 10], limit=12),
        seniority=seniority,
        seniority_evidence=evidence,
        min_years=min_years,
        competencies=competencies,
        closest_role_key=role_key,
        closest_role_reason=role_reason,
        notes=notes,
    )


def analyse_role(role_key: str) -> JobAnalysis:
    role = get_roles()[role_key]
    return JobAnalysis(
        required_skills=role.required_skills,
        preferred_skills=role.preferred_skills,
        responsibilities=role.responsibilities,
        competencies=role.competencies,
        closest_role_key=role.key,
        closest_role_reason="You chose this predefined role.",
    )
