"""MockLLMProvider: deterministic, template-based feedback. No AI model is involved.

docs/decisions/0002-mock-llm-provider-first.md: until a real provider is chosen, this class
plays the "generated feedback" role. It only rephrases the measured results it is given
(which rubric points were covered, whether an example was used, the ML label) into
readable sentences. It never invents facts, scores or probabilities, and it never repeats
or obeys the candidate's text. Every result it produces is labelled "mock" in the API and UI.
"""

from app.llm.schemas import (
    AnswerFeedback,
    AnswerFeedbackInput,
    SessionSummary,
    SessionSummaryInput,
)

BEHAVIOURAL_TYPES = {"behavioral", "situational"}

STAR_TEMPLATE = (
    "Situation: one or two sentences of context (where, when, what was at stake).\n"
    "Task: what you specifically were responsible for.\n"
    'Action: the steps YOU took, using "I", including one decision and why you made it.\n'
    "Result: what happened, ideally with a number (time saved, errors reduced, users helped).\n"
    "Reflection: what you learned or would do differently next time."
)

ML_PHRASES = {
    "correct": "closely matches the reference answer",
    "partial": "covers part of what the reference answer says",
    "incorrect": "differs substantially from the reference answer",
}


def _sentence(text: str) -> str:
    text = text.strip()
    return text[:1].upper() + text[1:] if text else text


class MockLLMProvider:
    name = "mock-v1"
    generative = False  # generic AI tasks use their rule-based fallbacks instead
    model = None

    def complete_json(self, system: str, user: str, schema: type, **_: object) -> dict:
        raise NotImplementedError("The mock provider does not generate free text.")

    def status(self) -> dict:
        return {"provider": "mock", "model": None, "reachable": True}

    def write_answer_feedback(self, data: AnswerFeedbackInput) -> AnswerFeedback:
        covered = [p.text for p in data.rubric if p.covered]
        missing = [p.text for p in data.rubric if not p.covered]
        behavioural = data.question_type in BEHAVIOURAL_TYPES

        if data.rubric:
            parts = [
                f"Your answer touched on {len(covered)} of the {len(data.rubric)} key points "
                "this question looks for (keyword check)."
            ]
        else:
            parts = [
                "Key-point keyword checks only work for English answers, so this feedback "
                "is based on the other measurements."
            ]
        if data.ml is not None:
            source = (
                "The ML estimate"
                if data.ml.method == "ml_prediction"
                else "A simple word-overlap heuristic (no trained model was available)"
            )
            parts.append(
                f"{source} suggests it {ML_PHRASES[data.ml.label]}. "
                "Treat this as a rough guide, not a grade."
            )
        if data.relevance == "low":
            parts.append("Parts of it may not address the question directly.")

        strengths = [f"You covered {p}." for p in covered[:3]]
        if data.has_example:
            strengths.append("You backed your answer with a concrete example.")
        if data.has_numbers and behavioural:
            strengths.append("You quantified something, which makes results believable.")

        improvements = [f"Add {p}." for p in missing[:3]]
        if data.word_count < 40 and not data.is_follow_up:
            improvements.append(
                f"Expand your answer: at {data.word_count} words it leaves out "
                "detail an interviewer would expect."
            )
        if behavioural and not data.has_example:
            improvements.append(
                "Anchor it in one specific situation rather than speaking in general terms."
            )

        if data.reference_answer:
            example, example_source = data.reference_answer, "reference_answer"
        elif behavioural and not data.is_follow_up:
            example, example_source = STAR_TEMPLATE, "structure_template"
        else:
            example, example_source = None, None

        practice = [
            f"Practise explaining {p} out loud in two or three sentences." for p in missing[:2]
        ]
        if not practice:
            practice = [
                "Try answering this question again in under two minutes, keeping every key point."
            ]

        return AnswerFeedback(
            assessment=" ".join(parts),
            strengths=[_sentence(s) for s in strengths][:6],
            improvements=[_sentence(s) for s in improvements][:6],
            example_answer=example,
            example_answer_source=example_source,  # type: ignore[arg-type]
            practice=practice[:4],
            structure_tip=(
                "Use the STAR structure: Situation, Task, Action, Result, then what you learned."
                if behavioural
                else None
            ),
        )

    def write_session_summary(self, data: SessionSummaryInput) -> SessionSummary:
        lines = [
            f"You answered {data.questions_answered} question"
            f"{'s' if data.questions_answered != 1 else ''} in a {data.interview_type} "
            f"interview for {data.job_title}."
        ]
        if data.strongest_competencies:
            lines.append(
                "Your answers covered the most key points in: "
                + ", ".join(data.strongest_competencies)
                + "."
            )
        if data.weakest_competencies:
            lines.append(
                "The most room to improve is in: " + ", ".join(data.weakest_competencies) + "."
            )
        if data.technical_estimates:
            counts = ", ".join(f"{n} {label}" for label, n in data.technical_estimates.items())
            lines.append(f"Technical answers were estimated as: {counts} (rough guide only).")

        priorities = [
            f"Strengthen {c.lower()}: revisit the key points you missed in those questions."
            for c in data.weakest_competencies[:2]
        ]
        priorities += [
            f"Prepare to talk about {s}: the job requires it and it didn't come up in your answers."
            for s in data.required_skills_not_discussed[:2]
        ]
        priorities += [f"Review {p}." for p in data.missed_points[:2]]

        return SessionSummary(
            summary=" ".join(lines),
            learning_priorities=priorities[:6]
            or ["Keep practising: try a longer or harder interview next."],
            next_practice=[
                "Start another interview of the same type and compare the key-point coverage.",
                "Answer one of today's weaker questions again, out loud.",
            ],
        )
