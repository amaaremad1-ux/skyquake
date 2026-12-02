"""Advanced experiment laboratories 21-24."""

from __future__ import annotations

import math
import time
from typing import Any

import numpy as np

from scientific_engine import fusion, physics

from . import common as c


def _equivalent_magnitude(energy_j: float) -> float:
    return (math.log10(max(energy_j, 1.0)) - 4.8) / 1.5


def lab_scenario_composer(params: dict[str, Any], seed: int) -> dict[str, Any]:
    started = time.perf_counter()
    event_type = c.as_str(params, "event_type", "airburst").lower()
    lat = c.clamp(c.as_float(params, "latitude", 45.2), -80.0, 80.0)
    lon = c.clamp(c.as_float(params, "longitude", 5.8), -180.0, 180.0)
    energy = c.clamp(c.as_float(params, "energy_j", 2e12), 1e8, 1e17)
    station_count = max(2, min(12, c.as_int(params, "station_count", 5)))
    modalities_raw = c.as_str(params, "modalities", "infrasound,seismic,optical")
    modalities = [m.strip().lower() for m in modalities_raw.split(",") if m.strip()]
    allowed = {"infrasound", "seismic", "optical", "satellite", "magnetic", "environmental"}
    modalities = [m for m in modalities if m in allowed] or ["infrasound"]
    magnitude = _equivalent_magnitude(energy)
    mass = max(0.001, 2.0 * energy / (18600.0**2))
    diameter = max(0.01, (6.0 * mass / (math.pi * 3300.0)) ** (1.0 / 3.0))
    stations = []
    for i in range(station_count):
        bearing = (360.0 * i / station_count + 12.0) % 360.0
        distance = 120.0 + 90.0 * i
        slat, slon = physics.destination_point(lat, lon, bearing, distance)
        stations.append({"station_code": f"SC-{i+1:02d}", "latitude": slat, "longitude": slon, "bearing": bearing, "distance_km": distance})
    observations = []
    arrival_rows = []
    for modality in modalities:
        if modality == "infrasound":
            prop = physics.infrasound_propagation(
                lat, lon, 30.0, [{"station_code": s["station_code"], "latitude": s["latitude"], "longitude": s["longitude"]} for s in stations[:4]],
                temperature_c=10.0, wind_speed_m_s=22.0, wind_direction_deg=270.0, dominant_frequency_hz=1.1, seed=seed,
            )
            for leg in prop["stations"]:
                amp = c.clamp(5.0 * leg["relative_amplitude"] * math.sqrt(energy) / 1e6, 1e-7, 10.0)
                snr = 20.0 * math.log10(max(amp / 0.01, 1e-9))
                observations.append(c.observation("infrasound", uid=f"SC-I-{leg['station_code']}", station_code=leg["station_code"], observed_at="2026-01-01T00:00:20Z", time_delay_s=leg["travel_time_s"], snr_db=snr, quality_score=82, dominant_frequency_hz=1.1, detection_score=c.clamp(0.3 + snr / 40.0, 0, 1)))
                arrival_rows.append([modality, leg["station_code"], round(leg["distance_km"], 1), round(leg["travel_time_s"], 2), round(amp, 6), round(snr, 2)])
        elif modality == "seismic":
            eq = physics.earthquake_scenario(magnitude=min(9.0, max(1.5, magnitude)), depth_km=12.0, latitude=lat, longitude=lon, station_distances_km=[s["distance_km"] for s in stations[:4]], seed=seed)
            for st in eq["stations"]:
                snr = 12.0 + 2.0 * magnitude - 8.0 * math.log10(max(st["distance_km"], 1.0))
                observations.append(c.observation("seismic", uid=f"SC-S-{st['index']}", station_code=f"SC-S{st['index']+1:02d}", observed_at="2026-01-01T00:00:04Z", time_delay_s=st["p_arrival_s"], snr_db=snr, quality_score=78, dominant_frequency_hz=5.0, detection_score=c.clamp(0.3 + snr / 40.0, 0, 1)))
                arrival_rows.append([modality, f"SC-S{st['index']+1:02d}", round(st["distance_km"], 1), round(st["p_arrival_s"], 2), st["estimated_amplitude"], round(snr, 2)])
        elif modality == "optical":
            for s in stations[:3]:
                snr = 10.0 + 1.8 * math.log10(max(energy, 1.0)) - 5.0
                observations.append(c.observation("optical", uid=f"SC-O-{s['station_code']}", station_code=f"CAM-{s['station_code'][-2:]}", observed_at="2026-01-01T00:00:00Z", time_delay_s=0.0, snr_db=snr, quality_score=86, dominant_frequency_hz=None, detection_score=c.clamp(0.4 + snr / 50.0, 0, 1)))
                arrival_rows.append([modality, f"CAM-{s['station_code'][-2:]}", round(s["distance_km"], 1), 0.0, "n/a", round(snr, 2)])
        elif modality == "satellite":
            snr = 6.0 + 1.5 * math.log10(max(energy, 1.0))
            observations.append(c.observation("satellite", uid="SC-SAT-01", station_code="SYN-GEO", observed_at="2026-01-01T00:00:01Z", time_delay_s=1.0, snr_db=snr, quality_score=70, dominant_frequency_hz=None, detection_score=c.clamp(0.3 + snr / 50.0, 0, 1)))
            arrival_rows.append([modality, "SYN-GEO", "geostationary", 1.0, "n/a", round(snr, 2)])
        elif modality == "magnetic":
            observations.append(c.observation("magnetic", uid="SC-MAG-01", station_code="SYN-MAG", observed_at="2026-01-01T00:00:02Z", time_delay_s=2.0, snr_db=3.0, quality_score=55, dominant_frequency_hz=None, detection_score=0.2))
            arrival_rows.append([modality, "SYN-MAG", 180.0, 2.0, "n/a", 3.0])
        elif modality == "environmental":
            observations.append(c.observation("environmental", uid="SC-ENV-01", station_code="NWS-POINT", observed_at="2026-01-01T00:00:00Z", time_delay_s=0.0, snr_db=0.0, quality_score=90, dominant_frequency_hz=None, detection_score=0.1))
            arrival_rows.append([modality, "NWS-POINT", 0.0, 0.0, "n/a", 0.0])
    fused = fusion.fuse_observations({"event_code": "SYNTH-SCENARIO"}, observations)
    classification = fused["classification"]
    metrics = [
        c.metric("Event type", event_type),
        c.metric("Energy", f"{energy:.3e}", "J"),
        c.metric("TNT equivalent", round(energy / 4.184e12, 3), "kt"),
        c.metric("Equivalent magnitude", round(magnitude, 2), "M", "Energy-to-magnitude proxy"),
        c.metric("Equivalent mass", f"{mass:.3e}", "kg", "At 18.6 km/s, for airburst-like cases"),
        c.metric("Equivalent diameter", round(diameter, 3), "m", "Sphere at 3300 kg/m3"),
        c.metric("Modalities requested", ", ".join(modalities)),
        c.metric("Observations generated", len(observations), "observations"),
        c.metric("Fusion label", classification["label"]),
        c.metric("Fusion confidence", round(float(classification["confidence"]), 3), "0-1"),
    ]
    charts = [
        c.chart(
            "scatter",
            "Scenario geometry",
            x_label="Longitude (deg)",
            y_label="Latitude (deg)",
            series_data=[
                c.series("Stations", [s["longitude"] for s in stations], [s["latitude"] for s in stations], color="#38bdf8", kind="scatter"),
                c.series("Source", [lon], [lat], color="#f59e0b", kind="scatter"),
            ],
            note="Synthetic station ring geometry; not a real deployment.",
        ),
        c.chart(
            "bar",
            "Modality observation counts",
            x_label="Modality",
            y_label="Observations",
            series_data=[c.series("Count", list({m: sum(1 for o in observations if o["modality"] == m) for m in modalities}.keys()), list({m: sum(1 for o in observations if o["modality"] == m) for m in modalities}.values()), color="#a78bfa", kind="bar")],
            note="Observations are generated, not collected.",
        ),
        c.chart(
            "bar",
            "Fusion probabilities",
            x_label="Hypothesis",
            y_label="Probability",
            series_data=[c.series("Probability", list(classification["probabilities"].keys()), list(classification["probabilities"].values()), color="#38bdf8", kind="bar")],
            note="Uncalibrated expert-rule fusion output.",
        ),
    ]
    return c.result(
        "scenario-composer",
        params,
        seed,
        metrics=metrics,
        charts=charts,
        tables=[
            c.table(
                "Generated observation geometry",
                ["Modality", "Station", "Distance (km)", "Delay (s)", "Amplitude proxy", "SNR (dB)"],
                arrival_rows,
                note="Amplitudes and SNRs are heuristic scenario values, not predictions.",
            ),
            c.table(
                "Scenario parameters",
                ["Parameter", "Value"],
                [
                    ["Event type", event_type],
                    ["Latitude / longitude", f"{lat:.4f} / {lon:.4f}"],
                    ["Energy (J)", f"{energy:.3e}"],
                    ["Stations", station_count],
                    ["Modalities", ", ".join(modalities)],
                ],
            ),
        ],
        payload={
            "event": {"type": event_type, "latitude": lat, "longitude": lon, "energy_j": energy},
            "equivalent": {"magnitude": magnitude, "mass_kg": mass, "diameter_m": diameter},
            "observations": observations,
            "fusion": fused,
        },
        interpretation=[
            f"The configured energy corresponds to a TNT-equivalent of {energy / 4.184e12:.2f} kt and an energy-magnitude proxy of {magnitude:.2f}.",
            f"{len(observations)} synthetic observations across {len(modalities)} modalities feed the fusion layer, which returns '{classification['label']}'.",
            "Changing the modality list changes the available evidence and the review recommendation, not the underlying scenario energy.",
        ],
        limitations=[
            "The energy-to-magnitude and energy-to-mass conversions are proxies, not validated source inversions.",
            "All observations, SNRs and arrival times are synthetic; no real event is being composed.",
            "The fusion weights are expert heuristics and the result is not a confirmed classification.",
        ],
        started=started,
    )


