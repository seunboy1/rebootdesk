"""The Admin page's routes, for leads and the online desk. Every one needs the admin password."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException

from auth import require_admin
from models import AnnouncementIn, AnswerIn, KnowledgeIn, LinkIn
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


# ── Questions logged at the desks ─────────────────────────────────────────────

@router.get("/questions")
def list_questions(status: Optional[str] = None):
    """Logged questions, newest first. status is "open" or "answered"; leave it out for all."""
    return db.select("questions", newest_first=True, **({"status": status} if status else {}))


@router.put("/questions/{question_id}/answer")
def answer_question(question_id: str, body: AnswerIn):
    if not db.select("questions", id=question_id):
        raise HTTPException(status_code=404, detail="Not found")
    question = db.answer_question(question_id, body.answer.strip(), body.answered_by.strip())
    if not question:
        raise HTTPException(status_code=409, detail="This question has already been answered.")
    if body.teach:
        try:
            db.insert("knowledge", {"source": "Online desk", "section": "",
                                    "question": question["question"], "answer": question["answer"]})
        except Exception:
            # put the question back as it was, so the lead can simply press Save again
            db.update("questions", question_id, {"status": "open", "answer": "", "answered_by": "", "answered_at": None})
            raise HTTPException(status_code=503, detail="We couldn't save that. Please try again.")
        ezra.refresh()
    return {"ok": True}
