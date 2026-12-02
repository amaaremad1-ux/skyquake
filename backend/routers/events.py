from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..api_utils import (
    build_fusion_records,
    event_evidence_graph,
    event_summary,
    get_event,
    observation_dict,
    station_dict,
)
from ..database import get_db
from ..models import Annotation, ClassificationResult, Event, Evidence, Observation, Review, Station, User
from ..schemas import EventCreate, EventUpdate, ReviewCreate
from ..science_service import classification_payload, evidence_payload, fuse_event
from ..security import audit, current_user, enforce_write_rate, write_access
from ..serializers import row_dict

router = APIRouter(prefix="/events", tags=["events"])


@router.get("")
def list_events(
    q: str | None = None,
    event_type: str | None = None,
    modality: str | None = None,
    synthetic: bool | None = None,
    review_status: str | None = None,
    min_confidence: float | None = Query(default=None, ge=0, le=1),
    start: datetime | None = None,
    end: datetime | None = None,
    sort: str = Query(default="newest", pattern=r"^(newest|oldest|confidence|uncertainty|quality)$"),
    limit: int = Query(default=50, ge=1, le=300),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> dict:
    query = select(Event)
    count_query = select(func.count()).select_from(Event)
    conditions = []
    if q:
        pattern = f"%{q.strip()}%"
        conditions.append(or_(Event.title.ilike(pattern), Event.event_code.ilike(pattern), Event.source.ilike(pattern)))
    if event_type:
        conditions.append(Event.event_type == event_type)
    if modality:
        conditions.append(Event.modalities.like(f'%"{modality}"%'))
    if synthetic is not None:
        conditions.append(Event.is_synthetic.is_(synthetic))
    if review_status:
        conditions.append(Event.review_status == review_status)
    if min_confidence is not None:
        conditions.append(Event.classification_confidence >= min_confidence)
    if start:
        conditions.append(Event.origin_time >= start)
    if end:
        conditions.append(Event.origin_time <= end)
    for condition in conditions:
        query = query.where(condition)
        count_query = count_query.where(condition)
    total = int(db.scalar(count_query) or 0)
    order = {
        "newest": (Event.origin_time.desc(), Event.id.desc()),
        "oldest": (Event.origin_time.asc(), Event.id.asc()),
        "confidence": (Event.classification_confidence.desc(), Event.origin_time.desc()),
        "uncertainty": (Event.uncertainty.desc(), Event.origin_time.desc()),
        "quality": (Event.data_quality.desc(), Event.origin_time.desc()),
    }[sort]
    rows = db.scalars(query.order_by(*order).offset(offset).limit(limit)).all()
    type_rows = db.execute(select(Event.event_type, func.count(Event.id)).group_by(Event.event_type)).all()
    return {
        "items": [event_summary(db, row) for row in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
        "facets": {
            "event_types": [{"value": name, "count": int(count)} for name, count in type_rows],
            "has_real": bool(db.scalar(select(func.count()).select_from(Event).where(Event.is_synthetic.is_(False)))),
        },
    }


@router.get("/geojson")
def events_geojson(
    synthetic: bool | None = None,
    event_type: str | None = None,
    limit: int = Query(default=300, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> dict:
    query = select(Event).where(Event.latitude.is_not(None), Event.longitude.is_not(None))
    if synthetic is not None:
        query = query.where(Event.is_synthetic.is_(synthetic))
    if event_type:
        query = query.where(Event.event_type == event_type)
    rows = db.scalars(query.order_by(Event.origin_time.desc()).limit(limit)).all()
    features = []
    for event in rows:
        features.append(
            {
                "type": "Feature",
                "id": event.id,
                "geometry": {"type": "Point", "coordinates": [event.longitude, event.latitude]},
                "properties": {
                    "id": event.id,
                    "event_code": event.event_code,
                    "title": event.title,
                    "event_type": event.event_type,
                    "origin_time": event.origin_time.isoformat(),
                    "altitude_km": event.altitude_km,
                    "confidence": event.classification_confidence,
                    "uncertainty": event.uncertainty,
                    "review_status": event.review_status,
                    "is_synthetic": event.is_synthetic,
                    "provenance": "SYNTHETIC" if event.is_synthetic else "REAL",
                    "modalities": event.modalities or [],
                },
            }
        )
    return {
        "type": "FeatureCollection",
        "features": features,
        "metadata": {
            "real_records": sum(1 for event in rows if not event.is_synthetic),
            "synthetic_records": sum(1 for event in rows if event.is_synthetic),
            "note": "Map features preserve the real/synthetic provenance flag. Synthetic scenarios are not observations.",
        },
    }


@router.get("/{event_id}")
def get_event_detail(event_id: int, db: Session = Depends(get_db)) -> dict:
    event = get_event(db, event_id)
    observations = db.scalars(select(Observation).where(Observation.event_id == event.id).order_by(Observation.observed_at)).all()
    return {
        "event": event_summary(db, event),
        "observations": [observation_dict(db, obs) for obs in observations],
        "classification": classification_payload(db, event.id),
        "evidence": evidence_payload(db, event.id),
    }


@router.get("/{event_id}/passport")
def event_passport(event_id: int, db: Session = Depends(get_db)) -> dict:
    event = get_event(db, event_id)
    observations = db.scalars(select(Observation).where(Observation.event_id == event.id).order_by(Observation.observed_at)).all()
    station_map: dict[int, Station] = {}
    for obs in observations:
        if obs.station_id and obs.station_id not in station_map:
            station = db.get(Station, obs.station_id)
            if station:
                station_map[station.id] = station
    reviews = db.scalars(select(Review).where(Review.event_id == event.id).order_by(Review.created_at.desc())).all()
    annotations = db.scalars(select(Annotation).where(Annotation.event_id == event.id).order_by(Annotation.created_at.desc())).all()
    classifications = db.scalars(
        select(ClassificationResult)
        .where(ClassificationResult.event_id == event.id)
        .order_by(ClassificationResult.created_at.desc(), ClassificationResult.id.desc())
    ).all()
    try:
        live_fusion = fuse_event(db, event, include_ablation=True)
        fusion_error = None
    except Exception as exc:  # surfaced explicitly
        live_fusion = None
        fusion_error = f"{type(exc).__name__}: {exc}"
    return {
        "event": event_summary(db, event),
        "observations": [observation_dict(db, obs) for obs in observations],
        "stations": [station_dict(db, station) for station in station_map.values()],
        "evidence": evidence_payload(db, event.id),
        "classification": classification_payload(db, event.id),
        "classification_history": [row_dict(row) for row in classifications],
        "reviews": [row_dict(row) for row in reviews],
        "annotations": [row_dict(row) for row in annotations],
        "fusion": live_fusion,
        "fusion_error": fusion_error,
        "evidence_graph": event_evidence_graph(db, event),
        "timeline": _timeline(db, event, observations, classifications, reviews),
        "provenance": {
            "label": "SYNTHETIC" if event.is_synthetic else "REAL",
            "source": event.source,
            "source_url": event.source_url,
            "details": event.provenance or {},
            "real_records_are_raw_waveforms": False if not event.is_synthetic else None,
        },
        "limitations": [
            "Event passports summarize stored evidence and transparent heuristics; they are not authoritative event bulletins.",
            "Labels mean 'compatible with', not confirmed physical origin.",
            "Real curated summary-table events do not have substituted synthetic waveforms.",
            "Evidence-fusion confidence is not a calibrated probability.",
        ],
    }


def _timeline(
    db: Session,
    event: Event,
    observations: list[Observation],
    classifications: list[ClassificationResult],
    reviews: list[Review],
) -> list[dict]:
    entries = [
        {
            "at": event.origin_time.isoformat(),
            "kind": "event",
            "title": "Event origin time",
            "detail": event.title,
            "is_synthetic": event.is_synthetic,
        }
    ]
    for obs in observations:
        station = db.get(Station, obs.station_id) if obs.station_id else None
        entries.append(
            {
                "at": obs.observed_at.isoformat(),
                "kind": "observation",
                "title": f"{obs.modality} observation",
                "detail": f"{station.station_code if station else 'unassigned station'} · {obs.observation_uid}",
                "is_synthetic": obs.is_synthetic,
            }
        )
    for classification in classifications:
        entries.append(
            {
                "at": classification.created_at.isoformat(),
                "kind": "classification",
                "title": classification.label,
                "detail": f"confidence {classification.confidence:.2f} · uncertainty {classification.uncertainty:.2f}",
                "is_synthetic": classification.is_synthetic,
            }
        )
    for review in reviews:
        entries.append(
            {
                "at": review.created_at.isoformat(),
                "kind": "review",
                "title": f"Review {review.status}",
                "detail": review.comments or review.decision or "No comment",
                "is_synthetic": False,
            }
        )
    return sorted(entries, key=lambda item: item["at"])


@router.post("", status_code=201)
def create_event(
    payload: EventCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(write_access),
) -> dict:
    enforce_write_rate(request)
    if db.scalar(select(Event).where(Event.event_code == payload.event_code)):
        raise HTTPException(status_code=409, detail="Event code already exists")
    data = payload.model_dump()
    if data["origin_time"].tzinfo is None:
        data["origin_time"] = data["origin_time"].replace(tzinfo=timezone.utc)
    event = Event(**data)
    db.add(event)
    db.flush()
    audit(db, user, "event.created", event.event_code, {"synthetic": event.is_synthetic})
    db.commit()
    return {"event": event_summary(db, event)}


@router.patch("/{event_id}")
def update_event(
    event_id: int,
    payload: EventUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(write_access),
) -> dict:
    enforce_write_rate(request)
    event = get_event(db, event_id)
    changes = payload.model_dump(exclude_none=True)
    for key, value in changes.items():
        setattr(event, key, value)
    audit(db, user, "event.updated", event.event_code, changes)
    db.commit()
    return {"event": event_summary(db, event)}


@router.delete("/{event_id}")
def delete_event(
    event_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(write_access),
) -> dict:
    if user.role not in {"administrator", "researcher"}:
        raise HTTPException(status_code=403, detail="Only researchers or administrators may delete events")
    event = get_event(db, event_id)
    code = event.event_code
    db.delete(event)
    audit(db, user, "event.deleted", code, {})
    db.commit()
    return {"deleted": True, "event_code": code}


@router.post("/{event_id}/recompute")
def recompute_event(
    event_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(write_access),
) -> dict:
    enforce_write_rate(request)
    event = get_event(db, event_id)
    try:
        result = fuse_event(db, event, include_ablation=True, persist=True)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    audit(db, user, "event.fusion_recomputed", event.event_code, {"label": result["classification"]["label"]})
    db.commit()
    return {"fusion": result, "classification": classification_payload(db, event.id)}


@router.post("/{event_id}/reviews", status_code=201)
def create_review(
    event_id: int,
    payload: ReviewCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(write_access),
) -> dict:
    enforce_write_rate(request)
    event = get_event(db, event_id)
    review = Review(
        event_id=event.id,
        reviewer=payload.reviewer if user.role == "administrator" else user.display_name,
        status=payload.status,
        decision=payload.decision,
        comments=payload.comments,
    )
    db.add(review)
    event.review_status = {
        "pending": "unreviewed",
        "in_review": "in_review",
        "approved": "approved",
        "rejected": "rejected",
        "needs_changes": "needs_review",
    }[payload.status]
    audit(db, user, "event.review_created", event.event_code, {"status": payload.status})
    db.commit()
    return {"review": row_dict(review), "event_review_status": event.review_status}


@router.get("/{event_id}/evidence-graph")
def evidence_graph(event_id: int, db: Session = Depends(get_db)) -> dict:
    event = get_event(db, event_id)
    return event_evidence_graph(db, event)