def lab_sensor_failure(params: dict[str, Any], seed: int) -> dict[str, Any]:
    started = time.perf_counter()
    mode = c.as_str(params, "failure_mode", "station_loss")
    severity = c.clamp(c.as_float(params, "severity", 0.5), 0.0, 1.0)
    station_count = max(3, min(15, c.as_int(params, "station_count", 6)))
    event_quality = c.clamp(c.as_float(params, "event_quality", 80.0), 20.0, 100.0)
    rng = np.random.default_rng(seed)
    base = []
    for i in range(station_count):
        base.append(
            {
                "station": f"FAIL-{i+1:02d}",
                "distance_km": 80.0 + 65.0 * i,
                "base_quality": c.clamp(event_quality + rng.normal(0, 5), 0, 100),
                "base_snr": round(24.0 - 0.8 * i + rng.normal(0, 1.2), 2),
            }
        )
    states = []
    for i, station in enumerate(base):
        state = dict(station)
        state.update({"active": True, "clock_offset_ms": 0.0, "missing_pct": 0.0, "gain_error_pct": 0.0, "noise_factor": 1.0, "conflict": None})
        if mode in {"station_loss", "cascade"}:
            if i < int(round(severity * station_count * (0.6 if mode == "cascade" else 0.45))):
                state["active"] = False
        if mode in {"clock_offset", "cascade"}:
            offset = severity * 2400.0 * (1.0 if i % 2 == 0 else 0.5)
            state["clock_offset_ms"] = round(offset, 2)
            if offset > 1000:
                state["conflict"] = f"Clock offset {offset:.0f} ms exceeds the 1000 ms review threshold."
        if mode in {"noise_increase", "cascade"}:
            state["noise_factor"] = round(1.0 + severity * 9.0, 3)
        if mode in {"data_gaps", "cascade"}:
            state["missing_pct"] = round(severity * 55.0, 2)
        if mode in {"calibration_error", "cascade"}:
            state["gain_error_pct"] = round(rng.choice([-1, 1]) * severity * 42.0, 2)
        if state["active"]:
            quality = state["base_quality"]
            quality *= max(0.05, 1.0 - state["missing_pct"] / 120.0)
            quality *= max(0.05, 1.0 - abs(state["gain_error_pct"]) / 120.0)
            quality *= max(0.05, 1.0 - (state["noise_factor"] - 1.0) / 12.0)
            if state["conflict"]:
                quality *= 0.7
            state["degraded_quality"] = round(c.clamp(quality, 0, 100), 2)
            state["degraded_snr"] = round(max(0.0, state["base_snr"] - 20.0 * math.log10(max(state["noise_factor"], 1.0)) - state["missing_pct"] * 0.08), 2)
        else:
            state["degraded_quality"] = 0.0
            state["degraded_snr"] = 0.0
        states.append(state)
    active = [s for s in states if s["active"]]
    retained = len(active) / station_count
    mean_quality = float(np.mean([s["degraded_quality"] for s in active])) if active else 0.0
    conflicts = sum(1 for s in active if s["conflict"])
    mean_snr = float(np.mean([s["degraded_snr"] for s in active])) if active else 0.0
    completeness = round(retained, 3)
    detection = c.clamp((mean_snr / 30.0) * retained, 0, 1)
    review = retained < 0.5 or conflicts >= 1 or mean_quality < 45
    metrics = [
        c.metric("Failure mode", mode.replace("_", " ")),
        c.metric("Severity", round(severity, 2), "0-1"),
        c.metric("Stations retained", f"{len(active)}/{station_count}", "stations"),
        c.metric("Mean degraded quality", round(mean_quality, 1), "0-100"),
        c.metric("Mean degraded SNR", round(mean_snr, 2), "dB"),
        c.metric("Conflicts", conflicts, "count", "Clock offsets above 1 s"),
        c.metric("Completeness", completeness, "fraction"),
        c.metric("Detection proxy", round(detection, 3), "0-1"),
        c.metric("Review required", "yes" if review else "no", "", "Heuristic threshold"),
        c.metric("Quality retained", round(100.0 * mean_quality / max(event_quality, 1e-9), 1), "%", "Relative to baseline"),
    ]
    charts = [
        c.chart(
            "bar",
            "Quality before and after failure injection",
            x_label="Station",
            y_label="Quality",
            series_data=[
                c.series("Baseline", [s["station"] for s in states], [s["base_quality"] for s in states], color="#64748b", kind="bar"),
                c.series("Degraded", [s["station"] for s in states], [s["degraded_quality"] for s in states], color="#fb7185", kind="bar"),
            ],
            note="Inactive stations have zero degraded quality.",
        ),
        c.chart(
            "bar",
            "SNR before and after failure injection",
            x_label="Station",
            y_label="SNR (dB)",
            series_data=[
                c.series("Baseline", [s["station"] for s in states], [s["base_snr"] for s in states], color="#64748b", kind="bar"),
                c.series("Degraded", [s["station"] for s in states], [s["degraded_snr"] for s in states], color="#f59e0b", kind="bar"),
            ],
            note="Noise and gap penalties are heuristic.",
        ),
        c.chart(
            "bar",
            "Failure-impact summary",
            x_label="Metric",
            y_label="Value",
            series_data=[c.series("Impact", ["Retained stations", "Mean quality", "Mean SNR", "Detection proxy"], [len(active), mean_quality, mean_snr, detection * 100.0], color="#a78bfa", kind="bar")],
            note="Mixed units normalized for display; see metrics for exact values.",
        ),
    ]
    return c.result(
        "sensor-failure",
        params,
        seed,
        metrics=metrics,
        charts=charts,
        tables=[
            c.table(
                "Station failure state",
                ["Station", "Active", "Clock (ms)", "Missing %", "Gain error %", "Noise factor", "Quality", "SNR (dB)"],
                [[s["station"], s["active"], s["clock_offset_ms"], s["missing_pct"], s["gain_error_pct"], s["noise_factor"], s["degraded_quality"], s["degraded_snr"]] for s in states],
                note="All failures are injected synthetically.",
            )
        ],
        payload={"states": states, "mode": mode, "severity": severity, "review_required": review, "retained_fraction": retained},
        interpretation=[
            f"The {mode.replace('_', ' ')} injection retains {len(active)} of {station_count} stations and {100.0 * mean_quality / max(event_quality, 1e-9):.0f}% of baseline mean quality.",
            f"{conflicts} station(s) exceed the 1000 ms clock-conflict threshold." if conflicts else "No station exceeds the 1000 ms clock-conflict threshold.",
            "The laboratory recommends review when completeness, quality or conflicts cross conservative heuristic thresholds.",
        ],
        limitations=[
            "Failure modes are idealized parameter perturbations, not empirical failure statistics.",
            "Quality and detection proxies are heuristics and are not validated against operational outages.",
            "No real station hardware, telemetry or network topology is represented.",
        ],
        started=started,
    )


