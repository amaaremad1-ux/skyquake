from __future__ import annotations

from statistics import median
from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from machine_learning.drift import compare_benchmark_populations

from ..database import get_db
from ..models import BenchmarkRun, DriftAlert, User
from ..schemas import ModelDriftRequest
from ..security import audit, current_user, enforce_write_rate

router = APIRouter(prefix="/monitoring", tags=["model monitoring"])


def _extract_metrics(run: BenchmarkRun) -> dict[str, Any]:
    metrics = run.metrics or {}
    primary = metrics.get("primary_model") or {}
    primary_metrics = primary.get("metrics") or {}
    calibration = metrics.get("calibration") or {}
    calibrated = calibration.get("calibrated_test_metrics") or {}
    uncalibrated = calibration.get("uncalibrated_test_metrics") or {}
    leakage = metrics.get("leakage_audit") or {}
    return {
        "run_id": run.id,
        "run_code": run.run_code,
        "name": run.name,
        "seed": run.seed,
        "status": run.status,
        "synthetic": run.synthetic,
        "dataset_hash": run.dataset_hash,
        "created_at": run.created_at.isoformat() if run.created_at else None,
        "primary_model": primary.get("model"),
        "accuracy": primary_metrics.get("accuracy"),
        "macro_f1": primary_metrics.get("f1_macro"),
        "ece_raw": primary_metrics.get("ece"),
        "calibration_temperature": calibration.get("temperature"),
        "ece_calibrated": calibrated.get("ece"),
        "brier_calibrated": calibrated.get("brier_multiclass"),
        "mean_calibrated_confidence": calibrated.get("mean_confidence"),
        "confidence_accuracy_gap": calibrated.get("confidence_accuracy_gap"),
        "calibration_available": bool(calibration),
        "leakage_passed": leakage.get("passed"),
        "leakage_status": leakage.get("status"),
        "n_test": ((metrics.get("dataset") or {}).get("n_test")),
        "data_class": metrics.get("data_class"),
    }


@router.get("/benchmark-history")
def benchmark_history(db: Session = Depends(get_db)) -> dict:
    runs = db.scalars(select(BenchmarkRun).order_by(BenchmarkRun.created_at.asc(), BenchmarkRun.id.asc())).all()
    history = [_extract_metrics(run) for run in runs]
    completed = [item for item in history if item["status"] == "completed" and item["macro_f1"] is not None]
    alerts: list[dict[str, Any]] = []
    trend = None
    if len(completed) >= 2:
        latest = completed[-1]
        previous = completed[:-1]
        baseline = float(median(item["macro_f1"] for item in previous))
        delta = float(latest["macro_f1"]) - baseline
        trend = {
            "baseline_median_macro_f1": round(baseline, 4),
            "latest_macro_f1": latest["macro_f1"],
            "delta": round(delta, 4),
            "runs_considered": len(history),
            "completed_runs_considered": len(completed),
        }
        if delta <= -0.05:
            alerts.append({
                "severity": "warning",
                "metric": "macro_f1",
                "message": (
                    f"Latest synthetic benchmark macro-F1 ({latest['macro_f1']}) is {abs(delta):.3f} below "
                    "the median of previous runs. Investigate configuration, data generation and model code."
                ),
            })
        latest_ece = latest.get("ece_calibrated")
        previous_ece = [item.get("ece_calibrated") for item in previous if item.get("ece_calibrated") is not None]
        if latest_ece is not None and previous_ece:
            ece_baseline = float(median(previous_ece))
            if latest_ece - ece_baseline >= 0.05:
                alerts.append({
                    "severity": "warning",
                    "metric": "calibration_ece",
                    "message": (
                        f"Calibrated ECE rose from a median of {ece_baseline:.3f} to {latest_ece:.3f}. "
                        "Review calibration split size and model probability outputs."
                    ),
                })
    if not alerts:
        alerts.append({
            "severity": "info",
            "metric": "status",
            "message": "No configured benchmark metric-degradation threshold was crossed in stored runs.",
        })
    return {
        "history": history,
        "trend": trend,
        "alerts": alerts,
        "monitoring_scope": "Stored synthetic benchmark runs. This is not monitoring of a production classifier fed by live sensors.",
        "criteria": {
            "macro_f1_degradation_warning": 0.05,
            "calibrated_ece_increase_warning": 0.05,
            "baseline": "median of previous completed runs",
            "minimum_runs_for_trend": 2,
        },
    }


@router.get("/overview")
def monitoring_overview(db: Session = Depends(get_db)) -> dict:
    runs = db.scalars(select(BenchmarkRun).order_by(BenchmarkRun.created_at.desc(), BenchmarkRun.id.desc())).all()
    latest = _extract_metrics(runs[0]) if runs else None
    completed = [run for run in runs if run.status == "completed"]
    latest_card = None
    latest_leakage = None
    latest_calibration = None
    if completed:
        metrics = completed[0].metrics or {}
        latest_card = metrics.get("model_card")
        latest_leakage = metrics.get("leakage_audit")
        latest_calibration = metrics.get("calibration")
    drift_alerts = db.scalars(select(DriftAlert).where(DriftAlert.acknowledged.is_(False))).all()
    return {
        "latest_benchmark": latest,
        "model_card": latest_card,
        "leakage_audit": latest_leakage,
        "calibration": latest_calibration,
        "sensor_drift": {
            "open_alerts": len(drift_alerts),
            "critical": sum(1 for alert in drift_alerts if alert.severity == "critical"),
            "warning": sum(1 for alert in drift_alerts if alert.severity == "warning"),
            "alerts": [
                {
                    "id": alert.id,
                    "metric": alert.metric,
                    "severity": alert.severity,
                    "z_score": alert.z_score,
                    "message": alert.message,
                    "synthetic": alert.message.startswith("SYNTHETIC"),
                }
                for alert in drift_alerts[:10]
            ],
            "method": "z-score drift detection over measured sensor-health series; seeded demonstration alerts are labeled SYNTHETIC.",
        },
        "benchmark_runs": len(runs),
        "notice": (
            "Model monitoring is limited to stored synthetic benchmark artifacts and measured sensor-health series. "
            "No live production model or fake telemetry is presented."
        ),
    }


@router.post("/feature-drift")
async def feature_drift(
    payload: ModelDriftRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    enforce_write_rate(request)
    result = await run_in_threadpool(
        compare_benchmark_populations,
        reference_seed=payload.reference_seed,
        current_seed=payload.current_seed,
        n_events=payload.n_events,
        reference_missing_modality_rate=payload.reference_missing_modality_rate,
        current_missing_modality_rate=payload.current_missing_modality_rate,
        reference_label_noise_rate=payload.reference_label_noise_rate,
        current_label_noise_rate=payload.current_label_noise_rate,
    )
    audit(db, user, "monitoring.feature_drift", "synthetic_benchmark", result["summary"])
    db.commit()
    return {
        "drift": result,
        "notice": "Both populations are synthetic. This measures benchmark-generator and pipeline drift, not real sensor drift.",
    }
