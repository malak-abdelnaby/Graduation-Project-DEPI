"""Prompt builders for the original feedback tasks (answer feedback, session summary).

Measured results are passed as trusted JSON produced by Intervo; the candidate's own text
is fenced as untrusted data (app/llm/safety.py).
"""

import json

from app.llm.languages import get_language
from app.llm.safety import UNTRUSTED_PREAMBLE, fence
from app.llm.schemas import AnswerFeedbackInput, SessionSummaryInput


def answer_feedback_messages(data: AnswerFeedbackInput) -> tuple[str, str]:
    language = get_language(data.language)
    system = (
        "You are an experienced, kind interview coach. You explain measured results to a "
        "candidate and suggest concrete improvements. You never give scores, numbers, "
        "grades or probabilities: those are measured elsewhere.\n"
        f"{language.instruction}\n"
        "If example_answer_source is 'reference_answer', set example_answer to an improved "
        "version of the candidate's answer that keeps their true facts and adds what is "
        "missing; otherwise use 'structure_template' for behavioural questions or null.\n"
        f"{UNTRUSTED_PREAMBLE}"
    )
    measured = data.model_dump(exclude={"answer_text", "reference_answer", "language"})
    user = (
        "Measured results (trusted, from Intervo):\n"
        f"{json.dumps(measured, ensure_ascii=False)}\n\n"
        f"Reference answer (trusted):\n{data.reference_answer or 'none'}\n\n"
        f"Candidate answer:\n{fence('answer', data.answer_text, 6000)}"
    )
    return system, user


def session_summary_messages(data: SessionSummaryInput) -> tuple[str, str]:
    language = get_language(data.language)
    system = (
        "You are an interview coach writing a short end-of-interview summary for a "
        "candidate: what went well, what to work on, and what to practise next. Base every "
        "sentence on the trusted results given. No scores or numbers you were not given.\n"
        f"{language.instruction}\n{UNTRUSTED_PREAMBLE}"
    )
    user = "Results (trusted, from Intervo):\n" + json.dumps(
        data.model_dump(exclude={"language"}), ensure_ascii=False
    )
    return system, user
