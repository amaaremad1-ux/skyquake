from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import (
    ClassificationResult,
    Event,
    Evidence,
    Observation,
    Sensor,
    Station,
    Waveform,
)
from .serializers import row_dict


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def get_or_404(db: Session, model: Any, object_id: int, name: str) -> Any:
    obj = db.get(model, object_id)
    if not obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{name} {object_id} not found")
    return obj


def get_event(db: Session, event_id: int) -> Event:
    return get_or_404(db, Event, event_id, "Event")


def station_dict(db: Session, station: Station, *, include_sensors: bool = True) -> dict[str, Any]:
    data = row_dict(station)
    if include_sensors:
        sensors = db.scalars(select(Sensor).where(Sensor.station_id == station.id).order_by(Sensor.sensor_code)).all()
        data["sensors"] = [row_dict(sensor) for sensor in sensors]
        data["sensor_count"] = len(sensors)
    return data


def sensor_dict(sensor: Sensor, station: Station | None = None) -> dict[str, Any]:
    data = row_dict(sensor)
    if station:
        data["station_code"] = station.station_code
        data["station_name"] = station.name
        data["latitude"] = station.latitude
        data["longitude"] = station.longitude
    return data


def observation_dict(
    db: Session,
    observation: Observation,
    *,
    include_waveform: bool = True,
    include_event: bool = True,
) -> dict[str, Any]:
    data = row_dict(observation)
    station = db.get(Station, observation.station_id) if observation.station_id else None
    sensor = db.get(Sensor, observation.sensor_id) if observation.sensor_id else None
    data["station_code"] = station.station_code if station else None
    data["station_name"] = station.name if station else None
    data["station_latitude"] = station.latitude if station else None
    data["station_longitude"] = station.longitude if station else None
    data["sensor_code"] = sensor.sensor_code if sensor else None
    data["sensor_type"] = sensor.sensor_type if sensor else None
    if include_event and observation.event_id:
        event = db.get(Event, observation.event_id)
        data["event_code"] = event.event_code if event else None
        data["event_title"] = event.title if event else None
    if include_waveform:
        waveform = db.scalar(
            select(Waveform).where(Waveform.observation_id == observation.id).order_by(Waveform.id.desc())
        )
        data["waveform"] = row_dict(waveform) if waveform else None
        data["has_waveform"] = waveform is not None
    return data


def latest_classification(db: Session, event_id: int) -> ClassificationResult | None:
    return db.scalar(
        select(ClassificationResult)
        .where(ClassificationResult.event_id == event_id)
        .order_by(ClassificationResult.created_at.desc(), ClassificationResult.id.desc())
    )


def event_summary(db: Session, event: Event) -> dict[str, Any]:
    counts = db.execute(
        select(Observation.modality, Observation.is_synthetic)
        .where(Observation.event_id == event.id)
    ).all()
    modalities = sorted({row[0] for row in counts})
    data = row_dict(event)
    data["modalities"] = modalities or list(event.modalities or [])
    data["observation_count"] = len(counts)
    data["real_observation_count"] = sum(1 for row in counts if not row[1])
    data["synthetic_observation_count"] = sum(1 for row in counts if row[1])
    data["provenance_label"] = "SYNTHETIC" if event.is_synthetic else "REAL"
    return data


def build_fusion_records(db: Session, event: Event, observations: list[Observation] | None = None) -> list[dict[str, Any]]:
    observations = observations or db.scalars(select(Observation).where(Observation.event_id == event.id)).all()
    records: list[dict[str, Any]] = []
    for obs in observations:
        station = db.get(Station, obs.station_id) if obs.station_id else None
        metadata = obs.metadata_json or {}
        delay = metadata.get("time_delay_s")
        if delay is None:
            delay = (obs.observed_at - event.origin_time).total_seconds()
        records.append(
            {
                "observation_uid": obs.observation_uid,
                "modality": obs.modality,
                "station_code": station.station_code if station else None,
                "observed_at": obs.observed_at.isoformat(),
                "time_delay_s": float(delay or 0.0),
                "snr_db": obs.snr_db,
                "quality_score": obs.quality_score,
                "dominant_frequency_hz": obs.dominant_frequency_hz,
                "detection_score": obs.detection_score,
                "is_synthetic": obs.is_synthetic,
                "association_conflict": metadata.get("association_conflict"),
                "metadata_json": metadata,
            }
        )
    return records


