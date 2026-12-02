"""Signal & sensor laboratories 9-12."""

from __future__ import annotations

import math
import time
from typing import Any

import numpy as np

from scientific_engine import coverage, fusion

from . import common as c


def _family_noise(rng: np.random.Generator, n: int, fs: float, family: str) -> np.ndarray:
    """Unit-RMS synthetic noise with family-specific spectral character."""
    family = str(family).lower()
    base = c.colored_noise(rng, n, exponent=1.3)
    t = np.arange(n) / fs
    tonal = np.zeros(n)
    if family in {"industrial", "mixed"}:
        for freq, amp in ((3.3, 0.55), (7.1, 0.32), (11.4, 0.18)):
            if freq < fs / 2:
                tonal += amp * np.sin(2 * math.pi * freq * t + rng.uniform(0, 2 * math.pi))
    if family in {"ocean", "mixed"}:
        for freq, amp in ((0.18, 0.7), (0.27, 0.45), (0.41, 0.25)):
            if freq < fs / 2:
                tonal += amp * np.sin(2 * math.pi * freq * t + rng.uniform(0, 2 * math.pi))
    if family == "wind":
        base = c.colored_noise(rng, n, exponent=1.9)
    combined = base + tonal
    return combined / max(float(np.std(combined)), 1e-9)


