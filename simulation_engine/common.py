"""Shared helpers for the SKYQUAKE laboratory engine.

Every helper here produces *synthetic* or *modeled* output. Nothing in this
module should be presented as observed data. Each lab result records an
explicit provenance label, the model version, the input configuration hash and
the random seed so a run can be reproduced.
"""

from __future__ import annotations

import hashlib
import json
import math
import time
from typing import Any, Callable

import numpy as np

from scientific_engine import physics
from scientific_engine import signal_processing as sp


LAB_PROVENANCE = {
    "label": "SYNTHETIC",
    "note": (
        "This laboratory generates a reproducible synthetic scenario using reduced-order "
        "models. It is not a measurement, forecast, detection, or operational product."
    ),
}


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def config_hash(params: dict[str, Any], seed: int) -> str:
    return hashlib.sha256(canonical_json({"params": params, "seed": seed}).encode("utf-8")).hexdigest()[:16]


def as_float(params: dict[str, Any], key: str, default: float) -> float:
    try:
        return float(params.get(key, default))
    except (TypeError, ValueError):
        return float(default)


def as_int(params: dict[str, Any], key: str, default: int) -> int:
    try:
        return int(round(float(params.get(key, default))))
    except (TypeError, ValueError):
        return int(default)


def as_bool(params: dict[str, Any], key: str, default: bool = False) -> bool:
    value = params.get(key, default)
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)


def as_str(params: dict[str, Any], key: str, default: str) -> str:
    return str(params.get(key, default))


def clamp(value: float, low: float, high: float) -> float:
    return float(max(low, min(high, value)))


def round_list(values: Any, digits: int = 5, limit: int | None = None) -> list[float]:
    arr = np.asarray(values, dtype=float).ravel()
    if limit is not None and arr.size > limit:
        idx = np.linspace(0, arr.size - 1, limit).astype(int)
        arr = arr[idx]
    return np.round(arr, digits).astype(float).tolist()


def metric(label: str, value: Any, unit: str = "", note: str = "") -> dict[str, Any]:
    if isinstance(value, (float, np.floating)):
        value = round(float(value), 4)
    return {"label": label, "value": value, "unit": unit, "note": note}


def _axis(values: Any, digits: int = 6) -> list[Any]:
    arr = np.asarray(values)
    if arr.dtype.kind in {"U", "S", "O", "b"}:
        return [bool(v) if isinstance(v, (bool, np.bool_)) else str(v) for v in arr.ravel().tolist()]
    return round_list(arr, digits)


def series(name: str, x: Any, y: Any, *, color: str | None = None, kind: str = "line") -> dict[str, Any]:
    item: dict[str, Any] = {
        "name": name,
        "x": _axis(x),
        "y": _axis(y),
        "kind": kind,
    }
    if color:
        item["color"] = color
    return item


def chart(
    kind: str,
    title: str,
    *,
    x_label: str = "",
    y_label: str = "",
    series_data: list[dict[str, Any]] | None = None,
    x: Any | None = None,
    y: Any | None = None,
    z: Any | None = None,
    note: str = "",
    options: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "kind": kind,
        "title": title,
        "x_label": x_label,
        "y_label": y_label,
        "series": series_data or [],
        "note": note,
    }
    if x is not None:
        payload["x"] = _axis(x)
    if y is not None:
        payload["y"] = _axis(y)
    if z is not None:
        z_arr = np.asarray(z, dtype=float)
        payload["z"] = np.round(z_arr, 5).astype(float).tolist()
    if options:
        payload["options"] = options
    return payload


def table(title: str, columns: list[str], rows: list[list[Any]], note: str = "") -> dict[str, Any]:
    return {"title": title, "columns": columns, "rows": rows, "note": note}


def result(
    lab_key: str,
    params: dict[str, Any],
    seed: int,
    *,
    metrics: list[dict[str, Any]],
    charts: list[dict[str, Any]] | None = None,
    tables: list[dict[str, Any]] | None = None,
    payload: dict[str, Any] | None = None,
    interpretation: list[str] | None = None,
    limitations: list[str] | None = None,
    status: str = "SYNTHETIC",
    started: float | None = None,
) -> dict[str, Any]:
    return {
        "lab_key": lab_key,
        "status": status,
        "provenance": dict(LAB_PROVENANCE),
        "seed": int(seed),
        "config_hash": config_hash(params, seed),
        "parameters": params,
        "metrics": metrics,
        "charts": charts or [],
        "tables": tables or [],
        "payload": payload or {},
        "interpretation": interpretation or [],
        "limitations": limitations or [],
        "runtime_ms": round((time.perf_counter() - started) * 1000.0, 2) if started is not None else None,
    }


