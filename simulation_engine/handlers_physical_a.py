"""Physical-event laboratories 1-4 (meteor, earthquake, infrasound, seismic)."""

from __future__ import annotations

import math
import time
from typing import Any

import numpy as np

from scientific_engine import physics
from scientific_engine import signal_processing as sp

from . import common as c


def lab_meteor_entry(params: dict[str, Any], seed: int) -> dict[str, Any]:
    started = time.perf_counter()
    velocity = c.as_float(params, "velocity_km_s", 18.6)
    angle = c.as_float(params, "angle_deg", 28.0)
    mass = c.as_float(params, "mass_kg", 5000.0)
    diameter = c.as_float(params, "diameter_m", 1.8)
    wind = c.as_float(params, "wind_speed_m_s", 20.0)
    noise = c.as_float(params, "noise_pa", 0.012)
    md = c.meteor_with_params(velocity, angle, mass, diameter)

    # Synthetic virtual array: source at 44.1 N, 121.8 W; station 280 km east.
    src_lat, src_lon = 44.1, -121.8
    station_lat, station_lon = physics.destination_point(src_lat, src_lon, 90.0, 280.0)
    propagation = physics.infrasound_propagation(
        src_lat,
        src_lon,
        md["airburst_altitude_km"],
        [{"station_code": "SYN-ARR", "latitude": station_lat, "longitude": station_lon}],
        temperature_c=10.0,
        wind_speed_m_s=wind,
        wind_direction_deg=270.0,
        dominant_frequency_hz=1.1,
        seed=seed,
    )
    leg = propagation["stations"][0]
    # A fixed illustrative stratospheric focusing factor makes the 1/r proxy
    # visible at regional range; it is not a calibrated transmission loss.
    focusing = 6.0
    received = md["estimated_infrasound_energy_j"] ** 0.5 * 1e-6 * leg["relative_amplitude"] * focusing
    received = c.clamp(received, 0.00005, 30.0)
    fs = 50.0
    duration = max(8.0, min(90.0, leg["travel_time_s"] * 1.08))
    t, transient = c.synthetic_transient(
        fs, duration, 1.1, received, center_s=leg["travel_time_s"], width_s=max(0.6, duration * 0.015)
    )
    rng = np.random.default_rng(seed)
    trace = transient + c.colored_noise(rng, t.size, exponent=1.0) * noise
    summarized = c.summarize_signal(trace, fs, low_cut=0.15, high_cut=16.0)
    features = summarized["features"]

    deposited_kt = md["deposited_energy_j"] / 4.184e12
    metrics = [
        c.metric("Airburst altitude", round(md["airburst_altitude_km"], 2), "km", "Altitude of peak modeled energy deposition"),
        c.metric("Peak deposition power", f"{md['peak_deposition_power_w']:.3e}", "W"),
        c.metric("Deposited energy", round(deposited_kt, 3), "kt TNT-equivalent", "Kinetic-energy loss proxy"),
        c.metric("Modeled infrasound energy", f"{md['estimated_infrasound_energy_j']:.3e}", "J", "Illustrative 0.1% conversion"),
        c.metric("Synthetic travel time", round(leg["travel_time_s"], 2), "s", "Constant effective celerity"),
        c.metric("Synthetic received peak", round(features["amplitude_peak"], 5), "Pa", "At 280 km virtual array"),
        c.metric("Processed SNR", round(features["snr_db"], 2), "dB", "Band-limited Welch estimate"),
        c.metric("Terminal mass", round(md["terminal_mass_kg"], 3), "kg", "Reduced-order ablation model"),
    ]
    lc = md["light_curve"]
    budget = [
        c.chart(
            "line",
            "Altitude and speed along the synthetic trajectory",
            x_label="Time (s)",
            y_label="Altitude (km) / speed (km/s)",
            series_data=[
                c.series("Altitude (km)", lc["time_s"], lc["altitude_km"], color="#38bdf8"),
                c.series("Speed (km/s)", lc["time_s"], lc["velocity_km_s"], color="#f59e0b"),
            ],
            note="Both quantities share the axis; values are model outputs, not measurements.",
        ),
        c.chart(
            "line",
            "Kinetic-energy deposition rate",
            x_label="Time (s)",
            y_label="Power (W)",
            series_data=[c.series("Deposition power", lc["time_s"], lc["power_w"], color="#fb7185")],
            note="Peak marks the simplified airburst altitude; no fragmentation is modeled.",
        ),
    ]
    charts = budget + c.signal_charts(summarized, title_prefix="Synthetic 280 km infrasound", max_spectrogram_bins=70)
    lc_x = np.asarray(lc["time_s"])
    sample_idx = np.linspace(0, lc_x.size - 1, min(14, lc_x.size)).astype(int)
    rows = [
        [
            round(float(lc["time_s"][i]), 2),
            round(float(lc["altitude_km"][i]), 2),
            round(float(lc["velocity_km_s"][i]), 2),
            f"{float(lc['power_w'][i]):.3e}",
        ]
        for i in sample_idx
    ]
    tables = [c.table("Trajectory samples", ["Time (s)", "Altitude (km)", "Speed (km/s)", "Power (W)"], rows)]
    return c.result(
        "meteor-entry",
        params,
        seed,
        metrics=metrics,
        charts=charts,
        tables=tables,
        payload={
            "meteor": md,
            "propagation": propagation,
            "waveform_summary": {k: features[k] for k in ("snr_db", "amplitude_peak", "dominant_frequency_hz", "detection_score")},
            "virtual_station": {"code": "SYN-ARR", "latitude": station_lat, "longitude": station_lon, "distance_km": 280.0},
        },
        interpretation=[
            f"The reduced-order model places peak deposition near {md['airburst_altitude_km']:.1f} km for this geometry.",
            "Steeper, faster and more massive entries generally deposit energy lower and produce stronger modeled signals.",
            f"The synthetic 280 km array records a modeled peak of {features['amplitude_peak']:.4f} Pa against {noise:.4f} Pa noise.",
        ],
        limitations=[
            "Airburst altitude is strongly sensitive to unconstrained strength, fragmentation and ablation parameters.",
            "The infrasound amplitude uses an illustrative focusing factor; it is not a calibrated transmission-loss model.",
            "Nothing here predicts meteorite fall location, hazard or true shock overpressure.",
        ],
        started=started,
    )


