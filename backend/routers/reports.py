from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..api_utils import get_event
from ..database import get_db
from ..models import Event, Observation, Report, User
from ..reporting import generate_event_report, generate_system_report
from ..schemas import ReportRequest
from ..science_service import classification_payload
from ..security import audit, current_user, enforce_write_rate, write_access
from ..serializers import row_dict

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("")
def list_reports(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> dict:
    total = int(db.scalar(select(func.count()).select_from(Report)) or 0)
    rows = db.scalars(select(Report).order_by(Report.created_at.desc(), Report.id.desc()).limit(limit)).all()
    items = []
    for row in rows:
        data = row_dict(row)
        data["file_exists"] = bool(row.file_path and Path(row.file_path).exists())
        items.append(data)
    return {"items": items, "total": total, "notice": "Reports are generated from stored records and explicitly separate real from synthetic evidence."}


@router.post("/event/{event_id}", status_code=201)
def create_event_report(
    event_id: int,
    payload: ReportRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(write_access),
) -> dict:
    enforce_write_rate(request)
    event = get_event(db, event_id)
    title = payload.title
    path = generate_event_report(db, event, title)
    classification = classification_payload(db, event.id)
    report = Report(
        title=title,
        report_type="event_passport",
        subject_id=event.event_code,
        file_path=str(path),
        format="pdf",
        summary={
            "event_code": event.event_code,
            "is_synthetic": event.is_synthetic,
            "observation_count": int(
                db.scalar(select(func.count()).select_from(Observation).where(Observation.event_id == event.id)) or 0
            ),
            "classification": classification["label"] if classification else None,
            "confidence": classification["confidence"] if classification else None,
            "provenance": "SYNTHETIC" if event.is_synthetic else "REAL",
            "file_size_bytes": path.stat().st_size,
        },
        created_by=user.email,
    )
    db.add(report)
    db.flush()
    audit(db, user, "report.generated", event.event_code, {"report_id": report.id, "path": str(path)})
    db.commit()
    return {"report": row_dict(report), "download_url": f"/api/reports/{report.id}/download"}


@router.post("/platform", status_code=201)
def create_platform_report(
    payload: ReportRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(write_access),
) -> dict:
    enforce_write_rate(request)
    path = generate_system_report(db, payload.title)
    report = Report(
        title=payload.title,
        report_type="platform_summary",
        subject_id=payload.subject_id or "platform",
        file_path=str(path),
        format="pdf",
        summary={"provenance": "Platform summary; mixed real and synthetic counts are separated.", "file_size_bytes": path.stat().st_size},
        created_by=user.email,
    )
    db.add(report)
    db.flush()
    audit(db, user, "report.generated", "platform", {"report_id": report.id})
    db.commit()
    return {"report": row_dict(report), "download_url": f"/api/reports/{report.id}/download"}


@router.get("/{report_id}")
def get_report(report_id: int, db: Session = Depends(get_db)) -> dict:
    row = db.get(Report, report_id)
    if not row:
        raise HTTPException(status_code=404, detail="Report not found")
    data = row_dict(row)
    data["file_exists"] = bool(row.file_path and Path(row.file_path).exists())
    return {"report": data}


@router.get("/{report_id}/download")
def download_report(report_id: int, db: Session = Depends(get_db)):
    row = db.get(Report, report_id)
    if not row:
        raise HTTPException(status_code=404, detail="Report not found")
    path = Path(row.file_path)
    if not path.exists():
        raise HTTPException(status_code=410, detail="Report file is missing from disk")
    return FileResponse(path, media_type="application/pdf", filename=path.name)


@router.delete("/{report_id}")
def delete_report(
    report_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(write_access),
) -> dict:
    row = db.get(Report, report_id)
    if not row:
        raise HTTPException(status_code=404, detail="Report not found")
    if user.role not in {"administrator", "researcher"}:
        raise HTTPException(status_code=403, detail="Only researchers or administrators may delete reports")
    path = Path(row.file_path)
    title = row.title
    db.delete(row)
    if path.exists() and path.is_file():
        try:
            path.unlink()
        except OSError:
            pass
    audit(db, user, "report.deleted", title, {})
    db.commit()
    return {"deleted": True, "report_id": report_id}
