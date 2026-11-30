"""The fixed list of competencies Intervo can assess.

Questions in the bank are tagged with these keys, job descriptions are mapped onto them,
and (from Phase 5) reports summarise results per competency.
"""

COMPETENCIES: dict[str, str] = {
    "technical_knowledge": "Technical knowledge",
    "problem_solving": "Problem solving",
    "system_design": "System & solution design",
    "communication": "Communication",
    "teamwork": "Teamwork & collaboration",
    "leadership": "Leadership & mentoring",
    "ownership": "Ownership & initiative",
    "adaptability": "Adaptability & learning",
    "stakeholder_management": "Stakeholder management",
    "product_thinking": "Product & user thinking",
}

# Words in a job description that suggest a competency is assessed.
# Matched case-insensitively at the start of a word, so "collaborat" covers
# collaborate/collaboration.
COMPETENCY_CUES: dict[str, list[str]] = {
    "problem_solving": [
        "problem solving",
        "problem-solving",
        "analytical",
        "troubleshoot",
        "debug",
        "root cause",
        "solve complex",
    ],
    "system_design": [
        "architecture",
        "system design",
        "scalable",
        "distributed system",
        "design and build",
        "technical design",
    ],
    "communication": [
        "communicat",
        "present",
        "written and verbal",
        "articulate",
        "explain complex",
        "storytelling",
    ],
    "teamwork": ["collaborat", "cross-functional", "team player", "work closely", "partner with"],
    "leadership": [
        "mentor",
        "coach",
        "lead a team",
        "leading a team",
        "people management",
        # Not plain "leadership": "dashboards for leadership" means executives, not a skill.
        "leadership skills",
        "leadership experience",
        "demonstrated leadership",
        "technical leadership",
    ],
    "ownership": [
        "ownership",
        "take ownership",
        "self-starter",
        "initiative",
        "autonomous",
        "accountab",
        "end-to-end",
        "end to end",
    ],
    "adaptability": [
        "fast-paced",
        "fast paced",
        "ambiguity",
        "adapt",
        "changing priorities",
        "eager to learn",
        "learn quickly",
        "growth mindset",
    ],
    "stakeholder_management": [
        "stakeholder",
        "client-facing",
        "customer-facing",
        "business partners",
        "executives",
        "manage expectations",
    ],
    "product_thinking": [
        "product sense",
        "user needs",
        "customer needs",
        "roadmap",
        "prioriti",
        "user experience",
        "product strategy",
        "business impact",
    ],
}
