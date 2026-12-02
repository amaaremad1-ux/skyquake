"""Evidence-based event classification for the simulation center.

The classifier uses observational summary statistics only. It does not read the
simulation ground truth. Detection confidence, classification confidence, data
quality and localization uncertainty are reported separately and must not be
treated as interchangeable.
"""

from __future__ import annotations

import math
from typing import Any

LABELS = [
    "Meteor airburst candidate",
    "Earthquake",
    "Other atmospheric event",
    "Background noise",
    "Unknown",
    "Inconclusive",
]

ASSUMPTIONS = [
    "Rules are transparent heuristics derived from infrasound/seismic phenomenology, not a trained classifier.",
    "Classification confidence is not physical evidence and is not comparable to statistical significance.",
    "A single signal characteristic never proves the event type.",
]
LIMITATIONS = [
    "No validated labelled dataset of real airbursts and earthquakes is used for calibration.",
    "Probabilities are normalized heuristic scores, not frequentist probabilities.",
    "Small events near detection thresholds are intentionally allowed to return Inconclusive.",
]


def _softmax(scores: dict[str, float], temperature: float = 0.35) -> dict[str, float]:
    keys = list(scores)
    values = [scores[key] / temperature for key in keys]
    peak = max(values)
    exponentials = [math.exp(value - peak) for value in values]
    total = sum(exponentials)
    return {key: round(value / total, 4) for key, value in zip(keys, exponentials, strict=True)}


