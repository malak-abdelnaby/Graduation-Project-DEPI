"""Small, dependency-free text helpers shared by CV parsing and job analysis.

These are *deterministic*: the same input always gives the same output, and every rule is
readable in this file, so students can see exactly why a section or line was detected.
"""

import re
import unicodedata

# Characters people use for bullet points in CVs and job ads.
BULLET_PATTERN = re.compile(r"^\s*(?:[-*•·▪◦‣–—>]|\d{1,2}[.)])\s+")
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def normalize_text(text: str) -> str:
    """Unify Unicode forms, drop control characters, and tidy whitespace per line."""
    text = unicodedata.normalize("NFKC", text)
    text = _CONTROL_CHARS.sub(" ", text).replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t ]+", " ", line).strip() for line in text.split("\n")]
    # Collapse runs of blank lines to a single blank line.
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def clean_snippet(text: str, max_length: int = 120) -> str:
    """Make a short, single-line, safe-to-display snippet (used for titles, projects...)."""
    snippet = BULLET_PATTERN.sub("", normalize_text(text)).replace("\n", " ").strip(" :;,.|")
    if len(snippet) > max_length:
        snippet = snippet[: max_length - 1].rstrip() + "…"
    return snippet


def is_bullet(line: str) -> bool:
    return bool(BULLET_PATTERN.match(line))


def strip_bullet(line: str) -> str:
    return BULLET_PATTERN.sub("", line).strip()


def heading_key(line: str) -> str:
    """Lower-case a line and remove punctuation, for comparing with known headings."""
    # Arabic letters are kept so Arabic CV headings ("الخبرات", "التعليم") are recognised.
    return re.sub(r"[^a-z&' ء-ي]+", " ", line.lower()).strip()


def split_sections(text: str, headings: dict[str, list[str]]) -> dict[str, list[str]]:
    """Split text into named sections, based on lines that look like headings.

    `headings` maps a section name to the heading texts that start it, e.g.
    {"education": ["education", "academic background"]}. A line counts as a heading if,
    after removing punctuation, it equals one of those texts (so "EDUCATION:" matches)
    and is short. Lines before the first recognised heading go to "_preamble".
    """
    lookup = {variant: name for name, variants in headings.items() for variant in variants}
    sections: dict[str, list[str]] = {"_preamble": []}
    current = "_preamble"
    for line in text.split("\n"):
        key = re.sub(r"\s+", " ", heading_key(line))
        if 0 < len(line) <= 60 and key in lookup:
            current = lookup[key]
            sections.setdefault(current, [])
            continue
        if line.strip():
            sections.setdefault(current, []).append(line.strip())
    return sections


def dedupe(items: list[str], limit: int) -> list[str]:
    """Remove case-insensitive duplicates while keeping order, and cap the list length."""
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        key = item.lower()
        if item and key not in seen:
            seen.add(key)
            result.append(item)
        if len(result) >= limit:
            break
    return result
