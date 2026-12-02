"""Deterministic database seeding for SKYQUAKE X.

Real and synthetic records are stored separately and explicitly labeled.
The Zenodo 15868512 event summary table is used for real curated meteor
events; no raw waveforms from that archive are fabricated or silently
substituted. Synthetic scenario waveforms are generated and stored as CSV
files with SHA-256 checksums.
"""

from __future__ import annotations

import csv
import hashlib
import math
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from machine_learning.benchmark import run_benchmark_cached
from scientific_engine import fusion
from simulation_engine import common as sim_common

from .competitor_catalog import COMPETITORS
from .config import get_settings
from .database import SessionLocal, engine
from .models import (
    Annotation, BenchmarkRun, ClassificationResult, Competitor, Dataset, DatasetVersion,
    DriftAlert, Event, Evidence, FailureRecord, Observation, ResearchProject,
    ResearchNote, Sensor, Station, User, Waveform, Workflow,
)
from .security import hash_password
from .models import Base


TABLES_XLSX = Path("datasets/zenodo_15868512/tables/meteor_dataset_table_infrasound.xlsx")
TABLES_ZIP = Path("datasets/zenodo_15868512/tables.zip")
# SHA-256 of the source archive bundled with the Zenodo record (tables.zip).
TABLES_ZIP_SHA256 = "D7007278BEA05E1CA02049F44F0729CD8C99AC507787E7B44976B79D0CFC47C0"
# SHA-256 of the infrasound summary table actually ingested for the 71 curated real events.
XLSX_SHA256 = "29E19AC0F7D22F183FA025C1A910B912A6BE87BC27691F8182BCF7589AB973D6"
USER_GUIDE_SHA256 = "61E9A21596C947AF916590AFACD9365BF61358318E0BD34F22FAC7869D145267"  # User_guide.pdf


def _write_credentials(admin_email: str, password: str) -> Path:
    settings = get_settings()
    path = settings.data_dir / "demo_credentials.txt"
    path.write_text(
        "SKYQUAKE X local development credentials\n"
        f"Admin email: {admin_email}\n"
        f"Admin password: {password}\n"
        "These credentials are generated locally and are not a production secret.\n"
        "Use POST /api/auth/demo for a short-lived demo viewer token.\n",
        encoding="utf-8",
    )
    return path


def _seed_users(db: Session) -> None:
    if db.scalar(select(func.count(User.id))):
        return
    settings = get_settings()
    admin_password = secrets.token_urlsafe(18)
    admin_hash, admin_salt, _ = hash_password(admin_password)
    demo_hash, demo_salt, _ = hash_password(secrets.token_urlsafe(24))
    db.add_all(
        [
            User(
                email="admin@skyquake.local",
                display_name="Local Administrator",
                role="administrator",
                password_hash=admin_hash,
                password_salt=admin_salt,
            ),
            User(
                email="demo@skyquake.local",
                display_name="Demo Viewer",
                role="viewer",
                password_hash=demo_hash,
                password_salt=demo_salt,
            ),
            User(
                email="researcher@skyquake.local",
                display_name="Demo Researcher",
                role="researcher",
                password_hash=demo_hash,
                password_salt=demo_salt,
            ),
        ]
    )
    db.flush()
    _write_credentials("admin@skyquake.local", admin_password)
    print(f"[seed] Generated local admin credentials -> {settings.data_dir / 'demo_credentials.txt'}")