def classify(
    infrasound: dict[str, Any],
    seismic: dict[str, Any],
    localization: dict[str, Any],
    station_count: int,
) -> dict[str, Any]:
    infra_stations = [item for item in infrasound.get("stations", []) if "snr_db" in item]
    seis_stations = [item for item in seismic.get("stations", []) if "snr_db" in item]
    infra_detected = [item for item in infra_stations if item.get("detected")]
    seis_detected = [item for item in seis_stations if item.get("detected")]
    infra_fraction = len(infra_detected) / max(1, len(infra_stations))
    seis_fraction = len(seis_detected) / max(1, len(seis_stations))
    infra_snr = _median([item.get("snr_db", 0.0) for item in infra_detected])
    seis_snr = _median([item.get("snr_db", 0.0) for item in seis_detected])
    infra_freq = _median([item.get("dominant_frequency_hz", 0.0) for item in infra_detected])
    sp_values = [item.get("s_minus_p_s", 0.0) for item in seis_detected if item.get("s_minus_p_s")]
    sp_median = _median(sp_values)
    sp_coherence = 0.0
    if len(sp_values) >= 3:
        mean = sum(sp_values) / len(sp_values)
        variance = sum((value - mean) ** 2 for value in sp_values) / len(sp_values)
        coefficient = math.sqrt(variance) / max(0.05, mean)
        sp_coherence = float(max(0.0, min(1.0, 1.0 - coefficient)))
    localization_confidence = float(localization.get("confidence") or 0.0)
    localization_status = localization.get("status")
    detection_count = len(infra_detected) + len(seis_detected)

    scores = {
        "Meteor airburst candidate": 0.05,
        "Earthquake": 0.05,
        "Other atmospheric event": 0.05,
        "Background noise": 0.05,
        "Unknown": 0.02,
        "Inconclusive": 0.05,
    }

    # Airburst-like: infrasound-dominated, weak or incoherent seismic, low-frequency acoustic.
    scores["Meteor airburst candidate"] += (
        1.15 * infra_fraction
        + 0.45 * (1.0 - seis_fraction)
        + 0.35 * (1.0 if 0.1 <= infra_freq <= 1.5 else 0.0)
        + 0.25 * min(1.0, infra_snr / 30.0)
        + 0.20 * (1.0 - min(1.0, sp_coherence))
    )
    # Earthquake-like: seismic-dominated, coherent S-P, low infrasound.
    scores["Earthquake"] += (
        1.35 * seis_fraction
        + 0.55 * sp_coherence
        + 0.45 * (1.0 - infra_fraction)
        + 0.20 * min(1.0, seis_snr / 35.0)
    )
    # Other atmospheric: acoustic detections with atypically high/low frequency.
    if infra_fraction > 0 and (infra_freq < 0.1 or infra_freq > 2.5):
        scores["Other atmospheric event"] += 0.55
    if infra_fraction > 0 and seis_fraction == 0:
        scores["Other atmospheric event"] += 0.15
    # Background noise: no coherent detections.
    if detection_count == 0:
        scores["Background noise"] += 1.6
        scores["Inconclusive"] += 0.5
    elif infra_fraction < 0.25 and seis_fraction < 0.25:
        scores["Background noise"] += 0.7
        scores["Unknown"] += 0.4
    # Inconclusive: weak or geometrically poor evidence.
    if detection_count < 3 or localization_status != "estimated" or localization_confidence < 0.3:
        scores["Inconclusive"] += 0.9
        scores["Meteor airburst candidate"] *= 0.55
        scores["Earthquake"] *= 0.55

    probabilities = _softmax(scores)
    ordered = sorted(probabilities.items(), key=lambda item: item[1], reverse=True)
    label, confidence = ordered[0]
    if detection_count == 0:
        label = "Background noise"
        confidence = max(confidence, probabilities["Background noise"])
    if detection_count < 2 and label not in {"Background noise", "Inconclusive"}:
        label = "Inconclusive"

    evidence = []
    evidence.append(
        {
            "observation": "Infrasound detections",
            "value": f"{len(infra_detected)}/{len(infra_stations)} stations",
            "direction": "supports meteor airburst" if infra_fraction >= 0.5 else "weak or absent",
            "weight": round(infra_fraction, 3),
        }
    )
    evidence.append(
        {
            "observation": "Seismic detections",
            "value": f"{len(seis_detected)}/{len(seis_stations)} stations",
            "direction": "supports earthquake" if seis_fraction >= 0.5 and sp_coherence > 0.4 else "weak or incoherent",
            "weight": round(seis_fraction, 3),
        }
    )
    evidence.append(
        {
            "observation": "Dominant infrasound frequency",
            "value": f"{infra_freq:.3f} Hz" if infra_detected else "not detected",
            "direction": "within broad airburst band" if 0.1 <= infra_freq <= 1.5 else "outside common airburst band",
            "weight": 0.3 if infra_detected else 0.0,
        }
    )
    evidence.append(
        {
            "observation": "S-P coherence",
            "value": f"{sp_coherence:.2f}",
            "direction": "consistent with a seismic source" if sp_coherence >= 0.5 else "not diagnostic",
            "weight": round(sp_coherence, 3),
        }
    )
    evidence.append(
        {
            "observation": "Independent localization",
            "value": localization.get("status", "unavailable"),
            "direction": "geometry constrains a point source" if localization_status == "estimated" else "insufficient geometry",
            "weight": round(localization_confidence, 3),
        }
    )

    detection_confidence = round(
        float(
            min(
                1.0,
                0.35 * min(1.0, len(infra_detected) / 4.0)
                + 0.35 * min(1.0, len(seis_detected) / 4.0)
                + 0.30 * min(1.0, max(infra_snr, seis_snr) / 30.0),
            )
        ),
        4,
    )
    data_quality = round(
        float(
            0.5
            * (
                _median([item.get("data_quality", 0.0) for item in infra_detected] or [0.0])
                + _median([item.get("data_quality", 0.0) for item in seis_detected] or [0.0])
            )
            / 100.0
        ),
        4,
    )

    return {
        "label": label,
        "confidence": round(float(confidence), 4),
        "probabilities": probabilities,
        "scores": {key: round(value, 4) for key, value in scores.items()},
        "evidence": evidence,
        "detection_confidence": detection_confidence,
        "classification_confidence": round(float(confidence), 4),
        "data_quality": data_quality,
        "localization_uncertainty": localization.get("uncertainty"),
        "detection_count": detection_count,
        "station_count": station_count,
        "metrics_note": (
            "Detection confidence, classification confidence, data quality and localization uncertainty "
            "are separate quantities and are not interchangeable."
        ),
        "assumptions": ASSUMPTIONS,
        "limitations": LIMITATIONS,
    }


def _median(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(float(value) for value in values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return 0.5 * (ordered[middle - 1] + ordered[middle])