def gaussian_pulse(t: np.ndarray, center_s: float, width_s: float) -> np.ndarray:
    width = max(float(width_s), 1e-6)
    return np.exp(-0.5 * ((t - center_s) / width) ** 2)


def synthetic_transient(
    fs: float,
    duration_s: float,
    frequency_hz: float,
    amplitude: float,
    *,
    center_s: float | None = None,
    width_s: float = 0.25,
    phase: float = 0.0,
    chirp_hz: float = 0.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Damped sinusoidal transient with a Gaussian envelope (synthetic)."""
    n = max(8, int(round(fs * duration_s)))
    t = np.arange(n, dtype=float) / fs
    center = duration_s * 0.45 if center_s is None else float(center_s)
    envelope = gaussian_pulse(t, center, width_s)
    instantaneous = frequency_hz + chirp_hz * (t - center)
    phase_s = 2.0 * math.pi * (frequency_hz * (t - center) + 0.5 * chirp_hz * (t - center) ** 2)
    carrier = np.sin(phase_s + phase)
    return t, amplitude * envelope * carrier


def colored_noise(rng: np.random.Generator, n: int, *, exponent: float = 0.0) -> np.ndarray:
    """Unit-RMS noise with a simple power-law spectrum (0=white, 1=pink-ish)."""
    white = rng.normal(size=n)
    if exponent <= 0:
        return white / max(np.std(white), 1e-9)
    spectrum = np.fft.rfft(white)
    freqs = np.fft.rfftfreq(n, d=1.0)
    scale = np.ones_like(freqs)
    scale[1:] = freqs[1:] ** (-exponent / 2.0)
    colored = np.fft.irfft(spectrum * scale, n=n)
    return colored / max(np.std(colored), 1e-9)


def apply_gaps(samples: np.ndarray, missing_pct: float, rng: np.random.Generator) -> tuple[np.ndarray, dict[str, Any]]:
    out = samples.copy()
    n = out.size
    missing = int(round(n * clamp(missing_pct, 0, 90) / 100.0))
    gaps: list[dict[str, int]] = []
    if missing > 0:
        # A handful of contiguous dropouts is more realistic than isolated holes.
        n_gaps = max(1, min(8, missing // max(1, n // 40)))
        each = max(1, missing // n_gaps)
        starts = rng.choice(max(1, n - each), size=n_gaps, replace=False)
        for start in starts:
            stop = min(n, int(start) + each)
            gaps.append({"start": int(start), "stop": stop, "samples": int(stop - start)})
            out[int(start):stop] = np.nan
    return out, {"missing_samples": int(missing), "missing_pct": round(100.0 * missing / n, 3), "gaps": gaps}


def add_outliers(samples: np.ndarray, outlier_pct: float, rng: np.random.Generator) -> tuple[np.ndarray, int]:
    out = samples.copy()
    n_out = int(round(out.size * clamp(outlier_pct, 0, 50) / 100.0))
    if n_out > 0:
        idx = rng.choice(out.size, size=n_out, replace=False)
        scale = max(float(np.nanstd(out)), 1e-6)
        out[idx] += rng.normal(0, 6.0 * scale, size=n_out)
    return out, n_out


def clip_saturation(samples: np.ndarray, saturation_pct: float, rng: np.random.Generator) -> tuple[np.ndarray, int]:
    out = samples.copy()
    limit = max(float(np.nanmax(np.abs(out))), 1e-9) * 0.82
    saturated = np.abs(out) >= limit
    n_target = int(round(out.size * clamp(saturation_pct, 0, 80) / 100.0))
    if n_target > 0:
        idx = np.flatnonzero(saturated)
        if idx.size == 0:
            idx = rng.choice(out.size, size=n_target, replace=False)
        out[idx] = np.sign(out[idx]) * limit
        return out, int(idx.size)
    return out, 0


def summarize_signal(samples: np.ndarray, fs: float, *, low_cut: float = 0.2, high_cut: float | None = None) -> dict[str, Any]:
    high = high_cut if high_cut is not None else min(fs / 2.0 * 0.9, 20.0)
    high = max(low_cut * 1.5, min(high, fs / 2.0 * 0.95))
    processed = sp.process_signal(
        samples,
        fs,
        low_cut_hz=low_cut,
        high_cut_hz=high,
        unit="Pa" if fs <= 200 else "normalized",
    )
    return {
        "processed": processed,
        "features": processed["features"],
        "quality": processed["quality"],
        "waveform": processed["waveform"],
        "spectrum": processed["spectrum"],
        "spectrogram": processed["spectrogram"],
    }


def signal_charts(
    summarized: dict[str, Any],
    *,
    title_prefix: str = "Synthetic",
    max_points: int = 600,
    max_spectrogram_bins: int = 80,
) -> list[dict[str, Any]]:
    waveform = summarized["waveform"]
    spectrum = summarized["spectrum"]
    spectrogram = summarized["spectrogram"]
    charts = [
        chart(
            "line",
            f"{title_prefix} waveform",
            x_label="Time (s)",
            y_label=waveform.get("unit", "amplitude"),
            series_data=[
                series("Processed", waveform["time_s"], waveform["processed"], color="#38bdf8"),
                series("Envelope", waveform["time_s"], waveform["envelope"], color="#f59e0b"),
            ],
            note="Zero-phase band-pass filtered; envelope is the Hilbert magnitude.",
        ),
        chart(
            "line",
            "Power spectral density",
            x_label="Frequency (Hz)",
            y_label="PSD",
            series_data=[series("Welch PSD", spectrum["frequencies_hz"], spectrum["psd"], color="#a78bfa")],
            note="Welch periodogram of the processed synthetic signal.",
        ),
    ]
    spec_x = spectrogram["time_s"]
    spec_y = spectrogram["frequencies_hz"]
    z = np.asarray(spectrogram["magnitude_db"], dtype=float)
    if z.shape[1] > max_spectrogram_bins:
        step = int(math.ceil(z.shape[1] / max_spectrogram_bins))
        z = z[:, ::step]
        spec_x = spec_x[::step]
    if z.shape[0] > max_spectrogram_bins:
        step = int(math.ceil(z.shape[0] / max_spectrogram_bins))
        z = z[::step, :]
        spec_y = spec_y[::step]
    charts.append(
        chart(
            "heatmap",
            "Spectrogram",
            x_label="Time (s)",
            y_label="Frequency (Hz)",
            x=spec_x,
            y=spec_y,
            z=z,
            note="Short-time Fourier transform magnitude (dB).",
        )
    )
    return charts


def feature_table(features: dict[str, Any], title: str = "Computed signal features") -> dict[str, Any]:
    keys = [
        "duration_s",
        "amplitude_peak",
        "amplitude_rms",
        "crest_factor",
        "kurtosis",
        "snr_db",
        "dominant_frequency_hz",
        "spectral_centroid_hz",
        "spectral_flatness",
        "spectral_entropy",
        "onset_estimate_s",
        "peak_count",
        "quality_score",
        "missing_pct",
        "saturation_pct",
        "outlier_pct",
        "detection_score",
    ]
    rows = [[k, round(float(features[k]), 6) if isinstance(features.get(k), (int, float, np.floating)) else features.get(k)] for k in keys if k in features]
    return table(title, ["Feature", "Value"], rows, note="Derived from the synthetic signal; not a validated detection threshold.")


def observation(
    modality: str,
    *,
    uid: str,
    station_code: str,
    observed_at: str,
    time_delay_s: float = 0.0,
    snr_db: float = 20.0,
    quality_score: float = 80.0,
    dominant_frequency_hz: float | None = None,
    detection_score: float = 0.8,
    synthetic: bool = True,
    conflict: str | None = None,
    clock_offset_ms: float = 0.0,
) -> dict[str, Any]:
    metadata = {"clock_offset_ms": float(clock_offset_ms), "transient": True}
    return {
        "observation_uid": uid,
        "modality": modality,
        "station_code": station_code,
        "observed_at": observed_at,
        "time_delay_s": round(float(time_delay_s), 4),
        "snr_db": round(float(max(0.0, snr_db)), 3),
        "quality_score": round(float(clamp(quality_score, 0, 100)), 3),
        "dominant_frequency_hz": dominant_frequency_hz,
        "detection_score": round(float(clamp(detection_score, 0, 1)), 4),
        "is_synthetic": bool(synthetic),
        "association_conflict": conflict,
        "metadata_json": metadata,
    }


def safe_call(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> dict[str, Any]:
    try:
        return {"ok": True, "value": fn(*args, **kwargs), "error": None}
    except Exception as exc:  # laboratory failures must be reported, not hidden
        return {"ok": False, "value": None, "error": f"{type(exc).__name__}: {exc}"}


def meteor_with_params(velocity: float, angle: float, mass: float, diameter: float) -> dict[str, Any]:
    return physics.meteor_entry(
        initial_velocity_km_s=clamp(velocity, 1.1, 72.0),
        entry_angle_deg=clamp(angle, 5.0, 90.0),
        initial_mass_kg=max(1.0, mass),
        diameter_m=max(0.05, diameter),
    )


def fidelity_note(lab_status: str) -> str:
    return (
        f"Scientific status: {lab_status} All numeric outputs are synthetic/modeled and are "
        "regenerated from the displayed parameters and seed."
    )


def scenario_observations(
    scenario: str,
    *,
    snr_db: float,
    quality: float,
    contradiction: bool = False,
    missing_modalities: int = 0,
    clock_offset_ms: float = 0.0,
    uid_prefix: str = "SYN",
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Build synthetic modality observations for classification/fusion labs.

    The mapping from one SNR knob to per-modality SNR is an explicit teaching
    convention, not a physical propagation model or a calibrated sensor model.
    """
    scenario = str(scenario).lower()
    base = max(0.0, float(snr_db))
    if scenario == "earthquake":
        snrs = {"seismic": base, "infrasound": max(0.0, base - 15.0), "optical": max(0.0, base - 20.0)}
        freq = {"seismic": 6.2, "infrasound": 4.1, "optical": None}
        quality_bias = {"seismic": 1.0, "infrasound": 0.75, "optical": 0.6}
    elif scenario == "atmospheric":
        snrs = {"seismic": max(0.0, base - 12.0), "infrasound": base, "optical": max(0.0, base - 6.0)}
        freq = {"seismic": 2.4, "infrasound": 2.1, "optical": None}
        quality_bias = {"seismic": 0.7, "infrasound": 1.0, "optical": 0.85}
    elif scenario == "contradictory":
        snrs = {"seismic": base + 4.0, "infrasound": base, "optical": base + 1.0}
        freq = {"seismic": 5.8, "infrasound": 1.4, "optical": None}
        quality_bias = {"seismic": 1.0, "infrasound": 1.0, "optical": 1.0}
        contradiction = True
    else:
        snrs = {"seismic": max(0.0, base - 16.0), "infrasound": base, "optical": base + 2.0}
        freq = {"seismic": 2.6, "infrasound": 1.25, "optical": None}
        quality_bias = {"seismic": 0.7, "infrasound": 1.0, "optical": 1.05}
    modalities = ["infrasound", "seismic", "optical"]
    removed = set()
    for mod in ["seismic", "optical", "infrasound"]:
        if len(removed) < int(missing_modalities):
            removed.add(mod)
    observations: list[dict[str, Any]] = []
    for i, mod in enumerate(modalities):
        if mod in removed:
            continue
        obs_quality = max(0.0, min(100.0, quality * quality_bias[mod]))
        conflict = None
        if contradiction and mod == "seismic":
            conflict = "Synthetic timing contradiction: seismic arrival precedes the modeled atmospheric source."
        observations.append(
            observation(
                mod,
                uid=f"{uid_prefix}-{mod.upper()}-01",
                station_code={"infrasound": "I51H1", "seismic": "IU-ANMO", "optical": "CAM-04"}[mod],
                observed_at=f"2026-01-01T00:00:0{i}.000Z",
                time_delay_s={"infrasound": 18.0, "seismic": 4.5, "optical": 0.0}[mod],
                snr_db=snrs[mod],
                quality_score=obs_quality,
                dominant_frequency_hz=freq[mod],
                detection_score=min(1.0, 0.25 + 0.75 * min(1.0, snrs[mod] / 30.0)),
                conflict=conflict,
                clock_offset_ms=clock_offset_ms,
            )
        )
    if missing_modalities >= 3:
        observations.append(
            observation(
                "environmental",
                uid=f"{uid_prefix}-ENV-01",
                station_code="NWS-POINT",
                observed_at="2026-01-01T00:00:00.000Z",
                time_delay_s=0.0,
                snr_db=0.0,
                quality_score=quality,
                dominant_frequency_hz=None,
                detection_score=0.1,
            )
        )
    context = {
        "scenario": scenario,
        "requested_snr_db": base,
        "modality_snr_db": {k: round(v, 3) for k, v in snrs.items()},
        "removed_modalities": sorted(removed),
        "contradiction_injected": bool(contradiction),
        "mapping_note": (
            "Per-modality SNR values are synthetic teaching inputs derived from one slider; "
            "they are not measurements or calibrated sensor responses."
        ),
    }
    return observations, context