def event_evidence_graph(db: Session, event: Event) -> dict[str, Any]:
    observations = db.scalars(select(Observation).where(Observation.event_id == event.id)).all()
    evidence = db.scalars(select(Evidence).where(Evidence.event_id == event.id)).all()
    classification = latest_classification(db, event.id)
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    nodes.append(
        {
            "id": f"event-{event.id}",
            "type": "event",
            "position": {"x": 0, "y": 0},
            "data": {
                "label": event.event_code,
                "title": event.title,
                "eventType": event.event_type,
                "isSynthetic": event.is_synthetic,
                "provenance": "SYNTHETIC" if event.is_synthetic else "REAL",
                "confidence": event.classification_confidence,
                "uncertainty": event.uncertainty,
            },
        }
    )
    station_ids: set[int] = set()
    for obs in observations:
        node_id = f"obs-{obs.id}"
        nodes.append(
            {
                "id": node_id,
                "type": "observation",
                "position": {"x": 0, "y": 0},
                "data": {
                    "label": obs.observation_uid,
                    "modality": obs.modality,
                    "station": None,
                    "snrDb": obs.snr_db,
                    "quality": obs.quality_score,
                    "isSynthetic": obs.is_synthetic,
                    "observedAt": obs.observed_at.isoformat(),
                },
            }
        )
        edges.append({"id": f"e-event-{obs.id}", "source": f"event-{event.id}", "target": node_id, "label": "has observation"})
        if obs.station_id:
            station_ids.add(obs.station_id)
    for station_id in station_ids:
        station = db.get(Station, station_id)
        if not station:
            continue
        nodes.append(
            {
                "id": f"station-{station.id}",
                "type": "station",
                "position": {"x": 0, "y": 0},
                "data": {
                    "label": station.station_code,
                    "name": station.name,
                    "latitude": station.latitude,
                    "longitude": station.longitude,
                    "isSynthetic": station.is_synthetic,
                    "status": station.status,
                },
            }
        )
        for obs in observations:
            if obs.station_id == station.id:
                edges.append(
                    {
                        "id": f"e-obs-{obs.id}-station-{station.id}",
                        "source": f"obs-{obs.id}",
                        "target": f"station-{station.id}",
                        "label": "recorded at",
                    }
                )
    for idx, item in enumerate(evidence):
        node_id = f"evidence-{item.id}"
        nodes.append(
            {
                "id": node_id,
                "type": "evidence",
                "position": {"x": 0, "y": 0},
                "data": {
                    "label": item.hypothesis,
                    "direction": item.direction,
                    "weight": item.weight,
                    "explanation": item.explanation,
                    "method": item.method,
                },
            }
        )
        edges.append(
            {
                "id": f"e-event-evidence-{item.id}",
                "source": f"event-{event.id}",
                "target": node_id,
                "label": item.direction,
            }
        )
    if classification:
        node_id = f"classification-{classification.id}"
        nodes.append(
            {
                "id": node_id,
                "type": "classification",
                "position": {"x": 0, "y": 0},
                "data": {
                    "label": classification.label,
                    "confidence": classification.confidence,
                    "uncertainty": classification.uncertainty,
                    "modelVersion": classification.model_version,
                    "probabilities": classification.probabilities,
                },
            }
        )
        edges.append(
            {
                "id": f"e-event-classification-{classification.id}",
                "source": f"event-{event.id}",
                "target": node_id,
                "label": "classified as",
            }
        )
    return {
        "nodes": nodes,
        "edges": edges,
        "legend": {
            "event": "Investigated event",
            "observation": "Observation linked to the event",
            "station": "Station that recorded an observation",
            "evidence": "Transparent supporting/opposing evidence item",
            "classification": "Latest evidence-fusion classification",
        },
        "note": "The graph is constructed from stored database relationships. It does not imply causal proof.",
    }
