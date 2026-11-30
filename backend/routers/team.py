import hmac

from fastapi import APIRouter, Depends, HTTPException, Request

from auth import check_not_blocked, client_ip, create_token, note_wrong_passcode, require_team
from config import get_settings
from models import LoginRequest
from services import db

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
