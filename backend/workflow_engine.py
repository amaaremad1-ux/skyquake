"""Small, explicit DAG workflow executor for SKYQUAKE X.

The executor is deliberately conservative: nodes perform real computations on
stored records, every node result is retained, and unsupported or missing data
produces an explicit failed/skipped node rather than fabricated output.
"""

from __future__ import annotations

import csv
import math
from datetime import datetime, timezone
from typing import Any

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from scientific_engine import coverage, fusion
from scientific_engine import signal_processing as sp

from .models import Event, Observation, Station, Waveform, WorkflowRun


NODE_TYPES = {
    "filter", "features", "fusion", "review_gate", "station_inventory",
    "coverage", "summary", "classify", "threshold", "report_payload",
}


def _load_observation_samples(db: Session, observation_id: int) -> tuple[np.ndarray, float, str]:
    obs = db.get(Observation, observation_id)
    if not obs:
        raise ValueError(f"Observation {observation_id} not found")
    waveform = db.scalar(select(Waveform).where(Waveform.observation_id == obs.id).order_by(Waveform.id.desc()))
    if not waveform:
        raise ValueError(
            f"Observation {obs.observation_uid} has no stored waveform. "
            "Real summary-table events intentionally do not have substituted waveforms."
        )
    path = waveform.file_path
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        amplitudes = [float(row["amplitude"]) for row in reader]
    if len(amplitudes) < 32:
        raise ValueError("Stored waveform is too short for processing")
    return np.asarray(amplitudes, dtype=float), float(waveform.sample_rate_hz or obs.sampling_rate_hz or 1.0), obs.amplitude_unit


def _observation_event(db: Session, observation_id: int) -> Event | None:
    obs = db.get(Observation, observation_id)
    return db.get(Event, obs.event_id) if obs and obs.event_id else None


def _node_filter(db: Session, config: dict[str, Any], state: dict[str, Any], observation_id: int | None) -> dict[str, Any]:
    if not observation_id:
        raise ValueError("A filter node requires input_observation_id")
    samples, fs, unit = _load_observation_samples(db, observation_id)
    low = float(config.get("low_cut_hz", 0.2))
    high = float(config.get("high_cut_hz", min(fs * 0.45, 20.0)))
    if high >= fs / 2:
        high = fs / 2 * 0.9
    result = sp.process_signal(samples, fs, low_cut_hz=low, high_cut_hz=high, unit=unit)
    state["samples"] = samples
    state["fs"] = fs
    state["processed"] = result
    state["unit"] = unit
    return {
        "summary": "Band-pass filtered observation",
        "fs": fs,
        "low_cut_hz": low,
        "high_cut_hz": high,
        "config_hash": result["config_hash"],
        "quality_score": result["features"]["quality_score"],
    }


def _node_features(db: Session, config: dict[str, Any], state: dict[str, Any], observation_id: int | None) -> dict[str, Any]:
    processed = state.get("processed")
    if processed is None:
        if not observation_id:
            raise ValueError("A features node needs a preceding filter or an input observation")
        samples, fs, unit = _load_observation_samples(db, observation_id)
        processed = sp.process_signal(samples, fs, unit=unit)
        state["processed"] = processed
    return {"summary": "Extracted signal features", "features": processed["features"]}