def _seed_stations(db: Session) -> dict[str, Station]:
    if db.scalar(select(func.count(Station.id))):
        return {s.station_code: s for s in db.scalars(select(Station)).all()}
    stations = [
        Station(
            station_code="ELFO",
            name="Elginfield Infrasound Array (published dataset context)",
            network="ELFO",
            latitude=43.1907,
            longitude=-81.3152,
            elevation_m=322.0,
            country="Canada",
            station_kind="array",
            modalities=["infrasound"],
            status="active",
            operator="Western University / published curated dataset context",
            time_accuracy_ms=100.0,
            is_synthetic=False,
            is_virtual=False,
            description=(
                "Coordinates associated with the Elginfield Infrasound Array used by the curated "
                "Southwestern Ontario meteor dataset (Silber et al., Zenodo 15868512). "
                "Only summary event tables are bundled; raw waveforms are not included."
            ),
            metadata_json={
                "provenance": "public dataset context and public station references",
                "coordinate_source": "public ELFO coordinates; verify against current station metadata before operational use",
                "dataset_doi": "10.5281/zenodo.15868512",
            },
        ),
        Station(
            station_code="IU-ANMO",
            name="Albuquerque Seismological Laboratory (IU ANMO)",
            network="IU",
            latitude=34.94591,
            longitude=-106.4572,
            elevation_m=1820.0,
            country="United States",
            station_kind="single",
            modalities=["seismic"],
            status="active",
            operator="EarthScope / GEOFON FDSN metadata",
            time_accuracy_ms=5.0,
            is_synthetic=False,
            is_virtual=False,
            description="Real station metadata retrieved from the EarthScope FDSN station service on 2026-11-09.",
            metadata_json={
                "provenance": "EarthScope FDSN station text query",
                "source_url": "https://service.earthscope.org/fdsnws/station/1/query?network=IU&station=ANMO&level=station&format=text",
                "verified": "2026-11-09",
            },
        ),
        Station(
            station_code="SYN-ARR",
            name="Synthetic Regional Infrasound Array",
            network="SYN",
            latitude=44.28,
            longitude=-121.66,
            elevation_m=940.0,
            country="Synthetic",
            station_kind="array",
            modalities=["infrasound", "environmental"],
            status="active",
            operator="SKYQUAKE synthetic scenario",
            time_accuracy_ms=20.0,
            is_synthetic=True,
            is_virtual=True,
            description="Virtual four-element infrasound array used by the demonstration scenarios.",
            metadata_json={"provenance": "SYNTHETIC", "elements": 4},
        ),
        Station(
            station_code="SYN-SEIS",
            name="Synthetic Regional Seismic Station",
            network="SYN",
            latitude=44.62,
            longitude=-121.28,
            elevation_m=1210.0,
            country="Synthetic",
            station_kind="single",
            modalities=["seismic"],
            status="active",
            operator="SKYQUAKE synthetic scenario",
            time_accuracy_ms=5.0,
            is_synthetic=True,
            is_virtual=True,
            description="Virtual broadband seismic station used by the demonstration scenarios.",
            metadata_json={"provenance": "SYNTHETIC"},
        ),
        Station(
            station_code="SYN-CAM",
            name="Synthetic All-Sky Camera",
            network="SYN",
            latitude=44.02,
            longitude=-122.04,
            elevation_m=860.0,
            country="Synthetic",
            station_kind="camera",
            modalities=["optical"],
            status="active",
            operator="SKYQUAKE synthetic scenario",
            time_accuracy_ms=16.0,
            is_synthetic=True,
            is_virtual=True,
            description="Virtual all-sky camera used by the demonstration scenarios.",
            metadata_json={"provenance": "SYNTHETIC", "fps": 30},
        ),
        Station(
            station_code="SYN-SAT",
            name="Synthetic Satellite Transient Sensor",
            network="SYN",
            latitude=0.0,
            longitude=0.0,
            elevation_m=35786000.0,
            country="Synthetic",
            station_kind="virtual",
            modalities=["satellite"],
            status="active",
            operator="SKYQUAKE synthetic scenario",
            time_accuracy_ms=1000.0,
            is_synthetic=True,
            is_virtual=True,
            description="Notional geostationary transient sensor; not a real instrument.",
            metadata_json={"provenance": "SYNTHETIC", "orbit": "notional geostationary"},
        ),
        Station(
            station_code="SYN-MAG",
            name="Synthetic Magnetometer",
            network="SYN",
            latitude=44.21,
            longitude=-121.92,
            elevation_m=900.0,
            country="Synthetic",
            station_kind="single",
            modalities=["magnetic"],
            status="degraded",
            operator="SKYQUAKE synthetic scenario",
            time_accuracy_ms=200.0,
            is_synthetic=True,
            is_virtual=True,
            description="Virtual magnetometer used to demonstrate non-specific transient evidence.",
            metadata_json={"provenance": "SYNTHETIC"},
        ),
        Station(
            station_code="SYN-ENV",
            name="Synthetic Weather Context Point",
            network="SYN",
            latitude=44.10,
            longitude=-121.80,
            elevation_m=700.0,
            country="Synthetic",
            station_kind="virtual",
            modalities=["environmental"],
            status="active",
            operator="SKYQUAKE synthetic scenario",
            time_accuracy_ms=0.0,
            is_synthetic=True,
            is_virtual=True,
            description="Context-only synthetic point; does not represent a weather station.",
            metadata_json={"provenance": "SYNTHETIC"},
        ),
    ]
    db.add_all(stations)
    db.flush()
    return {s.station_code: s for s in stations}


def _seed_sensors(db: Session, stations: dict[str, Station]) -> dict[str, Sensor]:
    if db.scalar(select(func.count(Sensor.id))):
        return {s.sensor_code: s for s in db.scalars(select(Sensor)).all()}
    specs = [
        ("ELFO", "ELFO-I01", "infrasound", "Synthetic placeholder sensor record for summary-table event context", "Pa", 20.0, 0.02, 20.0, False),
        ("IU-ANMO", "ANMO-BH1", "seismic", "EarthScope", "counts", 40.0, 0.008, 50.0, False),
        ("SYN-ARR", "SYN-I01", "infrasound", "SKYQUAKE synthetic", "Pa", 50.0, 0.05, 20.0, True),
        ("SYN-SEIS", "SYN-S01", "seismic", "SKYQUAKE synthetic", "normalized", 100.0, 0.5, 50.0, True),
        ("SYN-CAM", "SYN-O01", "optical", "SKYQUAKE synthetic", "relative", 30.0, 0.0, 30.0, True),
        ("SYN-SAT", "SYN-SAT01", "satellite", "SKYQUAKE synthetic", "relative", 0.01, 0.0, 100.0, True),
        ("SYN-MAG", "SYN-M01", "magnetic", "SKYQUAKE synthetic", "nT", 1.0, 0.001, 10.0, True),
        ("SYN-ENV", "SYN-E01", "environmental", "SKYQUAKE synthetic", "context", 0.003, 0.0, 0.0, True),
    ]
    sensors: list[Sensor] = []
    for code, sensor_code, kind, maker, units, fs, fmin, fmax, synthetic in specs:
        sensors.append(
            Sensor(
                station_id=stations[code].id,
                sensor_code=sensor_code,
                sensor_type=kind,
                manufacturer=maker,
                model="SYNTHETIC-PLACEHOLDER" if synthetic else "public metadata placeholder",
                sample_rate_hz=fs,
                units=units,
                frequency_min_hz=max(0.001, fmin),
                frequency_max_hz=max(fmin + 0.1, fmax),
                calibration_factor=1.0,
                calibration_uncertainty_pct=2.0,
                status="online" if code != "SYN-MAG" else "degraded",
                is_synthetic=synthetic,
                metadata_json={"provenance": "SYNTHETIC" if synthetic else "public metadata context; response not imported"},
            )
        )
    db.add_all(sensors)
    db.flush()
    return {s.sensor_code: s for s in sensors}


