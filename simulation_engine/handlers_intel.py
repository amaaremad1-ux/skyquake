"""Intelligence laboratories 17-20."""

from __future__ import annotations

import math
import time
from typing import Any

import numpy as np

from scientific_engine import fusion, physics
from machine_learning import benchmark as bench

from . import common as c


def lab_earth_digital_twin(params: dict[str, Any], seed: int) -> dict[str, Any]:
    started = time.perf_counter()
    lat = c.clamp(c.as_float(params, "latitude", 44.1), -80.0, 80.0)
    lon = c.clamp(c.as_float(params, "longitude", -121.8), -180.0, 180.0)
    altitude = c.clamp(c.as_float(params, "source_altitude_km", 32.0), 0.0, 100.0)
    event_kind = c.as_str(params, "event_kind", "airburst").lower()
    station_count = max(3, min(12, c.as_int(params, "station_count", 6)))
    rng = np.random.default_rng(seed)
    bearings = np.linspace(0, 360, station_count, endpoint=False) + rng.uniform(-11, 11)
    distances = np.linspace(160, 900, station_count)
    stations = []
    for i, (bearing, distance) in enumerate(zip(bearings, distances)):
        slat, slon = physics.destination_point(lat, lon, float(bearing % 360.0), float(distance))
        stations.append({"station_code": f"TWIN-{i+1:02d}", "latitude": slat, "longitude": slon, "bearing": float(bearing % 360.0), "distance_km": float(distance)})

    if event_kind == "earthquake":
        scenario = physics.earthquake_scenario(
            magnitude=5.6,
            depth_km=18.0,
            latitude=lat,
            longitude=lon,
            station_distances_km=[s["distance_km"] for s in stations],
            seed=seed,
        )
        station_obs = []
        for station, arrival in zip(stations, scenario["stations"]):
            p = float(arrival["p_arrival_s"])
            station_obs.append(
                {
                    **station,
                    "arrival_s": p,
                    "modality": "seismic",
                    "amplitude_proxy": float(arrival["estimated_amplitude"]),
                    "detection_probability": c.clamp(0.25 + 0.5 * math.log10(max(arrival["estimated_amplitude"], 1e-9) + 10.0) / 3.0, 0.05, 0.98),
                }
            )
        source_model = {"kind": "earthquake", "energy_j": scenario["energy_j"], "magnitude": 5.6, "depth_km": 18.0}
    else:
        meteor = physics.meteor_entry(initial_velocity_km_s=18.6, entry_angle_deg=30.0, initial_mass_kg=4000.0, diameter_m=1.7)
        propagation = physics.infrasound_propagation(
            lat, lon, altitude, [{"station_code": s["station_code"], "latitude": s["latitude"], "longitude": s["longitude"]} for s in stations],
            temperature_c=8.0, wind_speed_m_s=24.0, wind_direction_deg=260.0, dominant_frequency_hz=1.0, seed=seed,
        )
        by_code = {item["station_code"]: item for item in propagation["stations"]}
        station_obs = []
        for station in stations:
            leg = by_code[station["station_code"]]
            amp = c.clamp(50.0 * leg["relative_amplitude"] * math.sqrt(max(meteor["deposited_energy_j"], 1.0)) / 1e7, 1e-7, 5.0)
            station_obs.append(
                {
                    **station,
                    "arrival_s": float(leg["travel_time_s"]),
                    "modality": "infrasound",
                    "amplitude_proxy": amp,
                    "detection_probability": c.clamp(1.0 / (1.0 + math.exp(-(math.log10(max(amp / 0.008, 1e-9)) + 0.3) * 1.8)), 0.02, 0.98),
                    "celerity_m_s": float(leg["effective_celerity_m_s"]),
                }
            )
        source_model = {
            "kind": event_kind,
            "airburst_altitude_km": meteor["airburst_altitude_km"],
            "deposited_energy_j": meteor["deposited_energy_j"],
            "requested_source_altitude_km": altitude,
        }
    # Seeded detection outcome and reported arrival only for detected stations.
    for item in station_obs:
        item["detected"] = bool(rng.random() < item["detection_probability"])
        item["observed_arrival_s"] = round(item["arrival_s"] + float(rng.normal(0, 0.7)), 3) if item["detected"] else None
    detected = [s for s in station_obs if s["detected"]]
    arrivals = sorted(s["observed_arrival_s"] for s in detected) if detected else []
    earliest = arrivals[0] if arrivals else None
    median = float(np.median(arrivals)) if arrivals else None
    max_gap = 0.0
    if len(detected) >= 2:
        bearings_sorted = sorted(s["bearing"] for s in detected)
        gaps = [bearings_sorted[i + 1] - bearings_sorted[i] for i in range(len(bearings_sorted) - 1)]
        gaps.append(360.0 - bearings_sorted[-1] + bearings_sorted[0])
        max_gap = max(gaps)
    metrics = [
        c.metric("Virtual stations", station_count, "stations"),
        c.metric("Detected stations", len(detected), "stations", "Seeded Bernoulli draws"),
        c.metric("Earliest arrival", round(earliest, 2) if earliest is not None else "none", "s"),
        c.metric("Median arrival", round(median, 2) if median is not None else "none", "s"),
        c.metric("Largest azimuth gap", round(max_gap, 1), "deg", "Detected stations only"),
        c.metric("Completeness", f"{len(detected)}/{station_count}", "", "Fraction of virtual stations"),
        c.metric("Source type", event_kind, "", "Scenario family"),
        c.metric("Source latitude", round(lat, 4), "deg"),
        c.metric("Source longitude", round(lon, 4), "deg"),
    ]
    charts = [
        c.chart(
            "scatter",
            "Digital-twin site geometry",
            x_label="Longitude (deg)",
            y_label="Latitude (deg)",
            series_data=[
                c.series("Detected", [s["longitude"] for s in detected], [s["latitude"] for s in detected], color="#38bdf8", kind="scatter"),
                c.series("Not detected", [s["longitude"] for s in station_obs if not s["detected"]], [s["latitude"] for s in station_obs if not s["detected"]], color="#fb7185", kind="scatter"),
                c.series("Source", [lon], [lat], color="#f59e0b", kind="scatter"),
            ],
            note="Virtual geometry on an equirectangular plot; not a basemap projection.",
        ),
        c.chart(
            "scatter",
            "Modeled arrival time versus distance",
            x_label="Distance (km)",
            y_label="Arrival (s)",
            series_data=[
                c.series(
                    "Arrivals",
                    [s["distance_km"] for s in station_obs if s["observed_arrival_s"] is not None],
                    [s["observed_arrival_s"] for s in station_obs if s["observed_arrival_s"] is not None],
                    color="#f59e0b",
                    kind="scatter",
                )
            ],
            note="Observed arrivals include seeded timing jitter.",
        ),
        c.chart(
            "bar",
            "Detection probability per virtual station",
            x_label="Station",
            y_label="Probability",
            series_data=[c.series("Probability", [s["station_code"] for s in station_obs], [s["detection_probability"] for s in station_obs], color="#a78bfa", kind="bar")],
            note="Heuristic logistic mapping from amplitude proxy; not calibrated.",
        ),
    ]
    return c.result(
        "earth-digital-twin",
        params,
        seed,
        metrics=metrics,
        charts=charts,
        tables=[
            c.table(
                "Virtual station status",
                ["Station", "Lat", "Lon", "Distance (km)", "Bearing", "Arrival (s)", "Probability", "Detected"],
                [[s["station_code"], round(s["latitude"], 3), round(s["longitude"], 3), round(s["distance_km"], 1), round(s["bearing"], 1), s["observed_arrival_s"], round(s["detection_probability"], 3), s["detected"]] for s in station_obs],
            )
        ],
        payload={
            "source": {"latitude": lat, "longitude": lon, "altitude_km": altitude, "event_kind": event_kind},
            "model": source_model,
            "stations": station_obs,
            "detected_count": len(detected),
            "azimuth_gap_deg": round(max_gap, 2),
        },
        interpretation=[
            f"{len(detected)} of {station_count} virtual stations detect the scenario under the heuristic probability model.",
            f"The largest azimuth gap among detected stations is {max_gap:.1f} degrees, a simple geometry diagnostic.",
            "A digital twin here means a reproducible scenario projection, not a continuously synchronized replica of Earth.",
        ],
        limitations=[
            "This is a one-shot synthetic scenario projection, not a live digital twin or data assimilation system.",
            "Detection probabilities and amplitudes are heuristic mappings, not calibrated instrument models.",
            "There is no 3-D Earth, atmospheric ray tracing, real station metadata, or real-time ingestion in this lab.",
        ],
        started=started,
    )


