"""API for the Meteor Impact & Multi-Physics Simulation Center.

All runs persisted here are SYNTHETIC_SIMULATION. External resource metadata is
kept separate and is never merged into a simulation result as observations.
"""

from __future__ import annotations

import hashlib
import json
import math
import time
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from simulation_engine.meteor_center import MODEL_VERSION, PROVENANCE_LABEL
from simulation_engine.meteor_center.engine import SCENARIO_TYPES, run_simulation
from simulation_engine.meteor_center.network import PRESETS as NETWORK_PRESETS
from simulation_engine.meteor_center.params import (
    ADVANCED_DEFAULTS,
    PARAMETERS,
    ScenarioError,
    preset_catalog,
)
from simulation_engine.meteor_center.resources import RESOURCES, RESOURCE_BY_KEY, probe_resources, registry_payload

from ..database import get_db
from ..models import ExternalResourceProbe, Report, SimulationRun, User
from ..reporting import generate_simulation_report
from ..schemas import SimulationCenterRunRequest, SimulationResourceProbeRequest
from ..security import audit, current_user, enforce_write_rate
from ..serializers import row_dict

router = APIRouter(prefix="/simulation-center", tags=["simulation center"])


def _config_hash(payload: SimulationCenterRunRequest) -> str:
    body = {
        "scenario_type": payload.scenario_type,
        "params": payload.params,
        "advanced": payload.advanced,
        "earthquake": payload.earthquake,
        "stations": payload.stations,
        "seed": payload.seed,
    }
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def _finite(value: Any) -> Any:
    """Replace non-finite floats with None so JSON serialization is valid."""
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {key: _finite(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_finite(item) for item in value]
    return value


def _run_summary(result: dict[str, Any], runtime_ms: float) -> dict[str, Any]:
    truth = result.get("ground_truth") or {}
    localization = result.get("localization") or {}
    classification = result.get("classification") or {}
    infrasound = result.get("infrasound") or {}
    seismic = result.get("seismic") or {}
    network = result.get("network") or {}
    return {
        "runtime_ms": round(runtime_ms, 2),
        "ground_truth": {
            "event_type": truth.get("event_type"),
            "latitude": truth.get("latitude"),
            "longitude": truth.get("longitude"),
            "altitude_km": truth.get("altitude_km"),
            "depth_km": truth.get("depth_km"),
            "utc": truth.get("utc"),
            "total_deposited_energy_j": truth.get("total_deposited_energy_j"),
        },
        "localization": {
            "status": localization.get("status"),
            "modality": localization.get("modality"),
            "estimate": localization.get("estimate"),
            "errors": localization.get("errors"),
            "uncertainty": localization.get("uncertainty"),
            "confidence": localization.get("confidence"),
        },
        "classification": {
            "label": classification.get("label"),
            "confidence": classification.get("confidence"),
            "detection_confidence": classification.get("detection_confidence"),
            "data_quality": classification.get("data_quality"),
            "probabilities": classification.get("probabilities"),
        },
        "detections": {
            "infrasound_stations": (infrasound.get("summary") or {}).get("station_count"),
            "infrasound_detected": (infrasound.get("summary") or {}).get("detected_count"),
            "seismic_stations": (seismic.get("summary") or {}).get("station_count"),
            "seismic_detected": (seismic.get("summary") or {}).get("detected_count"),
        },
        "network": {
            "preset": network.get("preset"),
            "station_count": network.get("station_count"),
            "infrasound_station_count": network.get("infrasound_station_count"),
            "seismic_station_count": network.get("seismic_station_count"),
        },
        "charts": [chart.get("title") for chart in (result.get("charts") or [])],
        "timeline_events": len(result.get("timeline") or []),
    }


def _persist_run(
    db: Session,
    payload: SimulationCenterRunRequest,
    result: dict[str, Any],
    runtime_ms: float,
    user: User,
    name: str | None = None,
) -> SimulationRun:
    safe_result = _finite(jsonable_encoder(result))
    run = SimulationRun(
        name=(name or payload.name or f"{payload.scenario_type.title()} scenario")[:240],
        scenario_type=payload.scenario_type,
        seed=payload.seed,
        config_hash=_config_hash(payload),
        status="completed",
        parameters=safe_result.get("scenario", {}).get("params", {}),
        advanced=safe_result.get("scenario", {}).get("advanced", {}),
        earthquake=payload.earthquake,
        summary=_run_summary(safe_result, runtime_ms),
        result=safe_result,
        provenance=safe_result.get("provenance", {}),
        runtime_ms=round(runtime_ms, 2),
        engine_version=MODEL_VERSION,
        is_synthetic=True,
        created_by=user.email,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def _run_detail(run: SimulationRun, include_result: bool = True) -> dict[str, Any]:
    payload = row_dict(run, exclude=set() if include_result else {"result"})
    payload["provenance_label"] = PROVENANCE_LABEL
    return payload


@router.get("/config")
def simulation_config() -> dict[str, Any]:
    return {
        "model_version": MODEL_VERSION,
        "provenance": {
            "label": PROVENANCE_LABEL,
            "note": "All simulation-center runs are SYNTHETIC_SIMULATION. They are not observations or forecasts.",
        },
        "scenario_types": SCENARIO_TYPES,
        "parameter_count": len(PARAMETERS),
        "parameters": PARAMETERS,
        "advanced_defaults": ADVANCED_DEFAULTS,
        "network_presets": NETWORK_PRESETS,
        "presets": preset_catalog(),
        "capabilities": [
            "24-parameter atmospheric entry and airburst scenario",
            "RK4 entry, ablation, fragmentation and energy deposition",
            "virtual infrasound and seismic station network",
            "independent arrival-time localization with bootstrap uncertainty",
            "physically gated airburst seismic coupling",
            "earthquake and background-noise comparison scenarios",
            "evidence-based classification with separated confidence metrics",
            "charts, timeline, PDF report and JSON export",
        ],
        "limitations": [
            "Reduced-order physics; not an impact-hazard or operational warning model.",
            "All virtual stations and waveforms are synthetic.",
            "No external observational dataset is merged into a simulation.",
        ],
    }


@router.post("/run")
async def execute_run(
    payload: SimulationCenterRunRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict[str, Any]:
    enforce_write_rate(request)
    started = time.perf_counter()
    try:
        result = await run_in_threadpool(
            run_simulation,
            payload.params,
            payload.scenario_type,
            payload.advanced,
            payload.seed,
            payload.name,
            payload.stations,
            payload.earthquake,
        )
    except ScenarioError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - engine failure is explicit, never replaced with fake data
        raise HTTPException(
            status_code=500,
            detail=f"Simulation failed: {type(exc).__name__}: {exc}",
        ) from exc
    runtime_ms = (time.perf_counter() - started) * 1000.0
    run = _persist_run(db, payload, result, runtime_ms, user)
    audit(db, user, "simulation_run", run.run_code, {"scenario_type": run.scenario_type, "seed": run.seed})
    return {
        "run_id": run.id,
        "run_code": run.run_code,
        "runtime_ms": run.runtime_ms,
        "config_hash": run.config_hash,
        "run": _run_detail(run, include_result=False),
        "result": run.result,
    }


@router.get("/runs")
def list_runs(
    scenario_type: str | None = Query(default=None),
    search: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    statement = select(SimulationRun).order_by(SimulationRun.created_at.desc(), SimulationRun.id.desc())
    if scenario_type:
        if scenario_type not in SCENARIO_TYPES:
            raise HTTPException(status_code=422, detail=f"scenario_type must be one of {SCENARIO_TYPES}")
        statement = statement.where(SimulationRun.scenario_type == scenario_type)
    if search:
        pattern = f"%{search.strip()}%"
        statement = statement.where(or_(SimulationRun.name.ilike(pattern), SimulationRun.run_code.ilike(pattern)))
    runs = db.scalars(statement.limit(limit)).all()
    total = int(db.scalar(select(func.count()).select_from(SimulationRun)) or 0)
    return {
        "items": [_run_detail(run, include_result=False) for run in runs],
        "total": total,
        "returned": len(runs),
        "provenance": PROVENANCE_LABEL,
    }


@router.get("/runs/{run_id}")
def get_run(run_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    run = db.get(SimulationRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Simulation run not found")
    return {"run": _run_detail(run, include_result=True)}


@router.post("/runs/{run_id}/reproduce")
async def reproduce_run(
    run_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict[str, Any]:
    enforce_write_rate(request)
    original = db.get(SimulationRun, run_id)
    if original is None:
        raise HTTPException(status_code=404, detail="Simulation run not found")
    payload = SimulationCenterRunRequest(
        scenario_type=original.scenario_type,  # type: ignore[arg-type]
        name=f"{original.name} (reproduced)"[:240],
        params=original.parameters or {},
        advanced=original.advanced or {},
        earthquake=original.earthquake,
        seed=original.seed,
    )
    started = time.perf_counter()
    try:
        result = await run_in_threadpool(
            run_simulation,
            payload.params,
            payload.scenario_type,
            payload.advanced,
            payload.seed,
            payload.name,
            None,
            payload.earthquake,
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Reproduction failed: {type(exc).__name__}: {exc}") from exc
    runtime_ms = (time.perf_counter() - started) * 1000.0
    run = _persist_run(db, payload, result, runtime_ms, user, name=payload.name)
    audit(db, user, "simulation_reproduce", run.run_code, {"source_run": original.run_code})
    return {
        "run_id": run.id,
        "run_code": run.run_code,
        "source_run_code": original.run_code,
        "runtime_ms": run.runtime_ms,
        "run": _run_detail(run, include_result=False),
        "result": run.result,
    }


@router.delete("/runs/{run_id}")
def delete_run(
    run_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict[str, Any]:
    enforce_write_rate(request)
    run = db.get(SimulationRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Simulation run not found")
    code = run.run_code
    db.delete(run)
    db.commit()
    audit(db, user, "simulation_delete", code, {})
    return {"deleted": True, "run_code": code}


@router.get("/runs/{run_id}/export")
def export_run(run_id: int, db: Session = Depends(get_db)) -> JSONResponse:
    run = db.get(SimulationRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Simulation run not found")
    payload = {
        "run": _run_detail(run, include_result=True),
        "provenance": {"label": PROVENANCE_LABEL, "synthetic": True},
        "model_version": MODEL_VERSION,
    }
    body = json.dumps(payload, indent=2, default=str)
    return JSONResponse(
        content=json.loads(body),
        headers={"Content-Disposition": f'attachment; filename="{run.run_code}.json"'},
    )


@router.post("/runs/{run_id}/report")
async def create_report(
    run_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    enforce_write_rate(request)
    run = db.get(SimulationRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Simulation run not found")
    title = f"Simulation report: {run.name}"
    try:
        path: Path = await run_in_threadpool(generate_simulation_report, db, run, title)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Report generation failed: {type(exc).__name__}: {exc}") from exc
    report = Report(
        title=title[:240],
        report_type="simulation_run",
        subject_id=run.run_code,
        file_path=str(path),
        format="pdf",
        summary={
            "scenario_type": run.scenario_type,
            "seed": run.seed,
            "provenance": PROVENANCE_LABEL,
            "classification": (run.summary or {}).get("classification", {}),
        },
        created_by=user.email,
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    audit(db, user, "simulation_report", run.run_code, {"report_id": report.id})
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=f"{run.run_code}_simulation_report.pdf",
    )


@router.get("/compare")
def compare_runs(
    run_ids: str | None = Query(default=None, description="Comma-separated run IDs"),
    limit: int = Query(default=6, ge=2, le=20),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    runs: list[SimulationRun] = []
    if run_ids:
        try:
            ids = [int(value) for value in run_ids.split(",") if value.strip()]
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="run_ids must be a comma-separated list of integers") from exc
        if not ids:
            raise HTTPException(status_code=422, detail="run_ids was empty")
        runs = list(db.scalars(select(SimulationRun).where(SimulationRun.id.in_(ids))).all())
        order = {value: index for index, value in enumerate(ids)}
        runs.sort(key=lambda item: order.get(item.id, 9999))
    else:
        runs = list(
            db.scalars(select(SimulationRun).order_by(SimulationRun.created_at.desc()).limit(limit)).all()
        )
    if len(runs) < 2:
        return {"items": [], "count": len(runs), "note": "At least two stored runs are required for a comparison."}
    rows = []
    for run in runs:
        summary = run.summary or {}
        localization = summary.get("localization") or {}
        errors = localization.get("errors") or {}
        uncertainty = localization.get("uncertainty") or {}
        classification = summary.get("classification") or {}
        truth = summary.get("ground_truth") or {}
        detections = summary.get("detections") or {}
        rows.append(
            {
                "run_id": run.id,
                "run_code": run.run_code,
                "name": run.name,
                "scenario_type": run.scenario_type,
                "seed": run.seed,
                "created_at": run.created_at.isoformat() if run.created_at else None,
                "event_type": truth.get("event_type"),
                "latitude": truth.get("latitude"),
                "longitude": truth.get("longitude"),
                "altitude_km": truth.get("altitude_km"),
                "deposited_energy_j": truth.get("total_deposited_energy_j"),
                "localization_status": localization.get("status"),
                "localization_error_km": errors.get("horizontal_error_km"),
                "localization_time_error_s": errors.get("time_error_s"),
                "localization_95pct_km": uncertainty.get("horizontal_95pct_km"),
                "localization_confidence": localization.get("confidence"),
                "classification": classification.get("label"),
                "classification_confidence": classification.get("confidence"),
                "infrasound_detected": detections.get("infrasound_detected"),
                "seismic_detected": detections.get("seismic_detected"),
                "runtime_ms": summary.get("runtime_ms"),
            }
        )
    return {
        "items": rows,
        "count": len(rows),
        "provenance": PROVENANCE_LABEL,
        "note": "Comparison of synthetic scenarios. It is not a validation against real events.",
    }


@router.get("/resources")
def list_resources(db: Session = Depends(get_db)) -> dict[str, Any]:
    probes = db.scalars(
        select(ExternalResourceProbe).order_by(ExternalResourceProbe.checked_at.desc(), ExternalResourceProbe.id.desc())
    ).all()
    latest: dict[str, dict[str, Any]] = {}
    for probe in probes:
        if probe.resource_key not in latest:
            latest[probe.resource_key] = row_dict(probe)
    items = []
    for resource in RESOURCES:
        items.append({**resource, "latest_probe": latest.get(resource["key"])})
    payload = registry_payload()
    payload["items"] = items
    payload["probed_resources"] = len(latest)
    payload["latest_probe_at"] = max((item["checked_at"] for item in latest.values()), default=None)
    return payload


@router.post("/resources/probe")
async def run_resource_probe(
    payload: SimulationResourceProbeRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict[str, Any]:
    enforce_write_rate(request)
    try:
        results = await run_in_threadpool(probe_resources, payload.resource_keys)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Resource probe failed: {type(exc).__name__}: {exc}") from exc
    stored = []
    for item in results:
        probe = ExternalResourceProbe(
            resource_key=item["resource_key"],
            name=item["name"],
            url=item["url"],
            reachable=bool(item["reachable"]),
            status_code=item.get("status_code"),
            content_type=str(item.get("content_type") or "")[:160],
            content_bytes=item.get("content_bytes"),
            latency_ms=float(item.get("latency_ms") or 0.0),
            access_status=str(item.get("access_status") or "unknown")[:48],
            data_available=bool(item.get("data_available")),
            tls_verified=bool(item.get("tls_verified", True)),
            detail=item.get("detail") or {},
            error=str(item.get("error") or ""),
        )
        db.add(probe)
        stored.append(probe)
    db.commit()
    audit(db, user, "resource_probe", "simulation-center", {"count": len(stored)})
    for probe in stored:
        db.refresh(probe)
    return {
        "items": [row_dict(probe) for probe in stored],
        "count": len(stored),
        "provenance": "REAL_OBSERVATION at the metadata/reachability level; no observational dataset was ingested.",
    }


@router.get("/resources/{resource_key}/history")
def resource_history(
    resource_key: str,
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if resource_key not in RESOURCE_BY_KEY:
        raise HTTPException(status_code=404, detail="Unknown resource key")
    probes = db.scalars(
        select(ExternalResourceProbe)
        .where(ExternalResourceProbe.resource_key == resource_key)
        .order_by(ExternalResourceProbe.checked_at.desc())
        .limit(limit)
    ).all()
    return {"resource": RESOURCE_BY_KEY[resource_key], "items": [row_dict(probe) for probe in probes]}
