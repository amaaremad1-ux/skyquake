"""Physically gated seismic modeling for airbursts and earthquake scenarios.

An airburst is not assumed to generate detectable seismic waves. Ground
coupling is scaled by deposited energy and burst altitude, and stations report
"not detected" with an explicit reason when the modeled motion is below the
station threshold.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta
from typing import Any

import numpy as np

from .trajectory import haversine_km, initial_bearing_deg

ASSUMPTIONS = [
    "A layered crustal travel-time approximation is used (direct P/S, Pn/Sn, and a surface-wave branch).",
    "Airburst ground coupling decreases exponentially with burst altitude; high airbursts are often undetectable.",
    "Amplitude scaling is an empirical point-source relation, not a full waveform inversion or finite-fault model.",
    "Site effects, 3-D Earth structure, radiation pattern, and instrument response are not resolved.",
]
LIMITATIONS = [
    "Travel times can differ from real Earth structure by seconds at regional distances.",
    "The seismic magnitude equivalent is not an official magnitude and must not be reported as one.",
    "No claim is made that a real airburst would be detected by any specific real station.",
]


def airburst_source(ground_truth: dict[str, Any], advanced: dict[str, float]) -> dict[str, Any]:
    deposited = max(1.0, float(ground_truth.get("deposited_energy_to_peak_j") or ground_truth["total_deposited_energy_j"]))
    altitude = max(0.0, float(ground_truth["altitude_km"]))
    coupling_efficiency = float(advanced["seismic_coupling_efficiency"])
    altitude_factor = math.exp(-altitude / 10.0)
    seismic_energy = deposited * coupling_efficiency * altitude_factor
    magnitude_equivalent = (math.log10(max(1.0, seismic_energy)) - 4.8) / 1.5
    detectable = seismic_energy >= 1.0e6 and magnitude_equivalent >= 0.0
    reason = None
    if not detectable:
        reason = (
            "Modeled ground coupling is below the detection gate. A high-altitude or low-energy "
            "airburst is not assumed to produce a detectable seismic signal."
        )
    return {
        "source_type": "airburst",
        "latitude": float(ground_truth["latitude"]),
        "longitude": float(ground_truth["longitude"]),
        "depth_km": 0.0,
        "altitude_km": altitude,
        "origin_utc": ground_truth["utc"],
        "deposited_energy_j": deposited,
        "coupling_efficiency": coupling_efficiency,
        "altitude_coupling_factor": round(altitude_factor, 6),
        "seismic_energy_j": float(seismic_energy),
        "magnitude_equivalent": round(float(magnitude_equivalent), 3),
        "detectable": detectable,
        "reason": reason,
    }


def earthquake_source(params: dict[str, Any], magnitude: float, depth_km: float) -> dict[str, Any]:
    magnitude = float(magnitude)
    depth_km = float(depth_km)
    if not 0.0 <= magnitude <= 9.5:
        raise ValueError("Earthquake magnitude must be between 0 and 9.5")
    if depth_km <= 0 or depth_km > 700:
        raise ValueError("Earthquake depth must be between 0 and 700 km")
    energy = 10 ** (1.5 * magnitude + 4.8)
    return {
        "source_type": "earthquake",
        "latitude": float(params["initial_latitude_deg"]),
        "longitude": float(params["initial_longitude_deg"]),
        "depth_km": depth_km,
        "altitude_km": 0.0,
        "origin_utc": params["initial_utc"],
        "seismic_energy_j": float(energy),
        "magnitude_equivalent": magnitude,
        "coupling_efficiency": 1.0,
        "altitude_coupling_factor": 1.0,
        "detectable": True,
        "reason": None,
    }


def travel_times(distance_km: float, depth_km: float, mode: str = "layered_crust") -> dict[str, float]:
    distance = max(0.1, float(distance_km))
    depth = max(0.0, float(depth_km))
    hypocentral = math.hypot(distance, depth)
    direct_p = hypocentral / 6.0
    direct_s = hypocentral / 3.5
    if mode == "homogeneous_halfspace":
        p = direct_p
        s = direct_s
    else:
        pn = 0.6 + distance / 8.05
        sn = 1.2 + distance / 4.55
        p = min(direct_p, pn) if distance > 150 else direct_p
        s = min(direct_s, sn) if distance > 150 else direct_s
    surface = distance / 3.6 + 0.6 + 0.00016 * distance
    return {
        "p_s": round(float(p), 4),
        "s_s": round(float(s), 4),
        "surface_s": round(float(surface), 4),
        "s_minus_p_s": round(float(s - p), 4),
        "hypocentral_km": round(float(hypocentral), 3),
    }


def simulate_seismic(
    params: dict[str, Any],
    advanced: dict[str, float],
    source: dict[str, Any],
    stations: list[dict[str, Any]],
    seed: int = 42,
) -> dict[str, Any]:
    mode = str(params["seismic_propagation_mode"])
    fs = 20.0
    rng = np.random.default_rng(seed + 2207)
    event_time = datetime.fromisoformat(str(source["origin_utc"]).replace("Z", "+00:00"))
    magnitude = float(source["magnitude_equivalent"])
    source_energy = float(source["seismic_energy_j"])
    results: list[dict[str, Any]] = []
    best: dict[str, Any] | None = None

    for station in stations:
        if not station.get("available", True) or "seismic" not in (station.get("modalities") or []):
            results.append(
                {
                    **{key: station[key] for key in ("station_code", "name", "latitude", "longitude", "station_kind", "modalities")},
                    "detected": False,
                    "status": "unavailable_for_seismic",
                    "reason": "Station is disabled or has no seismic channel.",
                }
            )
            continue
        distance = haversine_km(
            source["latitude"], source["longitude"], float(station["latitude"]), float(station["longitude"])
        )
        bearing = initial_bearing_deg(
            source["latitude"], source["longitude"], float(station["latitude"]), float(station["longitude"])
        )
        times = travel_times(distance, float(source["depth_km"]), mode)
        # Empirical point-source amplitude relation. The magnitude is an
        # equivalent derived from modeled energy, not an official magnitude.
        log_amplitude = (
            0.5 * magnitude
            - 1.2 * math.log10(max(distance, 10.0) / 100.0)
            - 0.0025 * (distance / 100.0)
            + 0.9
        )
        amplitude = 10.0 ** log_amplitude
        noise = float(station.get("noise_um_s", 0.25))
        snr_db = 20.0 * math.log10(max(1e-9, amplitude / max(1e-9, noise)))
        threshold = float(station.get("detection_threshold_db", 6.0))
        coupling_ok = bool(source.get("detectable", True)) and source_energy >= 1.0e6
        detected = bool(coupling_ok and snr_db >= threshold and amplitude >= 1.5 * noise)

        timing_s = float(station.get("time_accuracy_ms", 10.0)) / 1000.0
        model_sigma_s = 0.004 * times["p_s"]
        pick_sigma = math.sqrt(
            timing_s**2
            + model_sigma_s**2
            + (0.12 + 0.8 / max(1.0, 10 ** (snr_db / 20.0))) ** 2
        )
        pick_error = float(rng.normal(0.0, pick_sigma)) if detected else 0.0
        picked_p = times["p_s"] + pick_error
        arrival_utc = (event_time + timedelta(seconds=picked_p)).isoformat()

        window_before = 8.0
        window_after = 62.0
        time_axis = np.arange(-window_before, window_after, 1.0 / fs)
        trace = rng.normal(0.0, noise, time_axis.size)
        if detected:
            p_amplitude = max(0.2, amplitude * 0.38)
            s_amplitude = max(0.3, amplitude * 0.72)
            p_shift = (time_axis - times["p_s"] - pick_error) / 0.55
            trace += p_amplitude * np.exp(-0.5 * p_shift**2) * np.sin(2 * math.pi * 5.5 * (time_axis - times["p_s"] - pick_error))
            s_shift = (time_axis - times["s_s"] - pick_error) / 1.1
            trace += s_amplitude * np.exp(-0.5 * s_shift**2) * np.sin(2 * math.pi * 2.3 * (time_axis - times["s_s"] - pick_error))
            if magnitude >= 3.0:
                surface_shift = (time_axis - times["surface_s"] - pick_error) / 4.0
                trace += 0.55 * amplitude * np.exp(-0.5 * surface_shift**2) * np.sin(
                    2 * math.pi * 0.3 * (time_axis - times["surface_s"] - pick_error)
                )
        peak = float(np.max(np.abs(trace))) if trace.size else 0.0
        measured_snr = 20.0 * math.log10(max(1e-12, peak / max(1e-9, noise))) if peak > 0 else 0.0
        quality = round(float(np.clip((measured_snr - threshold) / 40.0, 0.0, 1.0) * 100.0), 2)
        stride = max(1, math.ceil(time_axis.size / 240))
        preview = {
            "time_s": [round(float(value), 3) for value in time_axis[::stride]],
            "velocity_um_s": [round(float(value), 5) for value in trace[::stride]],
            "sample_rate_hz": fs,
            "window": "seconds relative to picked P onset",
        }
        entry = {
            "station_code": station["station_code"],
            "name": station.get("name", station["station_code"]),
            "latitude": station["latitude"],
            "longitude": station["longitude"],
            "station_kind": station.get("station_kind", "combined"),
            "modalities": station.get("modalities", []),
            "distance_km": round(distance, 3),
            "azimuth_deg": round(bearing, 2),
            "p_arrival_s": times["p_s"],
            "s_arrival_s": times["s_s"],
            "surface_arrival_s": times["surface_s"],
            "s_minus_p_s": times["s_minus_p_s"],
            "predicted_amplitude_um_s": round(amplitude, 4),
            "noise_um_s": noise,
            "predicted_snr_db": round(snr_db, 2),
            "snr_db": round(measured_snr, 2),
            "detection_threshold_db": threshold,
            "detected": detected,
            "status": "detected" if detected else ("source_not_coupled" if not coupling_ok else "below_threshold"),
            "reason": None if detected else (source.get("reason") or "Modeled ground motion is below the station threshold."),
            "picked_p_arrival_s": round(picked_p, 4),
            "picked_p_arrival_utc": arrival_utc,
            "arrival_uncertainty_s": round(pick_sigma, 3),
            "model_uncertainty_s": round(model_sigma_s, 3),
            "data_quality": quality,
            "waveform_preview": preview,
        }
        results.append(entry)
        if detected and (best is None or measured_snr > best["snr_db"]):
            best = {**entry, "trace": trace, "time_axis": time_axis}

    detected_entries = [item for item in results if item.get("detected")]
    first_arrival = min([item["picked_p_arrival_s"] for item in detected_entries] or [0.0])
    summary = {
        "station_count": len(results),
        "detected_count": len(detected_entries),
        "detection_fraction": round(len(detected_entries) / max(1, len(results)), 4),
        "max_snr_db": round(max([item.get("snr_db", 0.0) for item in results] or [0.0]), 2),
        "median_s_minus_p_s": round(float(np.median([item.get("s_minus_p_s", 0.0) for item in detected_entries] or [0.0])), 3),
        "first_arrival_s": round(first_arrival, 3),
    }
    return {
        "model_version": "seismic-1.0",
        "mode": mode,
        "source": source,
        "stations": results,
        "best_waveform": {
            "station_code": best["station_code"],
            **(best["waveform_preview"] if best else {"time_s": [], "velocity_um_s": [], "sample_rate_hz": fs}),
        }
        if best
        else None,
        "summary": summary,
        "assumptions": ASSUMPTIONS,
        "limitations": LIMITATIONS,
        "units": {"distance": "km", "arrival_time": "s", "velocity": "µm/s", "depth": "km"},
    }