def lab_multimodal_fusion(params: dict[str, Any], seed: int) -> dict[str, Any]:
    started = time.perf_counter()
    scenario = c.as_str(params, "scenario", "airburst").lower()
    infra_snr = c.as_float(params, "infrasound_snr", 24.0)
    seis_snr = c.as_float(params, "seismic_snr", 9.0)
    opt_snr = c.as_float(params, "optical_snr", 26.0)
    quality = c.as_float(params, "quality", 85.0)
    contradiction = c.as_bool(params, "contradiction", False)
    if scenario == "earthquake":
        freqs = {"seismic": 6.4, "infrasound": 3.8, "optical": None}
    elif scenario == "atmospheric":
        freqs = {"seismic": 2.1, "infrasound": 2.4, "optical": None}
    else:
        freqs = {"seismic": 2.8, "infrasound": 1.2, "optical": None}
    snrs = {"infrasound": infra_snr, "seismic": seis_snr, "optical": opt_snr}
    observations = []
    for i, modality in enumerate(["infrasound", "seismic", "optical"]):
        conflict = None
        if contradiction and modality == "seismic":
            conflict = "Injected contradiction: seismic arrival precedes the proposed atmospheric source."
        observations.append(
            c.observation(
                modality,
                uid=f"FUSION-{modality.upper()}-01",
                station_code={"infrasound": "I51H1", "seismic": "IU-ANMO", "optical": "CAM-04"}[modality],
                observed_at=f"2026-01-01T00:00:0{i}.000Z",
                time_delay_s={"infrasound": 18.0, "seismic": 4.5, "optical": 0.0}[modality],
                snr_db=snrs[modality],
                quality_score=quality,
                dominant_frequency_hz=freqs[modality],
                detection_score=c.clamp(0.25 + 0.75 * snrs[modality] / 30.0, 0, 1),
                conflict=conflict,
                clock_offset_ms=1400.0 if contradiction and modality == "seismic" else 0.0,
            )
        )
    fused = fusion.fuse_observations({"event_code": "SYNTH-FUSION"}, observations)
    classification = fused["classification"]
    metrics = [
        c.metric("Label", classification["label"]),
        c.metric("Raw top hypothesis", classification["raw_top_label"]),
        c.metric("Confidence", round(float(classification["confidence"]), 3), "0-1"),
        c.metric("Uncertainty", round(float(classification["uncertainty"]), 3), "0-1"),
        c.metric("Completeness", round(float(classification["evidence_completeness"]), 3), "0-1"),
        c.metric("Detection score", round(float(fused["detection"]["detection_score"]), 3), "0-1"),
        c.metric("Data quality", round(float(fused["data_quality"]), 1), "0-100"),
        c.metric("Conflicts", len(fused["conflicts"]), "count"),
        c.metric("Human review", "yes" if classification["requires_human_review"] else "no"),
    ]
    probs = classification["probabilities"]
    charts = [
        c.chart(
            "bar",
            "Fused hypothesis probabilities",
            x_label="Hypothesis",
            y_label="Uncalibrated probability",
            series_data=[c.series("Probability", list(probs.keys()), list(probs.values()), color="#38bdf8", kind="bar")],
            note="Transparent expert-weight softmax; not a calibrated posterior.",
        ),
        c.chart(
            "bar",
            "Input modality SNR",
            x_label="Modality",
            y_label="SNR (dB)",
            series_data=[c.series("SNR", list(snrs.keys()), list(snrs.values()), color="#f59e0b", kind="bar")],
            note="Synthetic inputs supplied directly by the experimenter.",
        ),
        c.chart(
            "bar",
            "Ablation confidence",
            x_label="Modality subset",
            y_label="Confidence",
            series_data=[c.series("Confidence", ["+".join(a["modalities"]) for a in fused["ablation"]], [a["confidence"] for a in fused["ablation"]], color="#a78bfa", kind="bar")],
            note="Single-modality subsets are routed to human review.",
        ),
    ]
    return c.result(
        "multimodal-fusion",
        params,
        seed,
        metrics=metrics,
        charts=charts,
        tables=[
            c.table(
                "Modality summary",
                ["Modality", "Count", "Median SNR (dB)", "Median quality", "Med. frequency (Hz)"],
                [[s["modality"], s["count"], s["median_snr_db"], s["median_quality"], s["median_frequency_hz"]] for s in fused["modality_summaries"]],
            ),
            c.table(
                "Top evidence items",
                ["Hypothesis", "Modality", "Direction", "Weight"],
                [[e["hypothesis"], e["modality"], e["direction"], e["weight"]] for e in (fused["evidence"]["supports"] + fused["evidence"]["contradicts"])[:10]],
            ),
        ],
        payload={"fusion": fused, "observations": observations, "scenario": scenario, "contradiction": contradiction},
        interpretation=[
            f"The fusion layer returns '{classification['label']}' with {classification['confidence']:.2f} confidence and {classification['uncertainty']:.2f} uncertainty.",
            f"{len(fused['conflicts'])} conflict(s) are reported; injected contradictions raise Unknown/review pressure.",
            "Evidence is aggregated with explicit rules, so every hypothesis weight can be traced to modality summaries.",
        ],
        limitations=[
            "Weights are expert-defined and not learned or calibrated on real events.",
            "The three observations are synthetic and deliberately idealized; no raw waveforms are fused here.",
            "A compatible label is not a confirmed source classification.",
        ],
        started=started,
    )


