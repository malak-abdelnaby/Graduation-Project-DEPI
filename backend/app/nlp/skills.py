"""Find known skills in free text with spaCy's PhraseMatcher.

How it works:
1. `skills.yaml` lists canonical skills and their alternative spellings.
2. Every spelling is turned into a token pattern with spaCy's tokenizer.
3. The PhraseMatcher scans a text's tokens for those patterns, which is much faster than
   running one regular expression per skill, and handles "React.js" vs "react" consistently.

We use `spacy.blank("en")`: just the English tokenizer, no statistical model. Matching a
fixed list doesn't need one, and it keeps the Docker image smaller and builds offline-friendly.

Limitations (shown to users as "please review"): only skills in the list are found,
context is ignored ("no Java experience" still matches Java), and very short exact-case
names such as "R" or "C" can occasionally produce false matches.
"""

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import spacy
import yaml
from spacy.matcher import PhraseMatcher
from spacy.tokens import Doc

SKILLS_FILE = Path(__file__).parent / "data" / "skills.yaml"

CATEGORIES = {
    "language": "Programming & CS fundamentals",
    "frontend": "Frontend",
    "backend": "Backend & APIs",
    "database": "Databases",
    "cloud_devops": "Cloud & DevOps",
    "testing": "Testing & quality",
    "security": "Security",
    "data": "Data analysis & engineering",
    "ml_ai": "Machine learning & AI",
    "mobile": "Mobile",
    "tools": "Tools",
    "methodology": "Ways of working",
    "product_design": "Product & design",
}


@dataclass(frozen=True)
class Skill:
    name: str
    category: str
    aliases: tuple[str, ...] = ()
    exact: tuple[str, ...] = ()


@dataclass
class SkillCatalog:
    skills: dict[str, Skill]
    nlp: spacy.language.Language
    lower_matcher: PhraseMatcher
    exact_matcher: PhraseMatcher
    by_lower_name: dict[str, str] = field(default_factory=dict)

    def find(self, text: str) -> list[str]:
        """Return canonical skill names found in `text`, in order of first appearance."""
        doc: Doc = self.nlp.make_doc(text)
        matches = self.lower_matcher(doc) + self.exact_matcher(doc)
        found: list[tuple[int, str]] = []
        for match_id, start, end in matches:
            name = self.nlp.vocab.strings[match_id]
            span = doc[start:end]
            if len(span.text) == 1 and not _stands_alone(doc, start, end):
                continue  # e.g. the "R" in "R&D" or the "C" in "C++" is not that language
            found.append((span.start_char, name))
        seen: set[str] = set()
        ordered: list[str] = []
        for _, name in sorted(found):
            if name not in seen:
                seen.add(name)
                ordered.append(name)
        return ordered

    def canonical(self, name: str) -> str | None:
        """Map any spelling (case-insensitive) to the canonical name, if it's known."""
        return self.by_lower_name.get(name.strip().lower())

    def category(self, name: str) -> str | None:
        skill = self.skills.get(name)
        return skill.category if skill else None


def _stands_alone(doc: Doc, start: int, end: int) -> bool:
    """True if a one-letter match is a separate word, like "R" in "Python, R and SQL".

    It must be separated from its neighbours by spaces or simple list punctuation.
    "C++", "C#", "R&D" and "C." all fail this test.
    """
    separators = {",", ";", ":", "(", ")", "/"}
    before_ok = start == 0 or bool(doc[start - 1].whitespace_) or doc[start - 1].text in separators
    after_ok = end == len(doc) or bool(doc[end - 1].whitespace_) or doc[end].text in separators
    return before_ok and after_ok


def load_skill_list(path: Path = SKILLS_FILE) -> list[Skill]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return [
        Skill(
            name=item["name"],
            category=item["category"],
            aliases=tuple(item.get("aliases", [])),
            exact=tuple(item.get("exact", [])),
        )
        for item in raw
    ]


@lru_cache
def get_catalog() -> SkillCatalog:
    """Build the matcher once per process; building it takes a moment, matching is fast."""
    skills = load_skill_list()
    nlp = spacy.blank("en")
    lower = PhraseMatcher(nlp.vocab, attr="LOWER")
    exact = PhraseMatcher(nlp.vocab, attr="ORTH")
    by_lower: dict[str, str] = {}
    for skill in skills:
        insensitive = [a for a in (skill.name, *skill.aliases) if a not in skill.exact]
        lower.add(skill.name, [nlp.make_doc(a) for a in insensitive])
        if skill.exact:
            exact.add(skill.name, [nlp.make_doc(a) for a in skill.exact])
        for spelling in (skill.name, *skill.aliases, *skill.exact):
            by_lower.setdefault(spelling.lower(), skill.name)
    return SkillCatalog(
        skills={s.name: s for s in skills},
        nlp=nlp,
        lower_matcher=lower,
        exact_matcher=exact,
        by_lower_name=by_lower,
    )