def lab_environmental_replay(params: dict[str, Any], seed: int) -> dict[str, Any]:
    started = time.perf_counter()
    pattern = c.as_str(params, "pattern", "diurnal_wind")
    base_noise = c.as_float(params, "base_noise", 0.035)
    wind_peak = c.as_float(params, "wind_peak", 35.0)
    signal_amp = c.as_float(params, "signal_amplitude", 0.4)
    frequency = c.as_float(params, "frequency_hz", 1.1)
    hours = np.arange(0, 24, 1 / 60.0)
    if pattern == "diurnal_wind":
        wind = wind_peak * (0.25 + 0.75 * (0.5 + 0.5 * np.sin(2 * math.pi * (hours - 9) / 24)))
    elif pattern == "storm":
        wind = wind_peak * np.exp(-0.5 * ((hours - 14.0) / 2.4) ** 2) + 3.0
    elif pattern == "frontal_passage":
        wind = wind_peak * (0.35 + 0.65 / (1 + np.exp(-(hours - 11.0) * 2.0))) + 3.0 * np.sin(hours / 2.0)
    else:
        wind = np.full_like(hours, max(2.0, wind_peak * 0.15))
    wind = np.maximum(0.0, wind)
    noise = base_noise * (1.0 + 2.4 * (wind / max(wind_peak, 1.0)) ** 2) + 0.002
    # Candidate transient at 16:00 for 20 minutes.
    event_time = 16.0
    signal_window = (hours >= event_time) & (hours <= event_time + 0.33)
    signal = np.zeros_like(hours)
    signal[signal_window] = signal_amp
    snr_ratio = signal / np.maximum(noise, 1e-9)
    snr_db = 20.0 * np.log10(np.maximum(snr_ratio, 1e-9))
    detected = snr_db >= 6.0
    detect_fraction = float(np.mean(detected))
    event_snr = float(np.max(snr_db[signal_window])) if signal_window.any() else 0.0
    peak_wind = float(np.max(wind))
    peak_noise = float(np.max(noise))
    quiet_window = float(np.mean(snr_db <= 0))
    metrics = [
        c.metric("Pattern", pattern.replace("_", " ")),
        c.metric("Baseline noise", base_noise, "normalized"),
        c.metric("Peak wind", round(peak_wind, 2), "m/s"),
        c.metric("Peak noise envelope", round(peak_noise, 4), "normalized"),
        c.metric("Event-time SNR", round(event_snr, 2), "dB", "At 16:00"),
        c.metric("Detectable time fraction", round(100.0 * detect_fraction, 1), "%", "SNR >= 6 dB heuristic"),
        c.metric("Quiet fraction", round(100.0 * quiet_window, 1), "%", "SNR <= 0 dB"),
        c.metric("Best hour", round(float(hours[int(np.argmax(snr_db))]), 2), "h"),
        c.metric("Signal frequency", frequency, "Hz", "Amplitude proxy only"),
    ]
    charts = [
        c.chart(
            "line",
            "Wind and noise envelope over 24 hours",
            x_label="Hour",
            y_label="Wind (m/s) / noise",
            series_data=[
                c.series("Wind (m/s)", hours, wind, color="#38bdf8"),
                c.series("Noise", hours, noise, color="#fb7185"),
            ],
            note="Procedural environmental replay; not a weather forecast or measurement.",
        ),
        c.chart(
            "line",
            "Candidate-signal SNR",
            x_label="Hour",
            y_label="SNR (dB)",
            series_data=[c.series("SNR", hours, snr_db, color="#f59e0b")],
            note="Constant signal amplitude divided by the synthetic noise envelope.",
        ),
        c.chart(
            "line",
            "Visibility window",
            x_label="Hour",
            y_label="Detected (1/0)",
            series_data=[c.series("Detected", hours, detected.astype(float), color="#a78bfa")],
            note="Binary threshold at 6 dB; heuristic only.",
        ),
    ]
    hourly = []
    for h in range(24):
        mask = (hours >= h) & (hours < h + 1)
        hourly.append([h, round(float(np.mean(wind[mask])), 2), round(float(np.mean(noise[mask])), 4), round(float(np.max(snr_db[mask])), 2), round(float(np.mean(detected[mask])), 3)])
    return c.result(
        "environmental-replay",
        params,
        seed,
        metrics=metrics,
        charts=charts,
        tables=[
            c.table(
                "Hourly environmental summary",
                ["Hour", "Mean wind (m/s)", "Mean noise", "Max SNR (dB)", "Detectable fraction"],
                hourly,
                note="Synthetic replay; no real weather or station data.",
            )
        ],
        payload={
            "hours": c.round_list(hours, 4, 720),
            "wind_m_s": c.round_list(wind, 4, 720),
            "noise": c.round_list(noise, 5, 720),
            "snr_db": c.round_list(snr_db, 4, 720),
            "event_time_hour": event_time,
            "event_snr_db": event_snr,
        },
        interpretation=[
            f"The {pattern.replace('_', ' ')} pattern peaks at {peak_wind:.1f} m/s and raises noise to {peak_noise:.3f}.",
            f"The candidate transient at 16:00 reaches {event_snr:.1f} dB SNR in this synthetic envelope.",
            f"Only {100.0 * detect_fraction:.1f}% of the 24-hour replay meets the illustrative 6 dB threshold.",
        ],
        limitations=[
            "The environmental patterns are procedural illustrations, not measured weather or reanalysis.",
            "Wind-to-noise coupling and the 6 dB threshold are heuristic.",
            "The signal is a constant amplitude proxy; real propagation and array response are not modeled.",
        ],
        started=started,
    )


