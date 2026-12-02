from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from data_connectors import fdsn_station, metadata_sources, nasa_cneos, nws_weather, usgs
from data_connectors.base import ConnectorResult

from ..connector_registry import CONNECTORS, CONNECTOR_BY_KEY
from ..database import get_db
from ..models import Event, ImportJob, Station, User
from ..schemas import ConnectorTestRequest, DataImportRequest
from ..security import audit, current_user, enforce_write_rate, write_access
from ..serializers import row_dict

router = APIRouter(prefix="/connectors", tags=["data connectors"])


PLACEHOLDER = {
    "date_min": "",
    "date_max": "",
    "start_date": "",
    "end_date": "",
    "day": "",
}


def _clean_params(body: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in body.items() if value not in (None, "", *PLACEHOLDER.values())}


async def _dispatch(key: str, params: dict[str, Any]) -> ConnectorResult:
    if key == "nasa_cneos":
        return await nasa_cneos.fetch_fireballs(
            limit=int(params.get("limit", 10)),
            date_min=params.get("date_min") or None,
            date_max=params.get("date_max") or None,
        )
    if key == "usgs_earthquakes":
        return await usgs.fetch_earthquakes(
            limit=int(params.get("limit", 10)),
            start_date=params.get("start_date") or None,
            end_date=params.get("end_date") or None,
            min_magnitude=float(params["min_magnitude"]) if params.get("min_magnitude") not in (None, "") else None,
        )
    if key in {"earthscope_station", "geofon_station"}:
        service = "earthscope" if key == "earthscope_station" else "geofon"
        return await fdsn_station.fetch_station(
            service,
            str(params.get("network", "IU")),
            str(params.get("station", "ANMO")),
        )
    if key == "noaa_nws":
        return await nws_weather.fetch_weather_context(
            float(params.get("latitude", 44.1)),
            float(params.get("longitude", -121.8)),
        )
    if key == "goes_glm":
        return await metadata_sources.fetch_goes_glm_catalog(
            max_keys=int(params.get("max_keys", 5)),
            day=params.get("day") or None,
        )
    if key == "zenodo_wmpg":
        return await metadata_sources.fetch_zenodo_metadata()
    if key == "crossref_wmpg":
        return await metadata_sources.fetch_crossref_descriptor()
    raise ValueError(f"Unknown connector: {key}")


def _safe_code(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.:-]+", "-", value).strip("-")


def _import_cneos(db: Session, result: ConnectorResult) -> tuple[list[str], list[str]]:
    imported, skipped = [], []
    for record in result.records:
        try:
            origin = datetime.fromisoformat(record["date"])
            code = f"CNEOS-{origin.strftime('%Y%m%d-%H%M%S')}"
            if db.scalar(select(Event).where(Event.event_code == code)):
                skipped.append(code)
                continue
            energy = record.get("radiated_energy_kt_tnt")
            event = Event(
                event_code=code,
                title=f"CNEOS fireball {origin.strftime('%Y-%m-%d %H:%M:%S')} UTC",
                event_type="Fireball (CNEOS catalog)",
                status="catalogued",
                origin_time=origin,
                latitude=record.get("latitude"),
                longitude=record.get("longitude"),
                altitude_km=record.get("altitude_km"),
                energy_joules=float(energy) * 4.184e12 if energy is not None else None,
                summary=(
                    "NASA/JPL CNEOS catalog fireball detection. This record is real external catalog metadata; "
                    "no waveform, infrasound or local sensor measurement is implied."
                ),
                modalities=["satellite"],
                detection_score=0.0,
                classification_confidence=0.0,
                data_quality=0.0,
                uncertainty=1.0,
                review_status="external_catalog",
                is_synthetic=False,
                source="NASA/JPL CNEOS Fireball and Bolide Data API",
                source_url=record.get("source_url", "https://ssd-api.jpl.nasa.gov/fireball.api"),
                provenance={
                    "label": "REAL — external catalog metadata",
                    "source_key": "nasa_cneos",
                    "retrieved_at": record.get("retrieved_at"),
                    "license": record.get("license"),
                    "raw_fields": record.get("raw_fields"),
                    "velocity_km_s": record.get("velocity_km_s"),
                    "impact_energy_kt_tnt": record.get("impact_energy_kt_tnt"),
                    "waveform_imported": False,
                    "note": "CNEOS is a space-based fireball catalog, not a local sensor network.",
                },
            )
            db.add(event)
            imported.append(code)
        except (KeyError, TypeError, ValueError):
            continue
    db.flush()
    return imported, skipped


