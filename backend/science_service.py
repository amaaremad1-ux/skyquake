from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from scientific_engine import fusion

from .api_utils import build_fusion_records, latest_classification
from .models import ClassificationResult, Event, Evidence, Observation


def fuse_event(
    db: Session,
    event: Event,
    observation_ids: list[int] | None = None,
    *,
    include_ablation: bool = True,
    persist: bool = False,
) -> dict[str, Any]:
    observations = db.scalars(
        select(Observation).where(Observation.event_id == event.id).order_by(Observation.observed_at)
    ).all()
    if observation_ids is not None:
        wanted = set(observation_ids)
        observations = [obs for obs in observations if obs.id in wanted]
        missing = wanted - {obs.id for obs in observations}
        if missing:
            raise ValueError(f"Observation(s) do not belong to event {event.event_code}: {sorted(missing)}")
    records = build_fusion_records(db, event, observations)
    result = fusion.fuse_observations({"event_code": event.event_code, "title": event.title}, records, include_ablation=include_ablation)
    result["observation_count"] = len(observations)
    result["event"] = {
        "id": event.id,
        "event_code": event.event_code,
        "title": event.title,
        "is_synthetic": event.is_synthetic,
        "provenance": "SYNTHETIC" if event.is_synthetic else "REAL",
    }
    result["provenance"] = {
        "label": "SYNTHETIC" if event.is_synthetic else "REAL",
        "mixed": any(obs.is_synthetic for obs in observations) and any(not obs.is_synthetic for obs in observations),
        "note": (
            "Computed live from stored observations with the transparent evidence-fusion engine. "
            "Probabilities are expert-rule weights, not calibrated posteriors."
        ),
    }
    if persist:
        synthetic = event.is_synthetic or any(obs.is_synthetic for obs in observations)
        classification = result["classification"]
        db.add(
            ClassificationResult(
                event_id=event.id,
                label=classification["label"],
                confidence=classification["confidence"],
                probabilities=classification["probabilities"],
                uncertainty=classification["uncertainty"],
                evidence_completeness=classification["evidence_completeness"],
                explanations={
                    "review_reasons": classification["review_reasons"],
                    "raw_top_label": classification["raw_top_label"],
                    "computed_from": [obs.observation_uid for obs in observations],
                },
                model_version=fusion.MODEL_VERSION,
                is_synthetic=synthetic,
            )
        )
        event.classification_confidence = classification["confidence"]
        event.uncertainty = classification["uncertainty"]
        event.detection_score = result["detection"]["detection_score"]
        event.data_quality = result["data_quality"]
        if classification["requires_human_review"]:
            event.review_status = "needs_review"
        db.flush()
    return result


def classification_payload(db: Session, event_id: int) -> dict[str, Any] | None:
    row = latest_classification(db, event_id)
    return None if row is None else {
        "id": row.id,
        "label": row.label,
        "confidence": row.confidence,
        "probabilities": row.probabilities,
        "uncertainty": row.uncertainty,
        "evidence_completeness": row.evidence_completeness,
        "explanations": row.explanations,
        "model_version": row.model_version,
        "is_synthetic": row.is_synthetic,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def evidence_payload(db: Session, event_id: int) -> list[dict[str, Any]]:
    rows = db.scalars(select(Evidence).where(Evidence.event_id == event_id).order_by(Evidence.id)).all()
    return [
        {
            "id": row.id,
            "hypothesis": row.hypothesis,
            "direction": row.direction,
            "weight": row.weight,
            "explanation": row.explanation,
            "method": row.method,
            "assumptions": row.assumptions or [],
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in rows
    ]