def lab_environmental_noise(params: dict[str, Any], seed: int) -> dict[str, Any]:
    started = time.perf_counter()
    family = c.as_str(params, "noise_family", "wind")
    noise_amp = c.as_float(params, "noise_amplitude", 0.08)
    signal_amp = c.as_float(params, "signal_amplitude", 0.8)
    frequency = c.as_float(params, "signal_frequency_hz", 1.3)
    stations = max(1, min(12, c.as_int(params, "station_count", 4)))
    fs = 50.0
    duration = 30.0
    t = np.arange(int(fs * duration)) / fs
    rng = np.random.default_rng(seed)
    traces: list[np.ndarray] = []
    station_metrics = []
    aligned_signal = c.synthetic_transient(fs, duration, frequency, signal_amp, center_s=15.0, width_s=0.9)[1]
    for i in range(stations):
        station_noise = _family_noise(rng, t.size, fs, family) * noise_amp
        jitter = rng.normal(0, 0.035)
        amp = signal_amp * rng.uniform(0.82, 1.18)
        arrival = c.synthetic_transient(fs, duration, frequency, amp, center_s=15.0 + jitter, width_s=0.9)[1]
        trace = station_noise + arrival
        traces.append(trace)
        features = c.summarize_signal(trace, fs, low_cut=0.25, high_cut=12.0)["features"]
        station_metrics.append(
            {
                "station": f"SYN-I{i+1:02d}",
                "jitter_s": round(float(jitter), 4),
                "snr_db": round(float(features["snr_db"]), 3),
                "quality": round(float(features["quality_score"]), 3),
                "detected": bool(features["detection_score"] >= 0.35),
            }
        )
    # Align on the known synthetic onset and stack. This is an idealised beam,
    # not an actual array processing result.
    stack = np.mean(np.vstack(traces), axis=0)
    stack_features = c.summarize_signal(stack, fs, low_cut=0.25, high_cut=12.0)["features"]
    single_snr = float(np.median([s["snr_db"] for s in station_metrics]))
    array_gain = float(stack_features["snr_db"] - single_snr)
    detections = sum(1 for s in station_metrics if s["detected"])
    metrics = [
        c.metric("Noise family", family, "", "Synthetic spectral character"),
        c.metric("Noise RMS", noise_amp, "normalized", "Before family shaping"),
        c.metric("Signal amplitude", signal_amp, "normalized"),
        c.metric("Median station SNR", round(single_snr, 2), "dB"),
        c.metric("Aligned stack SNR", round(float(stack_features["snr_db"]), 2), "dB", "Idealised mean stack"),
        c.metric("Array gain", round(array_gain, 2), "dB", "Not a validated beamforming result"),
        c.metric("Stations detecting", f"{detections}/{stations}", "stations", "Heuristic threshold"),
        c.metric("Stack peak frequency", round(float(stack_features["dominant_frequency_hz"]), 3), "Hz"),
    ]
    charts = [
        c.chart(
            "line",
            "Synthetic station traces",
            x_label="Time (s)",
            y_label="Normalized pressure",
            series_data=[c.series(s["station"], t, traces[i], color=["#38bdf8", "#f59e0b", "#a78bfa", "#fb7185"][i % 4]) for i, s in enumerate(station_metrics[:4])],
            note="First four stations shown; independent noise realisations share a coherent synthetic signal.",
        ),
        c.chart(
            "line",
            "Aligned array stack",
            x_label="Time (s)",
            y_label="Normalized pressure",
            series_data=[c.series("Stack", t, stack, color="#38bdf8")],
            note="Idealised mean of all stations after known-delay alignment.",
        ),
        c.chart(
            "bar",
            "Per-station SNR",
            x_label="Station",
            y_label="SNR (dB)",
            series_data=[c.series("SNR", [s["station"] for s in station_metrics], [s["snr_db"] for s in station_metrics], color="#f59e0b", kind="bar")],
            note="Heuristic band-limited SNR; thresholds are illustrative.",
        ),
    ]
    # PSD of the first station's noise only, to show family colour.
    noise_only = _family_noise(np.random.default_rng(seed + 101), t.size, fs, family) * noise_amp
    psd = c.summarize_signal(noise_only, fs, low_cut=0.1, high_cut=20.0)["spectrum"]
    charts.append(
        c.chart(
            "line",
            "Noise power spectral density",
            x_label="Frequency (Hz)",
            y_label="PSD",
            series_data=[c.series("Noise PSD", psd["frequencies_hz"], psd["psd"], color="#a78bfa")],
            note="Illustrative family shaping; not a measured noise model.",
        )
    )
    return c.result(
        "environmental-noise",
        params,
        seed,
        metrics=metrics,
        charts=charts,
        tables=[
            c.table(
                "Station detection summary",
                ["Station", "Delay jitter (s)", "SNR (dB)", "Quality", "Detected"],
                [[s["station"], s["jitter_s"], s["snr_db"], s["quality"], s["detected"]] for s in station_metrics],
            )
        ],
        payload={"stations": station_metrics, "family": family, "stack_snr_db": stack_features["snr_db"]},
        interpretation=[
            f"{detections} of {stations} synthetic stations pass the illustrative detection score threshold.",
            f"Coherent stacking changes median single-station SNR ({single_snr:.1f} dB) to {stack_features['snr_db']:.1f} dB.",
            f"The {family} noise family has a distinct spectrum; wind noise is concentrated at low frequencies.",
        ],
        limitations=[
            "Noise families are procedural approximations, not measured site noise or real array coherence.",
            "The stack uses known synthetic delays, so it is an upper bound rather than an achieved beamformer.",
            "The detection threshold is a heuristic and is not calibrated to a false-alarm rate.",
        ],
        started=started,
    )


