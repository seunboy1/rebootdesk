"""The Admin page's routes, for leads and the online desk. Every one needs the admin password."""
import logging
import threading
import time
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException

from auth import require_admin
from models import AnnouncementIn, AnswerIn, GivingIn, KnowledgeIn, LinkIn
from services import db, ezra

router = APIRouter(prefix="/admin", dependencies=[Depends(require_admin)])


def _manage(resource: str, Body, newest_first: bool = False) -> None:
    """List, add, edit and delete routes for one kind of content. Each save refreshes what Ezra has loaded."""

    def list_all():
        return db.select(resource, newest_first=newest_first)  # hidden ones included

    def create(body: Body):
        row_id = db.insert(resource, body.model_dump())
        ezra.refresh()
        return {"id": row_id}

    def edit(row_id: str, body: Body):
        if not db.update(resource, row_id, body.model_dump()):
            raise HTTPException(status_code=404, detail="Not found")
        ezra.refresh()
        return {"ok": True}

    def remove(row_id: str):
        if not db.delete(resource, row_id):
            raise HTTPException(status_code=404, detail="Not found")
        ezra.refresh()
        return {"ok": True}

    router.add_api_route(f"/{resource}", list_all, methods=["GET"])
    router.add_api_route(f"/{resource}", create, methods=["POST"], status_code=201)
    router.add_api_route(f"/{resource}/{{row_id}}", edit, methods=["PUT"])
    router.add_api_route(f"/{resource}/{{row_id}}", remove, methods=["DELETE"])


_manage("links", LinkIn)
_manage("announcements", AnnouncementIn, newest_first=True)
_manage("knowledge", KnowledgeIn)
_manage("giving", GivingIn)


# ── Questions logged at the desks ─────────────────────────────────────────────

@router.get("/questions")
def list_questions(status: Optional[str] = None):
    """Logged questions, newest first. status is "open" or "answered"; leave it out for all."""
    return db.select("questions", newest_first=True, **({"status": status} if status else {}))


# Teaching Ezra an answer. If the save fails, we keep trying on our own for about four minutes,
# so the lead never has to type the answer again. teach_status on the question says where it stands:
# "" (taught, or not asked for), "pending" (still trying) or "failed" (gave up; the lead can press Try again).
RETRY_WAITS = (5, 15, 30, 60, 120)  # seconds before each further try


def _in_background(work, *args) -> None:
    threading.Thread(target=work, args=args, daemon=True).start()


def _teach(question: dict) -> bool:
    try:
        db.insert("knowledge", {"source": "Online desk", "section": "",
                                "question": question["question"], "answer": question["answer"]})
        db.update("questions", question["id"], {"teach_status": ""})
    except Exception:
        logging.exception("could not teach Ezra an answer")
        return False
    ezra.refresh()
    return True


def _keep_teaching(question: dict) -> None:
    for wait in RETRY_WAITS:
        time.sleep(wait)
        if _teach(question):
            return
    try:
        db.update("questions", question["id"], {"teach_status": "failed"})
    except Exception:
        logging.exception("could not mark the teaching as failed")  # it stays "pending"; Try again still works


@router.put("/questions/{question_id}/answer")
def answer_question(question_id: str, body: AnswerIn):
    if not db.select("questions", id=question_id):
        raise HTTPException(status_code=404, detail="Not found")
    question = db.answer_question(question_id, body.answer.strip(), body.answered_by.strip())
    if not question:
        raise HTTPException(status_code=409, detail="This question has already been answered.")
    taught = body.teach and _teach(question)
    if body.teach and not taught:
        try:
            db.update("questions", question_id, {"teach_status": "pending"})
        except Exception:
            logging.exception("could not mark the teaching as pending")
        _in_background(_keep_teaching, question)
    return {"ok": True, "taught": taught}


@router.post("/questions/{question_id}/teach")
def teach_again(question_id: str):
    """The lead's "Try again" for an answer Ezra has not learned yet."""
    found = db.select("questions", id=question_id)
    if not found:
        raise HTTPException(status_code=404, detail="Not found")
    if found[0]["teach_status"] not in ("pending", "failed"):
        raise HTTPException(status_code=409, detail="Ezra already knows this answer.")
    if not _teach(found[0]):
        raise HTTPException(status_code=503, detail="We still couldn't save it. Please try again in a moment.")
    return {"ok": True, "taught": True}