def lab_benchmark_arena(params: dict[str, Any], seed: int) -> dict[str, Any]:
    started = time.perf_counter()
    n_events = max(80, min(600, c.as_int(params, "n_events", 240)))
    test_size = c.clamp(c.as_float(params, "test_size", 0.3), 0.15, 0.5)
    missing_rate = c.clamp(c.as_float(params, "missing_modality_rate", 0.0), 0.0, 0.8)
    label_noise = c.clamp(c.as_float(params, "label_noise_rate", 0.0), 0.0, 0.2)
    result = bench.run_benchmark_cached(
        seed=seed,
        n_events=n_events,
        test_size=test_size,
        missing_modality_rate=missing_rate,
        label_noise_rate=label_noise,
    )
    primary = result["primary_model"]
    metrics = [
        c.metric("Dataset class", "SYNTHETIC", "", "No real-world performance claim"),
        c.metric("Events", result["dataset"]["n_events"], "events"),
        c.metric("Train / test", f"{result['dataset']['n_train']} / {result['dataset']['n_test']}", "events"),
        c.metric("Primary model", "Random forest", "", "Multimodal feature set"),
        c.metric("Accuracy", round(float(primary["metrics"]["accuracy"]), 4), "0-1"),
        c.metric("Macro F1", round(float(primary["metrics"]["f1_macro"]), 4), "0-1"),
        c.metric("ECE", round(float(primary["metrics"]["ece"]), 4), "0-1", "Raw probabilities"),
        c.metric("Brier (multiclass)", round(float(primary["metrics"]["brier_multiclass"]), 4), "0-1"),
        c.metric("Leakage check", result["dataset"]["leakage_check"]),
        c.metric("Dataset hash", result["dataset"]["hash"][:12], ""),
    ]
    combo_names = list(dict.fromkeys(e["combination"] for e in result["experiments"]))
    models = ["logistic_regression", "random_forest", "gradient_boosting"]
    acc_series = []
    f1_series = []
    for model in models:
        rows = [e for e in result["experiments"] if e["model"] == model]
        by_combo = {e["combination"]: e for e in rows}
        acc_series.append(c.series(model, combo_names, [by_combo[name]["metrics"]["accuracy"] for name in combo_names], kind="bar"))
        f1_series.append(c.series(model, combo_names, [by_combo[name]["metrics"]["f1_macro"] for name in combo_names], kind="bar"))
    confusion = np.asarray(primary["confusion_matrix"], dtype=float)
    labels = primary["labels"]
    charts = [
        c.chart(
            "bar",
            "Accuracy by modality combination",
            x_label="Combination",
            y_label="Accuracy",
            series_data=acc_series,
            note="Synthetic hold-out accuracy; error bars omitted for readability.",
        ),
        c.chart(
            "bar",
            "Macro F1 by modality combination",
            x_label="Combination",
            y_label="Macro F1",
            series_data=f1_series,
            note="Synthetic hold-out metric; not real-world skill.",
        ),
        c.chart(
            "heatmap",
            "Primary model confusion matrix",
            x_label="Predicted label",
            y_label="True label",
            x=labels,
            y=labels,
            z=confusion,
            note="Rows are true classes; columns are predicted classes.",
        ),
    ]
    importance = primary.get("feature_importance") or []
    if importance:
        charts.append(
            c.chart(
                "bar",
                "Primary model feature importance",
                x_label="Feature",
                y_label="Importance",
                series_data=[c.series("Random forest", [f["feature"] for f in importance], [f["importance"] for f in importance], color="#38bdf8", kind="bar")],
                note="Impurity-based importance, not causal attribution.",
            )
        )
    table_rows = []
    for e in result["experiments"]:
        table_rows.append([
            e["combination"],
            e["model"],
            round(float(e["metrics"]["accuracy"]), 4),
            round(float(e["metrics"]["f1_macro"]), 4),
            round(float(e["metrics"]["ece"]), 4) if e["metrics"]["ece"] is not None else "n/a",
            round(float(e["metrics"]["brier_multiclass"]), 4) if e["metrics"]["brier_multiclass"] is not None else "n/a",
        ])
    return c.result(
        "benchmark-arena",
        params,
        seed,
        status="SYNTHETIC BENCHMARK",
        metrics=metrics,
        charts=charts,
        tables=[
            c.table(
                "All benchmark runs (synthetic)",
                ["Combination", "Model", "Accuracy", "Macro F1", "ECE", "Brier"],
                table_rows,
                note="All metrics are on synthetic hold-out events. Do not cite as real-world performance.",
            )
        ],
        payload={
            "benchmark": {
                "dataset": result["dataset"],
                "primary_model": primary,
                "not_evaluated": result["not_evaluated"],
                "limitations": result["limitations"],
                "reproducibility": result["reproducibility"],
            }
        },
        interpretation=[
            f"On {result['dataset']['n_test']} synthetic hold-out events, the multimodal random forest achieves accuracy {primary['metrics']['accuracy']:.3f} and macro F1 {primary['metrics']['f1_macro']:.3f}.",
            "Event-level splitting prevents the same synthetic event from appearing in both train and test.",
            "These numbers validate the experimental code path only; they say nothing about real detection or classification skill.",
        ],
        limitations=result["limitations"],
        started=started,
    )