def lab_sensor_network(params: dict[str, Any], seed: int) -> dict[str, Any]:
    started = time.perf_counter()
    n_stations = max(2, min(30, c.as_int(params, "station_count", 8)))
    radius = c.as_float(params, "sensing_radius_km", 2500.0)
    grid_step = c.as_float(params, "grid_step_deg", 12.0)
    virtual = max(0, min(8, c.as_int(params, "virtual_additions", 2)))
    # Deterministic quasi-uniform distribution using a Fibonacci sphere.
    indices = np.arange(n_stations) + 0.5
    phi = np.arccos(1 - 2 * indices / n_stations)
    theta = math.pi * (1 + 5 ** 0.5) * indices
    lat = 90.0 - np.degrees(phi)
    lon = ((np.degrees(theta) + 180.0) % 360.0) - 180.0
    stations = [
        {"station_code": f"SYN-{i+1:02d}", "latitude": round(float(lat[i]), 5), "longitude": round(float(lon[i]), 5), "network": "SYN"}
        for i in range(n_stations)
    ]
    proposed = []
    for i in range(virtual):
        idx = i % n_stations
        proposed.append(
            {
                "station_code": f"VIRT-{i+1:02d}",
                "latitude": round(float(lat[idx]) + 12.0 * math.cos(2 * math.pi * i / max(virtual, 1)), 5),
                "longitude": round(float(lon[idx]) + 18.0 * math.sin(2 * math.pi * i / max(virtual, 1)), 5),
            }
        )
    analysis = coverage.coverage_analysis(
        stations,
        grid_step_deg=grid_step,
        sensing_radius_km=radius,
        include_virtual=True,
        proposed_sites=proposed,
    )
    summary = analysis["summary"]
    cells = analysis["cells"]
    lats = sorted({round(float(cell["latitude"]), 4) for cell in cells})
    lons = sorted({round(float(cell["longitude"]), 4) for cell in cells})
    lat_index = {v: i for i, v in enumerate(lats)}
    lon_index = {v: i for i, v in enumerate(lons)}
    z = np.zeros((len(lats), len(lons)))
    for cell in cells:
        z[lat_index[round(float(cell["latitude"]), 4)], lon_index[round(float(cell["longitude"]), 4)]] = 1.0 if cell["covered"] else 0.0
    blind = analysis["blind_spot_indicators"][:8]
    metrics = [
        c.metric("Synthetic stations", n_stations, "stations"),
        c.metric("Nominal sensing radius", radius, "km", "Circular geometric proxy"),
        c.metric("Grid resolution", grid_step, "deg"),
        c.metric("Covered grid fraction", round(100.0 * summary["coverage_fraction"], 2), "%", "Distance-only coverage"),
        c.metric("Redundant coverage", round(100.0 * summary["redundant_coverage_fraction"], 2), "%", "At least two stations in range"),
        c.metric("Blind cells", summary["blind_cells"], "cells"),
        c.metric("Virtual sites", virtual, "sites"),
        c.metric("Newly covered by virtual", analysis["proposed_deployment_effect"]["newly_covered_cells"], "cells"),
    ]
    charts = [
        c.chart(
            "heatmap",
            "Modeled circular coverage",
            x_label="Longitude (deg)",
            y_label="Latitude (deg)",
            x=lons,
            y=lats,
            z=z,
            note="1 = at least one synthetic station within the nominal radius; 0 = blind.",
        ),
        c.chart(
            "bar",
            "Coverage before and after proposed sites",
            x_label="Scenario",
            y_label="Covered fraction",
            series_data=[
                c.series(
                    "Coverage",
                    ["Current synthetic", "With virtual additions"],
                    [analysis["proposed_deployment_effect"]["coverage_fraction_before"], analysis["proposed_deployment_effect"]["coverage_fraction_after"]],
                    color="#38bdf8",
                    kind="bar",
                )
            ],
            note="Virtual additions are hypothetical sites, not deployed instruments.",
        ),
    ]
    station_series = [
        c.series("Synthetic stations", [s["longitude"] for s in stations], [s["latitude"] for s in stations], color="#38bdf8", kind="scatter")
    ]
    if proposed:
        station_series.append(c.series("Proposed virtual sites", [s["longitude"] for s in proposed], [s["latitude"] for s in proposed], color="#f59e0b", kind="scatter"))
    charts.append(
        c.chart(
            "scatter",
            "Site geometry (longitude/latitude)",
            x_label="Longitude (deg)",
            y_label="Latitude (deg)",
            series_data=station_series,
            note="Fibonacci-sphere synthetic distribution; not a real network.",
        )
    )
    return c.result(
        "sensor-network",
        params,
        seed,
        metrics=metrics,
        charts=charts,
        tables=[
            c.table(
                "Largest blind-spot indicators",
                ["Latitude", "Longitude", "Stations in radius", "Nearest station (km)"],
                [[b["latitude"], b["longitude"], b["station_count_within_radius"], b["nearest_station_km"]] for b in blind],
                note="Indicative geometric blind spots only; no atmospheric or terrain effects.",
            ),
            c.table(
                "Synthetic site list",
                ["Site", "Latitude", "Longitude", "Role"],
                [[s["station_code"], s["latitude"], s["longitude"], "synthetic"] for s in stations]
                + [[s["station_code"], s["latitude"], s["longitude"], "proposed"] for s in proposed],
            ),
        ],
        payload={
            "summary": summary,
            "blind_spot_indicators": analysis["blind_spot_indicators"][:20],
            "proposed_deployment_effect": analysis["proposed_deployment_effect"],
            "assumptions": analysis["assumptions"],
            "limitations": analysis["limitations"],
        },
        interpretation=[
            f"This synthetic layout covers {100.0 * summary['coverage_fraction']:.1f}% of grid cells within {radius:.0f} km of at least one station.",
            f"{summary['blind_cells']} of {summary['grid_cells']} cells are blind under the geometric definition.",
            f"The {virtual} proposed virtual sites would add {analysis['proposed_deployment_effect']['newly_covered_cells']} newly covered cells.",
        ],
        limitations=[
            "Coverage is a circular distance proxy; it ignores atmospheric ducting, terrain, noise and directivity.",
            "Synthetic station locations are quasi-uniform and do not represent an existing or planned real network.",
            "A grid cell counted as covered may still have poor detection probability in reality.",
        ],
        started=started,
    )


