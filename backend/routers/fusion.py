from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from scientific_engine import fusion

from ..api_utils import build_fusion_records, get_event
from ..database import get_db
from ..models import Observation, User
from ..schemas import CounterfactualRequest, FusionRequest
from ..science_service import fuse_event
from ..security import audit, current_user, enforce_write_rate

router = APIRouter(prefix="/fusion", tags=["fusion"])


@router.get("/methodology")
def methodology() -> dict:
    return {
        "model_version": fusion.MODEL_VERSION,
        "labels": fusion.LABELS,
        "review_labels": sorted(fusion.REVIEW_LABELS),
        "core_modalities": fusion.CORE_MODALITIES,
        "modality_weights": fusion.MODE_WEIGHT,
        "method": "Transparent rule-based evidence weights, hypothesis scores and softmax normalization.",
        "not_claimed": [
            "Not a calibrated posterior",
            "Not a validated operational classifier",
            "Not trained on the real curated events",
            "Ablation is a decision-level sensitivity analysis",
        ],
        "review_policy": [
            "No associated observations -> Inconclusive",
            "One core modality only -> Needs Human Review",
            "Two or more high-severity conflicts -> Needs Human Review",
            "Posterior entropy / incompleteness above threshold -> Needs Human Review",
        ],
    }


@router.post("/run")
def run_fusion(
    payload: FusionRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    enforce_write_rate(request)
    event = get_event(db, payload.event_id)
    try:
        result = fuse_event(
            db,
            event,
            observation_ids=payload.observation_ids,
            include_ablation=payload.include_ablation,
            persist=True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    audit(db, user, "fusion.run", event.event_code, {"label": result["classification"]["label"], "modalities": result["modalities_present"]})
    db.commit()
    return {"fusion": result, "notice": "Evidence fusion computed from stored observations. Not a calibrated posterior."}


@router.post("/counterfactual")
def counterfactual(
    payload: CounterfactualRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    enforce_write_rate(request)
    event = get_event(db, payload.event_id)
    observations = db.scalars(select(Observation).where(Observation.event_id == event.id)).all()
    records = build_fusion_records(db, event, observations)
    result = fusion.counterfactual_recompute(
        {"event_code": event.event_code, "title": event.title},
        records,
        remove_modalities=payload.remove_modalities,
        unavailable_station_codes=payload.unavailable_station_codes,
        clock_offset_ms=payload.clock_offset_ms,
        noise_factor=payload.noise_factor,
    )
    result["event"] = {"id": event.id, "event_code": event.event_code, "title": event.title}
    audit(db, user, "fusion.counterfactual", event.event_code, payload.model_dump())
    db.commit()
    return {
        "counterfactual": result,
        "notice": "Decision-level counterfactual only. It does not re-propagate or reprocess raw waveforms.",
    }
