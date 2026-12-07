"""Schemas the LLM output has to match. Pydantic does the validation."""
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class TicketAnalysis(BaseModel):
    category: Literal["billing", "technical", "account", "delivery", "other"]
    urgency: Literal["low", "medium", "high"]
    sentiment: Literal["positive", "neutral", "negative"]
    summary: str = Field(description="One sentence, at most 25 words")
    order_id: str | None = Field(default=None, description="Order number if mentioned, else null")

    @field_validator("summary")
    @classmethod
    def summary_is_short(cls, value):
        if len(value.split()) > 25:
            raise ValueError("summary must be 25 words or fewer")
        return value


class ActionItem(BaseModel):
    owner: str
    task: str
    due: str | None = Field(default=None, description="Due date as written in the notes, else null")


class MeetingNotes(BaseModel):
    title: str
    decisions: list[str]
    action_items: list[ActionItem] = Field(min_length=1)
