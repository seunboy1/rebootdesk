from typing import List, Literal

from pydantic import BaseModel, Field

DESKS = (
    "Central Information Desk", "Lost and Found", "Lagos Region", "South West Region", "South South Region",
    "Northern Region", "Europe Region", "United States and Canada Region", "Australia Region", "Online Information Desk",
)
FOLLOW_UPS = ("I will message them on WhatsApp", "They will come back to the desk", "No follow-up needed")


class LoginRequest(BaseModel):
    passcode: str = Field(min_length=1, max_length=200)


class QuestionIn(BaseModel):
    """A question a team member could not answer at the desk."""
    question: str = Field(min_length=3, max_length=1000)
    logged_by: str = Field(min_length=2, max_length=80)
    desk: Literal[DESKS]
    follow_up: Literal[FOLLOW_UPS]
    attendee_contact: str = Field(default="", max_length=200)


class ChatTurn(BaseModel):
    me: bool  # True for the team member's message, False for Ezra's
    text: str = Field(max_length=2000)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    history: List[ChatTurn] = Field(default=[], max_length=8)
