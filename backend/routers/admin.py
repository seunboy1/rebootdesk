"""The Admin page's routes, for leads and the online desk. Every one needs the admin password."""
import base64
from datetime import datetime, timezone
import logging
import threading
import time
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException

from auth import require_admin
from models import AnnouncementIn, AnswerIn, GivingIn, ImportIn, KnowledgeIn, LinkIn, ReleaseIn
from routers.team import release
from services import db, documents, ezra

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


TAUGHT = ("Online desk", "Admin")  # entries written here; the FAQ documents' own entries are never overwritten


def _teach(question: dict) -> bool:
    """Update the entry that already asks this question, or add a new one. A matching FAQ entry stays as it is."""
    try:
        match = ezra.similar(question["question"], db.select("knowledge"))
        if match and match["source"] in TAUGHT:
            db.update("knowledge", match["id"], {"answer": question["answer"]})
            done = {"taught_id": match["id"], "taught_action": "updated", "taught_before": match["answer"]}
        else:
            kid = db.insert("knowledge", {"source": "Online desk", "section": "",
                                          "question": question["question"], "answer": question["answer"]})
            done = {"taught_id": kid, "taught_action": "added_beside_faq" if match else "added",
                    "taught_before": match["question"] if match else ""}
        db.update("questions", question["id"], {"teach_status": "", **done})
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


@router.post("/knowledge/import")
def import_document(body: ImportIn):
    """Read a document or link and list what it would add or change. Nothing is saved: the lead reviews and applies."""
    if body.url:
        text = documents.from_url(body.url)
    else:
        try:
            data = base64.b64decode(body.data, validate=True)
        except ValueError:
            raise HTTPException(status_code=400, detail="That file didn't upload properly. Please try again.")
        text = documents.from_file(body.filename, data)
    try:
        return {"changes": ezra.compare(text, db.select("knowledge"))}
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))


@router.put("/questions/{question_id}/answer-update")
def update_answer(question_id: str, body: AnswerIn):
    """Correct an answer already given. The member sees the new one under My questions; Ezra's entry follows."""
    found = db.select("questions", id=question_id)
    if not found:
        raise HTTPException(status_code=404, detail="Not found")
    q = found[0]
    if q["status"] != "answered":
        raise HTTPException(status_code=409, detail="This question hasn't been answered yet.")
    db.update("questions", question_id, {"answer": body.answer.strip(), "answered_by": body.answered_by.strip(),
                                         "answered_at": datetime.now(timezone.utc).isoformat()})
    # only the entry this answer taught; an undone one stays as it is, and Redo would teach the new wording
    ezra_updated = q["taught_action"] in ("added", "added_beside_faq", "updated") and bool(q["taught_id"]) \
        and db.update("knowledge", q["taught_id"], {"answer": body.answer.strip()})
    if ezra_updated:
        ezra.refresh()
    return {"ok": True, "ezra_updated": bool(ezra_updated)}


@router.post("/questions/{question_id}/undo-teach")
def undo_teach(question_id: str):
    """Put Ezra's knowledge back as it was before this answer was taught."""
    found = db.select("questions", id=question_id)
    if not found:
        raise HTTPException(status_code=404, detail="Not found")
    q = found[0]
    if q["taught_action"] == "updated":
        db.update("knowledge", q["taught_id"], {"answer": q["taught_before"]})
    elif q["taught_action"] in ("added", "added_beside_faq"):
        db.delete("knowledge", q["taught_id"])
    else:
        raise HTTPException(status_code=409, detail="There is nothing to undo.")
    db.update("questions", question_id, {"taught_action": "undone"})
    ezra.refresh()
    return {"ok": True}


@router.post("/questions/{question_id}/teach")
def teach_again(question_id: str):
    """The lead's "Try again" for an answer Ezra has not learned yet, and "Redo" after an Undo."""
    found = db.select("questions", id=question_id)
    if not found:
        raise HTTPException(status_code=404, detail="Not found")
    if found[0]["teach_status"] not in ("pending", "failed") and found[0]["taught_action"] != "undone":
        raise HTTPException(status_code=409, detail="Ezra already knows this answer.")
    if not _teach(found[0]):
        raise HTTPException(status_code=503, detail="We still couldn't save it. Please try again in a moment.")
    return {"ok": True, "taught": True}


@router.put("/lost/{item_id}/release")
def release_item(item_id: str, body: ReleaseIn):
    """A lead hands a found item to its owner, with a picture of the handover."""
    return release(item_id, {**body.model_dump(), "has_handover": True})
