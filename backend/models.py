from typing import Annotated, List, Literal, Optional

import re

from pydantic import BaseModel as _BaseModel, ConfigDict, Field, model_validator


class BaseModel(_BaseModel):
    # spaces around what someone typed are dropped before lengths are checked, so a blank box is refused
    model_config = ConfigDict(str_strip_whitespace=True)

DESKS = (
    "Central Information Desk", "Lost and Found", "Lagos Region", "South West Region", "South South Region",
    "Northern Region", "Europe Region", "United States and Canada Region", "Australia Region", "Online Information Desk",
)
# The online desk always contacts the attendee with the answer. FOLLOW_UPS is still accepted from phones on the old form.
CONTACT_TAKEN = "Contact details taken"
FOLLOW_UPS = (CONTACT_TAKEN, "Attendee on standby or will return")
SESSIONS = ("Thursday Evening", "Friday Morning", "Friday Evening", "Saturday Morning", "Saturday Vigil", "Sunday Service")
# A picture arrives as text, already shrunk by the phone. 700,000 characters is about half a megabyte.
Photo = Annotated[str, Field(max_length=700_000, pattern=r"^data:image/(jpeg|png|webp);base64,[A-Za-z0-9+/=]+$")]


class LoginRequest(BaseModel):
    passcode: str = Field(min_length=1, max_length=200)


class QuestionIn(BaseModel):
    """A question a team member could not answer at the desk."""
    question: str = Field(min_length=3, max_length=1000)
    logged_by: str = Field(min_length=2, max_length=80)
    desk: Literal[DESKS]
    attendee_name: str = Field(min_length=2, max_length=80)
    follow_up: Literal[FOLLOW_UPS] = CONTACT_TAKEN
    contact_type: Literal["phone", "email", ""] = ""
    attendee_contact: str = Field(default="", max_length=120)

    @model_validator(mode="after")
    def contact_is_given(self):
        self.follow_up = CONTACT_TAKEN
        if self.contact_type == "email":
            if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}", self.attendee_contact):
                raise ValueError("Enter the attendee's full email address.")
        elif self.contact_type == "phone":
            if len(re.sub(r"\D", "", self.attendee_contact)) < 7 or not re.fullmatch(r"[\d\s()+\-]+", self.attendee_contact):
                raise ValueError("Enter the attendee's phone number.")
        else:
            raise ValueError("Choose phone number or email, and enter it.")
        return self


class ChatTurn(BaseModel):
    me: bool  # True for the team member's message, False for Ezra's
    text: str = Field(max_length=2000)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    history: List[ChatTurn] = Field(default=[], max_length=8)


# ── Lost and Found ───────────────────────────────────────────────────────────

class LostItemIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=600)
    session: Literal[SESSIONS]
    received_by: str = Field(min_length=2, max_length=80)
    photo: Optional[Photo] = None


class PhotoIn(BaseModel):
    photo: Photo


class CollectIn(BaseModel):
    """Who took a found item away, and how they showed it was theirs."""
    collected_by: str = Field(min_length=2, max_length=80)
    collector_phone: str = Field(default="", max_length=40)
    proof: str = Field(min_length=2, max_length=300)
    released_by: str = Field(min_length=2, max_length=80)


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


class GivingIn(BaseModel):
    """A bank account attendees can give to, shown on the Giving tab."""
    bank: str = Field(min_length=1, max_length=80)
    account_name: str = Field(min_length=1, max_length=150)
    account_number: str = Field(min_length=1, max_length=40)
    note: str = Field(default="", max_length=300)
    active: bool = True


class KnowledgeIn(BaseModel):
    """One thing Ezra knows."""
    question: str = Field(min_length=3, max_length=500)
    answer: str = Field(min_length=1, max_length=3000)
    source: str = Field(default="Admin", max_length=60)
    section: str = Field(default="", max_length=100)


class ImportIn(BaseModel):
    """A document for Ezra's knowledge: a link, or a file sent as base64 text."""
    url: str = Field(default="", max_length=1000)
    filename: str = Field(default="", max_length=200)
    data: str = Field(default="", max_length=14_000_000)  # about 10 MB once decoded

    @model_validator(mode="after")
    def one_of_them(self):
        if not self.url and not (self.filename and self.data):
            raise ValueError("Paste a link or choose a file.")
        return self


class AnswerIn(BaseModel):
    answer: str = Field(min_length=1, max_length=3000)
    answered_by: str = Field(min_length=2, max_length=80)
    teach: bool = True  # also add the answer to what Ezra knows