def _parse_zenodo(row: pd.Series) -> datetime:
    token_value = str(row.iloc[0]).strip()
    return datetime.strptime(token_value, "%Y%m%d_%H%M%S").replace(tzinfo=timezone.utc)


def _seed_zenodo_events(db: Session, stations: dict[str, Station], sensors: dict[str, Sensor]) -> list[Event]:
    existing = db.scalar(select(func.count(Event.id)).where(Event.event_code.like("ZEN-%")))
    if existing or not TABLES_XLSX.exists():
        return []
    frame: pd.DataFrame = pd.read_excel(TABLES_XLSX, header=None, skiprows=3).reset_index(drop=True)
    grouped: dict[str, list[pd.Series]] = {}
    for _, row in frame.iterrows():
        if pd.isna(row.iloc[0]) or pd.isna(row.iloc[10]) or pd.isna(row.iloc[11]):
            continue
        grouped.setdefault(str(row.iloc[0]).strip(), []).append(row)
    created: list[Event] = []
    elfo = stations.get("ELFO")
    sensor = sensors.get("ELFO-I01")
    for _token, rows in sorted(grouped.items()):
        origin = _parse_zenodo(rows[0])
        first = rows[0]
        event_code = f"ZEN-{origin.strftime('%Y%m%d-%H%M%S')}"
        lat = float(first.iloc[10])
        lon = float(first.iloc[11])
        alt = float(first.iloc[12]) if not pd.isna(first.iloc[12]) else None
        mean_snr_ratio = float(np.nanmean([float(r.iloc[64]) for r in rows if not pd.isna(r.iloc[64])])) if rows else 0.0
        viability = [float(r.iloc[70]) for r in rows if not pd.isna(r.iloc[70])]
        mean_viability = float(np.mean(viability)) if viability else 3.0
        quality = max(0.0, min(100.0, mean_viability / 5.0 * 100.0))
        event = Event(
            event_code=event_code,
            title=f"Southwestern Ontario meteor event {origin.strftime('%Y-%m-%d %H:%M:%S')} UTC",
            event_type="Meteor Airburst-like",
            status="catalogued",
            origin_time=origin,
            latitude=lat,
            longitude=lon,
            altitude_km=alt,
            summary=(
                "Curated meteor event with simultaneous ground-based optical and ELFO infrasound "
                "observations, published by Silber et al. (2025). Only summary-table fields are "
                "imported; raw optical and infrasound archives are not bundled. No synthetic "
                "waveform is substituted for this real event."
            ),
            modalities=["optical", "infrasound"],
            detection_score=round(min(1.0, math.log10(max(mean_snr_ratio, 1.0)) / 2.0), 4),
            classification_confidence=0.0,
            data_quality=round(quality, 2),
            uncertainty=1.0,
            review_status="curated",
            is_synthetic=False,
            source="Silber et al. 2025, curated Southwestern Ontario meteor dataset",
            source_url="https://doi.org/10.5281/zenodo.15868512",
            provenance={
                "label": "REAL — curated published dataset",
                "dataset": "Zenodo 15868512",
                "doi": "10.5281/zenodo.15868512",
                "license": "CC BY 4.0",
                "table_sha256": XLSX_SHA256,
                "user_guide_sha256": USER_GUIDE_SHA256,
                "raw_waveforms_imported": False,
                "rows_for_event": len(rows),
                "coordinate_type": "meteor start coordinates from summary table",
                "optical_components": "documented in source dataset; not imported as numeric observations",
            },
        )
        db.add(event)
        db.flush()
        obs_records: list[dict[str, Any]] = []
        for idx, row in enumerate(rows):
            travel = float(row.iloc[44]) if not pd.isna(row.iloc[44]) else None
            arrival = origin + timedelta(seconds=travel) if travel is not None else origin
            amplitude = float(row.iloc[60]) if not pd.isna(row.iloc[60]) else 0.0
            dominant = float(row.iloc[57]) if not pd.isna(row.iloc[57]) else 0.0
            raw_snr = float(row.iloc[64]) if not pd.isna(row.iloc[64]) else 0.0
            duration = float(row.iloc[51]) if not pd.isna(row.iloc[51]) else 0.0
            back_az = float(row.iloc[45]) if not pd.isna(row.iloc[45]) else None
            trace_velocity = float(row.iloc[52]) * 1000.0 if not pd.isna(row.iloc[52]) else None
            obs = Observation(
                observation_uid=f"{event_code}-INFRA-{idx+1:02d}",
                event_id=event.id,
                station_id=elfo.id if elfo else None,
                sensor_id=sensor.id if sensor else None,
                modality="infrasound",
                observed_at=arrival,
                start_time=arrival - timedelta(seconds=duration),
                end_time=arrival + timedelta(seconds=duration),
                sampling_rate_hz=0.0,
                duration_s=duration,
                amplitude=amplitude,
                amplitude_unit="Pa",
                dominant_frequency_hz=dominant,
                snr_db=round(20.0 * math.log10(raw_snr), 3) if raw_snr > 0 else 0.0,
                quality_score=quality,
                detection_score=event.detection_score,
                direction_deg=back_az,
                apparent_velocity_m_s=trace_velocity,
                is_synthetic=False,
                provenance={
                    "label": "REAL — published summary table row",
                    "dataset": "Zenodo 15868512",
                    "raw_waveform_available_in_archive": True,
                    "raw_waveform_imported": False,
                    "sampling_rate_note": "not present in the summary table",
                },
                metadata_json={
                    "observed_travel_time_s": travel,
                    "back_azimuth_deg": back_az,
                    "signal_duration_s": duration,
                    "trace_velocity_km_s": float(row.iloc[52]) if not pd.isna(row.iloc[52]) else None,
                    "celerity_km_s": float(row.iloc[53]) * 1000.0 if not pd.isna(row.iloc[53]) else None,
                    "filter_low_hz": float(row.iloc[55]) if not pd.isna(row.iloc[55]) else None,
                    "filter_high_hz": float(row.iloc[56]) if not pd.isna(row.iloc[56]) else None,
                    "peak_to_peak_pa": float(row.iloc[62]) if not pd.isna(row.iloc[62]) else None,
                    "raw_amplitude_snr": raw_snr,
                    "solution_viability": float(row.iloc[70]) if not pd.isna(row.iloc[70]) else None,
                    "signal_class": str(row.iloc[72]) if not pd.isna(row.iloc[72]) else None,
                },
                processing_status="imported_summary",
            )
            db.add(obs)
            db.flush()
            obs_records.append(
                {
                    "observation_uid": obs.observation_uid,
                    "modality": obs.modality,
                    "station_code": "ELFO",
                    "observed_at": obs.observed_at.isoformat(),
                    "time_delay_s": travel or 0.0,
                    "snr_db": obs.snr_db,
                    "quality_score": obs.quality_score,
                    "dominant_frequency_hz": obs.dominant_frequency_hz,
                    "detection_score": obs.detection_score,
                    "is_synthetic": False,
                    "metadata_json": dict(obs.metadata_json or {}),
                }
            )
        fused = fusion.fuse_observations({"event_code": event.event_code}, obs_records)
        event.detection_score = fused["detection"]["detection_score"]
        event.classification_confidence = fused["classification"]["confidence"]
        event.data_quality = fused["data_quality"]
        event.uncertainty = fused["classification"]["uncertainty"]
        for item in fused["evidence"]["supports"] + fused["evidence"]["contradicts"] + fused["evidence"]["neutral"]:
            db.add(
                Evidence(
                    event_id=event.id,
                    hypothesis=item["hypothesis"],
                    direction=item["direction"],
                    weight=float(item["weight"]),
                    explanation=item["explanation"],
                    method=item.get("method", "transparent modality evidence rule"),
                    assumptions=[item.get("caveat")] if item.get("caveat") else [],
                )
            )
        db.add(
            ClassificationResult(
                event_id=event.id,
                label=fused["classification"]["label"],
                confidence=fused["classification"]["confidence"],
                probabilities=fused["classification"]["probabilities"],
                uncertainty=fused["classification"]["uncertainty"],
                evidence_completeness=fused["classification"]["evidence_completeness"],
                explanations={
                    "review_reasons": fused["classification"]["review_reasons"],
                    "raw_top_label": fused["classification"]["raw_top_label"],
                    "provenance": "REAL curated summary-table infrasound observations; optical not imported as numeric observations",
                },
                model_version=fusion.MODEL_VERSION,
                is_synthetic=False,
            )
        )
        created.append(event)
    db.flush()
    return created