def lab_earthquake_source(params: dict[str, Any], seed: int) -> dict[str, Any]:
    started = time.perf_counter()
    magnitude = c.as_float(params, "magnitude", 4.8)
    depth = c.as_float(params, "depth_km", 12.0)
    noise = c.as_float(params, "noise_level", 0.06)
    station_count = max(2, min(10, c.as_int(params, "station_count", 5)))
    distances = np.linspace(35.0, 620.0, station_count)
    scenario = physics.earthquake_scenario(
        magnitude=magnitude,
        depth_km=depth,
        station_distances_km=distances.tolist(),
        noise_level=noise,
        seed=seed,
    )
    waveforms = physics.synthetic_seismic_waveform(
        fs=100.0, duration_s=60.0, stations=scenario["stations"], seed=seed, noise_level=noise
    )
    nearest = scenario["stations"][0]
    nearest_trace = np.asarray(waveforms[0]["samples"])
    summarized = c.summarize_signal(nearest_trace, 100.0, low_cut=0.5, high_cut=25.0)
    features = summarized["features"]

    station_rows = []
    for st in scenario["stations"]:
        station_rows.append(
            [
                st["index"] + 1,
                round(st["distance_km"], 1),
                round(st["p_arrival_s"], 2),
                round(st["s_arrival_s"], 2),
                round(st["s_minus_p_s"], 2),
                f"{st['estimated_amplitude']:.3e}",
            ]
        )
    metrics = [
        c.metric("Seismic energy", f"{scenario['energy_j']:.3e}", "J", "Gutenberg-Richter proxy"),
        c.metric("Nearest P arrival", round(nearest["p_arrival_s"], 2), "s"),
        c.metric("Nearest S arrival", round(nearest["s_arrival_s"], 2), "s"),
        c.metric("S-P interval", round(nearest["s_minus_p_s"], 2), "s"),
        c.metric("Synthetic peak", round(features["amplitude_peak"], 5), "normalized"),
        c.metric("Processed SNR", round(features["snr_db"], 2), "dB"),
        c.metric("Detection score", round(features["detection_score"], 3), "0-1", "Heuristic, not calibrated"),
        c.metric("Hypocentral distance", round(math.hypot(nearest["distance_km"], depth), 2), "km"),
    ]
    dist = np.array([s["distance_km"] for s in scenario["stations"]])
    p_times = np.array([s["p_arrival_s"] for s in scenario["stations"]])
    s_times = np.array([s["s_arrival_s"] for s in scenario["stations"]])
    amplitudes = np.array([s["estimated_amplitude"] for s in scenario["stations"]])
    charts = [
        c.chart(
            "line",
            "P and S travel times",
            x_label="Epicentral distance (km)",
            y_label="Travel time (s)",
            series_data=[
                c.series("P arrival", dist, p_times, color="#38bdf8"),
                c.series("S arrival", dist, s_times, color="#f59e0b"),
            ],
            note="Homogeneous half-space; real Earth structure will differ.",
        ),
        c.chart(
            "line",
            "Amplitude decay with distance",
            x_label="Epicentral distance (km)",
            y_label="Relative amplitude",
            series_data=[c.series("Modeled amplitude", dist, amplitudes, color="#a78bfa")],
            note="Simplified 1/r geometric spreading; no site response.",
        ),
    ]
    charts += c.signal_charts(summarized, title_prefix="Nearest synthetic station", max_spectrogram_bins=70)
    return c.result(
        "earthquake-source",
        params,
        seed,
        metrics=metrics,
        charts=charts,
        tables=[
            c.table(
                "Synthetic station arrivals",
                ["Station", "Distance (km)", "P (s)", "S (s)", "S-P (s)", "Amplitude"],
                station_rows,
            )
        ],
        payload={"scenario": scenario, "waveforms_meta": [{"index": w["index"], "samples": len(w["samples"]), "fs": w["fs"]} for w in waveforms]},
        interpretation=[
            f"A magnitude {magnitude:.1f} source at {depth:.0f} km depth produces an S-P interval of {nearest['s_minus_p_s']:.1f} s at {nearest['distance_km']:.0f} km.",
            "Deeper sources increase hypocentral distance for the same epicentral range and delay both phases.",
            f"The nearest synthetic station reaches {features['snr_db']:.1f} dB band-limited SNR at noise level {noise:.3f}.",
        ],
        limitations=[
            "Uniform half-space travel times are not a substitute for a regional velocity model.",
            "No finite-fault rupture, radiation pattern, basin amplification or magnitude saturation is modeled.",
            "Amplitudes are instrument-relative and cannot be compared directly with real counts.",
        ],
        started=started,
    )


