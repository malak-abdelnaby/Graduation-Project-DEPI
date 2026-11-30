"""Import every model so `Base.metadata` knows all tables (used by Alembic)."""

from app.assistant.models import AssistantConversation, AssistantMessage
from app.auth.models import AuthSession, User
from app.cv.models import CvDocument
from app.db.base import Base
from app.evaluation.models import Evaluation, SessionReport
from app.interviews.models import Answer, InterviewSession, SessionQuestion
from app.jobs.models import JobTarget
from app.profiles.models import CandidateProfile
from app.recommendations.models import JobApplication, JobFetchLog, JobListing
from app.roadmaps.models import CareerRoadmap, RoadmapMilestone

__all__ = [
    "Answer",
    "AssistantConversation",
    "AssistantMessage",
    "CareerRoadmap",
    "JobApplication",
    "JobFetchLog",
    "JobListing",
    "RoadmapMilestone",
    "AuthSession",
    "Base",
    "CandidateProfile",
    "CvDocument",
    "Evaluation",
    "InterviewSession",
    "JobTarget",
    "SessionQuestion",
    "SessionReport",
    "User",
]
