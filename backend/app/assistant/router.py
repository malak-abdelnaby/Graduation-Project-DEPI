"""HTTP endpoints for the career companion: /api/assistant."""

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.assistant import service
from app.assistant.models import AssistantMessage
from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.core.errors import AppError
from app.core.rate_limit import SlidingWindowRateLimiter
from app.db.session import get_db

router = APIRouter(prefix="/api/assistant", tags=["assistant"])
message_limiter = SlidingWindowRateLimiter(max_attempts=60, window_seconds=3600)

LanguageField = Field(default=None, pattern=r"^(en|ar|ar-EG)$")


class MessageOut(BaseModel):
    id: uuid.UUID
    role: str
    content: str
    actions: list[dict[str, Any]]
    provider: str | None
    created_at: datetime


class ConversationSummary(BaseModel):
    id: uuid.UUID
    title: str
    language: str
    updated_at: datetime


class ConversationOut(ConversationSummary):
    messages: list[MessageOut]


class ConversationCreate(BaseModel):
    language: str | None = LanguageField


class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=2000)
    page: str | None = Field(default=None, max_length=100)
    entity_id: uuid.UUID | None = None
    language: str | None = LanguageField

    @field_validator("content")
    @classmethod
    def _strip(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("The message is empty.")
        return value.strip()


class ExchangeOut(BaseModel):
    user_message: MessageOut
    assistant_message: MessageOut


def _msg(m: AssistantMessage) -> MessageOut:
    return MessageOut.model_validate(m, from_attributes=True)


@router.get("/conversations", response_model=list[ConversationSummary])
def list_conversations(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[ConversationSummary]:
    return [
        ConversationSummary.model_validate(c, from_attributes=True)
        for c in service.list_conversations(db, user)
    ]


@router.post("/conversations", response_model=ConversationOut, status_code=status.HTTP_201_CREATED)
def create_conversation(
    body: ConversationCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> ConversationOut:
    from app.careers.service import get_profile_row

    language = body.language or get_profile_row(db, user).preferred_language
    conv = service.create_conversation(db, user, language)
    return ConversationOut(
        id=conv.id,
        title=conv.title,
        language=conv.language,
        updated_at=conv.updated_at,
        messages=[],
    )


@router.get("/conversations/{conversation_id}", response_model=ConversationOut)
def get_conversation(
    conversation_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationOut:
    conv = service._get_conversation(db, user, conversation_id)
    return ConversationOut(
        id=conv.id,
        title=conv.title,
        language=conv.language,
        updated_at=conv.updated_at,
        messages=[_msg(m) for m in conv.messages],
    )


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conversation_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    service.delete_conversation(db, user, conversation_id)


@router.post("/conversations/{conversation_id}/messages", response_model=ExchangeOut)
def send_message(
    conversation_id: uuid.UUID,
    body: MessageCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExchangeOut:
    """Ask the companion. Replies may include suggested actions; the app asks you before acting."""
    if not message_limiter.hit(str(user.id)):
        raise AppError(429, "too_many_messages", "Too many messages. Please wait a little.")
    user_msg, bot_msg = service.send_message(
        db, user, conversation_id, body.content, body.page, body.entity_id, body.language
    )
    return ExchangeOut(user_message=_msg(user_msg), assistant_message=_msg(bot_msg))