def lab_infrasound_propagation(params: dict[str, Any], seed: int) -> dict[str, Any]:
    started = time.perf_counter()
    frequency = c.as_float(params, "dominant_frequency_hz", 1.2)
    source_amp = c.as_float(params, "source_amplitude_pa", 2.0)
    distance = c.as_float(params, "distance_km", 280.0)
    temperature = c.as_float(params, "temperature_c", 12.0)
    wind = c.as_float(params, "wind_speed_m_s", 22.0)
    noise = c.as_float(params, "noise_pa", 0.01)
    src_lat, src_lon = 48.0, 11.0
    station_lat, station_lon = physics.destination_point(src_lat, src_lon, 90.0, distance)
    propagation = physics.infrasound_propagation(
        src_lat,
        src_lon,
        30.0,
        [{"station_code": "SYN-I01", "latitude": station_lat, "longitude": station_lon}],
        temperature_c=temperature,
        wind_speed_m_s=wind,
        wind_direction_deg=270.0,
        dominant_frequency_hz=frequency,
        seed=seed,
    )
    leg = propagation["stations"][0]
    focusing = 6.0
    received = c.clamp(source_amp * leg["relative_amplitude"] * focusing, 1e-6, 50.0)
    fs = max(20.0, min(120.0, frequency * 25.0))
    duration = max(12.0, min(240.0, leg["travel_time_s"] * 1.06))
    t, transient = c.synthetic_transient(
        fs,
        duration,
        frequency,
        received,
        center_s=leg["travel_time_s"],
        width_s=max(0.4, min(6.0, 3.0 / max(frequency, 0.2))),
    )
    rng = np.random.default_rng(seed)
    trace = transient + c.colored_noise(rng, t.size, exponent=0.8) * noise
    summarized = c.summarize_signal(trace, fs, low_cut=max(0.05, frequency * 0.2), high_cut=min(fs * 0.4, frequency * 6 + 2))
    features = summarized["features"]

    azimuths = np.arange(0, 360, 5.0)
    sound_speed = 331.3 + 0.606 * temperature
    celerities = []
    for az in azimuths:
        projection = wind * math.cos(math.radians(az - 270.0))
        celerities.append(max(220.0, sound_speed + 0.55 * projection))
    celerities_arr = np.array(celerities)
    dists = np.linspace(20, 3000, 60)
    absorption = 0.00008 * (frequency**1.45) * dists
    travel = dists * 1000.0 / float(np.mean(celerities_arr))
    metrics = [
        c.metric("Adiabatic sound speed", round(sound_speed, 2), "m/s", "Surface approximation"),
        c.metric("Effective celerity", round(leg["effective_celerity_m_s"], 2), "m/s"),
        c.metric("Travel time", round(leg["travel_time_s"], 1), "s", f"{distance:.0f} km path"),
        c.metric("Wind projection", round(leg["wind_projection_m_s"], 2), "m/s", "Along the source-station path"),
        c.metric("Modeled received amplitude", round(received, 5), "Pa", "Illustrative focusing applied"),
        c.metric("Processed SNR", round(features["snr_db"], 2), "dB"),
        c.metric("Absorption", round(leg["absorption_db"], 4), "dB", "Broad empirical proxy"),
        c.metric("Peak frequency", round(features["dominant_frequency_hz"], 3), "Hz"),
    ]
    charts = [
        c.chart(
            "line",
            "Effective celerity versus propagation azimuth",
            x_label="Azimuth (deg)",
            y_label="Effective celerity (m/s)",
            series_data=[c.series("Celerity", azimuths, celerities_arr, color="#38bdf8")],
            note="0/360 deg is north; wind is modeled from 270 deg.",
        ),
        c.chart(
            "line",
            "Travel time and absorption proxies",
            x_label="Distance (km)",
            y_label="Travel time (s) / absorption (dB)",
            series_data=[
                c.series("Travel time (s)", dists, travel, color="#f59e0b"),
                c.series("Absorption (dB)", dists, absorption, color="#fb7185"),
            ],
            note="Constant mean celerity and broad frequency scaling; not ray tracing.",
        ),
    ]
    charts += c.signal_charts(summarized, title_prefix=f"Synthetic {frequency:.2f} Hz arrival", max_spectrogram_bins=60)
    return c.result(
        "infrasound-propagation",
        params,
        seed,
        metrics=metrics,
        charts=charts,
        tables=[
            c.table(
                "Virtual station geometry",
                ["Station", "Latitude", "Longitude", "Distance (km)", "Azimuth (deg)", "Celerity (m/s)", "Delay (s)"],
                [[
                    leg["station_code"],
                    round(station_lat, 5),
                    round(station_lon, 5),
                    round(leg["distance_km"], 2),
                    round(leg["azimuth_from_source_deg"], 2),
                    round(leg["effective_celerity_m_s"], 2),
                    round(leg["travel_time_s"], 2),
                ]],
            )
        ],
        payload={"propagation": propagation, "received_amplitude_pa": received, "focusing_factor": focusing},
        interpretation=[
            f"At {distance:.0f} km the modeled celerity is {leg['effective_celerity_m_s']:.1f} m/s, giving a {leg['travel_time_s']:.1f} s delay.",
            "Downwind paths are faster and less attenuated in this approximation; crosswind paths are slower.",
            f"With a {noise:.4f} Pa noise floor the synthetic arrival reaches {features['snr_db']:.1f} dB SNR.",
        ],
        limitations=[
            "No atmospheric ray tracing, ducting, shadow zone, terrain diffraction or realistic absorption spectrum.",
            "The stratospheric focusing factor of 6 is illustrative and not calibrated to any station.",
            "A synthetic SNR here does not imply that a real array would detect an equivalent source.",
        ],
        started=started,
    )


