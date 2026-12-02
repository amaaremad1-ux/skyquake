from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..api_utils import get_or_404, sensor_dict, station_dict
from ..database import get_db
from ..models import (
    DriftAlert,
    FailureRecord,
    Observation,
    Sensor,
    SensorCalibration,
    SensorHealth,
    Station,
    User,
)
from ..schemas import SensorCreate, SensorHealthCreate, StationCreate, StationUpdate
from ..security import audit, current_user, enforce_write_rate, write_access
from ..serializers import row_dict

router = APIRouter(tags=["network"])


@router.get("/stations")
def list_stations(
    q: str | None = None,
    modality: str | None = None,
    synthetic: bool | None = None,
    status: str | None = None,
    include_sensors: bool = True,
    db: Session = Depends(get_db),
) -> dict:
    query = select(Station)
    if q:
        pattern = f"%{q}%"
        query = query.where(or_(Station.name.ilike(pattern), Station.station_code.ilike(pattern), Station.country.ilike(pattern)))
    if modality:
        query = query.where(Station.modalities.like(f'%"{modality}"%'))
    if synthetic is not None:
        query = query.where(Station.is_synthetic.is_(synthetic))
    if status:
        query = query.where(Station.status == status)
    rows = db.scalars(query.order_by(Station.station_code)).all()
    items = []
    counts = dict(
        db.execute(select(Observation.station_id, func.count(Observation.id)).group_by(Observation.station_id)).all()
    )
    for station in rows:
        data = station_dict(db, station, include_sensors=include_sensors)
        data["observation_count"] = int(counts.get(station.id, 0))
        data["provenance_label"] = "SYNTHETIC" if station.is_synthetic else "REAL/PUBLIC METADATA"
        items.append(data)
    return {
        "items": items,
        "total": len(items),
        "counts": {
            "real_metadata": sum(1 for station in rows if not station.is_synthetic),
            "synthetic": sum(1 for station in rows if station.is_synthetic),
            "active": sum(1 for station in rows if station.status == "active"),
        },
        "note": "Station coordinates are metadata. A real station entry does not imply that SKYQUAKE ingests its raw data.",
    }


@router.post("/stations", status_code=201)
def create_station(
    payload: StationCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(write_access),
) -> dict:
    enforce_write_rate(request)
    if db.scalar(select(Station).where(Station.station_code == payload.station_code)):
        raise HTTPException(status_code=409, detail="Station code already exists")
    station = Station(**payload.model_dump())
    db.add(station)
    db.flush()
    audit(db, user, "station.created", station.station_code, {"synthetic": station.is_synthetic})
    db.commit()
    return {"station": station_dict(db, station)}


@router.get("/stations/{station_id}")
def get_station(station_id: int, db: Session = Depends(get_db)) -> dict:
    station = get_or_404(db, Station, station_id, "Station")
    sensors = db.scalars(select(Sensor).where(Sensor.station_id == station.id).order_by(Sensor.sensor_code)).all()
    observations = db.scalars(
        select(Observation).where(Observation.station_id == station.id).order_by(Observation.observed_at.desc()).limit(25)
    ).all()
    return {
        "station": station_dict(db, station, include_sensors=False),
        "sensors": [sensor_dict(sensor, station) for sensor in sensors],
        "recent_observations": [row_dict(obs) for obs in observations],
        "observation_total": int(
            db.scalar(select(func.count()).select_from(Observation).where(Observation.station_id == station.id)) or 0
        ),
    }


@router.patch("/stations/{station_id}")
def update_station(
    station_id: int,
    payload: StationUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(write_access),
) -> dict:
    enforce_write_rate(request)
    station = get_or_404(db, Station, station_id, "Station")
    changes = payload.model_dump(exclude_none=True)
    for key, value in changes.items():
        setattr(station, key, value)
    audit(db, user, "station.updated", station.station_code, changes)
    db.commit()
    return {"station": station_dict(db, station)}


