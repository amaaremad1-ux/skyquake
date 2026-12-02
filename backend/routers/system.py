from __future__ import annotations

import os
import platform
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import psutil
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from simulation_engine.labs import list_labs

from ..config import get_settings
from ..database import engine, get_db
from ..models import (
    AuditLog,
    BenchmarkRun,
    ClassificationResult,
    Competitor,
    Dataset,
    Event,
    Experiment,
    FailureRecord,
    ImportJob,
    Observation,
    Report,
    ResearchProject,
    Sensor,
    Station,
    User,
    Workflow,
)
from ..observability import data_dir_size
from ..security import require_roles
from ..serializers import row_dict

router = APIRouter(prefix="/system", tags=["system"])


def _count(db: Session, model) -> int:
    return int(db.scalar(select(func.count()).select_from(model)) or 0)


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    database_ok = True
    try:
        db.execute(select(1))
    except Exception:  # pragma: no cover - only on database outage
        database_ok = False
    return {
        "status": "ok" if database_ok else "degraded",
        "app": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
        "database": "ok" if database_ok else "unavailable",
        "time": datetime.now(timezone.utc).isoformat(),
        "synthetic_labs": len(list_labs()),
        "notice": "Scientific research platform. Every synthetic result is labeled; not an operational warning service.",
    }


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)) -> dict:
    real_events = int(db.scalar(select(func.count()).select_from(Event).where(Event.is_synthetic.is_(False))) or 0)
    synthetic_events = int(db.scalar(select(func.count()).select_from(Event).where(Event.is_synthetic.is_(True))) or 0)
    real_obs = int(db.scalar(select(func.count()).select_from(Observation).where(Observation.is_synthetic.is_(False))) or 0)
    synthetic_obs = int(db.scalar(select(func.count()).select_from(Observation).where(Observation.is_synthetic.is_(True))) or 0)
    real_stations = int(db.scalar(select(func.count()).select_from(Station).where(Station.is_synthetic.is_(False))) or 0)
    synthetic_stations = int(db.scalar(select(func.count()).select_from(Station).where(Station.is_synthetic.is_(True))) or 0)

    modality_rows = db.execute(
        select(Observation.modality, Observation.is_synthetic, func.count(Observation.id))
        .group_by(Observation.modality, Observation.is_synthetic)
        .order_by(Observation.modality)
    ).all()
    modality_map: dict[str, dict] = {}
    for modality, synthetic, count in modality_rows:
        entry = modality_map.setdefault(modality, {"modality": modality, "total": 0, "real": 0, "synthetic": 0})
        entry["total"] += int(count)
        entry["synthetic" if synthetic else "real"] += int(count)

    type_rows = db.execute(
        select(Event.event_type, func.count(Event.id)).group_by(Event.event_type).order_by(func.count(Event.id).desc())
    ).all()

    recent_events = db.scalars(select(Event).order_by(Event.origin_time.desc()).limit(8)).all()
    review_queue = db.scalars(
        select(Event)
        .where(Event.review_status.in_(["unreviewed", "needs_review", "in_review"]))
        .order_by(Event.uncertainty.desc(), Event.origin_time.desc())
        .limit(8)
    ).all()
    latest_benchmark = db.scalar(select(BenchmarkRun).order_by(BenchmarkRun.created_at.desc(), BenchmarkRun.id.desc()))
    latest_classifications = db.execute(
        select(ClassificationResult.label, func.count(ClassificationResult.id))
        .group_by(ClassificationResult.label)
        .order_by(func.count(ClassificationResult.id).desc())
    ).all()

    counts = {
        "events": _count(db, Event),
        "real_events": real_events,
        "synthetic_events": synthetic_events,
        "observations": _count(db, Observation),
        "real_observations": real_obs,
        "synthetic_observations": synthetic_obs,
        "stations": _count(db, Station),
        "real_stations": real_stations,
        "synthetic_stations": synthetic_stations,
        "sensors": _count(db, Sensor),
        "users": _count(db, User),
        "labs": len(list_labs()),
        "experiments": _count(db, Experiment),
        "benchmark_runs": _count(db, BenchmarkRun),
        "workflows": _count(db, Workflow),
        "datasets": _count(db, Dataset),
        "competitors": _count(db, Competitor),
        "reports": _count(db, Report),
        "research_projects": _count(db, ResearchProject),
        "import_jobs": _count(db, ImportJob),
        "failures": _count(db, FailureRecord),
    }

    benchmark_summary = None
    if latest_benchmark:
        metrics = latest_benchmark.metrics or {}
        experiments = metrics.get("experiments") or []
        primary = metrics.get("primary_model") or {}
        benchmark_summary = {
            "id": latest_benchmark.id,
            "run_code": latest_benchmark.run_code,
            "name": latest_benchmark.name,
            "created_at": latest_benchmark.created_at.isoformat() if latest_benchmark.created_at else None,
            "synthetic": latest_benchmark.synthetic,
            "dataset_events": (metrics.get("dataset") or {}).get("n_events"),
            "primary_model": primary.get("name") if isinstance(primary, dict) else None,
            "macro_f1": primary.get("macro_f1") if isinstance(primary, dict) else None,
            "experiment_count": len(experiments),
            "notice": "Synthetic event-level benchmark. Not evidence of real-world performance.",
        }

    return {
        "counts": counts,
        "provenance": {
            "real_event_records": real_events,
            "synthetic_event_records": synthetic_events,
            "real_observation_records": real_obs,
            "synthetic_observation_records": synthetic_obs,
            "real_station_metadata": real_stations,
            "synthetic_stations": synthetic_stations,
            "statement": (
                "Real and synthetic records are stored separately with explicit provenance fields. "
                "Real events are curated summary-table records, not raw waveform archives."
            ),
        },
        "modalities": sorted(modality_map.values(), key=lambda item: item["total"], reverse=True),
        "event_types": [{"event_type": name, "count": int(count)} for name, count in type_rows],
        "classification_labels": [{"label": label, "count": int(count)} for label, count in latest_classifications],
        "recent_events": [row_dict(event) for event in recent_events],
        "review_queue": [row_dict(event) for event in review_queue],
        "latest_benchmark": benchmark_summary,
        "honesty": {
            "synthetic_labs": True,
            "real_data": [
                "Zenodo 15868512 curated event summary tables (CC BY 4.0)",
                "Public station metadata context for ELFO and IU-ANMO",
                "On-demand connectors: NASA CNEOS, USGS, EarthScope/GEOFON FDSN, NOAA NWS, NOAA GLM",
            ],
            "not_claimed": [
                "No operational early-warning capability",
                "No calibrated real-world classifier performance",
                "No fabricated raw waveforms for real summary-table events",
            ],
        },
    }


