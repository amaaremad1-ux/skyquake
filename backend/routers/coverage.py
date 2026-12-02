from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from scientific_engine import coverage

from ..database import get_db
from ..models import Station, User
from ..schemas import CoverageRequest
from ..security import audit, current_user, enforce_write_rate
from ..serializers import row_dict

router = APIRouter(prefix="/coverage", tags=["coverage"])


@router.post("/analyze")
def analyze_coverage(
    payload: CoverageRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    enforce_write_rate(request)
    stations = db.scalars(select(Station)).all()
    station_records = [
        {
            "station_code": station.station_code,
            "latitude": station.latitude,
            "longitude": station.longitude,
            "station_kind": station.station_kind,
            "modalities": station.modalities or [],
            "is_virtual": station.is_virtual,
            "is_synthetic": station.is_synthetic,
        }
        for station in stations
    ]
    result = coverage.coverage_analysis(
        station_records,
        grid_step_deg=payload.grid_step_deg,
        sensing_radius_km=payload.sensing_radius_km,
        include_virtual=payload.include_virtual,
        proposed_sites=payload.proposed_sites,
    )
    audit(db, user, "coverage.analyzed", "global-grid", {
        "grid_step_deg": payload.grid_step_deg,
        "sensing_radius_km": payload.sensing_radius_km,
        "coverage_fraction": result["summary"]["coverage_fraction"],
    })
    db.commit()
    return {
        "coverage": result,
        "stations": [row_dict(station) for station in stations],
        "note": "Geometric coverage only. It is not a probability of detection and does not model terrain, winds or sensor sensitivity differences.",
    }
