from typing import List, Literal

from pydantic import BaseModel as _BaseModel, ConfigDict, Field


class BaseModel(_BaseModel):
    # spaces around what someone typed are dropped before lengths are checked, so a blank box is refused
    model_config = ConfigDict(str_strip_whitespace=True)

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


# ── Admin ─────────────────────────────────────────────────────────────────────

class LinkIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=300)
    cat: str = Field(min_length=1, max_length=40)
    url: str = Field(min_length=1, max_length=500)  # an address starting with # opens a form inside RebootDesk
    active: bool = True


class AnnouncementIn(BaseModel):
    title: str = Field(min_length=1, max_length=150)
    message: str = Field(min_length=1, max_length=2000)
    active: bool = True
    important: bool = False  # important ones stay in the moving bar on the team page


class KnowledgeIn(BaseModel):
    """One thing Ezra knows."""
    question: str = Field(min_length=3, max_length=500)
    answer: str = Field(min_length=1, max_length=3000)
    source: str = Field(default="Admin", max_length=60)
    section: str = Field(default="", max_length=100)


class AnswerIn(BaseModel):
    answer: str = Field(min_length=1, max_length=3000)
    answered_by: str = Field(min_length=2, max_length=80)
    teach: bool = True  # also add the answer to what Ezra knows
