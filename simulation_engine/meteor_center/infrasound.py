"""Atmospheric infrasound generation and propagation.

The model is deliberately reduced-order. It converts a fraction of the
deposited airburst energy into acoustic power, spreads it geometrically,
applies a frequency-dependent absorption term, and uses a wind-adjusted
effective celerity. It does not solve the acoustic wave equation or resolve
stratospheric ducts, shadow zones, or terrain.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta
from typing import Any

import numpy as np
from scipy import signal as scipy_signal

from .atmosphere import atmosphere_at
from .trajectory import haversine_km, initial_bearing_deg

ASSUMPTIONS = [
    "Acoustic power is a fixed fraction (scenario advanced setting) of the modeled deposited energy.",
    "Propagation is treated as a single effective celerity with a horizontal wind projection; no ray tracing.",
    "Absorption is a broad empirical frequency-dependent term, not a full atmospheric absorption model.",
    "The synthetic waveform is an N-wave-like pulse; it is not a measured or predicted pressure record.",
    "Station noise is stationary Gaussian noise; real infrasound noise is strongly non-stationary.",
]
LIMITATIONS = [
    "Shadow zones and stratospheric returns are not resolved, so detection ranges are illustrative.",
    "Amplitude calibration is not validated against a real infrasound network.",
    "Near-source nonlinear propagation and terrain effects are excluded.",
]


def _dominant_frequency(trace: np.ndarray, fs: float) -> float:
    if trace.size < 8:
        return 0.0
    windowed = trace * np.hanning(trace.size)
    spectrum = np.abs(np.fft.rfft(windowed))
    frequencies = np.fft.rfftfreq(trace.size, 1.0 / fs)
    if spectrum.size <= 1:
        return 0.0
    index = int(np.argmax(spectrum[1:]) + 1)
    return float(frequencies[index])


def simulate_infrasound(
    params: dict[str, Any],
    advanced: dict[str, float],
    ground_truth: dict[str, Any],
    stations: list[dict[str, Any]],
    seed: int = 42,
) -> dict[str, Any]:
    energy = max(1.0, float(ground_truth.get("deposited_energy_to_peak_j") or ground_truth["total_deposited_energy_j"]))
    burst_altitude_km = max(0.1, float(ground_truth.get("altitude_km") or 0.0))
    source_lat = float(ground_truth["latitude"])
    source_lon = float(ground_truth["longitude"])
    event_time = datetime.fromisoformat(str(ground_truth["utc"]).replace("Z", "+00:00"))
    mode = str(params["infrasound_propagation_mode"])
    acoustic_efficiency = float(advanced["acoustic_efficiency"])
    tau = 2.0
    fs = 20.0
    atmospheric = atmosphere_at(0.0, params["atmosphere_model"], params["surface_pressure_pa"], params["atmospheric_temperature_k"])
    c0 = atmospheric["sound_speed_m_s"]
    rho0 = atmospheric["density_kg_m3"]
    acoustic_energy = acoustic_efficiency * energy
    source_frequency = min(1.6, max(0.12, 1.1 * (energy / 1.0e12) ** -0.11))
    results: list[dict[str, Any]] = []
    best: dict[str, Any] | None = None
    fallback: dict[str, Any] | None = None
    rng = np.random.default_rng(seed + 1103)

    for index, station in enumerate(stations):
        if not station.get("available", True) or "infrasound" not in (station.get("modalities") or []):
            results.append(
                {
                    **{key: station[key] for key in ("station_code", "name", "latitude", "longitude", "station_kind", "modalities")},
                    "detected": False,
                    "status": "unavailable_for_infrasound",
                    "reason": "Station is disabled or has no infrasound channel.",
                }
            )
            continue
        distance = haversine_km(source_lat, source_lon, float(station["latitude"]), float(station["longitude"]))
        bearing = initial_bearing_deg(source_lat, source_lon, float(station["latitude"]), float(station["longitude"]))
        # Effective celerity uses a representative stratospheric altitude
        # (35 km) so the value is not the ground sound speed alone.
        celerity = _celerity(params, mode, bearing, c0)
        slant = math.hypot(distance, burst_altitude_km)
        # Unresolved atmospheric structure: a per-path perturbation that the
        # estimator cannot invert, and that is carried into the reported
        # arrival-time uncertainty instead of being hidden.
        path_perturbation = float(rng.normal(0.0, 0.010))
        travel_time = slant * 1000.0 / celerity * (1.0 + path_perturbation)
        propagation_m = max(5.0e3, slant * 1000.0)
        intensity = acoustic_energy / (2.0 * math.pi * propagation_m**2 * tau)
        pressure_rms = math.sqrt(max(0.0, rho0 * celerity * intensity))
        absorption_np = 2.0e-7 * (max(0.05, source_frequency) / 0.5) ** 1.2 * propagation_m
        pressure_rms *= math.exp(-absorption_np)
        noise = float(station.get("noise_pa", 0.02))
        if pressure_rms <= 0:
            snr_db = -999.0
        else:
            snr_db = 20.0 * math.log10(max(1e-12, pressure_rms / max(1e-9, noise)))
        threshold = float(station.get("detection_threshold_db", 6.0))
        detected = bool("infrasound" in station.get("modalities", []) and snr_db >= threshold and pressure_rms >= 1.5 * noise)
        # Picking error is larger for weak signals and station clock offsets.
        timing_s = float(station.get("time_accuracy_ms", 10.0)) / 1000.0
        model_sigma_s = max(2.0, 0.015 * travel_time)
        pick_sigma = math.sqrt(
            timing_s**2
            + model_sigma_s**2
            + (0.6 + 1.6 / max(1.0, 10 ** (snr_db / 20.0))) ** 2
        )
        pick_error = float(rng.normal(0.0, pick_sigma)) if detected else 0.0
        picked_arrival_s = travel_time + pick_error
        arrival_utc = (event_time + timedelta(seconds=travel_time + pick_error)).isoformat()
        true_arrival_utc = (event_time + timedelta(seconds=travel_time)).isoformat()

        window_before = 12.0
        window_after = 43.0
        time_axis = np.arange(-window_before, window_after, 1.0 / fs)
        trace = rng.normal(0.0, noise, time_axis.size)
        if detected:
            width = max(0.55, 1.35 / max(0.2, source_frequency))
            shifted = (time_axis - pick_error) / width
            pulse = -1.7 * pressure_rms * shifted * np.exp(-0.5 * shifted**2)
            trace += pulse
            # Weak stratospheric return with a delay and lower amplitude.
            delayed = shifted - min(4.5, 8.0 / max(0.2, source_frequency))
            trace += 0.22 * pressure_rms * (-1.4) * delayed * np.exp(-0.5 * delayed**2)
        peak = float(np.max(np.abs(trace))) if trace.size else 0.0
        rms = float(np.sqrt(np.mean(trace**2))) if trace.size else 0.0
        measured_frequency = _dominant_frequency(trace, fs)
        measured_snr = 20.0 * math.log10(max(1e-12, peak / max(1e-9, noise))) if peak > 0 else 0.0
        quality = round(float(np.clip((measured_snr - threshold) / 34.0, 0.0, 1.0) * 100.0), 2)
        preview_stride = max(1, math.ceil(time_axis.size / 220))
        preview = {
            "time_s": [round(float(value), 3) for value in time_axis[::preview_stride]],
            "pressure_pa": [round(float(value), 6) for value in trace[::preview_stride]],
            "sample_rate_hz": fs,
            "window": "seconds relative to picked onset",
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
            "effective_celerity_m_s": round(celerity, 2),
            "predicted_arrival_s": round(travel_time, 3),
            "picked_arrival_s": round(picked_arrival_s, 3),
            "picked_arrival_utc": arrival_utc,
            "true_arrival_utc": true_arrival_utc,
            "arrival_uncertainty_s": round(pick_sigma, 3),
            "model_uncertainty_s": round(model_sigma_s, 3),
            "peak_pa": round(peak, 6),
            "rms_pa": round(rms, 6),
            "noise_pa": noise,
            "dominant_frequency_hz": round(measured_frequency, 4),
            "source_frequency_hz": round(source_frequency, 4),
            "snr_db": round(measured_snr, 2),
            "predicted_snr_db": round(snr_db, 2),
            "absorption_np": round(absorption_np, 4),
            "detection_threshold_db": threshold,
            "detected": detected,
            "status": "detected" if detected else "below_threshold",
            "data_quality": quality,
            "waveform_preview": preview,
        }
        results.append(entry)
        if detected and (best is None or measured_snr > best["snr_db"]):
            best = {**entry, "trace": trace, "time_axis": time_axis}
        if fallback is None or rms > fallback["rms_pa"]:
            fallback = {**entry, "trace": trace, "time_axis": time_axis}

    spectrogram = None
    best_waveform = None
    selected = best or fallback
    noise_only = best is None
    if selected is not None:
        trace = selected["trace"]
        nperseg = int(min(128, max(32, trace.size // 8)))
        noverlap = int(nperseg * 0.75)
        frequencies, times, power = scipy_signal.spectrogram(trace, fs=fs, nperseg=nperseg, noverlap=noverlap, scaling="density")
        mask = frequencies <= 5.0
        frequencies = frequencies[mask]
        power = power[mask]
        db = 10.0 * np.log10(np.maximum(power, 1e-18))
        if db.size:
            db = db - float(np.max(db))
        freq_stride = max(1, math.ceil(len(frequencies) / 34))
        time_stride = max(1, math.ceil(len(times) / 52))
        spectrogram = {
            "title": "Infrasound spectrogram (noise only)" if noise_only else "Infrasound spectrogram",
            "kind": "heatmap",
            "x": [round(float(value), 2) for value in times[::time_stride]],
            "y": [round(float(value), 3) for value in frequencies[::freq_stride]],
            "z": [[round(float(value), 2) for value in row[::time_stride]] for row in db[::freq_stride]],
            "x_label": "Time relative to window start (s)",
            "y_label": "Frequency (Hz)",
            "z_label": "Normalized power (dB)",
            "station_code": selected["station_code"],
        }
        best_waveform = {
            "station_code": selected["station_code"],
            "noise_only": noise_only,
            **selected["waveform_preview"],
        }

    detected_entries = [item for item in results if item.get("detected")]
    summary = {
        "station_count": len(results),
        "detected_count": len(detected_entries),
        "detection_fraction": round(len(detected_entries) / max(1, len(results)), 4),
        "max_peak_pa": round(max([item.get("peak_pa", 0.0) for item in results] or [0.0]), 6),
        "median_snr_db": round(float(np.median([item.get("snr_db", 0.0) for item in detected_entries] or [0.0])), 2),
        "source_energy_j": float(energy),
        "acoustic_energy_j": float(acoustic_energy),
        "source_frequency_hz": round(source_frequency, 4),
        "first_detection_s": round(min([item["picked_arrival_s"] for item in detected_entries] or [0.0]), 3),
    }

    return {
        "model_version": "infrasound-1.0",
        "mode": mode,
        "source": {
            "latitude": source_lat,
            "longitude": source_lon,
            "altitude_km": burst_altitude_km,
            "utc": ground_truth["utc"],
            "deposited_energy_j": energy,
            "acoustic_efficiency": acoustic_efficiency,
        },
        "stations": results,
        "best_waveform": best_waveform,
        "spectrogram": spectrogram,
        "summary": summary,
        "assumptions": ASSUMPTIONS,
        "limitations": LIMITATIONS,
        "units": {"pressure": "Pa", "distance": "km", "time": "s", "celerity": "m/s", "frequency": "Hz"},
    }


def _celerity(params: dict[str, Any], mode: str, bearing_deg: float, ground_sound_speed: float) -> float:
    if mode != "wind_adjusted":
        return max(220.0, ground_sound_speed)
    # Representative stratospheric temperature for the duct.
    warm = atmosphere_at(35000.0, "us_standard_1976", params["surface_pressure_pa"], params["atmospheric_temperature_k"])
    base = 0.55 * ground_sound_speed + 0.45 * warm["sound_speed_m_s"]
    projection = float(params["wind_speed_m_s"]) * math.cos(
        math.radians(bearing_deg - float(params["wind_direction_deg"]))
    )
    return max(240.0, base + 0.55 * projection)
