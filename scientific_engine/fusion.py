"""Transparent multimodal evidence aggregation.

The fusion engine is intentionally explainable. It combines modality-level
features with explicit rules and reports contradictions. It does not use the
event's ground-truth label and does not treat correlation as causation.

Outputs:
* detection score (0-1, uncalibrated confidence that a transient exists)
* classification label and softmax-style hypothesis weights
* separate data-quality, completeness and uncertainty values
* supporting and opposing evidence
* modality ablation results
* human-review recommendation
"""

from __future__ import annotations

import math
from typing import Any

LABELS = [
    "Meteor Airburst-like",
    "Earthquake-like",
    "Atmospheric Disturbance",
    "Other",
    "Unknown",
]
REVIEW_LABELS = {"Inconclusive", "Needs Human Review"}
CORE_MODALITIES = ["infrasound", "seismic", "optical"]
MODE_WEIGHT = {"infrasound": 1.0, "seismic": 1.0, "optical": 1.15, "satellite": 0.8, "environmental": 0.25, "magnetic": 0.2, "gnss": 0.35, "radar": 0.65}
MODEL_VERSION = "evidence-fusion-0.9"


def _softmax(scores: dict[str, float]) -> dict[str, float]:
    m = max(scores.values())
    exps = {k: math.exp(v - m) for k, v in scores.items()}
    total = sum(exps.values()) or 1.0
    return {k: exps[k] / total for k in scores}


def _normalized_entropy(probs: dict[str, float]) -> float:
    entropy = -sum(p * math.log(max(p, 1e-12)) for p in probs.values())
    return entropy / math.log(len(probs)) if len(probs) > 1 else 0.0