def lab_mission_replay(params: dict[str, Any], seed: int) -> dict[str, Any]:
    started = time.perf_counter()
    event_delay = c.as_float(params, "event_delay_s", 3.0)
    processing_delay = c.as_float(params, "processing_delay_s", 5.0)
    replay_speed = c.as_float(params, "replay_speed", 8.0)
    station_loss = c.as_bool(params, "station_loss", False)
    noise = c.as_float(params, "noise", 0.05)
    station_count = 6
    rng = np.random.default_rng(seed)
    distances = np.linspace(120, 720, station_count)
    stations = []
    for i, distance in enumerate(distances):
        celerity = 320.0 + rng.normal(0, 8)
        arrival = distance / celerity
        signal_proxy = 0.9 / (1.0 + distance / 500.0)
        detect_prob = c.clamp(1.0 / (1.0 + math.exp(-(signal_proxy / max(noise, 1e-4) - 3.0))), 0.02, 0.98)
        active = True
        if station_loss and i == 0:
            active = False
        detected = bool(active and rng.random() < detect_prob)
        stations.append(
            {
                "station": f"RPL-{i+1:02d}",
                "distance_km": round(float(distance), 1),
                "celerity_m_s": round(float(celerity), 1),
                "propagation_s": round(float(arrival), 3),
                "observable_s": round(float(event_delay + arrival), 3),
                "detection_probability": round(float(detect_prob), 3),
                "active": active,
                "detected": detected,
                "alert_s": round(float(event_delay + arrival + processing_delay), 3) if detected else None,
            }
        )
    detected = [s for s in stations if s["detected"]]
    alert_times = sorted(s["alert_s"] for s in detected)
    first_alert = alert_times[0] if alert_times else None
    last_alert = alert_times[-1] if alert_times else None
    response = first_alert if first_alert is not None else None
    replay_duration = (last_alert or 0.0) / max(replay_speed, 1e-6)
    # Frame-level replay samples (speed-scaled wall clock).
    if detected:
        max_t = last_alert or 1.0
        frames = np.linspace(0, max_t, 120)
    else:
        max_t = event_delay + processing_delay
        frames = np.linspace(0, max_t, 120)
    metrics = [
        c.metric("First observable", round(event_delay, 2), "s", "Scenario onset offset"),
        c.metric("First detection alert", round(first_alert, 2) if first_alert is not None else "none", "s"),
        c.metric("Response time", round(response, 2) if response is not None else "none", "s", "Event time to first alert"),
        c.metric("Last station alert", round(last_alert, 2) if last_alert is not None else "none", "s"),
        c.metric("Stations detected", f"{len(detected)}/{station_count}", "stations"),
        c.metric("Station loss injected", "yes" if station_loss else "no", "", "Nearest station removed" if station_loss else ""),
        c.metric("Processing latency", round(processing_delay, 2), "s"),
        c.metric("Replay wall-clock duration", round(replay_duration, 2), "s", f"At {replay_speed:.1f}x"),
        c.metric("Noise input", round(noise, 3), "normalized"),
    ]
    charts = [
        c.chart(
            "scatter",
            "Detection timeline",
            x_label="Scenario time (s)",
            y_label="Station",
            series_data=[
                c.series("Alerts", [s["alert_s"] for s in detected], [s["station"] for s in detected], color="#38bdf8", kind="scatter"),
                c.series("Missed / inactive", [s["observable_s"] for s in stations if not s["detected"]], [s["station"] for s in stations if not s["detected"]], color="#fb7185", kind="scatter"),
            ],
            note="Alert time includes configured processing latency; missed stations have no alert.",
        ),
        c.chart(
            "bar",
            "Per-station response",
            x_label="Station",
            y_label="Time (s)",
            series_data=[
                c.series("Observable", [s["station"] for s in stations], [s["observable_s"] for s in stations], color="#f59e0b", kind="bar"),
                c.series("Alert", [s["station"] for s in detected], [s["alert_s"] for s in detected], color="#38bdf8", kind="bar"),
            ],
            note="Observable time is event delay plus modeled propagation.",
        ),
        c.chart(
            "line",
            "Detection probability versus distance",
            x_label="Distance (km)",
            y_label="Probability",
            series_data=[c.series("Probability", [s["distance_km"] for s in stations], [s["detection_probability"] for s in stations], color="#a78bfa")],
            note="Heuristic logistic mapping; noise parameter shifts it.",
        ),
    ]
    return c.result(
        "mission-replay",
        params,
        seed,
        metrics=metrics,
        charts=charts,
        tables=[
            c.table(
                "Replay station log",
                ["Station", "Distance (km)", "Propagation (s)", "Observable (s)", "Probability", "Active", "Detected", "Alert (s)"],
                [[s["station"], s["distance_km"], s["propagation_s"], s["observable_s"], s["detection_probability"], s["active"], s["detected"], s["alert_s"]] for s in stations],
            )
        ],
        payload={
            "stations": stations,
            "frames": {
                "scenario_time_s": c.round_list(frames, 3),
                "wall_time_s": c.round_list(frames / max(replay_speed, 1e-6), 3),
                "final_alert_s": first_alert,
                "detected_stations": [s["station"] for s in detected],
            },
            "event_delay_s": event_delay,
            "processing_delay_s": processing_delay,
            "replay_speed": replay_speed,
        },
        interpretation=[
            f"The first alert would arrive at {first_alert:.1f} s scenario time, giving a {response:.1f} s response from event time." if first_alert is not None else "No station detects the event under this configuration.",
            f"{len(detected)} of {station_count} stations produce an alert; the last is at {last_alert:.1f} s." if last_alert is not None else "No alert timeline is produced.",
            f"At {replay_speed:.1f}x replay speed the timeline occupies {replay_duration:.1f} s of wall-clock time.",
        ],
        limitations=[
            "This is a scenario replay, not an operational alerting system or a real-time feed.",
            "Detection and noise mappings are heuristic; there is no validated false-alarm model.",
            "Processing latency is a single configured constant, not a measured pipeline distribution.",
        ],
        started=started,
    )
