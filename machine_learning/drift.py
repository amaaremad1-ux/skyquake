"""Measured distribution-drift diagnostics for synthetic benchmark features.

These diagnostics are not a production model-monitoring service. They compare
two explicitly generated synthetic event populations and report measured
distribution statistics. No real-world drift claim is implied.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from scipy import stats

from .benchmark import ALL_FEATURES, FEATURE_GROUPS, generate_synthetic_events


def _drift_level(psi: float, p_value: float | None) -> str:
    if psi >= 0.25 or (p_value is not None and p_value < 0.001):
        return "high"
    if psi >= 0.1 or (p_value is not None and p_value < 0.05):
        return "moderate"
    return "low"


def population_stability_index(reference: np.ndarray, current: np.ndarray, bins: int = 10) -> float:
    reference = reference[np.isfinite(reference)]
    current = current[np.isfinite(current)]
    if reference.size < 5 or current.size < 5:
        return 0.0
    edges = np.unique(np.quantile(reference, np.linspace(0, 1, bins + 1)))
    if edges.size < 3:
        return 0.0
    edges[0] = -np.inf
    edges[-1] = np.inf
    ref_counts, _ = np.histogram(reference, bins=edges)
    cur_counts, _ = np.histogram(current, bins=edges)
    ref_pct = np.clip(ref_counts / max(ref_counts.sum(), 1), 1e-6, None)
    cur_pct = np.clip(cur_counts / max(cur_counts.sum(), 1), 1e-6, None)
    return float(np.sum((cur_pct - ref_pct) * np.log(cur_pct / ref_pct)))


def feature_drift_report(
    reference: dict[str, Any],
    current: dict[str, Any],
) -> dict[str, Any]:
    rows = []
    high = moderate = low = 0
    for feature in ALL_FEATURES:
        ref_values = np.array([row.get(feature, np.nan) for row in reference["rows"]], dtype=float)
        cur_values = np.array([row.get(feature, np.nan) for row in current["rows"]], dtype=float)
        ref_finite = ref_values[np.isfinite(ref_values)]
        cur_finite = cur_values[np.isfinite(cur_values)]
        psi = population_stability_index(ref_values, cur_values)
        if ref_finite.size >= 5 and cur_finite.size >= 5:
            ks = stats.ks_2samp(ref_finite, cur_finite)
            ks_statistic = round(float(ks.statistic), 4)
            ks_pvalue = float(ks.pvalue)
        else:
            ks_statistic = None
            ks_pvalue = None
        level = _drift_level(psi, ks_pvalue)
        if level == "high":
            high += 1
        elif level == "moderate":
            moderate += 1
        else:
            low += 1
        rows.append({
            "feature": feature,
            "group": next(group for group, features in FEATURE_GROUPS.items() if feature in features),
            "reference_mean": round(float(np.nanmean(ref_values)), 4) if ref_finite.size else None,
            "current_mean": round(float(np.nanmean(cur_values)), 4) if cur_finite.size else None,
            "reference_missing_rate": round(float(np.mean(~np.isfinite(ref_values))), 4),
            "current_missing_rate": round(float(np.mean(~np.isfinite(cur_values))), 4),
            "psi": round(psi, 4),
            "ks_statistic": ks_statistic,
            "ks_pvalue": round(ks_pvalue, 6) if ks_pvalue is not None else None,
            "drift_level": level,
        })
    rows.sort(key=lambda item: item["psi"], reverse=True)
    return {
        "features": rows,
        "summary": {
            "high_drift_features": high,
            "moderate_drift_features": moderate,
            "low_drift_features": low,
            "features_checked": len(rows),
            "reference_events": len(reference["rows"]),
            "current_events": len(current["rows"]),
            "reference_dataset_hash": reference["hash"],
            "current_dataset_hash": current["hash"],
        },
        "method": {
            "psi": "Population Stability Index over reference-quantile bins (10 bins); <0.1 low, 0.1-0.25 moderate, >=0.25 high.",
            "ks": "Two-sample Kolmogorov-Smirnov test on finite feature values.",
            "missingness": "Difference in missing-feature rates is reported for every feature.",
        },
        "caveats": [
            "Both populations are synthetically generated; this is a diagnostic of the generator and benchmark pipeline.",
            "Statistical drift does not imply model failure or real sensor drift.",
            "PSI is sensitive to binning; KS is reported alongside it.",
        ],
        "synthetic": True,
        "data_class": "SYNTHETIC DRIFT DIAGNOSTIC",
    }


def compare_benchmark_populations(
    *,
    reference_seed: int = 42,
    current_seed: int = 43,
    n_events: int = 240,
    reference_missing_modality_rate: float = 0.0,
    current_missing_modality_rate: float = 0.0,
    reference_label_noise_rate: float = 0.0,
    current_label_noise_rate: float = 0.0,
) -> dict[str, Any]:
    reference = generate_synthetic_events(
        n_events,
        reference_seed,
        reference_missing_modality_rate,
        reference_label_noise_rate,
    )
    current = generate_synthetic_events(
        n_events,
        current_seed,
        current_missing_modality_rate,
        current_label_noise_rate,
    )
    report = feature_drift_report(reference, current)
    report["configuration"] = {
        "reference": {
            "seed": reference_seed,
            "n_events": n_events,
            "missing_modality_rate": reference_missing_modality_rate,
            "label_noise_rate": reference_label_noise_rate,
        },
        "current": {
            "seed": current_seed,
            "n_events": n_events,
            "missing_modality_rate": current_missing_modality_rate,
            "label_noise_rate": current_label_noise_rate,
        },
    }
    return report