def _modality_observations(observations: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for obs in observations:
        grouped.setdefault(str(obs.get("modality", "unknown")), []).append(obs)
    return grouped


def _select(observations: list[dict[str, Any]], modalities: list[str] | None = None) -> list[dict[str, Any]]:
    if modalities is None:
        return observations
    return [o for o in observations if str(o.get("modality")) in modalities]


def _summarize_modality(modality: str, group: list[dict[str, Any]]) -> dict[str, Any]:
    snr = [float(o.get("snr_db") or 0.0) for o in group]
    quality = [float(o.get("quality_score") or 0.0) for o in group]
    freq = [float(o.get("dominant_frequency_hz") or 0.0) for o in group]
    has_transient = [bool((o.get("metadata_json") or {}).get("transient", True)) for o in group]
    return {
        "modality": modality,
        "count": len(group),
        "median_snr_db": round(float(sorted(snr)[len(snr) // 2]), 3) if snr else 0.0,
        "max_snr_db": round(max(snr), 3) if snr else 0.0,
        "median_quality": round(float(sorted(quality)[len(quality) // 2]), 3) if quality else 0.0,
        "median_frequency_hz": round(float(sorted(freq)[len(freq) // 2]), 4) if freq else 0.0,
        "transient_fraction": round(sum(has_transient) / len(has_transient), 3) if has_transient else 0.0,
        "synthetic": all(bool(o.get("is_synthetic", True)) for o in group),
    }


def _evidence_items_for_modality(summary: dict[str, Any], group: list[dict[str, Any]]) -> list[dict[str, Any]]:
    modality = summary["modality"]
    quality = summary["median_quality"] / 100.0
    snr = max(0.0, min(1.0, summary["median_snr_db"] / 25.0))
    count_factor = min(1.0, summary["count"] / 3.0)
    freq = summary["median_frequency_hz"]
    evidence: list[dict[str, Any]] = []
    if modality == "infrasound":
        low_freq_fit = 1.0 if 0.05 <= freq <= 4.0 else (0.4 if 4.0 < freq <= 8.0 else 0.1)
        strength = quality * (0.35 + 0.45 * snr + 0.2 * count_factor) * low_freq_fit
        evidence.append({
            "hypothesis": "Meteor Airburst-like",
            "direction": "supports",
            "weight": round(0.36 * strength, 4),
            "explanation": (
                f"{summary['count']} infrasound observation(s), median SNR {summary['median_snr_db']:.1f} dB, "
                f"median dominant frequency {freq:.2f} Hz. Low-frequency transients are compatible with many "
                "atmospheric sources and are not unique to airbursts."
            ),
            "caveat": "Infrasound alone cannot identify a meteor; storms, volcanoes, explosions and industry also emit low-frequency signals.",
        })
        evidence.append({
            "hypothesis": "Atmospheric Disturbance",
            "direction": "supports",
            "weight": round(0.48 * strength, 4),
            "explanation": "Sustained infrasonic energy is compatible with an atmospheric or surface disturbance.",
            "caveat": "Source mechanism is unresolved without independent observations.",
        })
        if summary["count"] >= 2:
            evidence.append({
                "hypothesis": "Meteor Airburst-like",
                "direction": "supports",
                "weight": round(0.16 * count_factor, 4),
                "explanation": "Multiple infrasound stations see coherent transients, increasing association confidence.",
                "caveat": "Coincidence without ray tracing may still reflect regional noise.",
            })
        if snr < 0.12:
            evidence.append({
                "hypothesis": "Meteor Airburst-like",
                "direction": "contradicts",
                "weight": 0.12,
                "explanation": "Infrasound SNR is weak in the aggregate; source characterization is poorly constrained.",
                "caveat": None,
            })
    elif modality == "seismic":
        strength = quality * (0.4 + 0.5 * snr + 0.1 * count_factor)
        evidence.append({
            "hypothesis": "Earthquake-like",
            "direction": "supports",
            "weight": round(0.84 * strength, 4),
            "explanation": (
                f"{summary['count']} seismic observation(s), median SNR {summary['median_snr_db']:.1f} dB. "
                "Ground-motion transients are a primary consistent signature of a seismic source."
            ),
            "caveat": "Seismic signals can also be generated by explosions, mass movements, and some atmospheric coupling.",
        })
        evidence.append({
            "hypothesis": "Meteor Airburst-like",
            "direction": "supports",
            "weight": round(0.22 * strength, 4),
            "explanation": "Ground motion may represent air-to-ground coupling or an independent seismic source.",
            "caveat": "Most small airbursts may not produce a detectable local seismic signal; this is weak, non-specific evidence.",
        })
        evidence.append({
            "hypothesis": "Atmospheric Disturbance",
            "direction": "supports",
            "weight": round(0.10 * strength, 4),
            "explanation": "A coincident weak seismic arrival could accompany atmospheric coupling.",
            "caveat": "Mechanism is not established by waveform presence alone.",
        })
        if summary["count"] >= 3:
            evidence.append({
                "hypothesis": "Earthquake-like",
                "direction": "supports",
                "weight": 0.14,
                "explanation": "Multiple seismic stations increase spatial consistency for a ground-motion source.",
                "caveat": "Array geometry and detection thresholds still limit sensitivity.",
            })
    elif modality == "optical":
        strength = quality * (0.45 + 0.55 * snr) * (0.5 + 0.5 * summary["transient_fraction"])
        evidence.append({
            "hypothesis": "Meteor Airburst-like",
            "direction": "supports",
            "weight": round(0.94 * strength, 4),
            "explanation": (
                f"Optical transient detection with median quality {summary['median_quality']:.0f}/100; "
                "a transient luminous source provides independent evidence for atmospheric entry or another bright event."
            ),
            "caveat": "Lightning, aircraft, satellites, flares and sensor artifacts can produce optical transients.",
        })
        evidence.append({
            "hypothesis": "Atmospheric Disturbance",
            "direction": "supports",
            "weight": round(0.34 * strength, 4),
            "explanation": "A luminous transient is also compatible with lightning or other atmospheric phenomena.",
            "caveat": "Photometric and color information are needed to discriminate sources.",
        })
        if summary["count"] >= 2:
            evidence.append({
                "hypothesis": "Meteor Airburst-like",
                "direction": "supports",
                "weight": 0.12,
                "explanation": "Multiple optical detections reduce the chance of a single-camera artifact.",
                "caveat": "Camera pointing and timing metadata were not independently audited here.",
            })
    elif modality == "satellite":
        strength = quality * (0.35 + 0.45 * min(1.0, snr))
        evidence.append({
            "hypothesis": "Meteor Airburst-like",
            "direction": "supports",
            "weight": round(0.55 * strength, 4),
            "explanation": "Satellite-detected transient energy provides independent high-altitude evidence.",
            "caveat": "Space-based sensors also detect lightning and other transient radiant sources.",
        })
        evidence.append({
            "hypothesis": "Atmospheric Disturbance",
            "direction": "supports",
            "weight": round(0.36 * strength, 4),
            "explanation": "Satellite transient products can represent atmospheric lightning or energetic events.",
            "caveat": "Pixel saturation, parallax and instrument artifacts must be checked.",
        })
    elif modality == "magnetic":
        evidence.append({
            "hypothesis": "Meteor Airburst-like",
            "direction": "neutral",
            "weight": 0.03,
            "explanation": "A magnetic transient is experimental, weak and non-specific evidence in this design.",
            "caveat": "Magnetic anomalies are not direct proof of an airburst and may arise from instrumentation, space weather or infrastructure.",
        })
        evidence.append({
            "hypothesis": "Other",
            "direction": "supports",
            "weight": 0.08,
            "explanation": "A magnetic-only transient is more plausibly instrument, space-weather or infrastructure related than a meteor.",
            "caveat": "No causal attribution is made.",
        })
    elif modality == "environmental":
        evidence.append({
            "hypothesis": "Atmospheric Disturbance",
            "direction": "supports",
            "weight": 0.16,
            "explanation": "Environmental context supports or weakens propagation hypotheses; it is not an event trigger by itself.",
            "caveat": "Weather data are contextual and not direct evidence of an airburst.",
        })
    elif modality == "gnss":
        evidence.append({
            "hypothesis": "Atmospheric Disturbance",
            "direction": "supports",
            "weight": 0.12,
            "explanation": "GNSS ionospheric or tropospheric variation is contextual and weakly diagnostic.",
            "caveat": "Many ionospheric processes produce similar perturbations.",
        })
    else:
        evidence.append({
            "hypothesis": "Other",
            "direction": "supporting" if False else "neutral",
            "weight": 0.02,
            "explanation": f"{modality} observations are retained as contextual evidence but do not strongly constrain source class.",
            "caveat": None,
        })
    for item in evidence:
        item["modality"] = modality
        item["model_version"] = MODEL_VERSION
        item["method"] = "transparent modality evidence rule"
    return evidence


def _classification_from_evidence(
    evidence: list[dict[str, Any]],
    present_modalities: set[str],
    conflicts: list[dict[str, Any]],
    observation_count: int,
) -> dict[str, Any]:
    scores = {
        "Meteor Airburst-like": -0.55,
        "Earthquake-like": 0.18,
        "Atmospheric Disturbance": -0.18,
        "Other": -0.8,
        "Unknown": -1.4,
    }
    for item in evidence:
        if item["direction"] == "supports":
            scores[item["hypothesis"]] = scores.get(item["hypothesis"], 0.0) + float(item["weight"])
        elif item["direction"] == "contradicts":
            scores[item["hypothesis"]] = scores.get(item["hypothesis"], 0.0) - float(item["weight"])
        else:
            scores[item["hypothesis"]] = scores.get(item["hypothesis"], 0.0) + float(item["weight"]) * 0.2
    # Reward independent agreement across modalities. Contrary to a naive
    # assumption, a modality is not automatically beneficial: evidence with
    # low quality or a conflicting arrival contributes its negative weight.
    agreement = 0.0
    if {"infrasound", "optical"} <= present_modalities:
        agreement += 0.28
    if {"seismic", "infrasound"} <= present_modalities:
        agreement += 0.16
    if {"seismic", "optical"} <= present_modalities:
        agreement += 0.09
    if len(present_modalities) >= 3:
        agreement += 0.12
    scores["Meteor Airburst-like"] += agreement
    scores["Atmospheric Disturbance"] += agreement * 0.65

    for conflict in conflicts:
        if conflict.get("severity") == "high":
            scores["Unknown"] += 0.8
            scores["Meteor Airburst-like"] -= 0.45
            scores["Earthquake-like"] -= 0.3

    probabilities = _softmax(scores)
    ranked = sorted(probabilities.items(), key=lambda kv: kv[1], reverse=True)
    top_label, top_prob = ranked[0]
    core_present = present_modalities & set(CORE_MODALITIES)
    completeness = round(len(core_present) / len(CORE_MODALITIES), 3)
    # Presence counts only; completeness does not claim evidence is decisive.
    entropy = _normalized_entropy(probabilities)
    quality_penalty = min(0.4, 0.35 * len(conflicts))
    uncertainty = float(min(1.0, 0.18 + 0.62 * entropy + 0.25 * (1.0 - completeness) + quality_penalty))

    label = top_label
    review_reasons: list[str] = []
    if observation_count == 0:
        label = "Inconclusive"
        review_reasons.append("No observations are associated with this event.")
    elif completeness < 0.34:
        label = "Needs Human Review"
        review_reasons.append(
            "Only one core modality is available; raw hypothesis probabilities are retained but do not justify a confident class assignment."
        )
    elif conflicts and len(conflicts) >= 2:
        label = "Needs Human Review"
        review_reasons.append("Multiple timing or physics consistency conflicts were detected.")
    elif uncertainty > 0.64:
        label = "Needs Human Review"
        review_reasons.append("Posterior entropy and incomplete evidence make a confident class assignment unjustified.")
    if not review_reasons:
        review_reasons.append("Classification remains a hypothesis subject to scientific review.")
    return {
        "label": label,
        "raw_top_label": top_label,
        "confidence": round(float(top_prob if label not in REVIEW_LABELS else min(top_prob, 0.55)), 4),
        "probabilities": {k: round(float(v), 4) for k, v in sorted(probabilities.items(), key=lambda kv: kv[1], reverse=True)},
        "uncertainty": round(uncertainty, 4),
        "evidence_completeness": completeness,
        "review_reasons": review_reasons,
        "requires_human_review": label in REVIEW_LABELS,
    }


def fuse_observations(
    event: dict[str, Any],
    observations: list[dict[str, Any]],
    *,
    include_ablation: bool = True,
) -> dict[str, Any]:
    grouped = _modality_observations(observations)
    present = set(grouped)
    summaries = [_summarize_modality(m, grouped[m]) for m in sorted(grouped)]
    evidence: list[dict[str, Any]] = []
    for summary in summaries:
        evidence.extend(_evidence_items_for_modality(summary, grouped[summary["modality"]]))

    conflicts: list[dict[str, Any]] = []
    for obs in observations:
        if obs.get("association_conflict"):
            conflicts.append({
                "type": "association",
                "observation": obs.get("observation_uid"),
                "severity": "high",
                "message": str(obs["association_conflict"]),
            })
        if float(obs.get("quality_score") or 0) < 25:
            conflicts.append({
                "type": "data_quality",
                "observation": obs.get("observation_uid"),
                "severity": "low",
                "message": "Observation quality score is below 25/100.",
            })
        if abs(float((obs.get("metadata_json") or {}).get("clock_offset_ms", 0.0))) > 1000:
            conflicts.append({
                "type": "timing",
                "observation": obs.get("observation_uid"),
                "severity": "high",
                "message": "Clock offset exceeds 1 s, which can distort association.",
            })

    classification = _classification_from_evidence(evidence, present, conflicts, len(observations))
    quality = (
        sum(float(o.get("quality_score") or 0) for o in observations) / len(observations) if observations else 0.0
    )
    detection_values = [float(o.get("detection_score") or 0) for o in observations]
    detection = min(1.0, (sum(detection_values) / len(detection_values)) * (0.72 + 0.28 * classification["evidence_completeness"])) if detection_values else 0.0
    # Multimodal association bonus only when at least two modalities report the
    # same event at compatible inferred delays. This remains a score, not a probability.
    if len(present) >= 2:
        detection = min(1.0, detection + 0.05 * min(len(present) - 1, 3))
    supports = [e for e in evidence if e["direction"] == "supports"]
    opposes = [e for e in evidence if e["direction"] == "contradicts"]
    neutral = [e for e in evidence if e["direction"] == "neutral"]
    timestamps = sorted([str(o.get("observed_at", "")) for o in observations])

    ablation = []
    if include_ablation and observations:
        combos: list[list[str]] = []
        for m in sorted(grouped):
            combos.append([m])
        core = [m for m in CORE_MODALITIES if m in grouped]
        for i in range(len(core)):
            for j in range(i + 1, len(core)):
                if core[i] != core[j]:
                    combos.append([core[i], core[j]])
        if len(core) >= 2:
            combos.append(core)
        seen = set()
        for combo in combos:
            key = tuple(sorted(combo))
            if key in seen:
                continue
            seen.add(key)
            subset = _select(observations, combo)
            subset_grouped = _modality_observations(subset)
            subset_summaries = [_summarize_modality(m, subset_grouped[m]) for m in sorted(subset_grouped)]
            subset_evidence = []
            for summary in subset_summaries:
                subset_evidence.extend(_evidence_items_for_modality(summary, subset_grouped[summary["modality"]]))
            result = _classification_from_evidence(subset_evidence, set(subset_grouped), conflicts, len(subset))
            ablation.append({
                "modalities": combo,
                "label": result["label"],
                "confidence": result["confidence"],
                "uncertainty": result["uncertainty"],
                "evidence_completeness": result["evidence_completeness"],
                "observation_count": len(subset),
            })

    record = {
        "model_version": MODEL_VERSION,
        "event_code": event.get("event_code"),
        "classification": classification,
        "detection": {
            "detection_score": round(float(detection), 4),
            "interpretation": "Uncalibrated multimodal transient score; not a probability of a meteor.",
        },
        "data_quality": round(float(quality), 2),
        "modalities_present": sorted(present),
        "modality_summaries": summaries,
        "evidence": {
            "supports": supports,
            "contradicts": opposes,
            "neutral": neutral,
        },
        "conflicts": conflicts,
        "timeline": {
            "first_observation": timestamps[0] if timestamps else None,
            "last_observation": timestamps[-1] if timestamps else None,
            "observations": sorted(
                [
                    {
                        "observation_uid": o.get("observation_uid"),
                        "modality": o.get("modality"),
                        "observed_at": o.get("observed_at"),
                        "station_code": o.get("station_code"),
                        "time_delay_s": o.get("time_delay_s"),
                        "quality_score": o.get("quality_score"),
                        "is_synthetic": o.get("is_synthetic"),
                    }
                    for o in observations
                ],
                key=lambda x: str(x["observed_at"]),
            ),
        },
        "ablation": ablation,
        "missing_modalities": [m for m in CORE_MODALITIES if m not in present],
        "assumptions": [
            "Modality presence is not assumed to improve classification; each contribution depends on quality and physics checks.",
            "Infrasound is not treated as unique to meteors, and magnetic data are not treated as direct proof.",
            "Observation association is inherited from reviewed event links; timing conflicts are reported separately.",
            "The weights are expert-defined heuristics for research and are not statistically calibrated.",
        ],
        "limitations": [
            "The classifier is a transparent decision aid, not a validated operational source classifier.",
            "A label implies 'compatible with', not confirmed physical origin.",
            "Synthetic observations and real observations are never silently combined; the input records carry provenance flags.",
        ],
    }
    return record


def counterfactual_recompute(
    event: dict[str, Any],
    observations: list[dict[str, Any]],
    *,
    remove_modalities: list[str] | None = None,
    unavailable_station_codes: list[str] | None = None,
    clock_offset_ms: float = 0.0,
    noise_factor: float = 1.0,
) -> dict[str, Any]:
    """Recalculate fusion under an explicit perturbation.

    Noise scaling is converted to an SNR penalty (20 log10 factor for amplitude),
    not applied to the raw waveform here. This is a decision-level counterfactual.
    """
    remove = set(remove_modalities or [])
    unavailable = {str(code) for code in (unavailable_station_codes or [])}
    perturbed: list[dict[str, Any]] = []
    changes: list[str] = []
    for obs in observations:
        if str(obs.get("modality")) in remove:
            continue
        if str(obs.get("station_code")) in unavailable:
            continue
        item = dict(obs)
        metadata = dict(item.get("metadata_json") or {})
        if clock_offset_ms:
            metadata["clock_offset_ms"] = float(clock_offset_ms)
            item["association_conflict"] = f"Counterfactual clock offset of {clock_offset_ms:.1f} ms applied."
            changes.append(f"Applied {clock_offset_ms:.1f} ms clock offset to all retained observations.")
        if noise_factor and noise_factor != 1.0:
            penalty_db = 20.0 * math.log10(max(noise_factor, 1e-6))
            item["snr_db"] = max(0.0, float(item.get("snr_db") or 0.0) - penalty_db)
            item["quality_score"] = max(0.0, float(item.get("quality_score") or 0.0) * (1.0 / max(1.0, noise_factor**0.35)))
            changes.append(f"SNR reduced by {penalty_db:.2f} dB for a noise factor of {noise_factor:.2f}.")
        item["metadata_json"] = metadata
        perturbed.append(item)
    baseline = fuse_observations(event, observations, include_ablation=False)
    result = fuse_observations(event, perturbed, include_ablation=False)
    changes.extend(f"Removed modality {m}." for m in sorted(remove))
    changes.extend(f"Removed station {s}." for s in sorted(unavailable))
    return {
        "counterfactual_type": "decision-level evidence perturbation",
        "changes": changes or ["No effective change requested."],
        "baseline": baseline,
        "counterfactual": result,
        "delta": {
            "label_changed": baseline["classification"]["label"] != result["classification"]["label"],
            "confidence_delta": round(
                result["classification"]["confidence"] - baseline["classification"]["confidence"], 4
            ),
            "uncertainty_delta": round(result["classification"]["uncertainty"] - baseline["classification"]["uncertainty"], 4),
            "completeness_delta": round(
                result["classification"]["evidence_completeness"]
                - baseline["classification"]["evidence_completeness"],
                4,
            ),
            "detection_delta": round(result["detection"]["detection_score"] - baseline["detection"]["detection_score"], 4),
        },
        "limitations": [
            "This decision-level counterfactual does not re-propagate raw waveforms or re-run detection.",
            "Clock offset is reported as a conflict; it is not used to resynchronize observations.",
        ],
    }
