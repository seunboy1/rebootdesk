import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt
from fastapi import Header, HTTPException, Request

from config import get_settings

settings = get_settings()

# Wrong passcodes per network address. Correct sign-ins are never counted: at the stadium
# many phones share one address, and they must all be able to sign in at once.
WRONG_PASSCODES = defaultdict(list)
MAX_WRONG = 10
WINDOW_SECONDS = 60


def client_ip(request: Request) -> str:
    """The visitor's address, for the wrong-passcode limit."""
    # Render sits behind Cloudflare, which sets this header itself, so a caller can't fake it
    real = request.headers.get("cf-connecting-ip")
    if real:
        return real
    # shortcut: the first X-Forwarded-For entry can be faked by the caller; fine as a fallback off Render
    return request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (
        request.client.host if request.client else "unknown")


def check_not_blocked(ip: str) -> None:
    """Refuse an address that has just had too many wrong passcodes, even if this try is right.

    Otherwise someone guessing would still be told the moment they hit the right one.
    """
    now = time.time()
    WRONG_PASSCODES[ip] = [t for t in WRONG_PASSCODES[ip] if now - t < WINDOW_SECONDS]
    if len(WRONG_PASSCODES[ip]) >= MAX_WRONG:
        raise HTTPException(status_code=429, detail="Too many wrong passcodes. Try again in a minute.")


# Ezra costs money per question and the team page has no passcode, so a stranger could run up the bill.
# 20 a minute per phone (a random id the phone keeps); many phones share one stadium address, so that ceiling is higher.
CHAT_ASKS = defaultdict(list)
CHAT_PER_PHONE = 20
CHAT_PER_ADDRESS = 120


def check_chat_limit(request: Request) -> None:
    now = time.time()
    if len(CHAT_ASKS) > 10000:
        CHAT_ASKS.clear()
    keys = [("ip", client_ip(request), CHAT_PER_ADDRESS)]
    phone = request.headers.get("x-device", "")[:64]
    if phone:
        keys.append(("phone", phone, CHAT_PER_PHONE))
    for kind, key, limit in keys:
        CHAT_ASKS[kind, key] = [t for t in CHAT_ASKS[kind, key] if now - t < WINDOW_SECONDS]
        if len(CHAT_ASKS[kind, key]) >= limit:
            raise HTTPException(status_code=429, detail="That's a lot of questions at once. Please wait a minute and ask again.")
    for kind, key, _ in keys:
        CHAT_ASKS[kind, key].append(now)


def note_wrong_passcode(ip: str) -> None:
    if len(WRONG_PASSCODES) > 10000:  # don't let old addresses pile up forever
        WRONG_PASSCODES.clear()
    WRONG_PASSCODES[ip].append(time.time())


def create_token(role: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(days=settings.jwt_expire_days)
    return jwt.encode({"role": role, "exp": expire}, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def _role(authorization: Optional[str]) -> Optional[str]:
    """The role in a valid "Bearer <token>" header, or None."""
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        return None
    try:
        role = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm]).get("role")
    except jwt.PyJWTError:
        return None
    return role if role in ("team", "admin") else None


def require_team(authorization: Optional[str] = Header(default=None)) -> str:
    role = _role(authorization)
    if role:
        return role
    if not settings.team_passcode:  # no team passcode set: the team page is open
        return "team"
    raise HTTPException(status_code=401, detail="Not signed in")


def require_team_for_image(authorization: Optional[str] = Header(default=None), token: Optional[str] = None) -> str:
    """As require_team, but a picture on a page can't send the sign-in header, so the token may come in the address."""
    return require_team(authorization or (f"Bearer {token}" if token else None))


def require_admin(authorization: Optional[str] = Header(default=None)) -> str:
    role = _role(authorization)
    if not role:
        raise HTTPException(status_code=401, detail="Not signed in")
    if role != "admin":
        raise HTTPException(status_code=403, detail="Leads only")
    return role


def require_admin_for_image(authorization: Optional[str] = Header(default=None), token: Optional[str] = None) -> str:
    """As require_admin, with the token allowed in the address, for a picture."""
    return require_admin(authorization or (f"Bearer {token}" if token else None))
