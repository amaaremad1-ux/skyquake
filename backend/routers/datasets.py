from __future__ import annotations

import hashlib
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import ROOT_DIR, get_settings
from ..database import get_db
from ..models import Dataset, DatasetVersion, Event
from ..serializers import row_dict

router = APIRouter(prefix="/datasets", tags=["datasets and provenance"])

ZENODO_DIR = ROOT_DIR / "datasets" / "zenodo_15868512"
ZENODO_HASHES = {
    "tables.zip": "D7007278BEA05E1CA02049F44F0729CD8C99AC507787E7B44976B79D0CFC47C0",
    "User_guide.pdf": "61E9A21596C947AF916590AFACD9365BF61358318E0BD34F22FAC7869D145267",
}
ZENODO_FILES = {
    "infrasound_table": ZENODO_DIR / "tables" / "meteor_dataset_table_infrasound.xlsx",
    "astrometry_table": ZENODO_DIR / "tables" / "meteor_dataset_table_astrometry.xlsx",
    "user_guide": ZENODO_DIR / "User_guide.pdf",
    "tables_zip": ZENODO_DIR / "tables.zip",
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


@router.get("")
def list_datasets(db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(Dataset).order_by(Dataset.is_synthetic, Dataset.name)).all()
    items = []
    for row in rows:
        data = row_dict(row)
        versions = db.scalars(select(DatasetVersion).where(DatasetVersion.dataset_id == row.id).order_by(DatasetVersion.imported_at.desc())).all()
        data["versions"] = [row_dict(version) for version in versions]
        data["version_count"] = len(versions)
        data["provenance_label"] = "SYNTHETIC" if row.is_synthetic else "REAL / EXTERNAL"
        items.append(data)
    return {
        "items": items,
        "total": len(items),
        "real_datasets": sum(1 for row in rows if not row.is_synthetic),
        "synthetic_datasets": sum(1 for row in rows if row.is_synthetic),
        "notice": "Dataset status is explicit: live API, bundled subset, synthetic suite, or metadata-only integration.",
    }


@router.get("/provenance-ledger")
def provenance_ledger(db: Session = Depends(get_db)) -> dict:
    local_entries = [
        {
            "key": "zenodo_15868512",
            "name": "Curated Southwestern Ontario meteor events with simultaneous optical and infrasound observations",
            "source": "Silber, Brown, Brown, Thompson & Sawal (2025), Zenodo",
            "doi": "10.5281/zenodo.15868512",
            "license": "CC BY 4.0",
            "verified_at": "2026-11-09",
            "records": "71 unique event tokens; 90 arrival rows in the infrasound summary table",
            "bundled": True,
            "bundled_files": {
                "tables.zip": ZENODO_HASHES["tables.zip"],
                "User_guide.pdf": ZENODO_HASHES["User_guide.pdf"],
            },
            "not_bundled": ["Raw optical archives", "Raw infrasound waveform archives"],
            "data_class": "REAL — curated summary table",
        },
        {
            "key": "nasa_cneos",
            "name": "NASA/JPL CNEOS Fireball and Bolide Data",
            "source": "NASA/JPL Center for Near Earth Object Studies",
            "doi": None,
            "license": "NASA/JPL public data; consult official API terms",
            "verified_at": "2026-11-09",
            "records": "Fetched on demand; event metadata only",
            "bundled": False,
            "endpoint": "https://ssd-api.jpl.nasa.gov/fireball.api",
            "data_class": "REAL — live external catalog metadata",
        },
        {
            "key": "usgs_anss",
            "name": "USGS ANSS Comprehensive Earthquake Catalog (ComCat) API",
            "source": "U.S. Geological Survey",
            "doi": None,
            "license": "USGS public data; consult USGS policy",
            "verified_at": "2026-11-09",
            "records": "Fetched on demand; event metadata only",
            "bundled": False,
            "endpoint": "https://earthquake.usgs.gov/fdsnws/event/1/query",
            "data_class": "REAL — live external catalog metadata",
        },
        {
            "key": "earthscope_fdsn",
            "name": "EarthScope FDSN Station Metadata",
            "source": "EarthScope Consortium",
            "doi": None,
            "license": "Network-specific open data policies",
            "verified_at": "2026-11-09",
            "records": "Station metadata query verified with IU/ANMO",
            "bundled": False,
            "endpoint": "https://service.earthscope.org/fdsnws/station/1/query",
            "data_class": "REAL — public station metadata",
        },
        {
            "key": "geofon_fdsn",
            "name": "GEOFON FDSN Station Metadata",
            "source": "GFZ German Research Centre for Geosciences",
            "doi": None,
            "license": "GEOFON/GFZ data policy",
            "verified_at": "2026-11-09",
            "records": "Station metadata query verified with GE/APE",
            "bundled": False,
            "endpoint": "https://geofon.gfz.de/fdsnws/station/1/query",
            "data_class": "REAL — public station metadata",
        },
        {
            "key": "noaa_nws",
            "name": "NOAA National Weather Service API",
            "source": "NOAA / National Weather Service",
            "doi": None,
            "license": "US Government work; NWS terms apply",
            "verified_at": "2026-11-09",
            "records": "Forecast/observation context for US points only",
            "bundled": False,
            "endpoint": "https://api.weather.gov",
            "data_class": "REAL — environmental context",
        },
        {
            "key": "noaa_goes_glm",
            "name": "NOAA GOES-19 Geostationary Lightning Mapper products",
            "source": "NOAA NCEI / GOES-R",
            "doi": None,
            "license": "NOAA open data; consult NOAA/NCEI terms",
            "verified_at": "2026-11-09",
            "records": "Public S3 object inventory only; NetCDF not ingested",
            "bundled": False,
            "endpoint": "https://noaa-goes19.s3.amazonaws.com/",
            "data_class": "REAL — live product inventory",
        },
    ]
    return {
        "real_sources": local_entries,
        "synthetic_sources": [
            {
                "key": "skyquake_labs",
                "name": "SKYQUAKE X 24-laboratory synthetic suite",
                "data_class": "SYNTHETIC",
                "note": "Generated from parameters and seeds; every result carries a SYNTHETIC label.",
            },
            {
                "key": "skyquake_benchmark",
                "name": "SKYQUAKE event-level synthetic benchmark",
                "data_class": "SYNTHETIC",
                "note": "Generated event rows; scikit-learn fits are real but performance is not a real-world claim.",
            },
            {
                "key": "skyquake_scenarios",
                "name": "Seeded multimodal demonstration scenarios",
                "data_class": "SYNTHETIC",
                "note": "Four synthetic events, including contradictory and single-modality cases.",
            },
        ],
        "statement": (
            "This ledger separates bundled real summary data, live external real metadata, and synthetic/modeled output. "
            "A live connector success is not evidence that SKYQUAKE has validated or ingested an operational data stream."
        ),
    }


@router.get("/{slug}")
def dataset_detail(slug: str, db: Session = Depends(get_db)) -> dict:
    row = db.scalar(select(Dataset).where(Dataset.slug == slug))
    if not row:
        raise HTTPException(status_code=404, detail="Dataset not found")
    versions = db.scalars(select(DatasetVersion).where(DatasetVersion.dataset_id == row.id)).all()
    linked_events = []
    if slug == "zenodo-15868512":
        linked_events = db.scalars(
            select(Event).where(Event.source_url.contains("15868512")).order_by(Event.origin_time).limit(200)
        ).all()
    data = row_dict(row)
    data["versions"] = [row_dict(version) for version in versions]
    data["linked_event_count"] = len(linked_events)
    data["linked_event_preview"] = [row_dict(event) for event in linked_events[:20]]
    data["files"] = [
        {
            "key": key,
            "available": path.exists(),
            "size_bytes": path.stat().st_size if path.exists() else 0,
            "download_url": f"/api/datasets/{slug}/files/{key}" if path.exists() else None,
        }
        for key, path in ZENODO_FILES.items()
    ] if slug == "zenodo-15868512" else []
    return {"dataset": data, "notice": "Downloading raw archives is out of scope; only the files listed as available are bundled."}


@router.get("/{slug}/files/{file_key}")
def download_dataset_file(slug: str, file_key: str):
    if slug != "zenodo-15868512" or file_key not in ZENODO_FILES:
        raise HTTPException(status_code=404, detail="Bundled file not found for this dataset")
    path = ZENODO_FILES[file_key]
    if not path.exists():
        raise HTTPException(status_code=410, detail="Bundled file is missing from disk")
    media = "application/pdf" if path.suffix.lower() == ".pdf" else (
        "application/zip" if path.suffix.lower() == ".zip" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    return FileResponse(path, media_type=media, filename=path.name)


@router.post("/{slug}/verify")
def verify_dataset(slug: str):
    if slug != "zenodo-15868512":
        raise HTTPException(status_code=409, detail="Only the bundled Zenodo dataset has local files to verify")
    checks = []
    for filename, expected in ZENODO_HASHES.items():
        path = ZENODO_DIR / filename
        if not path.exists():
            checks.append({"file": filename, "exists": False, "expected_sha256": expected, "actual_sha256": None, "match": False})
            continue
        actual = _sha256(path)
        checks.append({
            "file": filename,
            "exists": True,
            "size_bytes": path.stat().st_size,
            "expected_sha256": expected,
            "actual_sha256": actual,
            "match": actual == expected,
        })
    tables = ZENODO_FILES["infrasound_table"]
    tables_check = None
    if tables.exists():
        tables_check = {
            "file": "tables/meteor_dataset_table_infrasound.xlsx",
            "size_bytes": tables.stat().st_size,
            "sha256": _sha256(tables),
            "note": "Extracted summary table hash recorded for transparency; expected hash was recorded for the enclosing tables.zip.",
        }
    return {
        "dataset": "zenodo-15868512",
        "verified_at": "2026-11-09",
        "checks": checks,
        "all_match": all(check["match"] for check in checks),
        "summary_table": tables_check,
        "action": "SHA-256 recomputed from local bundled files and compared with the recorded provenance hashes.",
    }