def _node_fusion(db: Session, config: dict[str, Any], state: dict[str, Any], observation_id: int | None) -> dict[str, Any]:
    event = _observation_event(db, observation_id) if observation_id else None
    if not event:
        raise ValueError("A fusion node requires an observation linked to an event")
    observations = db.scalars(select(Observation).where(Observation.event_id == event.id)).all()
    records = []
    for obs in observations:
        station = db.get(Station, obs.station_id) if obs.station_id else None
        records.append(
            {
                "observation_uid": obs.observation_uid,
                "modality": obs.modality,
                "station_code": station.station_code if station else None,
                "observed_at": obs.observed_at.isoformat(),
                "time_delay_s": obs.metadata_json.get("time_delay_s", 0.0) if obs.metadata_json else 0.0,
                "snr_db": obs.snr_db,
                "quality_score": obs.quality_score,
                "dominant_frequency_hz": obs.dominant_frequency_hz,
                "detection_score": obs.detection_score,
                "is_synthetic": obs.is_synthetic,
                "association_conflict": (obs.metadata_json or {}).get("association_conflict"),
                "metadata_json": obs.metadata_json or {},
            }
        )
    result = fusion.fuse_observations({"event_code": event.event_code}, records, include_ablation=bool(config.get("include_ablation", True)))
    state["fusion"] = result
    return {
        "summary": "Fused event evidence",
        "label": result["classification"]["label"],
        "confidence": result["classification"]["confidence"],
        "uncertainty": result["classification"]["uncertainty"],
        "modalities": result["modalities_present"],
        "conflicts": len(result["conflicts"]),
    }


def _node_review_gate(db: Session, config: dict[str, Any], state: dict[str, Any], observation_id: int | None) -> dict[str, Any]:
    fused = state.get("fusion")
    if not fused:
        raise ValueError("A review gate requires a preceding fusion node")
    threshold = float(config.get("uncertainty_threshold", 0.64))
    review = fused["classification"]["requires_human_review"] or fused["classification"]["uncertainty"] > threshold
    return {
        "summary": "Review gate evaluated",
        "review_required": bool(review),
        "label": fused["classification"]["label"],
        "uncertainty": fused["classification"]["uncertainty"],
        "threshold": threshold,
        "reasons": fused["classification"]["review_reasons"],
    }


def _node_station_inventory(db: Session, config: dict[str, Any], state: dict[str, Any], observation_id: int | None) -> dict[str, Any]:
    stations = db.scalars(select(Station)).all()
    real = sum(1 for station in stations if not station.is_synthetic)
    state["station_count"] = len(stations)
    return {
        "summary": "Station inventory summarized",
        "total": len(stations),
        "real_metadata": real,
        "synthetic": len(stations) - real,
        "active": sum(1 for station in stations if station.status == "active"),
    }


def _node_coverage(db: Session, config: dict[str, Any], state: dict[str, Any], observation_id: int | None) -> dict[str, Any]:
    stations = db.scalars(select(Station)).all()
    station_records = [
        {
            "station_code": s.station_code,
            "latitude": s.latitude,
            "longitude": s.longitude,
            "station_kind": s.station_kind,
            "is_synthetic": s.is_synthetic,
        }
        for s in stations
    ]
    result = coverage.coverage_analysis(
        station_records,
        grid_step_deg=float(config.get("grid_step_deg", 10.0)),
        sensing_radius_km=float(config.get("sensing_radius_km", 2500.0)),
        include_virtual=bool(config.get("include_virtual", True)),
    )
    state["coverage"] = result
    return {
        "summary": "Geometric coverage computed",
        "coverage_fraction": result["summary"]["coverage_fraction"],
        "blind_cells": result["summary"]["blind_cells"],
        "grid_cells": result["summary"]["grid_cells"],
    }


def _node_summary(db: Session, config: dict[str, Any], state: dict[str, Any], observation_id: int | None) -> dict[str, Any]:
    available = {k: v for k, v in state.items() if k not in {"samples", "processed", "coverage", "fusion"}}
    return {"summary": "Workflow state summarized", "available_stages": sorted(available), "detail": available}


def _node_threshold(db: Session, config: dict[str, Any], state: dict[str, Any], observation_id: int | None) -> dict[str, Any]:
    processed = state.get("processed")
    if not processed:
        raise ValueError("A threshold node requires processed features")
    threshold = float(config.get("detection_threshold", 0.35))
    score = float(processed["features"].get("detection_score", 0.0))
    return {"summary": "Detection threshold applied", "score": score, "threshold": threshold, "detected": score >= threshold}