@router.delete("/stations/{station_id}")
def delete_station(
    station_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(write_access),
) -> dict:
    station = get_or_404(db, Station, station_id, "Station")
    linked = int(db.scalar(select(func.count()).select_from(Observation).where(Observation.station_id == station.id)) or 0)
    if linked and user.role != "administrator":
        raise HTTPException(status_code=409, detail=f"Station has {linked} linked observations; only an administrator may remove it")
    code = station.station_code
    db.delete(station)
    audit(db, user, "station.deleted", code, {"linked_observations": linked})
    db.commit()
    return {"deleted": True, "station_code": code, "linked_observations_orphaned": linked}


@router.get("/stations/{station_id}/sensors")
def station_sensors(station_id: int, db: Session = Depends(get_db)) -> dict:
    station = get_or_404(db, Station, station_id, "Station")
    rows = db.scalars(select(Sensor).where(Sensor.station_id == station.id).order_by(Sensor.sensor_code)).all()
    return {"items": [sensor_dict(row, station) for row in rows], "total": len(rows)}


@router.post("/stations/{station_id}/sensors", status_code=201)
def create_sensor(
    station_id: int,
    payload: SensorCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(write_access),
) -> dict:
    enforce_write_rate(request)
    station = get_or_404(db, Station, station_id, "Station")
    if payload.station_id != station.id:
        raise HTTPException(status_code=422, detail="station_id in body must match the route station")
    if db.scalar(select(Sensor).where(Sensor.station_id == station.id, Sensor.sensor_code == payload.sensor_code)):
        raise HTTPException(status_code=409, detail="Sensor code already exists for this station")
    sensor = Sensor(**payload.model_dump())
    db.add(sensor)
    db.flush()
    audit(db, user, "sensor.created", f"{station.station_code}/{sensor.sensor_code}", {})
    db.commit()
    return {"sensor": sensor_dict(sensor, station)}


@router.get("/sensors")
def list_sensors(
    station_id: int | None = None,
    sensor_type: str | None = None,
    status: str | None = None,
    synthetic: bool | None = None,
    db: Session = Depends(get_db),
) -> dict:
    query = select(Sensor)
    if station_id:
        query = query.where(Sensor.station_id == station_id)
    if sensor_type:
        query = query.where(Sensor.sensor_type == sensor_type)
    if status:
        query = query.where(Sensor.status == status)
    if synthetic is not None:
        query = query.where(Sensor.is_synthetic.is_(synthetic))
    rows = db.scalars(query.order_by(Sensor.sensor_code)).all()
    items = []
    for row in rows:
        station = db.get(Station, row.station_id)
        items.append(sensor_dict(row, station))
    return {"items": items, "total": len(items)}


@router.get("/sensors/health")
def aggregate_sensor_health(
    limit: int = Query(default=200, ge=1, le=2000),
    db: Session = Depends(get_db),
) -> dict:
    """Recent health records across all sensors, newest first.

    Declared before /sensors/{sensor_id} so the literal path is not parsed as an id.
    """
    rows = db.scalars(
        select(SensorHealth).order_by(SensorHealth.recorded_at.desc(), SensorHealth.id.desc()).limit(limit)
    ).all()
    sensors = {sensor.id: sensor for sensor in db.scalars(select(Sensor)).all()}
    items = []
    for row in rows:
        data = row_dict(row)
        sensor = sensors.get(row.sensor_id)
        data["sensor_code"] = sensor.sensor_code if sensor else None
        data["sensor_type"] = sensor.sensor_type if sensor else None
        data["station_id"] = sensor.station_id if sensor else None
        items.append(data)
    return {
        "items": items,
        "total": len(items),
        "note": "Measured health records. Records sourced from seeded demonstration data are labeled synthetic where applicable.",
    }


