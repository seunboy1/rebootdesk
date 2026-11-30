import hmac

from fastapi import APIRouter, Depends, HTTPException, Request

from auth import check_not_blocked, client_ip, create_token, note_wrong_passcode, require_team
from config import get_settings
from models import ChatRequest, LoginRequest, QuestionIn
from services import db, ezra

router = APIRouter()
settings = get_settings()


def _same(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


# ── Sign-in ───────────────────────────────────────────────────────────────────

@router.get("/config")
def config():
    """Tells the site whether team members need a passcode."""
    return {"team_passcode_required": bool(settings.team_passcode)}


@router.post("/login")
def login(body: LoginRequest, request: Request):
    ip = client_ip(request)
    check_not_blocked(ip)
    if _same(body.passcode, settings.admin_password):
        role = "admin"
    elif settings.team_passcode and _same(body.passcode, settings.team_passcode):
        role = "team"
    else:
        note_wrong_passcode(ip)
        raise HTTPException(status_code=401, detail="Wrong passcode")
    return {"token": create_token(role), "role": role}


# ── Links ─────────────────────────────────────────────────────────────────────

@router.get("/links")
def get_links(role: str = Depends(require_team)):
    """The links shown to the team, hidden ones left out."""
    return [{k: l[k] for k in ("id", "name", "description", "cat", "url")} for l in db.select("links", active=True)]


# ── Announcements ─────────────────────────────────────────────────────────────

@router.get("/announcements")
def get_announcements(role: str = Depends(require_team)):
    rows = db.select("announcements", newest_first=True, active=True)
    return [{k: a[k] for k in ("id", "title", "message", "important", "created_at")} for a in rows]


# ── Questions the desk could not answer ───────────────────────────────────────

@router.post("/questions", status_code=201)
def log_question(body: QuestionIn, role: str = Depends(require_team)):
    data = body.model_dump()
    data.update(question=body.question.strip(), logged_by=body.logged_by.strip())
    return {"id": db.insert("questions", data)}


@router.get("/questions")
def my_questions(logged_by: str, role: str = Depends(require_team)):
    """One member's questions, newest first. The attendee's contact is left out."""
    def same(text: str) -> str:
        return " ".join(text.split()).lower()  # "Tolu  Ade" and " tolu ade" are the same person
    name = same(logged_by)
    keep = ("id", "question", "desk", "status", "answer", "answered_by", "created_at", "answered_at")
    # shortcut: reads every question to filter by name; move the filter into SQL past a few thousand rows
    return [{k: q[k] for k in keep} for q in db.select("questions", newest_first=True)
            if same(q["logged_by"]) == name]


# ── Ezra ──────────────────────────────────────────────────────────────────────

@router.post("/chat")
def chat(body: ChatRequest, role: str = Depends(require_team)):
    """Ezra: answer a team member's question from the knowledge base, with its sources."""
    return ezra.answer(body.question, [turn.model_dump() for turn in body.history])