def _make_waveform(settings_data_dir: Path, uid: str, samples: np.ndarray, fs: float, unit: str) -> tuple[str, str, int, float]:
    path = settings_data_dir / "observations" / f"{uid}.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["time_s", "amplitude", "unit"])
        for i, value in enumerate(samples):
            writer.writerow([round(i / fs, 6), round(float(value), 9), unit])
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return (str(path), digest, int(samples.size), fs)


def _synthetic_waveform(
    uid: str, modality: str, seed: int, duration: float, fs: float, freq: float, amp: float, delay: float, noise: float
) -> np.ndarray:
    del uid
    rng = np.random.default_rng(seed)
    t, transient = sim_common.synthetic_transient(fs, duration, freq, amp, center_s=delay, width_s=0.9)
    if modality == "seismic":
        # P and S-like pulses, normalized synthetic counts.
        p = sim_common.gaussian_pulse(t, delay, 0.55) * np.sin(2 * math.pi * 9.0 * (t - delay))
        s = sim_common.gaussian_pulse(t, delay + 3.2, 0.9) * np.sin(2 * math.pi * 3.6 * (t - delay - 3.2))
        return 0.45 * amp * (p + 2.0 * s) + sim_common.colored_noise(rng, t.size, exponent=0.4) * noise
    if modality == "infrasound":
        return transient + sim_common.colored_noise(rng, t.size, exponent=1.0) * noise
    return transient + sim_common.colored_noise(rng, t.size, exponent=0.6) * noise