def lab_seismic_waveform(params: dict[str, Any], seed: int) -> dict[str, Any]:
    started = time.perf_counter()
    magnitude = c.as_float(params, "magnitude", 4.2)
    distance = c.as_float(params, "distance_km", 90.0)
    depth = c.as_float(params, "depth_km", 15.0)
    noise = c.as_float(params, "noise_level", 0.08)
    vp = c.as_float(params, "p_velocity_km_s", 6.0)
    vs = vp / 1.73
    hyp = math.hypot(distance, depth)
    p_time = hyp / vp
    s_time = hyp / vs
    amp = 10 ** (0.8 * magnitude - 1.7 * math.log10(max(distance, 1.0))) / 1000.0
    fs = 100.0
    duration = max(30.0, s_time * 1.7)
    t = np.arange(int(fs * duration)) / fs
    rng = np.random.default_rng(seed)
    trace = rng.normal(0.0, noise, t.size)
    for arrival, freq, multiplier, width in (
        (p_time, 9.0, 1.0, 0.55),
        (s_time, 3.6, 2.1, 0.9),
    ):
        pulse = c.gaussian_pulse(t, arrival, width) * np.sin(2 * math.pi * freq * (t - arrival))
        trace += amp * multiplier * pulse
    # Add a small coda after the S arrival with a decaying envelope.
    coda_mask = t > s_time
    coda = np.zeros_like(t)
    coda[coda_mask] = (
        amp
        * 0.35
        * np.exp(-(t[coda_mask] - s_time) / max(4.0, duration * 0.18))
        * rng.normal(size=int(coda_mask.sum()))
    )
    trace = trace + coda
    summarized = c.summarize_signal(trace, fs, low_cut=0.5, high_cut=30.0)
    features = summarized["features"]
    metrics = [
        c.metric("P arrival", round(p_time, 2), "s"),
        c.metric("S arrival", round(s_time, 2), "s"),
        c.metric("S-P interval", round(s_time - p_time, 2), "s", "Increases with distance"),
        c.metric("Hypocentral distance", round(hyp, 2), "km"),
        c.metric("Source amplitude proxy", f"{amp:.3e}", "normalized"),
        c.metric("Detected dominant frequency", round(features["dominant_frequency_hz"], 3), "Hz"),
        c.metric("Processed SNR", round(features["snr_db"], 2), "dB"),
        c.metric("Detection score", round(features["detection_score"], 3), "0-1"),
    ]
    charts = c.signal_charts(summarized, title_prefix="Synthetic regional seismogram", max_spectrogram_bins=70)
    charts.insert(
        0,
        c.chart(
            "line",
            "Modeled arrivals",
            x_label="Time (s)",
            y_label="Amplitude (normalized)",
            series_data=[
                c.series("P time", [p_time, p_time], [-amp * 2.4, amp * 2.4], color="#38bdf8", kind="line"),
                c.series("S time", [s_time, s_time], [-amp * 3.2, amp * 3.2], color="#f59e0b", kind="line"),
            ],
            note="Markers show the analytic arrival times used to build the synthetic trace.",
        ),
    )
    return c.result(
        "seismic-waveform",
        params,
        seed,
        metrics=metrics,
        charts=charts,
        tables=[c.feature_table(features)],
        payload={
            "arrival_model": {
                "vp_km_s": vp,
                "vs_km_s": round(vs, 4),
                "hypocentral_distance_km": round(hyp, 3),
                "p_arrival_s": round(p_time, 4),
                "s_arrival_s": round(s_time, 4),
            },
            "waveform_samples": int(t.size),
            "fs": fs,
        },
        interpretation=[
            f"The synthetic S-P interval is {s_time - p_time:.2f} s at {distance:.0f} km epicentral distance and {depth:.0f} km depth.",
            f"The processed trace peaks at {features['amplitude_peak']:.4f} with {features['snr_db']:.1f} dB SNR.",
            "Increasing the noise level lowers the detection score roughly as expected, but the heuristic threshold is not calibrated.",
        ],
        limitations=[
            "The trace is a hand-built Gaussian-pulse synthetic, not a physical rupture simulation.",
            "Frequency content and coda are illustrative; real earthquakes require regional velocity and attenuation models.",
            "The P/S amplitude ratio is fixed and does not represent a radiation pattern.",
        ],
        started=started,
    )
