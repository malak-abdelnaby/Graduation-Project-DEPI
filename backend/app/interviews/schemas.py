"""Request and response shapes for interviews."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

InterviewType = Literal["technical", "behavioral", "hr", "mixed"]
Mode = Literal["text", "voice"]
Difficulty = Literal["easy", "medium", "hard", "adaptive"]
Language = Literal["en", "ar", "ar-EG"]
Seniority = Literal["intern", "junior", "mid", "senior", "lead"]
Status = Literal["draft", "in_progress", "completed", "abandoned"]

ANSWER_MAX_CHARS = 5000


class InterviewCreate(BaseModel):
    job_id: uuid.UUID
    interview_type: InterviewType = "mixed"
    # Either give the number of questions, or a duration and let Intervo size it.
    num_questions: int | None = Field(default=None, ge=3, le=10)
    duration_minutes: int | None = Field(default=None, ge=5, le=90)
    seniority: Seniority | None = None
    use_cv: bool = True
    mode: Mode = "text"
    language: Language | None = None  # default: the user's preferred language
    difficulty: Difficulty = "adaptive"

    def question_count(self) -> int:
        if self.num_questions is not None:
            return self.num_questions
        if self.duration_minutes is not None:
            per_question = 4 if self.mode == "voice" else 3  # minutes, including follow-ups
            return max(3, min(10, round(self.duration_minutes / per_question)))
        return 5


class AnswerCreate(BaseModel):
    question_id: uuid.UUID
    text: str = Field(min_length=1, max_length=ANSWER_MAX_CHARS)
    # "voice": the text came from /transcribe (and may have been corrected by the user).
    input_mode: Mode = "text"

    @field_validator("text")
    @classmethod
    def _not_blank(cls, text: str) -> str:
        if not text.strip():
            raise ValueError("The answer is empty.")
        return text.strip()


class AnswerOut(BaseModel):
    id: uuid.UUID
    text: str
    submitted_at: datetime
    evaluation_status: Literal["pending", "completed", "failed"]
    input_mode: Mode = "text"


class RubricPointOut(BaseModel):
    id: str
    text: str


class QuestionOut(BaseModel):
    id: uuid.UUID
    number: int  # 1-based order in which the question is shown
    kind: Literal["main", "follow_up"]
    parent_id: uuid.UUID | None
    source: Literal["bank", "template", "follow_up", "ai_follow_up"]
    question_type: str
    text: str
    competencies: list[str]
    skills: list[str]
    selection_reason: str
    # What the interviewer says before this question (acknowledgement + transition).
    preface: str | None = None
    # Original English wording when the question was translated.
    text_en: str | None = None
    answer: AnswerOut | None
    # Only revealed once the interview is completed, for learning afterwards.
    reference_answer: str | None = None
    rubric_points: list[RubricPointOut] | None = None


class Progress(BaseModel):
    main_answered: int
    main_total: int
    follow_ups: int


class ConversationTurn(BaseModel):
    role: Literal["interviewer"]
    kind: Literal["intro", "closing"]
    text: str


class InterviewOut(BaseModel):
    id: uuid.UUID
    status: Status
    interview_type: InterviewType
    mode: Mode
    language: Language
    difficulty: Difficulty
    duration_minutes: int | None
    deadline: datetime | None
    num_questions: int
    seniority: Seniority | None
    job_title: str
    job_id: uuid.UUID | None
    used_cv: bool
    bank_version: str | None
    created_at: datetime
    started_at: datetime | None
    ended_at: datetime | None
    progress: Progress
    conversation: list[ConversationTurn]
    ended_reason: str | None
    translation: str | None  # native | catalog | ai | partial (non-English interviews)
    interviewer: str  # "ai" when a local model plans the turns, else "rules"
    current_question: QuestionOut | None
    # Answered questions plus the current one. Upcoming questions stay hidden, as in a
    # real interview. After completion, every question is included.
    questions: list[QuestionOut]


class InterviewSummary(BaseModel):
    id: uuid.UUID
    status: Status
    interview_type: InterviewType
    mode: Mode
    language: Language
    job_title: str
    created_at: datetime
    ended_at: datetime | None
    progress: Progress