def _seed_synthetic_events(db: Session, stations: dict[str, Station], sensors: dict[str, Sensor]) -> list[Event]:
    existing = db.scalar(select(func.count(Event.id)).where(Event.event_code.like("SYN-2026-%")))
    if existing:
        return []
    settings = get_settings()
    definitions: list[dict[str, Any]] = [
        {
            "code": "SYN-2026-001",
            "title": "Synthetic Pacific Northwest airburst composite",
            "origin": datetime(2026, 10, 18, 21, 42, 0, tzinfo=timezone.utc),
            "lat": 44.10, "lon": -121.80, "alt": 32.0, "energy": 2.0e12,
            "type": "Meteor Airburst-like", "modalities": ["infrasound", "seismic", "optical", "satellite"],
            "summary": "SYNTHETIC multimodal airburst scenario designed to exercise the full evidence pipeline. All observations and waveforms are generated by SKYQUAKE.",
            "obs": [
                ("infrasound", "SYN-ARR", "SYN-I01", 18.0, 24.0, 88.0, 1.2, 50.0, 120.0, 0.045, 0.01),
                ("seismic", "SYN-SEIS", "SYN-S01", 4.5, 8.0, 76.0, 3.2, 100.0, 60.0, 0.12, 0.02),
                ("optical", "SYN-CAM", "SYN-O01", 0.0, 28.0, 91.0, None, 30.0, 12.0, 1.0, 0.03),
                ("satellite", "SYN-SAT", "SYN-SAT01", 1.0, 16.0, 82.0, None, 0.03, 0.0, 0.0, 0.0),
            ],
        },
        {
            "code": "SYN-2026-002",
            "title": "Synthetic offshore subduction earthquake",
            "origin": datetime(2026, 10, 22, 6, 14, 0, tzinfo=timezone.utc),
            "lat": 36.20, "lon": 141.00, "depth": 18.0, "energy": 1.1e15, "magnitude": 5.9,
            "type": "Earthquake-like", "modalities": ["seismic", "infrasound"],
            "summary": "SYNTHETIC earthquake scenario used to test seismic-first evidence weighting and weak coupled infrasound.",
            "obs": [
                ("seismic", "SYN-SEIS", "SYN-S01", 6.2, 26.0, 84.0, 6.2, 100.0, 70.0, 0.28, 0.02),
                ("seismic", "IU-ANMO", "ANMO-BH1", 9.4, 12.0, 70.0, 5.8, 40.0, 70.0, 0.09, 0.01),
                ("infrasound", "SYN-ARR", "SYN-I01", 22.0, 4.0, 45.0, 4.8, 50.0, 90.0, 0.004, 0.01),
            ],
        },
        {
            "code": "SYN-2026-003",
            "title": "Synthetic contradictory North Atlantic transient",
            "origin": datetime(2026, 10, 25, 3, 8, 0, tzinfo=timezone.utc),
            "lat": 52.00, "lon": -35.00, "alt": 25.0, "energy": 5.0e10,
            "type": "Atmospheric Disturbance", "modalities": ["infrasound", "seismic", "optical"],
            "summary": "SYNTHETIC contradictory-evidence scenario: strong seismic timing conflicts with the atmospheric hypothesis, forcing review.",
            "obs": [
                ("infrasound", "SYN-ARR", "SYN-I01", 16.0, 22.0, 62.0, 2.4, 50.0, 100.0, 0.02, 0.012),
                ("seismic", "SYN-SEIS", "SYN-S01", 2.0, 28.0, 58.0, 5.8, 100.0, 70.0, 0.22, 0.03, "Synthetic contradiction: seismic arrival precedes the proposed atmospheric source."),
                ("optical", "SYN-CAM", "SYN-O01", 0.0, 18.0, 70.0, None, 30.0, 8.0, 0.7, 0.05),
            ],
        },
        {
            "code": "SYN-2026-004",
            "title": "Synthetic single-modality weak transient",
            "origin": datetime(2026, 10, 28, 11, 31, 0, tzinfo=timezone.utc),
            "lat": -12.40, "lon": 130.80, "alt": 40.0, "energy": 8.0e9,
            "type": "Unknown", "modalities": ["infrasound"],
            "summary": "SYNTHETIC weak single-modality case used to demonstrate conservative human-review behavior.",
            "obs": [
                ("infrasound", "SYN-ARR", "SYN-I01", 34.0, 9.0, 38.0, 3.6, 50.0, 110.0, 0.008, 0.012),
            ],
        },
    ]
    created: list[Event] = []
    station_codes = {station.id: code for code, station in stations.items()}
    for definition in definitions:
        event = Event(
            event_code=definition["code"],
            title=definition["title"],
            event_type=definition["type"],
            status="candidate",
            origin_time=definition["origin"],
            latitude=definition["lat"],
            longitude=definition["lon"],
            altitude_km=definition.get("alt"),
            depth_km=definition.get("depth"),
            energy_joules=definition["energy"],
            magnitude=definition.get("magnitude"),
            summary=definition["summary"],
            modalities=definition["modalities"],
            detection_score=0.0,
            classification_confidence=0.0,
            data_quality=0.0,
            uncertainty=1.0,
            review_status="unreviewed",
            is_synthetic=True,
            source="SKYQUAKE synthetic scenario generator",
            source_url="",
            provenance={"label": "SYNTHETIC", "generator": "simulation_engine", "seed": 42},
        )
        db.add(event)
        db.flush()
        observations: list[Observation] = []
        for item in definition["obs"]:
            modality, station_code, sensor_code, delay, snr, quality, freq, fs, duration, amp, noise = item[:11]
            conflict = item[11] if len(item) > 11 else None
            station = stations[station_code]
            sensor = sensors[sensor_code]
            observed_at = definition["origin"] + timedelta(seconds=delay)
            obs = Observation(
                observation_uid=f"{definition['code']}-{modality[:3].upper()}-{len(observations)+1:02d}",
                event_id=event.id,
                station_id=station.id,
                sensor_id=sensor.id,
                modality=modality,
                observed_at=observed_at,
                start_time=observed_at - timedelta(seconds=duration),
                end_time=observed_at + timedelta(seconds=duration),
                sampling_rate_hz=fs,
                duration_s=duration,
                amplitude=amp,
                amplitude_unit="Pa" if modality == "infrasound" else "normalized",
                dominant_frequency_hz=freq or 0.0,
                snr_db=snr,
                quality_score=quality,
                detection_score=min(1.0, max(0.0, 0.25 + 0.75 * snr / 30.0)),
                direction_deg=None,
                apparent_velocity_m_s=None,
                is_synthetic=True,
                provenance={"label": "SYNTHETIC", "generator": "SKYQUAKE synthetic scenario", "seed": 42},
                metadata_json={
                    "clock_offset_ms": 1400.0 if conflict else 0.0,
                    "transient": True,
                    "conflict": conflict,
                },
                processing_status="processed" if fs else "metadata_only",
            )
            if modality == "seismic" and conflict:
                obs.metadata_json = {**dict(obs.metadata_json or {}), "association_conflict": conflict}
            db.add(obs)
            db.flush()
            if duration > 0 and fs > 0:
                samples = _synthetic_waveform(obs.observation_uid, modality, 42 + len(observations), duration, fs, freq or 1.0, amp if modality != "seismic" else max(amp, 0.01), delay, noise)
                path, checksum, n_samples, sample_rate = _make_waveform(settings.data_dir, obs.observation_uid, samples, fs, obs.amplitude_unit)
                db.add(
                    Waveform(
                        observation_id=obs.id,
                        file_path=path,
                        file_format="csv",
                        n_samples=n_samples,
                        sample_rate_hz=sample_rate,
                        checksum_sha256=checksum,
                        is_immutable=True,
                    )
                )
            observations.append(obs)
        fused = fusion.fuse_observations(
            {"event_code": event.event_code},
            [
                {
                    "observation_uid": o.observation_uid,
                    "modality": o.modality,
                    "station_code": station_codes.get(o.station_id, "UNKNOWN") if o.station_id is not None else "UNKNOWN",
                    "observed_at": o.observed_at.isoformat(),
                    "time_delay_s": (o.observed_at - event.origin_time).total_seconds(),
                    "snr_db": o.snr_db,
                    "quality_score": o.quality_score,
                    "dominant_frequency_hz": o.dominant_frequency_hz,
                    "detection_score": o.detection_score,
                    "is_synthetic": True,
                    "association_conflict": dict(o.metadata_json or {}).get("association_conflict"),
                    "metadata_json": dict(o.metadata_json or {}),
                }
                for o in observations
            ],
        )
        event.detection_score = fused["detection"]["detection_score"]
        event.classification_confidence = fused["classification"]["confidence"]
        event.data_quality = fused["data_quality"]
        event.uncertainty = fused["classification"]["uncertainty"]
        event.review_status = "needs_review" if fused["classification"]["requires_human_review"] else "unreviewed"
        for item in fused["evidence"]["supports"] + fused["evidence"]["contradicts"] + fused["evidence"]["neutral"]:
            db.add(
                Evidence(
                    event_id=event.id,
                    hypothesis=item["hypothesis"],
                    direction=item["direction"],
                    weight=float(item["weight"]),
                    explanation=item["explanation"],
                    method=item.get("method", "transparent modality evidence rule"),
                    assumptions=[item.get("caveat")] if item.get("caveat") else [],
                )
            )
        db.add(
            ClassificationResult(
                event_id=event.id,
                label=fused["classification"]["label"],
                confidence=fused["classification"]["confidence"],
                probabilities=fused["classification"]["probabilities"],
                uncertainty=fused["classification"]["uncertainty"],
                evidence_completeness=fused["classification"]["evidence_completeness"],
                explanations={"review_reasons": fused["classification"]["review_reasons"], "raw_top_label": fused["classification"]["raw_top_label"]},
                model_version=fusion.MODEL_VERSION,
                is_synthetic=True,
            )
        )
        created.append(event)
    db.flush()
    return created