def _import_usgs(db: Session, result: ConnectorResult) -> tuple[list[str], list[str]]:
    imported, skipped = [], []
    for record in result.records:
        try:
            external_id = str(record.get("id") or "")
            if not external_id:
                continue
            code = _safe_code(f"USGS-{external_id}")[:64]
            if db.scalar(select(Event).where(Event.event_code == code)):
                skipped.append(code)
                continue
            origin = datetime.fromisoformat(record["origin_time"])
            event = Event(
                event_code=code,
                title=str(record.get("title") or f"USGS event {external_id}"),
                event_type="Earthquake-like (USGS catalog)",
                status="catalogued",
                origin_time=origin,
                latitude=record.get("latitude"),
                longitude=record.get("longitude"),
                depth_km=record.get("depth_km"),
                magnitude=record.get("magnitude"),
                summary=(
                    f"USGS catalog event. Place: {record.get('place') or 'not reported'}. "
                    "Imported as real external catalog metadata; no seismic waveform was downloaded."
                ),
                modalities=["seismic"],
                detection_score=0.0,
                classification_confidence=0.0,
                data_quality=0.0,
                uncertainty=1.0,
                review_status="external_catalog",
                is_synthetic=False,
                source="USGS FDSN Event Web Service",
                source_url=str(record.get("url") or result.endpoint),
                provenance={
                    "label": "REAL — external catalog metadata",
                    "source_key": "usgs_earthquakes",
                    "external_id": external_id,
                    "retrieved_at": result.retrieved_at,
                    "updated": record.get("updated"),
                    "magnitude_type": record.get("magnitude_type"),
                    "license": result.license,
                    "waveform_imported": False,
                },
            )
            db.add(event)
            imported.append(code)
        except (KeyError, TypeError, ValueError):
            continue
    db.flush()
    return imported, skipped


def _import_station(db: Session, result: ConnectorResult, network: str, station_code: str) -> tuple[list[str], list[str]]:
    if not result.records:
        return [], []
    record = result.records[0]
    code = _safe_code(f"{record.get('network') or network}-{record.get('station') or station_code}")[:48]
    if db.scalar(select(Station).where(Station.station_code == code)):
        return [], [code]
    station = Station(
        station_code=code,
        name=record.get("site_name") or f"FDSN station {code}",
        network=record.get("network") or network,
        latitude=float(record["latitude"]),
        longitude=float(record["longitude"]),
        elevation_m=float(record.get("elevation_m") or 0.0),
        country="",
        station_kind="single",
        modalities=["seismic"],
        status="active",
        operator="EarthScope" if result.source_key == "earthscope_station" else "GEOFON / GFZ",
        time_accuracy_ms=10.0,
        is_synthetic=False,
        is_virtual=False,
        description="Real station metadata imported from a verified FDSN text service. No waveform or response data imported.",
        metadata_json={
            "provenance": "FDSN station metadata",
            "source_url": result.endpoint,
            "source_key": result.source_key,
            "retrieved_at": result.retrieved_at,
            "start_time": record.get("start_time"),
            "end_time": record.get("end_time"),
            "license": result.license,
        },
    )
    db.add(station)
    db.flush()
    return [code], []


@router.get("")
def list_connectors(db: Session = Depends(get_db)) -> dict:
    jobs = db.scalars(select(ImportJob).order_by(ImportJob.requested_at.desc()).limit(80)).all()
    latest: dict[str, Any] = {}
    for job in jobs:
        latest.setdefault(job.source_key, {
            "status": job.status,
            "requested_at": job.requested_at.isoformat() if job.requested_at else None,
            "records_imported": job.records_imported,
        })
    items = []
    for connector in CONNECTORS:
        items.append({**connector, "last_job": latest.get(connector["key"])})
    return {
        "items": items,
        "total": len(items),
        "notice": (
            "Connectors retrieve real external data on request. Network errors, rate limits and coverage limits "
            "are returned explicitly; no synthetic data is substituted for a failed request."
        ),
    }


