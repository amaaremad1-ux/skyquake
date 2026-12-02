from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from scientific_engine import signal_processing as sp

from ..api_utils import get_or_404, observation_dict, sensor_dict, station_dict
from ..database import get_db
from ..models import Event, Observation, ProcessingRecord, Sensor, Station, User, Waveform
from ..schemas import SignalProcessRequest, WaveletRequest
from ..security import audit, current_user, enforce_write_rate
from ..serializers import row_dict

router = APIRouter(prefix="/observations", tags=["observations"])


def _load_samples(db: Session, observation_id: int) -> tuple[np.ndarray, float, str, Waveform]:
    observation = get_or_404(db, Observation, observation_id, "Observation")
    waveform = db.scalar(
        select(Waveform).where(Waveform.observation_id == observation.id).order_by(Waveform.id.desc())
    )
    if not waveform:
        raise HTTPException(
            status_code=409,
            detail=(
                "No stored waveform is available for this observation. Real curated summary-table "
                "observations intentionally have no substituted synthetic waveform."
            ),
        )
    path = Path(waveform.file_path)
    if not path.exists():
        raise HTTPException(status_code=410, detail="The stored waveform file is missing from the data directory")
    amplitudes: list[float] = []
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            try:
                amplitudes.append(float(row["amplitude"]))
            except (KeyError, TypeError, ValueError):
                continue
    if len(amplitudes) < 32:
        raise HTTPException(status_code=422, detail="Stored waveform has fewer than 32 readable samples")
    fs = float(waveform.sample_rate_hz or observation.sampling_rate_hz)
    if fs <= 0:
        raise HTTPException(status_code=422, detail="Stored waveform has no valid sampling rate")
    return np.asarray(amplitudes, dtype=float), fs, observation.amplitude_unit, waveform


def _decimate_series(time: np.ndarray, values: np.ndarray, max_points: int) -> tuple[list[float], list[float]]:
    step = max(1, int(math.ceil(values.size / max_points)))
    return time[::step].round(6).tolist(), values[::step].round(8).tolist()