def lab_signal_processing(params: dict[str, Any], seed: int) -> dict[str, Any]:
    started = time.perf_counter()
    frequency = c.as_float(params, "frequency_hz", 1.3)
    noise = c.as_float(params, "noise_amplitude", 0.06)
    snr_target = c.as_float(params, "snr_target", 14.0)
    low_cut = c.as_float(params, "low_cut_hz", 0.25)
    high_cut = c.as_float(params, "high_cut_hz", 6.0)
    fs = c.as_float(params, "sample_rate_hz", 100.0)
    nyquist = fs / 2.0
    low_cut = c.clamp(low_cut, 0.01, nyquist * 0.5)
    high_cut = c.clamp(high_cut, low_cut * 1.2, nyquist * 0.95)
    signal_amp = noise * 10 ** (snr_target / 20.0)
    signal_amp = c.clamp(signal_amp, 1e-5, 50.0)
    duration = 20.0
    fs = c.clamp(fs, 20.0, 500.0)
    t, transient = c.synthetic_transient(fs, duration, frequency, signal_amp, center_s=10.0, width_s=0.8)
    rng = np.random.default_rng(seed)
    trace = transient + c.colored_noise(rng, t.size, exponent=0.7) * noise
    raw_processed = c.summarize_signal(trace, fs, low_cut=max(0.01, min(0.05, frequency * 0.05)), high_cut=min(nyquist * 0.95, max(frequency * 4, 10.0)))
    filtered = c.summarize_signal(trace, fs, low_cut=low_cut, high_cut=high_cut)
    raw_features = raw_processed["features"]
    features = filtered["features"]
    snr_gain = float(features["snr_db"] - raw_features["snr_db"])
    metrics = [
        c.metric("Sampling rate", fs, "Hz"),
        c.metric("Nyquist frequency", round(nyquist, 2), "Hz"),
        c.metric("Target input SNR", snr_target, "dB", "Sets the synthetic signal amplitude"),
        c.metric("Realized raw SNR", round(float(raw_features["snr_db"]), 2), "dB"),
        c.metric("Filtered SNR", round(float(features["snr_db"]), 2), "dB"),
        c.metric("SNR change", round(snr_gain, 2), "dB", "Positive means filtering improved the heuristic SNR"),
        c.metric("Dominant frequency", round(float(features["dominant_frequency_hz"]), 3), "Hz"),
        c.metric("Passband", f"{low_cut:.2f}-{high_cut:.2f}", "Hz"),
        c.metric("Quality score", round(float(features["quality_score"]), 2), "0-100"),
    ]
    charts = [
        c.chart(
            "line",
            "Raw versus filtered waveform",
            x_label="Time (s)",
            y_label="Normalized pressure",
            series_data=[
                c.series("Raw", filtered["waveform"]["time_s"], filtered["waveform"]["original"], color="#64748b"),
                c.series("Filtered", filtered["waveform"]["time_s"], filtered["waveform"]["processed"], color="#38bdf8"),
            ],
            note="Zero-phase Butterworth band-pass; non-causal.",
        ),
        c.chart(
            "line",
            "Filtered power spectral density",
            x_label="Frequency (Hz)",
            y_label="PSD",
            series_data=[
                c.series("PSD", filtered["spectrum"]["frequencies_hz"], filtered["spectrum"]["psd"], color="#a78bfa"),
                c.series("Low cutoff", [low_cut, low_cut], [0, max(filtered["spectrum"]["psd"])], color="#f59e0b", kind="line"),
                c.series("High cutoff", [high_cut, high_cut], [0, max(filtered["spectrum"]["psd"])], color="#fb7185", kind="line"),
            ],
            note="Cutoff lines are displayed over the PSD of the filtered signal.",
        ),
    ]
    charts += c.signal_charts(filtered, title_prefix="Synthetic processing", max_spectrogram_bins=70)[2:]
    return c.result(
        "signal-processing",
        params,
        seed,
        metrics=metrics,
        charts=charts,
        tables=[c.feature_table(features, "Filtered signal features")],
        payload={
            "raw_features": {k: raw_features[k] for k in ("snr_db", "amplitude_peak", "dominant_frequency_hz", "quality_score")},
            "filtered_features": features,
            "effective_config": {"low_cut_hz": low_cut, "high_cut_hz": high_cut, "fs": fs, "signal_amplitude": signal_amp},
        },
        interpretation=[
            f"The synthetic source was scaled to approximately {snr_target:.1f} dB input SNR and realizes {raw_features['snr_db']:.1f} dB before filtering.",
            f"The {low_cut:.2f}-{high_cut:.2f} Hz passband changes the heuristic SNR by {snr_gain:+.1f} dB.",
            f"The detected peak frequency is {features['dominant_frequency_hz']:.2f} Hz against an injected {frequency:.2f} Hz.",
        ],
        limitations=[
            "SNR is a band-limited spectral heuristic, not a calibrated detection probability.",
            "Zero-phase filtering is non-causal and unsuitable for real-time onset timing.",
            "The target SNR is imposed by scaling amplitude, not by solving a physical propagation model.",
        ],
        started=started,
    )