@router.get("/performance")
def performance(request: Request, db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    process = psutil.Process(os.getpid())
    memory = process.memory_info()
    db_path = settings.database_url.replace("sqlite:///", "") if settings.database_url.startswith("sqlite") else ""
    db_size = Path(db_path).stat().st_size if db_path and Path(db_path).exists() else None
    disk = shutil.disk_usage(settings.data_dir)
    payload = {
        "process": {
            "pid": os.getpid(),
            "cpu_percent": process.cpu_percent(interval=None),
            "rss_mb": round(memory.rss / (1024 * 1024), 2),
            "vms_mb": round(memory.vms / (1024 * 1024), 2),
            "threads": process.num_threads(),
            "python": sys.version.split()[0],
        },
        "host": {
            "platform": platform.platform(),
            "cpu_count": psutil.cpu_count(logical=True),
            "load_percent": psutil.cpu_percent(interval=None),
            "memory_used_percent": psutil.virtual_memory().percent,
        },
        "storage": {
            "data_dir_bytes": data_dir_size(settings.data_dir),
            "database_bytes": db_size,
            "disk_total_bytes": disk.total,
            "disk_free_bytes": disk.free,
        },
        "request_metrics": request.app.state.metrics.snapshot(),
        "database": {
            "engine": engine.url.get_backend_name(),
            "events": _count(db, Event),
            "observations": _count(db, Observation),
            "experiments": _count(db, Experiment),
        },
        "measured": True,
        "note": "All values are measured from this local process and host; no synthetic telemetry is displayed.",
    }
    return payload


@router.get("/audit")
def audit_log(
    limit: int = Query(default=100, ge=1, le=500),
    action: str | None = None,
    db: Session = Depends(get_db),
    _=Depends(require_roles("administrator", "researcher", "reviewer")),
) -> dict:
    query = select(AuditLog)
    if action:
        query = query.where(AuditLog.action.ilike(f"%{action}%"))
    rows = db.scalars(query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(limit)).all()
    return {"items": [row_dict(row) for row in rows], "total": len(rows)}


@router.get("/limitations")
def limitations() -> dict:
    return {
        "scientific": [
            "Evidence-fusion outputs are transparent expert-rule heuristics, not calibrated posteriors.",
            "Detection scores are uncalibrated and must not be interpreted as probabilities of a meteor.",
            "The synthetic benchmark measures behavior on generated data only; it is not real-world validation.",
            "Geometric coverage is a distance model, not a probability of detection.",
            "Counterfactuals perturb decision-level evidence; they do not re-propagate waveforms.",
        ],
        "data": [
            "The bundled Zenodo dataset contains curated summary tables and a user guide, not raw waveforms.",
            "Real summary-table events deliberately have no substituted synthetic waveforms.",
            "Station metadata for ELFO is published context and should be re-verified before operational use.",
            "External connectors can fail, rate-limit or change schemas; errors are surfaced rather than replaced with data.",
            "NOAA GLM integration checks public bucket inventory and metadata; it does not ingest full products by default.",
        ],
        "operations": [
            "Authentication is local-development grade (SQLite users, HMAC tokens) and must be replaced for production.",
            "The rate limiter is in-process and not suitable for multi-worker deployments.",
            "Docker and PostgreSQL/PostGIS deployment definitions are provided but were not executed in this environment.",
        ],
    }