@router.get("/sensors/{sensor_id}")
def get_sensor(sensor_id: int, db: Session = Depends(get_db)) -> dict:
    sensor = get_or_404(db, Sensor, sensor_id, "Sensor")
    station = db.get(Station, sensor.station_id)
    health = db.scalars(
        select(SensorHealth).where(SensorHealth.sensor_id == sensor.id).order_by(SensorHealth.recorded_at.desc()).limit(24)
    ).all()
    calibrations = db.scalars(
        select(SensorCalibration).where(SensorCalibration.sensor_id == sensor.id).order_by(SensorCalibration.performed_at.desc())
    ).all()
    return {
        "sensor": sensor_dict(sensor, station),
        "health": [row_dict(row) for row in health],
        "calibrations": [row_dict(row) for row in calibrations],
    }


@router.patch("/sensors/{sensor_id}")
def update_sensor(
    sensor_id: int,
    payload: dict,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(write_access),
) -> dict:
    enforce_write_rate(request)
    sensor = get_or_404(db, Sensor, sensor_id, "Sensor")
    allowed = {"status", "calibration_factor", "calibration_uncertainty_pct", "metadata_json", "model", "manufacturer"}
    changes = {key: value for key, value in payload.items() if key in allowed}
    if not changes:
        raise HTTPException(status_code=422, detail=f"No editable fields supplied. Supported: {sorted(allowed)}")
    for key, value in changes.items():
        setattr(sensor, key, value)
    audit(db, user, "sensor.updated", sensor.sensor_code, changes)
    db.commit()
    return {"sensor": sensor_dict(sensor, db.get(Station, sensor.station_id))}


@router.post("/sensors/{sensor_id}/health", status_code=201)
def record_health(
    sensor_id: int,
    payload: SensorHealthCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(write_access),
) -> dict:
    enforce_write_rate(request)
    sensor = get_or_404(db, Sensor, sensor_id, "Sensor")
    row = SensorHealth(sensor_id=sensor.id, **payload.model_dump())
    db.add(row)
    if payload.status == "critical":
        sensor.status = "degraded"
    elif payload.status == "offline":
        sensor.status = "offline"
    elif payload.status == "ok" and sensor.status in {"degraded", "offline"}:
        sensor.status = "online"
    audit(db, user, "sensor.health_recorded", sensor.sensor_code, {"status": payload.status})
    db.commit()
    return {"health": row_dict(row), "sensor_status": sensor.status}


@router.get("/sensors/{sensor_id}/health")
def sensor_health(sensor_id: int, limit: int = Query(default=50, ge=1, le=500), db: Session = Depends(get_db)) -> dict:
    get_or_404(db, Sensor, sensor_id, "Sensor")
    rows = db.scalars(
        select(SensorHealth).where(SensorHealth.sensor_id == sensor_id).order_by(SensorHealth.recorded_at.desc()).limit(limit)
    ).all()
    return {"items": [row_dict(row) for row in rows], "total": len(rows)}


@router.post("/sensors/{sensor_id}/calibrations", status_code=201)
def calibrate_sensor(
    sensor_id: int,
    payload: dict,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(write_access),
) -> dict:
    enforce_write_rate(request)
    sensor = get_or_404(db, Sensor, sensor_id, "Sensor")
    factor = float(payload.get("factor", 1.0))
    if factor <= 0:
        raise HTTPException(status_code=422, detail="Calibration factor must be positive")
    uncertainty = float(payload.get("uncertainty_pct", sensor.calibration_uncertainty_pct))
    if not 0 <= uncertainty <= 100:
        raise HTTPException(status_code=422, detail="Uncertainty must be between 0 and 100 percent")
    reference = str(payload.get("reference", "manual calibration entry"))[:160]
    notes = str(payload.get("notes", ""))[:4000]
    row = SensorCalibration(
        sensor_id=sensor.id,
        factor=factor,
        reference=reference,
        uncertainty_pct=uncertainty,
        notes=notes,
    )
    db.add(row)
    sensor.calibration_factor = factor
    sensor.calibration_uncertainty_pct = uncertainty
    sensor.calibration_date = datetime.now(timezone.utc)
    audit(db, user, "sensor.calibrated", sensor.sensor_code, {"factor": factor, "uncertainty_pct": uncertainty})
    db.commit()
    return {"calibration": row_dict(row), "sensor": sensor_dict(sensor, db.get(Station, sensor.station_id))}