def _seed_datasets(db: Session) -> None:
    if db.scalar(select(func.count(Dataset.id))):
        return
    datasets = [
        Dataset(
            slug="zenodo-15868512",
            name="Curated Southwestern Ontario meteor events with optical and infrasound observations",
            source="Silber, Brown, Brown, Thompson & Sawal (2025), Zenodo",
            dataset_type="curated event summary tables and user guide",
            description=(
                "71 meteor events (2006-2011) with simultaneous optical and ELFO infrasound observations. "
                "SKYQUAKE bundles the summary XLSX and user guide; the very large raw optical and waveform "
                "archives are not downloaded."
            ),
            license="CC BY 4.0",
            url="https://doi.org/10.5281/zenodo.15868512",
            citation="Silber, E. A., Brown, P. G., Brown, E., Thompson, A., & Sawal, V. (2025). A Curated Dataset of Regional Meteor Events with Simultaneous Optical and Infrasound Observations. Zenodo. https://doi.org/10.5281/zenodo.15868512",
            is_synthetic=False,
            status="available_subset",
            access_notes="Summary table and user guide bundled locally. Raw archives require separate download.",
        ),
        Dataset(
            slug="nasa-cneos-fireballs",
            name="NASA CNEOS Fireball and Bolide Data",
            source="NASA/JPL CNEOS",
            dataset_type="live public API",
            description="Public fireball records with date, energy, location, altitude and velocity fields.",
            license="NASA public data (verify current terms)",
            url="https://ssd-api.jpl.nasa.gov/fireball.api",
            citation="NASA/JPL CNEOS Fireball and Bolide Data API.",
            is_synthetic=False,
            status="available_live",
            access_notes="Fetched on request; no API key required in local tests. Rate limits may apply.",
        ),
        Dataset(
            slug="usgs-anss-events",
            name="USGS ANSS Comprehensive Earthquake Catalog (ComCat) API",
            source="U.S. Geological Survey",
            dataset_type="live public API",
            description="Earthquake event catalog with filters for time, location and magnitude.",
            license="USGS public data (verify current terms)",
            url="https://earthquake.usgs.gov/fdsnws/event/1/",
            citation="U.S. Geological Survey ANSS Comprehensive Earthquake Catalog.",
            is_synthetic=False,
            status="available_live",
            access_notes="Fetched on request; public GeoJSON endpoint.",
        ),
        Dataset(
            slug="earthscope-fdsn-stations",
            name="EarthScope FDSN Station Metadata",
            source="EarthScope Consortium",
            dataset_type="live public API",
            description="Station coordinates, elevation and metadata from FDSN station services.",
            license="Network-specific open data policies",
            url="https://service.earthscope.org/fdsnws/station/1/",
            citation="EarthScope Consortium FDSN station web service.",
            is_synthetic=False,
            status="available_live",
            access_notes="Use format=text for the verified station query path.",
        ),
        Dataset(
            slug="geofon-fdsn-stations",
            name="GEOFON FDSN Station Metadata",
            source="GFZ German Research Centre for Geosciences",
            dataset_type="live public API",
            description="GEOFON station metadata through FDSN services.",
            license="GEOFON network-specific policies",
            url="https://geofon.gfz.de/fdsnws/station/1/",
            citation="GEOFON FDSN station web service.",
            is_synthetic=False,
            status="available_live",
            access_notes="Use format=text for the verified station query path.",
        ),
        Dataset(
            slug="noaa-nws-api",
            name="NOAA National Weather Service API",
            source="NOAA / National Weather Service",
            dataset_type="live public API",
            description="Point metadata, forecasts and observations for environmental context.",
            license="NOAA public data (verify current terms)",
            url="https://www.weather.gov/documentation/services-web-api",
            citation="National Weather Service API documentation.",
            is_synthetic=False,
            status="available_live",
            access_notes="Requires a User-Agent header; used for context only.",
        ),
        Dataset(
            slug="noaa-goes-glm",
            name="NOAA GOES Geostationary Lightning Mapper products",
            source="NOAA NCEI / GOES-R",
            dataset_type="public cloud archive",
            description="GLM Level-2 event/group/flash products in public NOAA S3 buckets.",
            license="NOAA public data (verify current terms)",
            url="https://www.ncei.noaa.gov/products/geostationary-lightning-mapper",
            citation="NOAA GOES-R Geostationary Lightning Mapper product documentation.",
            is_synthetic=False,
            status="available_live",
            access_notes="Bucket inventory queries verified; product-level access depends on file size and time range.",
        ),
        Dataset(
            slug="skyquake-labs-24",
            name="SKYQUAKE X 24-laboratory synthetic scenario suite",
            source="SKYQUAKE X",
            dataset_type="deterministic synthetic experiments",
            description="24 reproducible laboratories covering meteor entry, seismic, infrasound, optical, satellite, fusion, benchmark and sensitivity experiments.",
            license="Project code license",
            url="/labs",
            citation="SKYQUAKE X laboratory engine (synthetic scenarios).",
            is_synthetic=True,
            status="available",
            access_notes="Every run records seed, parameters and a configuration hash.",
        ),
    ]
    db.add_all(datasets)
    db.flush()
    zenodo = next(d for d in datasets if d.slug == "zenodo-15868512")
    db.add(
        DatasetVersion(
            dataset_id=zenodo.id,
            version="summary-tables-2025-08",
            checksum_sha256=XLSX_SHA256,
            size_bytes=TABLES_XLSX.stat().st_size if TABLES_XLSX.exists() else 0,
            row_count=90,
            metadata_json={
                "rows_are_arrivals": True,
                "unique_event_tokens": 71,
                "user_guide_sha256": USER_GUIDE_SHA256,
                "tables_zip_sha256": TABLES_ZIP_SHA256,
                "checksum_covers": "meteor_dataset_table_infrasound.xlsx (ingested artifact)",
                "raw_archives_downloaded": False,
            },
        )
    )


