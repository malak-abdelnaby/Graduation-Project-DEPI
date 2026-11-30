"""Explainable hybrid ranking of job listings for one candidate (ADR-0013).

score = Σ weight × component, each component in [0, 1]:

    skills       0.30  share of the posting's required (×2) and preferred skills you have
    title        0.18  how close the title is to your target roles / past titles
    semantic     0.17  meaning similarity of your profile and the posting (multilingual)
    seniority    0.10  level in the title/posting vs your level
    location     0.10  remote/location preference fit
    experience   0.05  years asked for vs your years
    interview    0.05  matched skills you have already demonstrated in interviews
    recency      0.05  how recently it was posted

Unknown information gives a neutral value instead of a penalty. The final percentage is
rounded to 5 points to avoid false precision; the component breakdown, matching/missing
skills and concerns are returned so every score can be explained.
"""

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import numpy as np

from app.recommendations.aggregator import normalise_title

WEIGHTS: dict[str, float] = {
    "skills": 0.30,
    "title": 0.18,
    "semantic": 0.17,
    "seniority": 0.10,
    "location": 0.10,
    "experience": 0.05,
    "interview": 0.05,
    "recency": 0.05,
}
LEVELS = {"intern": 0, "junior": 1, "mid": 2, "senior": 3, "lead": 4}
_TITLE_LEVEL = [  # most senior first: "Senior Staff Engineer" is staff level
    (re.compile(r"\b(lead|principal|staff|head of|director|manager of)\b", re.I), 4),
    (re.compile(r"\b(senior|sr\.?)\b", re.I), 3),
    (re.compile(r"\b(junior|jr\.?|graduate|entry[- ]level)\b", re.I), 1),
    (re.compile(r"\b(intern|internship|trainee)\b", re.I), 0),
]


@dataclass
class CandidateProfile:
    skills: set[str]
    titles: list[str]  # target roles first, then past titles
    level: int | None
    years: float | None
    locations: list[str]
    remote_preference: str | None
    demonstrated_skills: set[str] = field(default_factory=set)
    embedding: np.ndarray | None = None


@dataclass
class ListingView:
    title: str
    location: str
    remote_type: str
    seniority: str | None
    required: list[str]
    preferred: list[str]
    mentioned: list[str]
    min_years: int | None
    posted_at: datetime | None
    embedding: np.ndarray | None


@dataclass
class Match:
    score: int
    band: str
    relevant: bool  # at least one real signal (title, skill or meaning), not only neutral values
    components: dict[str, float]
    matching_skills: list[str]
    missing_skills: list[str]
    concerns: list[str]
    cv_suggestions: list[dict[str, Any]]
    interview_prep: list[dict[str, Any]]

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


def listing_level(view: ListingView) -> int | None:
    for pattern, level in _TITLE_LEVEL:
        if pattern.search(view.title):
            return level
    if view.seniority:
        text = view.seniority.lower()
        for name, level in LEVELS.items():
            if name in text:
                return level
        if "entry" in text:
            return 1
    return None


# Generic job nouns say little about the kind of role ("iOS Engineer" vs "Backend Engineer").
_GENERIC = {
    "engineer",
    "developer",
    "programmer",
    "specialist",
    "consultant",
    "officer",
    "associate",
    "staff",
    "member",
    "team",
    "remote",
    "fully",
    "and",
    "of",
    "the",
}


def _jaccard(a: str, b: str) -> float:
    wa, wb = set(a.split()), set(b.split())
    ca, cb = wa - _GENERIC, wb - _GENERIC
    if ca and cb:  # compare the distinctive words when both titles have some
        wa, wb = ca, cb
    return len(wa & wb) / len(wa | wb) if wa and wb else 0.0


def title_score(candidate_titles: list[str], listing_title: str) -> float:
    target = normalise_title(listing_title)
    best = 0.0
    for i, title in enumerate(candidate_titles[:6]):
        weight = 1.0 if i == 0 else 0.85  # the first title is the target role
        norm = normalise_title(title)
        sim = _jaccard(norm, target)
        # One title contained in the other as a whole phrase ("backend engineer" in "backend
        # engineer platform"). Generic-only titles don't count: "Junior Developer" normalises
        # to "developer", which must not match "Developer Relations".
        distinctive = set(norm.split()) - _GENERIC and set(target.split()) - _GENERIC
        if distinctive and (f" {norm} " in f" {target} " or f" {target} " in f" {norm} "):
            sim = max(sim, 0.9)
        best = max(best, sim * weight)
    return round(best, 3)