@router.get("/sensors/{sensor_id}/calibrations")
def sensor_calibrations(sensor_id: int, db: Session = Depends(get_db)) -> dict:
    get_or_404(db, Sensor, sensor_id, "Sensor")
    rows = db.scalars(
        select(SensorCalibration).where(SensorCalibration.sensor_id == sensor_id).order_by(SensorCalibration.performed_at.desc())
    ).all()
    return {"items": [row_dict(row) for row in rows], "total": len(rows)}


operations = APIRouter(prefix="/operations", tags=["operations"])


@operations.get("/failures")
def failures(category: str | None = None, db: Session = Depends(get_db)) -> dict:
    query = select(FailureRecord)
    if category:
        query = query.where(FailureRecord.category == category)
    rows = db.scalars(query.order_by(FailureRecord.created_at.desc())).all()
    return {
        "items": [row_dict(row) for row in rows],
        "total": len(rows),
        "notice": "Failure records explain known or injected failure modes; only records with is_synthetic=false describe observed local incidents.",
    }


@operations.get("/drift")
def drift_alerts(acknowledged: bool | None = None, db: Session = Depends(get_db)) -> dict:
    query = select(DriftAlert)
    if acknowledged is not None:
        query = query.where(DriftAlert.acknowledged.is_(acknowledged))
    rows = db.scalars(query.order_by(DriftAlert.created_at.desc())).all()
    return {"items": [row_dict(row) for row in rows], "total": len(rows)}


@operations.post("/drift/{alert_id}/acknowledge")
def acknowledge_drift(
    alert_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(write_access),
) -> dict:
    enforce_write_rate(request)
    row = get_or_404(db, DriftAlert, alert_id, "Drift alert")
    row.acknowledged = True
    audit(db, user, "operations.drift_acknowledged", str(alert_id), {"metric": row.metric})
    db.commit()
    return {"alert": row_dict(row)}


@operations.post("/drift/evaluate")
def evaluate_drift(
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    """Evaluate measured sensor-health series; report without inventing observations."""
    sensors = db.scalars(select(Sensor)).all()
    created = []
    insufficient = []
    for sensor in sensors:
        rows = db.scalars(
            select(SensorHealth).where(SensorHealth.sensor_id == sensor.id).order_by(SensorHealth.recorded_at.desc()).limit(30)
        ).all()
        if len(rows) < 5:
            insufficient.append({"sensor_code": sensor.sensor_code, "records": len(rows)})
            continue
        for metric in ("clock_offset_ms", "latency_ms", "data_loss_pct"):
            values = [float(getattr(row, metric) or 0.0) for row in rows[1:]]
            current = float(getattr(rows[0], metric) or 0.0)
            mean = sum(values) / len(values)
            variance = sum((value - mean) ** 2 for value in values) / max(1, len(values) - 1)
            std = variance ** 0.5
            z = (current - mean) / std if std > 1e-9 else 0.0
            if abs(z) >= 3.0:
                alert = DriftAlert(
                    sensor_id=sensor.id,
                    metric=metric,
                    baseline_value=round(mean, 4),
                    current_value=round(current, 4),
                    z_score=round(z, 3),
                    severity="critical" if abs(z) >= 5 else "warning",
                    message=(
                        f"Measured {metric} on {sensor.sensor_code} differs from the recent baseline "
                        f"(z={z:.2f}); review the sensor and its timing chain."
                    ),
                )
                db.add(alert)
                created.append(row_dict(alert))
    audit(db, user, "operations.drift_evaluated", "sensor_health", {"alerts": len(created)})
    db.commit()
    return {
        "alerts_created": created,
        "insufficient_sensor_series": insufficient,
        "method": "z-score of latest measured health value against the previous records; |z| >= 3 flags drift",
        "notice": "No alert is generated from synthetic or fabricated telemetry. Populate sensor health records first.",
    }
