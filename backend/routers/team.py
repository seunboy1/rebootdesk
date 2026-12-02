import base64
import hmac
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from auth import check_chat_limit, check_not_blocked, client_ip, create_token, note_wrong_passcode, require_admin_for_image, require_team, require_team_for_image
from config import get_settings
from models import ChatRequest, LoginRequest, LostItemIn, PhotoIn, QuestionIn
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


# ── Giving ────────────────────────────────────────────────────────────────────

@router.get("/giving")
def get_giving(role: str = Depends(require_team)):
    """The bank accounts on the Giving tab, hidden ones left out."""
    return [{k: g[k] for k in ("id", "bank", "account_name", "account_number", "note")} for g in db.select("giving", active=True)]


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
def chat(body: ChatRequest, request: Request, role: str = Depends(require_team)):
    """Ezra: answer a team member's question from the knowledge base, with its sources."""
    check_chat_limit(request)
    return ezra.answer(body.question, [turn.model_dump() for turn in body.history])


# ── Lost and Found ────────────────────────────────────────────────────────────

LOST_FIELDS = [c for c in db.TABLES["lost_items"] if c not in ("photo", "handover_photo")]  # everything but the pictures
# who collected an item and how they proved it: records for leads only, since the team page has no passcode
RELEASE_FIELDS = ("collected_by", "collector_phone", "proof", "released_by", "has_handover")


@router.get("/lost")
def lost_items(role: str = Depends(require_team)):
    """Found items, newest first. Pictures are fetched one at a time from /lost/{id}/photo."""
    fields = LOST_FIELDS if role == "admin" else [c for c in LOST_FIELDS if c not in RELEASE_FIELDS]
    return db.select("lost_items", newest_first=True, columns=["id", "created_at", *fields])


@router.post("/lost", status_code=201)
def log_lost_item(body: LostItemIn, role: str = Depends(require_team)):
    data = body.model_dump()
    data.update(photo=body.photo or "", has_photo=bool(body.photo), status="with us")
    return {"id": db.insert("lost_items", data)}


@router.put("/lost/{item_id}/photo")
def add_photo(item_id: str, body: PhotoIn, role: str = Depends(require_team)):
    if not db.update("lost_items", item_id, {"photo": body.photo, "has_photo": True}):
        raise HTTPException(status_code=404, detail="Not found")
    return {"ok": True}


def _picture(item_id: str, column: str) -> Response:
    found = db.select("lost_items", columns=[column], id=item_id)
    if not found or not found[0][column]:
        raise HTTPException(status_code=404, detail="No photo")
    kind, _, data = found[0][column].partition(";base64,")
    return Response(content=base64.b64decode(data), media_type=kind.removeprefix("data:"),
                    headers={"Cache-Control": "private, max-age=300"})


@router.get("/lost/{item_id}/photo")
def get_photo(item_id: str, role: str = Depends(require_team_for_image)):
    return _picture(item_id, "photo")


@router.get("/lost/{item_id}/handover-photo")
def get_handover_photo(item_id: str, role: str = Depends(require_admin_for_image)):
    return _picture(item_id, "handover_photo")


def release(item_id: str, data: dict) -> dict:
    """Only an item still with us can be released, so it can't go out twice."""
    if not db.select("lost_items", columns=["status"], id=item_id):
        raise HTTPException(status_code=404, detail="Not found")
    data = {**data, "status": "collected", "collected_at": datetime.now(timezone.utc)}
    if not db.update_where("lost_items", item_id, data, status="with us"):
        raise HTTPException(status_code=409, detail="This item has already been collected.")
    return {"ok": True}