@router.get("")
def list_observations(
    event_id: int | None = None,
    station_id: int | None = None,
    modality: str | None = None,
    synthetic: bool | None = None,
    processing_status: str | None = None,
    q: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> dict:
    query = select(Observation)
    count_query = select(func.count()).select_from(Observation)
    conditions = []
    if event_id:
        conditions.append(Observation.event_id == event_id)
    if station_id:
        conditions.append(Observation.station_id == station_id)
    if modality:
        conditions.append(Observation.modality == modality)
    if synthetic is not None:
        conditions.append(Observation.is_synthetic.is_(synthetic))
    if processing_status:
        conditions.append(Observation.processing_status == processing_status)
    if q:
        conditions.append(Observation.observation_uid.ilike(f"%{q}%"))
    for condition in conditions:
        query = query.where(condition)
        count_query = count_query.where(condition)
    total = int(db.scalar(count_query) or 0)
    rows = db.scalars(query.order_by(Observation.observed_at.desc(), Observation.id.desc()).offset(offset).limit(limit)).all()
    waveform_ids = set(
        db.scalars(select(Waveform.observation_id).where(Waveform.observation_id.in_([row.id for row in rows]))).all()
    ) if rows else set()
    items = []
    for row in rows:
        data = observation_dict(db, row, include_waveform=False)
        data["has_waveform"] = row.id in waveform_ids
        data["provenance_label"] = "SYNTHETIC" if row.is_synthetic else "REAL"
        items.append(data)
    modality_rows = db.execute(
        select(Observation.modality, func.count(Observation.id)).group_by(Observation.modality)
    ).all()
    return {
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset,
        "modalities": [{"value": modality_name, "count": int(count)} for modality_name, count in modality_rows],
        "notice": "Real summary-table observations have no waveform. Synthetic waveform files are labeled SYNTHETIC.",
    }


@router.get("/{observation_id}")
def observation_detail(observation_id: int, db: Session = Depends(get_db)) -> dict:
    obs = get_or_404(db, Observation, observation_id, "Observation")
    station = db.get(Station, obs.station_id) if obs.station_id else None
    sensor = db.get(Sensor, obs.sensor_id) if obs.sensor_id else None
    event = db.get(Event, obs.event_id) if obs.event_id else None
    records = db.scalars(
        select(ProcessingRecord).where(ProcessingRecord.observation_id == obs.id).order_by(ProcessingRecord.started_at.desc())
    ).all()
    return {
        "observation": observation_dict(db, obs),
        "station": station_dict(db, station) if station else None,
        "sensor": sensor_dict(sensor, station) if sensor else None,
        "event": row_dict(event) if event else None,
        "processing_records": [row_dict(record) for record in records],
        "provenance": {
            "label": "SYNTHETIC" if obs.is_synthetic else "REAL",
            "details": obs.provenance or {},
        },
    }


@router.get("/{observation_id}/waveform")
def waveform_data(
    observation_id: int,
    max_points: int = Query(default=2000, ge=100, le=20000),
    db: Session = Depends(get_db),
) -> dict:
    samples, fs, unit, waveform = _load_samples(db, observation_id)
    time = np.arange(samples.size) / fs
    env = sp.envelope(samples)
    xs, ys = _decimate_series(time, samples, max_points)
    _, env_values = _decimate_series(time, env, max_points)
    return {
        "observation_id": observation_id,
        "time_s": xs,
        "amplitude": ys,
        "envelope": env_values,
        "unit": unit,
        "sampling_rate_hz": fs,
        "n_samples": int(samples.size),
        "decimated_points": len(xs),
        "waveform": row_dict(waveform),
        "provenance": "SYNTHETIC stored waveform file" if not (db.get(Observation, observation_id).is_synthetic is False) else "Real waveform file",
        "checksum_note": "The file is immutable in this application; processing results are stored separately.",
    }


@router.get("/{observation_id}/waveform.csv")
def download_waveform(observation_id: int, db: Session = Depends(get_db)):
    _, _, _, waveform = _load_samples(db, observation_id)
    path = Path(waveform.file_path)
    return FileResponse(path, media_type="text/csv", filename=f"{path.stem}.csv")


@router.post("/{observation_id}/process")
def process_observation(
    observation_id: int,
    payload: SignalProcessRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    enforce_write_rate(request)
    if payload.observation_id != observation_id:
        raise HTTPException(status_code=422, detail="observation_id in body must match the route")
    samples, fs, unit, waveform = _load_samples(db, observation_id)
    nyquist = fs / 2
    high = min(payload.high_cut_hz, nyquist * 0.9)
    if payload.low_cut_hz >= high:
        raise HTTPException(status_code=422, detail=f"Analysis band is invalid for Nyquist {nyquist:.1f} Hz")
    try:
        result = sp.process_signal(
            samples,
            fs,
            detrend=payload.detrend,
            demean=payload.demean,
            bandpass=payload.bandpass,
            low_cut_hz=payload.low_cut_hz,
            high_cut_hz=high,
            notch_hz=payload.notch_hz,
            window=payload.window,
            nperseg=min(payload.nperseg, max(64, samples.size // 2)),
            unit=unit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    result["applied_high_cut_hz"] = high
    result["nyquist_hz"] = nyquist
    result["waveform_checksum_sha256"] = waveform.checksum_sha256
    result["provenance"] = {
        "label": "SYNTHETIC" if db.get(Observation, observation_id).is_synthetic else "REAL",
        "note": "Computed from the stored waveform. Zero-phase filtering is non-causal and not suitable for real-time onset timing.",
    }
    if payload.max_frequency_hz:
        limit = payload.max_frequency_hz
        spectrum = result["spectrum"]
        keep = [i for i, value in enumerate(spectrum["fft_frequencies_hz"]) if value <= limit]
        result["spectrum"] = {
            "frequencies_hz": [spectrum["frequencies_hz"][i] for i in keep if i < len(spectrum["frequencies_hz"])],
            "psd": [spectrum["psd"][i] for i in keep if i < len(spectrum["psd"])],
            "fft_frequencies_hz": [spectrum["fft_frequencies_hz"][i] for i in keep],
            "fft_amplitude": [spectrum["fft_amplitude"][i] for i in keep],
        }
        spectrogram_frequencies = result["spectrogram"]["frequencies_hz"]
        keep_rows = [i for i, value in enumerate(spectrogram_frequencies) if value <= limit]
        result["spectrogram"]["frequencies_hz"] = [spectrogram_frequencies[i] for i in keep_rows]
        result["spectrogram"]["magnitude_db"] = [result["spectrogram"]["magnitude_db"][i] for i in keep_rows]
    record = ProcessingRecord(
        observation_id=observation_id,
        operation="signal_processing",
        parameters=payload.model_dump(),
        result_summary={
            "config_hash": result["config_hash"],
            "features": result["features"],
            "methods": result["methods"],
        },
        config_hash=result["config_hash"],
        status="completed",
    )
    db.add(record)
    observation = db.get(Observation, observation_id)
    observation.processing_status = "processed"
    observation.detection_score = float(result["features"].get("detection_score", observation.detection_score))
    audit(db, user, "observation.processed", observation.observation_uid, {"config_hash": result["config_hash"]})
    db.commit()
    return {"result": result, "processing_record": row_dict(record), "observation": observation_dict(db, observation)}


@router.post("/{observation_id}/wavelet")
def wavelet_transform(
    observation_id: int,
    payload: WaveletRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    enforce_write_rate(request)
    if payload.observation_id != observation_id:
        raise HTTPException(status_code=422, detail="observation_id in body must match the route")
    samples, fs, unit, _ = _load_samples(db, observation_id)
    try:
        result = sp.cwt_ricker(
            samples,
            fs,
            min_hz=payload.min_frequency_hz,
            max_hz=payload.max_frequency_hz,
            n_freq=payload.n_frequencies,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    power = result["power"]
    time = result["time_s"]
    freqs = result["frequencies_hz"]
    time_idx = np.linspace(0, time.size - 1, min(320, time.size)).astype(int)
    freq_idx = np.linspace(0, freqs.size - 1, min(64, freqs.size)).astype(int)
    record = ProcessingRecord(
        observation_id=observation_id,
        operation="cwt_ricker",
        parameters=payload.model_dump(),
        result_summary={"n_frequencies": int(freqs.size), "n_samples": int(time.size), "unit": unit},
        config_hash=hashlib.sha256(json.dumps(payload.model_dump(), sort_keys=True).encode()).hexdigest()[:16],
        status="completed",
    )
    db.add(record)
    audit(db, user, "observation.wavelet", str(observation_id), {"wavelet": payload.wavelet})
    db.commit()
    return {
        "observation_id": observation_id,
        "wavelet": payload.wavelet,
        "frequencies_hz": freqs[freq_idx].round(4).tolist(),
        "time_s": time[time_idx].round(4).tolist(),
        "power": np.round(power[np.ix_(freq_idx, time_idx)], 10).tolist(),
        "note": "Ricker CWT magnitudes are normalized and comparable across scales; they are not calibrated physical amplitudes.",
        "processing_record": row_dict(record),
    }


@router.post("/cross-correlation")
def cross_correlate(
    payload: dict[str, Any],
    db: Session = Depends(get_db),
) -> dict:
    first_id = int(payload.get("first_observation_id", 0))
    second_id = int(payload.get("second_observation_id", 0))
    max_lag_s = float(payload.get("max_lag_s", 10.0))
    if first_id == second_id:
        raise HTTPException(status_code=422, detail="Choose two different observations")
    first, fs_first, unit_first, _ = _load_samples(db, first_id)
    second, fs_second, _, _ = _load_samples(db, second_id)
    if abs(fs_first - fs_second) / max(fs_first, fs_second) > 0.005:
        raise HTTPException(status_code=422, detail="Observations must share the same sampling rate for this simple correlation")
    first = first - np.mean(first)
    second = second - np.mean(second)
    if np.std(first) < 1e-12 or np.std(second) < 1e-12:
        raise HTTPException(status_code=422, detail="One channel is constant and cannot be correlated")
    result = sp.cross_correlation(first, second, fs_first, max_lag_s=min(max_lag_s, 60.0), normalize=True)
    lags = np.asarray(result["lags_s"])
    corr = np.asarray(result["correlation"])
    step = max(1, int(math.ceil(corr.size / 1200)))
    return {
        "first_observation_id": first_id,
        "second_observation_id": second_id,
        "unit": unit_first,
        "best_lag_s": round(result["best_lag_s"], 6),
        "best_correlation": round(result["best_correlation"], 6),
        "lags_s": lags[::step].round(6).tolist(),
        "correlation": corr[::step].round(6).tolist(),
        "normalization": result["normalization"],
        "max_lag_s": result["max_lag_s"],
        "caveat": "A correlation peak is not proof of a shared source; propagation, filtering and noise can create false associations.",
    }