def lab_parameter_sensitivity(params: dict[str, Any], seed: int) -> dict[str, Any]:
    started = time.perf_counter()
    sweep = c.as_str(params, "sweep_parameter", "angle_deg")
    sweep_min = c.as_float(params, "sweep_min", 8.0)
    sweep_max = c.as_float(params, "sweep_max", 85.0)
    points = max(3, min(30, c.as_int(params, "sweep_points", 12)))
    fixed_velocity = c.clamp(c.as_float(params, "fixed_velocity", 18.0), 8.0, 60.0)
    fixed_mass = max(10.0, c.as_float(params, "fixed_mass", 3000.0))
    if sweep_min > sweep_max:
        sweep_min, sweep_max = sweep_max, sweep_min
    values = np.linspace(sweep_min, sweep_max, points)
    rng = np.random.default_rng(seed)
    rows = []
    altitude = []
    peak_power = []
    deposited = []
    snr_values = []
    travel_times = []
    celerities = []
    noise_level = 0.012
    base_meteor = None
    for value in values:
        v = fixed_velocity
        angle = 30.0
        mass = fixed_mass
        noise = noise_level
        wind = 20.0
        if sweep == "angle_deg":
            angle = float(c.clamp(value, 5.0, 90.0))
        elif sweep == "velocity_km_s":
            v = float(c.clamp(value, 8.0, 60.0))
        elif sweep == "wind_speed_m_s":
            wind = float(c.clamp(value, 0.0, 100.0))
        elif sweep == "noise_pa":
            noise = float(c.clamp(value, 0.0001, 0.2))
        try:
            md = physics.meteor_entry(initial_velocity_km_s=v, entry_angle_deg=angle, initial_mass_kg=mass, diameter_m=max(0.2, (mass / 3300.0) ** (1 / 3) * 0.8))
        except Exception as exc:
            rows.append([round(float(value), 3), "error", str(exc)[:60]])
            continue
        if base_meteor is None:
            base_meteor = md
        propagation = physics.infrasound_propagation(
            44.1, -121.8, md["airburst_altitude_km"],
            [{"station_code": "SENS-01", "latitude": 44.1, "longitude": -120.0}],
            temperature_c=10.0, wind_speed_m_s=wind, wind_direction_deg=270.0, dominant_frequency_hz=1.1, seed=seed,
        )
        leg = propagation["stations"][0]
        received = c.clamp(math.sqrt(max(md["estimated_infrasound_energy_j"], 1.0)) * 1e-6 * leg["relative_amplitude"] * 6.0, 1e-8, 20.0)
        snr = 20.0 * math.log10(max(received / noise, 1e-9))
        altitude.append(md["airburst_altitude_km"])
        peak_power.append(md["peak_deposition_power_w"])
        deposited.append(md["deposited_energy_j"] / 4.184e12)
        snr_values.append(snr)
        travel_times.append(leg["travel_time_s"])
        celerities.append(leg["effective_celerity_m_s"])
        rows.append([
            round(float(value), 3),
            round(float(md["airburst_altitude_km"]), 3),
            round(float(md["deposited_energy_j"] / 4.184e12), 4),
            f"{md['peak_deposition_power_w']:.3e}",
            round(float(leg["effective_celerity_m_s"]), 2),
            round(float(leg["travel_time_s"]), 2),
            round(float(snr), 2),
        ])
    if not rows or all(len(r) < 7 for r in rows):
        raise ValueError("Parameter sweep produced no successful model evaluations")
    alt_arr = np.array(altitude, dtype=float)
    snr_arr = np.array(snr_values, dtype=float)
    dep_arr = np.array(deposited, dtype=float)
    if sweep == "noise_pa":
        primary_name = "Synthetic SNR"
        primary_series = snr_arr
        metric_unit = "dB"
    elif sweep == "wind_speed_m_s":
        primary_name = "Travel time"
        primary_series = np.array(travel_times, dtype=float)
        metric_unit = "s"
    else:
        primary_name = "Airburst altitude"
        primary_series = alt_arr
        metric_unit = "km"
    # Numerical sensitivity via finite differences where spacing is defined.
    dx = np.diff(values[: len(primary_series)])
    dy = np.diff(primary_series)
    slopes = dy / np.where(np.abs(dx) > 1e-12, dx, np.nan)
    finite = slopes[np.isfinite(slopes)]
    max_slope = float(np.max(np.abs(finite))) if finite.size else 0.0
    metrics = [
        c.metric("Sweep parameter", sweep),
        c.metric("Sweep range", f"{sweep_min:g} to {sweep_max:g}", ""),
        c.metric("Evaluations", len(rows), "runs"),
        c.metric("Primary output", primary_name, "", "Selected by sweep type"),
        c.metric("Primary range", round(float(np.max(primary_series) - np.min(primary_series)), 4), metric_unit),
        c.metric("Max local sensitivity", round(max_slope, 4), f"{metric_unit}/unit", "Absolute finite-difference slope"),
        c.metric("Deposited energy range", round(float(np.max(dep_arr) - np.min(dep_arr)), 4), "kt"),
        c.metric("SNR range", round(float(np.max(snr_arr) - np.min(snr_arr)), 2), "dB"),
        c.metric("Fixed velocity", fixed_velocity, "km/s"),
        c.metric("Fixed mass", fixed_mass, "kg"),
    ]
    charts = [
        c.chart(
            "line",
            f"{primary_name} versus {sweep}",
            x_label=sweep,
            y_label=f"{primary_name} ({metric_unit})",
            series_data=[c.series(primary_name, values[: len(primary_series)], primary_series, color="#38bdf8")],
            note="Values from repeated reduced-order model evaluations; no uncertainty propagation.",
        ),
        c.chart(
            "line",
            "Airburst altitude",
            x_label=sweep,
            y_label="Altitude (km)",
            series_data=[c.series("Altitude", values[: len(alt_arr)], alt_arr, color="#f59e0b")],
            note="Airburst altitude is model-dependent and sensitive to unconstrained strength parameters.",
        ),
        c.chart(
            "line",
            "Deposited energy and synthetic SNR",
            x_label=sweep,
            y_label="kt / dB",
            series_data=[
                c.series("Deposited energy (kt)", values[: len(dep_arr)], dep_arr, color="#fb7185"),
                c.series("Synthetic SNR (dB)", values[: len(snr_arr)], snr_arr, color="#a78bfa"),
            ],
            note="Mixed units on a shared axis; inspect separately in tables.",
        ),
    ]
    return c.result(
        "parameter-sensitivity",
        params,
        seed,
        metrics=metrics,
        charts=charts,
        tables=[
            c.table(
                "Sweep results",
                [sweep, "Airburst alt (km)", "Deposited (kt)", "Peak power (W)", "Celerity (m/s)", "Travel time (s)", "Synthetic SNR (dB)"],
                rows,
                note="Each row is a separate synthetic model evaluation with fixed other parameters.",
            )
        ],
        payload={
            "sweep_parameter": sweep,
            "values": c.round_list(values[: len(primary_series)], 5),
            "primary_output": {"name": primary_name, "unit": metric_unit, "values": c.round_list(primary_series, 5)},
            "airburst_altitude_km": c.round_list(alt_arr, 5),
            "deposited_kt": c.round_list(dep_arr, 5),
            "synthetic_snr_db": c.round_list(snr_arr, 4),
            "travel_time_s": c.round_list(travel_times, 4),
            "celerity_m_s": c.round_list(celerities, 4),
            "noise_pa": noise_level,
            "fixed": {"velocity_km_s": fixed_velocity, "mass_kg": fixed_mass},
        },
        interpretation=[
            f"The sweep of {sweep} spans {sweep_min:g} to {sweep_max:g} over {len(rows)} model evaluations.",
            f"The {primary_name.lower()} ranges by {np.max(primary_series) - np.min(primary_series):.3f} {metric_unit}; the largest absolute local slope is {max_slope:.4f} {metric_unit}/unit.",
            "Sensitivity here is one-at-a-time local behavior, not a global variance decomposition or calibrated uncertainty analysis.",
        ],
        limitations=[
            "One-at-a-time sweeps cannot reveal interactions between parameters.",
            "The underlying meteor and propagation models are reduced-order and not validated.",
            "No parameter uncertainty distributions or Monte Carlo confidence intervals are estimated.",
        ],
        started=started,
    )
