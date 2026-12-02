from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..api_utils import get_event
from ..database import get_db
from ..models import Annotation, Event, ResearchNote, ResearchProject, Review, User
from ..schemas import AnnotationCreate, NoteCreate
from ..security import audit, enforce_write_rate, write_access
from ..serializers import row_dict

router = APIRouter(prefix="/research", tags=["research collaboration"])


@router.get("/summary")
def summary(db: Session = Depends(get_db)) -> dict:
    return {
        "projects": int(db.scalar(select(func.count()).select_from(ResearchProject)) or 0),
        "notes": int(db.scalar(select(func.count()).select_from(ResearchNote)) or 0),
        "annotations": int(db.scalar(select(func.count()).select_from(Annotation)) or 0),
        "reviews": int(db.scalar(select(func.count()).select_from(Review)) or 0),
        "pending_reviews": int(
            db.scalar(select(func.count()).select_from(Event).where(Event.review_status.in_(["unreviewed", "needs_review", "in_review"]))) or 0
        ),
        "notice": "Collaboration records are local research notes, not published findings.",
    }


@router.get("/projects")
def list_projects(db: Session = Depends(get_db)) -> dict:
    projects = db.scalars(select(ResearchProject).order_by(ResearchProject.created_at.desc())).all()
    items = []
    for project in projects:
        data = row_dict(project)
        data["note_count"] = int(
            db.scalar(select(func.count()).select_from(ResearchNote).where(ResearchNote.project_id == project.id)) or 0
        )
        data["annotation_count"] = int(
            db.scalar(select(func.count()).select_from(Annotation).where(Annotation.project_id == project.id)) or 0
        )
        data["linked_event_count"] = len(project.linked_event_codes or [])
        items.append(data)
    return {"items": items, "total": len(items)}


@router.post("/projects", status_code=201)
def create_project(
    payload: dict,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(write_access),
) -> dict:
    enforce_write_rate(request)
    title = str(payload.get("title", "")).strip()
    if len(title) < 3:
        raise HTTPException(status_code=422, detail="Project title must contain at least 3 characters")
    linked = [str(code) for code in (payload.get("linked_event_codes") or [])]
    project = ResearchProject(
        title=title,
        objective=str(payload.get("objective", "")),
        owner=str(payload.get("owner") or user.display_name),
        linked_event_codes=linked,
        status=str(payload.get("status", "active")),
    )
    db.add(project)
    db.flush()
    audit(db, user, "research.project_created", title, {"linked_events": len(linked)})
    db.commit()
    return {"project": row_dict(project)}


@router.get("/projects/{project_id}")
def get_project(project_id: int, db: Session = Depends(get_db)) -> dict:
    project = db.get(ResearchProject, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Research project not found")
    notes = db.scalars(select(ResearchNote).where(ResearchNote.project_id == project.id).order_by(ResearchNote.created_at.desc())).all()
    annotations = db.scalars(select(Annotation).where(Annotation.project_id == project.id).order_by(Annotation.created_at.desc())).all()
    linked_events = db.scalars(select(Event).where(Event.event_code.in_(project.linked_event_codes or []))).all()
    return {
        "project": row_dict(project),
        "notes": [row_dict(note) for note in notes],
        "annotations": [row_dict(annotation) for annotation in annotations],
        "linked_events": [row_dict(event) for event in linked_events],
    }


@router.patch("/projects/{project_id}")
def update_project(
    project_id: int,
    payload: dict,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(write_access),
) -> dict:
    enforce_write_rate(request)
    project = db.get(ResearchProject, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Research project not found")
    allowed = {"title", "objective", "status", "owner", "linked_event_codes"}
    changes = {key: value for key, value in payload.items() if key in allowed}
    for key, value in changes.items():
        setattr(project, key, value)
    audit(db, user, "research.project_updated", project.title, changes)
    db.commit()
    return {"project": row_dict(project)}


@router.post("/projects/{project_id}/notes", status_code=201)
def add_note(
    project_id: int,
    payload: NoteCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(write_access),
) -> dict:
    enforce_write_rate(request)
    if project_id and not db.get(ResearchProject, project_id):
        raise HTTPException(status_code=404, detail="Research project not found")
    note = ResearchNote(
        project_id=payload.project_id or project_id,
        title=payload.title,
        body=payload.body,
        author=payload.author or user.display_name,
    )
    db.add(note)
    audit(db, user, "research.note_added", str(note.project_id), {"title": payload.title})
    db.commit()
    return {"note": row_dict(note)}


@router.get("/notes")
def list_notes(project_id: int | None = None, db: Session = Depends(get_db)) -> dict:
    query = select(ResearchNote)
    if project_id:
        query = query.where(ResearchNote.project_id == project_id)
    rows = db.scalars(query.order_by(ResearchNote.created_at.desc())).all()
    return {"items": [row_dict(row) for row in rows], "total": len(rows)}


@router.post("/annotations", status_code=201)
def add_annotation(
    payload: AnnotationCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(write_access),
) -> dict:
    enforce_write_rate(request)
    if payload.event_id:
        get_event(db, payload.event_id)
    if payload.project_id and not db.get(ResearchProject, payload.project_id):
        raise HTTPException(status_code=404, detail="Research project not found")
    if not payload.event_id and not payload.project_id:
        raise HTTPException(status_code=422, detail="Attach the annotation to an event, a project or both")
    annotation = Annotation(
        event_id=payload.event_id,
        project_id=payload.project_id,
        author=payload.author or user.display_name,
        kind=payload.kind,
        text=payload.text,
    )
    db.add(annotation)
    audit(db, user, "research.annotation_added", str(payload.event_id or payload.project_id), {"kind": payload.kind})
    db.commit()
    return {"annotation": row_dict(annotation)}


@router.get("/annotations")
def list_annotations(
    event_id: int | None = None,
    project_id: int | None = None,
    db: Session = Depends(get_db),
) -> dict:
    query = select(Annotation)
    if event_id:
        query = query.where(Annotation.event_id == event_id)
    if project_id:
        query = query.where(Annotation.project_id == project_id)
    rows = db.scalars(query.order_by(Annotation.created_at.desc())).all()
    return {"items": [row_dict(row) for row in rows], "total": len(rows)}


@router.get("/reviews")
def list_reviews(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> dict:
    rows = db.scalars(select(Review).order_by(Review.created_at.desc()).limit(limit)).all()
    items = []
    for row in rows:
        data = row_dict(row)
        event = db.get(Event, row.event_id)
        data["event_code"] = event.event_code if event else None
        data["event_title"] = event.title if event else None
        items.append(data)
    return {"items": items, "total": len(items)}