def skills_score(have: set[str], view: ListingView) -> tuple[float, list[str], list[str]]:
    wanted = view.required + [s for s in view.preferred if s not in view.required]
    if not have:  # no skills on the profile yet: neutral, but list what the job asks for
        return 0.5, [], wanted[:10]
    if not wanted:
        mentioned = list(view.mentioned)
        matched = [s for s in mentioned if s in have]
        if not mentioned:
            return 0.3, [], []  # the posting lists no recognisable skills
        return min(1.0, 0.3 + 0.7 * len(matched) / len(mentioned)), matched, []
    weight = {s: 2.0 for s in view.required} | {
        s: 1.0 for s in view.preferred if s not in view.required
    }
    total = sum(weight.values())
    got = sum(w for s, w in weight.items() if s in have)
    matched = [s for s in wanted if s in have] + [
        s for s in view.mentioned if s in have and s not in wanted
    ]
    missing = [s for s in view.required if s not in have] + [
        s for s in view.preferred if s not in have and s not in view.required
    ]
    return round(got / total, 3), matched, missing


def semantic_score(a: np.ndarray | None, b: np.ndarray | None) -> float | None:
    if a is None or b is None:
        return None
    cosine = float(np.dot(a, b))
    return round(min(1.0, max(0.0, (cosine - 0.15) / 0.55)), 3)  # map ~[0.15, 0.70] → [0, 1]


def location_score(c: CandidateProfile, view: ListingView) -> tuple[float, str | None]:
    loc = view.location.lower()
    in_preferred = any(p.lower() in loc for p in c.locations if len(p) >= 2)
    pref = c.remote_preference
    if view.remote_type == "remote":
        if pref in ("remote", "flexible", None):
            return (1.0 if pref == "remote" else 0.85), None
        if pref == "hybrid":
            return 0.7, None
        return (0.6 if in_preferred else 0.4), "remote_not_preferred"
    if in_preferred:
        return 1.0, None
    if pref == "remote" and view.remote_type in ("onsite", "hybrid"):
        return 0.15, "not_remote"
    if not c.locations:
        return 0.5, None
    if view.location:
        return 0.25, "location_mismatch"
    return 0.5, None


def score_listing(c: CandidateProfile, view: ListingView, now: datetime | None = None) -> Match:
    now = now or datetime.now(UTC)
    concerns: list[str] = []
    skills, matched, missing = skills_score(c.skills, view)
    title = title_score(c.titles, view.title) if c.titles else 0.5
    semantic_real = semantic_score(c.embedding, view.embedding)
    semantic = 0.5 if semantic_real is None else semantic_real

    level = listing_level(view)
    if level is None or c.level is None:
        seniority = 0.6
    else:
        gap = abs(level - c.level)
        seniority = {0: 1.0, 1: 0.6}.get(gap, 0.1)
        if level - c.level >= 2:
            concerns.append("seniority_above")
        elif c.level - level >= 2:
            concerns.append("seniority_below")

    if view.min_years is None or c.years is None:
        experience = 0.7
    elif c.years >= view.min_years:
        experience = 1.0
    elif c.years >= view.min_years - 1:
        experience = 0.6
    else:
        experience = 0.2
        concerns.append("experience_gap")

    location, location_concern = location_score(c, view)
    if location_concern:
        concerns.append(location_concern)

    if matched and c.demonstrated_skills:
        interview = len([s for s in matched if s in c.demonstrated_skills]) / len(matched)
    else:
        interview = 0.5

    if view.posted_at is None:
        recency = 0.5
    else:
        age = (now - view.posted_at).days
        recency = 1.0 if age <= 7 else 0.75 if age <= 21 else 0.5 if age <= 45 else 0.2
        if age > 60:
            concerns.append("old_posting")

    if view.required and len([s for s in view.required if s in c.skills]) < max(
        1, len(view.required) // 3
    ):
        concerns.append("few_required_skills")

    components = {
        "skills": skills,
        "title": title,
        "semantic": semantic,
        "seniority": seniority,
        "location": location,
        "experience": experience,
        "interview": round(interview, 3),
        "recency": recency,
    }
    raw = sum(WEIGHTS[k] * v for k, v in components.items())
    # Role gate: skills alone can't make a strong match for a different kind of job
    # ("Developer Relations" for a backend engineer). Applied only when we know the target.
    role_fit = max(title, semantic_real or 0.0)
    if c.titles and role_fit < 0.25:
        raw *= 0.75
        concerns.append("role_mismatch")
    score = int(round(raw * 100 / 5) * 5)
    band = "strong" if score >= 75 else "good" if score >= 60 else "fair" if score >= 45 else "low"

    cv_suggestions = [
        {"code": "evidence_for_skill", "skill": s}
        for s in matched[:2]
        if s not in c.demonstrated_skills
    ]
    cv_suggestions += [{"code": "add_if_true", "skill": s} for s in missing[:2]]
    interview_prep = [{"code": "practise_skill", "skill": s} for s in missing[:2]]
    interview_prep.append({"code": "practise_role", "title": view.title[:120]})
    relevant = (
        title >= 0.3 or bool(matched) or (semantic_real is not None and semantic_real >= 0.45)
    )
    return Match(
        score=max(0, min(100, score)),
        band=band,
        relevant=relevant,
        components=components,
        matching_skills=matched[:12],
        missing_skills=missing[:10],
        concerns=concerns,
        cv_suggestions=cv_suggestions[:4],
        interview_prep=interview_prep[:3],
    )