def _seed_competitors(db: Session) -> None:
    if db.scalar(select(func.count(Competitor.id))):
        return
    for item in COMPETITORS:
        db.add(Competitor(**item))


def _seed_workflows(db: Session) -> None:
    if db.scalar(select(func.count(Workflow.id))):
        return
    db.add_all(
        [
            Workflow(
                workflow_code="wf_airburst_evidence",
                name="Airburst evidence pipeline",
                description="Filter an observation, extract features, fuse the event evidence and apply a review gate.",
                graph={
                    "nodes": [
                        {"id": "filter", "type": "filter", "label": "Band-pass filter", "config": {"low_cut_hz": 0.3, "high_cut_hz": 8.0}},
                        {"id": "features", "type": "features", "label": "Extract features", "config": {}},
                        {"id": "fusion", "type": "fusion", "label": "Evidence fusion", "config": {}},
                        {"id": "gate", "type": "review_gate", "label": "Review gate", "config": {"uncertainty_threshold": 0.64}},
                    ],
                    "edges": [{"source": "filter", "target": "features"}, {"source": "features", "target": "fusion"}, {"source": "fusion", "target": "gate"}],
                },
                created_by="demo",
            ),
            Workflow(
                workflow_code="wf_coverage_audit",
                name="Coverage audit pipeline",
                description="Summarize station inventory, compute geometric coverage and produce an audit record.",
                graph={
                    "nodes": [
                        {"id": "stations", "type": "station_inventory", "label": "Station inventory", "config": {}},
                        {"id": "coverage", "type": "coverage", "label": "Coverage analysis", "config": {"grid_step_deg": 10, "sensing_radius_km": 2500}},
                        {"id": "summary", "type": "summary", "label": "Summary", "config": {}},
                    ],
                    "edges": [{"source": "stations", "target": "coverage"}, {"source": "coverage", "target": "summary"}],
                },
                created_by="demo",
            ),
        ]
    )