def _node_report_payload(db: Session, config: dict[str, Any], state: dict[str, Any], observation_id: int | None) -> dict[str, Any]:
    return {
        "summary": "Report payload assembled",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "stages": [k for k in state if k not in {"samples", "processed"}],
    }


NODE_HANDLERS = {
    "filter": _node_filter,
    "features": _node_features,
    "fusion": _node_fusion,
    "classify": _node_fusion,
    "review_gate": _node_review_gate,
    "station_inventory": _node_station_inventory,
    "coverage": _node_coverage,
    "summary": _node_summary,
    "threshold": _node_threshold,
    "report_payload": _node_report_payload,
}


def validate_graph(graph: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    nodes = graph.get("nodes")
    edges = graph.get("edges", [])
    if not isinstance(nodes, list) or not nodes:
        raise ValueError("Graph must contain a non-empty nodes list")
    ids = []
    for node in nodes:
        node_id = str(node.get("id", "")).strip()
        if not node_id:
            raise ValueError("Every node must have a non-empty id")
        if node_id in ids:
            raise ValueError(f"Duplicate node id: {node_id}")
        if node.get("type") not in NODE_TYPES:
            raise ValueError(f"Unsupported node type: {node.get('type')}")
        ids.append(node_id)
    id_set = set(ids)
    adjacency: dict[str, list[str]] = {node_id: [] for node_id in ids}
    indegree = {node_id: 0 for node_id in ids}
    for edge in edges:
        source = str(edge.get("source", ""))
        target = str(edge.get("target", ""))
        if source not in id_set or target not in id_set:
            raise ValueError(f"Edge references unknown node: {source} -> {target}")
        adjacency[source].append(target)
        indegree[target] += 1
    queue = [node_id for node_id in ids if indegree[node_id] == 0]
    ordered: list[str] = []
    while queue:
        current = queue.pop(0)
        ordered.append(current)
        for target in adjacency[current]:
            indegree[target] -= 1
            if indegree[target] == 0:
                queue.append(target)
    if len(ordered) != len(ids):
        raise ValueError("Workflow graph contains a cycle")
    by_id = {str(n["id"]): n for n in nodes}
    return [by_id[node_id] for node_id in ordered], list(edges)


def execute_graph(
    db: Session,
    graph: dict[str, Any],
    *,
    input_observation_id: int | None = None,
    seed: int = 42,
    workflow_id: int | None = None,
) -> WorkflowRun:
    ordered, edges = validate_graph(graph)
    run = WorkflowRun(workflow_id=workflow_id, status="running", graph_snapshot=graph, node_results={})
    db.add(run)
    db.flush()
    state: dict[str, Any] = {"seed": seed}
    node_results: dict[str, Any] = {}
    failed = False
    for node in ordered:
        node_id = str(node["id"])
        node_type = str(node["type"])
        config = node.get("config") or {}
        try:
            result = NODE_HANDLERS[node_type](db, config, state, input_observation_id)
            result["status"] = "completed"
            result["type"] = node_type
            result["label"] = node.get("label", node_id)
        except Exception as exc:  # node-level failure is surfaced, not hidden
            result = {
                "status": "failed",
                "type": node_type,
                "label": node.get("label", node_id),
                "error": f"{type(exc).__name__}: {exc}",
            }
            failed = True
        node_results[node_id] = result
        if failed:
            # Continue independent branches? For simplicity, stop on first failure
            # and record why remaining nodes were not executed.
            break
    if failed:
        executed = set(node_results)
        for node in ordered:
            node_id = str(node["id"])
            if node_id not in executed:
                node_results[node_id] = {
                    "status": "skipped",
                    "type": node["type"],
                    "label": node.get("label", node_id),
                    "reason": "An earlier node failed; execution stopped.",
                }
    run.node_results = node_results
    run.status = "failed" if failed else "completed"
    run.error = next((r.get("error", "") for r in node_results.values() if r.get("status") == "failed"), "")
    run.finished_at = datetime.now(timezone.utc)
    db.flush()
    return run