def lab_classification(params: dict[str, Any], seed: int) -> dict[str, Any]:
    started = time.perf_counter()
    scenario = c.as_str(params, "scenario", "airburst")
    snr = c.as_float(params, "snr_db", 22.0)
    quality = c.as_float(params, "quality", 85.0)
    clock = c.as_float(params, "clock_offset_ms", 20.0)
    missing = max(0, min(3, c.as_int(params, "missing_modalities", 0)))
    observations, context = c.scenario_observations(
        scenario,
        snr_db=snr,
        quality=quality,
        contradiction=scenario == "contradictory",
        missing_modalities=missing,
        clock_offset_ms=clock,
        uid_prefix="CLASS",
    )
    fused = fusion.fuse_observations({"event_code": "SYNTH-CLASSIFICATION"}, observations)
    classification = fused["classification"]
    metrics = [
        c.metric("Assigned label", classification["label"], "", "Human-review labels are possible"),
        c.metric("Raw top hypothesis", classification["raw_top_label"]),
        c.metric("Confidence", round(float(classification["confidence"]), 3), "0-1", "Uncalibrated"),
        c.metric("Uncertainty", round(float(classification["uncertainty"]), 3), "0-1"),
        c.metric("Evidence completeness", round(float(classification["evidence_completeness"]), 3), "0-1", "Core modalities present"),
        c.metric("Data quality", round(float(fused["data_quality"]), 1), "0-100"),
        c.metric("Detection score", round(float(fused["detection"]["detection_score"]), 3), "0-1"),
        c.metric("Conflicts", len(fused["conflicts"]), "count"),
        c.metric("Human review", "yes" if classification["requires_human_review"] else "no", "", classification["review_reasons"][0] if classification["review_reasons"] else ""),
    ]
    probs = classification["probabilities"]
    charts = [
        c.chart(
            "bar",
            "Class hypothesis probabilities",
            x_label="Hypothesis",
            y_label="Uncalibrated probability",
            series_data=[c.series("Probability", list(probs.keys()), list(probs.values()), color="#38bdf8", kind="bar")],
            note="Softmax-like normalization of expert-defined evidence weights; not calibrated.",
        ),
        c.chart(
            "bar",
            "Per-modality evidence counts",
            x_label="Modality",
            y_label="Supporting items",
            series_data=[c.series("Supports", list({s["modality"]: 0 for s in fused["modality_summaries"]}.keys()), [sum(1 for e in fused["evidence"]["supports"] if e["modality"] == m) for m in {s["modality"]: 0 for s in fused["modality_summaries"]}], color="#f59e0b", kind="bar")],
            note="Counts of transparent rule items, not independent measurements.",
        ),
        c.chart(
            "bar",
            "Modality ablation outcomes",
            x_label="Modality subset",
            y_label="Confidence",
            series_data=[c.series("Ablation", ["+".join(a["modalities"]) for a in fused["ablation"]], [a["confidence"] for a in fused["ablation"]], color="#a78bfa", kind="bar")],
            note="Decision-level ablation; single-modality subsets require human review.",
        ),
    ]
    return c.result(
        "classification",
        params,
        seed,
        metrics=metrics,
        charts=charts,
        tables=[
            c.table(
                "Review and provenance summary",
                ["Field", "Value"],
                [
                    ["Scenario", scenario],
                    ["Modalities present", ", ".join(fused["modalities_present"])],
                    ["Missing core modalities", ", ".join(fused["missing_modalities"]) or "none"],
                    ["Review reasons", "; ".join(classification["review_reasons"])],
                    ["Synthetic observations", "yes"],
                ],
            ),
            c.table(
                "Supporting evidence",
                ["Hypothesis", "Modality", "Direction", "Weight", "Explanation"],
                [[e["hypothesis"], e["modality"], e["direction"], e["weight"], e["explanation"][:120]] for e in fused["evidence"]["supports"]],
                note="Truncated explanations; full text is retained in the payload.",
            ),
        ],
        payload={"fusion": fused, "input_context": context, "observations": observations},
        interpretation=[
            f"The transparent fusion engine returns '{classification['label']}' with raw top hypothesis '{classification['raw_top_label']}'.",
            f"Completeness is {classification['evidence_completeness']:.2f}; single-modality inputs are sent to human review rather than forced into a class.",
            f"{len(fused['conflicts'])} synthetic conflict(s) were reported; conflicts raise uncertainty and can change the review label.",
        ],
        limitations=[
            "The evidence rules and weights are expert-defined heuristics and are not statistically calibrated.",
            "The synthetic per-modality SNR mapping is a teaching convention, not a propagation or sensor model.",
            "A label means 'compatible with', not confirmed source origin; human review remains required.",
        ],
        started=started,
    )