@router.get("/import-jobs")
def import_jobs(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> dict:
    rows = db.scalars(select(ImportJob).order_by(ImportJob.requested_at.desc()).limit(limit)).all()
    return {"items": [row_dict(row) for row in rows], "total": len(rows)}


@router.post("/{source_key}/test")
async def test_connector(
    source_key: str,
    payload: ConnectorTestRequest,
    request: Request,
    user: User = Depends(current_user),
) -> dict:
    enforce_write_rate(request)
    if source_key not in CONNECTOR_BY_KEY:
        raise HTTPException(status_code=404, detail="Unknown connector")
    params = _clean_params(payload.params)
    try:
        result = await _dispatch(source_key, params)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Connector request failed: {type(exc).__name__}: {exc}") from exc
    data = result.as_dict()
    data["records"] = data["records"][:10]
    return {
        "connector": CONNECTOR_BY_KEY[source_key],
        "result": data,
        "notice": "Successful retrieval is not an endorsement of data quality and does not import records.",
    }


@router.post("/{source_key}/import")
async def import_connector(
    source_key: str,
    payload: DataImportRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(write_access),
) -> dict:
    enforce_write_rate(request)
    if source_key not in CONNECTOR_BY_KEY:
        raise HTTPException(status_code=404, detail="Unknown connector")
    params: dict[str, Any] = {
        "limit": payload.limit,
        "start_date": payload.start_date,
        "end_date": payload.end_date,
    }
    if payload.min_magnitude is not None:
        params["min_magnitude"] = payload.min_magnitude
    params.update(_clean_params(payload.params))
    connector = CONNECTOR_BY_KEY[source_key]
    job = ImportJob(
        source_key=source_key,
        status="running",
        request_json={**params, "import_events": payload.import_events},
    )
    db.add(job)
    db.commit()
    try:
        result = await _dispatch(source_key, params)
    except Exception as exc:
        job.status = "failed"
        job.completed_at = datetime.now(timezone.utc)
        job.message = f"{type(exc).__name__}: {exc}"
        db.commit()
        raise HTTPException(status_code=502, detail=f"Connector request failed: {job.message}") from exc

    imported: list[str] = []
    skipped: list[str] = []
    if result.ok and payload.import_events:
        if source_key == "nasa_cneos":
            imported, skipped = _import_cneos(db, result)
        elif source_key == "usgs_earthquakes":
            imported, skipped = _import_usgs(db, result)
        elif source_key in {"earthscope_station", "geofon_station"}:
            imported, skipped = _import_station(
                db,
                result,
                str(params.get("network", "IU")),
                str(params.get("station", "ANMO")),
            )
    job.records_received = len(result.records)
    job.records_imported = len(imported)
    job.status = "completed" if result.ok else result.status
    job.completed_at = datetime.now(timezone.utc)
    job.result_json = {
        "source_name": result.source_name,
        "endpoint": result.endpoint,
        "retrieved_at": result.retrieved_at,
        "license": result.license,
        "warnings": result.warnings,
        "metadata": result.metadata,
        "imported_codes": imported,
        "skipped_codes": skipped,
        "record_preview": result.records[:10],
        "raw_data_type": "external real data" if result.ok else "no data",
    }
    job.message = (
        f"Retrieved {len(result.records)} record(s); imported {len(imported)} event(s)."
        if payload.import_events
        else f"Retrieved {len(result.records)} record(s); inspection only (no domain records imported)."
    )
    audit(db, user, "connector.imported", source_key, {"imported": len(imported), "received": len(result.records)})
    db.commit()
    return {
        "job": {
            "id": job.id,
            "source_key": job.source_key,
            "status": job.status,
            "records_received": job.records_received,
            "records_imported": job.records_imported,
            "message": job.message,
            "completed_at": job.completed_at.isoformat() if job.completed_at else None,
        },
        "imported_codes": imported,
        "skipped_codes": skipped,
        "warnings": result.warnings,
        "connector": connector,
        "records": result.records[:20],
        "note": (
            "Imported records are real external catalog metadata and are marked is_synthetic=false. "
            "No waveform data is created or inferred."
        ),
    }