def _seed_benchmark(db: Session) -> None:
    if db.scalar(select(func.count(BenchmarkRun.id))):
        return
    try:
        result = run_benchmark_cached(seed=42, n_events=80, test_size=0.3, missing_modality_rate=0.0, label_noise_rate=0.0)
        db.add(
            BenchmarkRun(
                run_code="bench_seed_080",
                name="Seeded synthetic benchmark (80 events)",
                seed=42,
                status="completed",
                synthetic=True,
                config={"n_events": 80, "test_size": 0.3, "missing_modality_rate": 0.0, "label_noise_rate": 0.0},
                metrics=result,
                dataset_hash=result["dataset"]["hash"],
            )
        )
    except Exception as exc:  # pragma: no cover - seed should not prevent startup
        db.add(
            BenchmarkRun(
                run_code="bench_seed_failed",
                name="Seeded synthetic benchmark (failed to execute)",
                seed=42,
                status="failed",
                synthetic=True,
                config={"n_events": 80, "error": str(exc)},
                metrics={},
                dataset_hash="",
            )
        )


def _seed_research(db: Session, events: list[Event]) -> None:
    if db.scalar(select(func.count(ResearchProject.id))):
        return
    project = ResearchProject(
        title="Evaluating multimodal meteor evidence against curated regional events",
        objective="Reproduce the curated Southwestern Ontario event context, compare transparent fusion hypotheses, and document every data limitation.",
        status="active",
        owner="demo",
        linked_event_codes=[e.event_code for e in events[:6]],
    )
    db.add(project)
    db.flush()
    db.add(
        ResearchNote(
            project_id=project.id,
            title="Scope and provenance note",
            body=(
                "The Zenodo 15868512 summary table is real curated data. Raw optical/infrasound archives "
                "are not bundled, so SKYQUAKE does not fabricate their waveforms. Synthetic scenarios are "
                "stored separately and labeled SYNTHETIC. Fusion probabilities are expert-rule heuristics, "
                "not calibrated posteriors."
            ),
            author="demo",
        )
    )
    db.add(
        Annotation(
            project_id=project.id,
            event_id=events[0].id if events else None,
            author="demo",
            kind="provenance",
            text="Review the source table hash and the absence of raw waveform imports before using this event in any analysis.",
        )
    )


def _seed_operations(db: Session) -> None:
    if db.scalar(select(func.count(FailureRecord.id))):
        return
    db.add_all(
        [
            FailureRecord(
                failure_code="fail_seed_clock",
                category="timing",
                event_code="SYN-2026-003",
                description="Synthetic station clock offset exceeded the review threshold.",
                root_cause="Injected 1400 ms offset in the contradictory-evidence scenario.",
                impact="Association and fusion uncertainty increased; human review required.",
                remediation="Check NTP/GNSS timing and exclude the affected channel until corrected.",
                is_synthetic=True,
            ),
            FailureRecord(
                failure_code="fail_seed_gap",
                category="data_gap",
                event_code="SYN-2026-004",
                description="Synthetic weak single-modality event has low completeness.",
                root_cause="Only one core modality available by scenario design.",
                impact="Conservative human-review routing.",
                remediation="Add independent optical or seismic context if available.",
                is_synthetic=True,
            ),
            FailureRecord(
                failure_code="fail_seed_connector",
                category="connector",
                event_code="",
                description="External data connectors can fail or rate-limit; errors must surface, not be replaced with fake data.",
                root_cause="Network, remote service policy, or schema change.",
                impact="Import or context request returns an explicit error state.",
                remediation="Retry later, check source status, and preserve the failed request in import_jobs.",
                is_synthetic=True,
            ),
        ]
    )
    db.add_all(
        [
            DriftAlert(
                metric="clock_offset_ms",
                baseline_value=0.0,
                current_value=1400.0,
                z_score=9.2,
                severity="critical",
                message="SYNTHETIC: station clock offset exceeds 1000 ms review threshold.",
            ),
            DriftAlert(
                metric="data_loss_pct",
                baseline_value=0.5,
                current_value=8.0,
                z_score=3.1,
                severity="warning",
                message="SYNTHETIC: elevated data loss in the demonstration network.",
            ),
        ]
    )


def seed_database() -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        _seed_users(db)
        stations = _seed_stations(db)
        sensors = _seed_sensors(db, stations)
        zenodo_events = _seed_zenodo_events(db, stations, sensors)
        synthetic_events = _seed_synthetic_events(db, stations, sensors)
        _seed_datasets(db)
        _seed_competitors(db)
        _seed_workflows(db)
        _seed_benchmark(db)
        _seed_research(db, zenodo_events + synthetic_events)
        _seed_operations(db)
        db.commit()
        print(
            f"[seed] users={db.scalar(select(func.count(User.id)))} stations={db.scalar(select(func.count(Station.id)))} "
            f"events={db.scalar(select(func.count(Event.id)))} observations={db.scalar(select(func.count(Observation.id)))} "
            f"competitors={db.scalar(select(func.count(Competitor.id)))}"
        )


if __name__ == "__main__":
    seed_database()
