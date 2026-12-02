"""Reproducible event-level synthetic benchmarking for SKYQUAKE X.

This module makes no claims about real-world performance. It generates a
controlled synthetic feature dataset, holds out entire events, fits transparent
baseline classifiers, and reports measured metrics on that synthetic benchmark.

Why event-level? Each row corresponds to one independent simulated event. No
time windows or modality records from the same event appear in both train and
test partitions.
"""

from __future__ import annotations

import hashlib
import json
import math
import time
from collections import Counter
from typing import Any

import numpy as np
from scipy.optimize import minimize_scalar
from sklearn.ensemble import RandomForestClassifier
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    log_loss,
    precision_score,
    recall_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

LABELS = ["Atmospheric Disturbance", "Earthquake-like", "Meteor Airburst-like", "Other"]
FEATURE_GROUPS = {
    "seismic": ["seismic_frequency", "seismic_snr", "seismic_quality", "seismic_crest"],
    "infrasound": ["infrasound_frequency", "infrasound_snr", "infrasound_quality", "infrasound_crest"],
    "optical": ["optical_snr", "optical_duration", "optical_quality", "optical_peakiness"],
}
ALL_FEATURES = [feature for group in FEATURE_GROUPS.values() for feature in group]
MODE_COMBINATIONS = {
    "seismic_only": ["seismic"],
    "infrasound_only": ["infrasound"],
    "optical_only": ["optical"],
    "seismic_infrasound": ["seismic", "infrasound"],
    "optical_infrasound": ["optical", "infrasound"],
    "seismic_optical": ["seismic", "optical"],
    "multimodal": ["seismic", "infrasound", "optical"],
}


def _clip(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def generate_synthetic_events(
    n_events: int = 240,
    seed: int = 42,
    missing_modality_rate: float = 0.0,
    label_noise_rate: float = 0.0,
) -> dict[str, Any]:
    rng = np.random.default_rng(seed)
    rows: list[dict[str, Any]] = []
    true_labels: list[str] = []
    for i in range(n_events):
        label = LABELS[i % len(LABELS)]
        true_label = label
        # Modalities are deliberately incomplete. Observability differs by class
        # (e.g. optical is less likely to be available for a deep earthquake),
        # but all source classes can have missing data.
        pixel_drop = missing_modality_rate
        p_optical = {
            "Meteor Airburst-like": 0.88,
            "Atmospheric Disturbance": 0.55,
            "Earthquake-like": 0.25,
            "Other": 0.35,
        }[label]
        p_seismic = {
            "Meteor Airburst-like": 0.45,
            "Atmospheric Disturbance": 0.3,
            "Earthquake-like": 0.94,
            "Other": 0.45,
        }[label]
        p_infra = {
            "Meteor Airburst-like": 0.9,
            "Atmospheric Disturbance": 0.83,
            "Earthquake-like": 0.35,
            "Other": 0.45,
        }[label]
        has_optical = rng.random() > (1 - p_optical) + pixel_drop * rng.random()
        has_seismic = rng.random() > (1 - p_seismic) + pixel_drop * rng.random()
        has_infra = rng.random() > (1 - p_infra) + pixel_drop * rng.random()

        if label == "Meteor Airburst-like":
            inf_freq = rng.uniform(0.35, 3.2)
            inf_snr = rng.normal(21, 6)
            inf_crest = rng.normal(2.8, 0.7)
            opt_snr = rng.normal(21, 7)
            opt_duration = rng.uniform(0.8, 7.0)
            opt_peak = rng.normal(2.8, 0.8)
            seis_freq = rng.uniform(1.0, 5.0)
            seis_snr = rng.normal(7, 4)
            seismic_crest = rng.normal(2.0, 0.5)
        elif label == "Earthquake-like":
            inf_freq = rng.uniform(0.6, 5.5)
            inf_snr = rng.normal(7, 4.5)
            inf_crest = rng.normal(1.8, 0.45)
            opt_snr = rng.normal(2.5, 2.0)
            opt_duration = rng.uniform(0.1, 2.0)
            opt_peak = rng.normal(1.0, 0.4)
            seis_freq = rng.uniform(2.0, 13.0)
            seis_snr = rng.normal(21, 6)
            seismic_crest = rng.normal(2.6, 0.8)
        elif label == "Atmospheric Disturbance":
            inf_freq = rng.uniform(0.2, 5.5)
            inf_snr = rng.normal(17, 6)
            inf_crest = rng.normal(1.6, 0.5)
            opt_snr = rng.normal(8, 6)
            opt_duration = rng.uniform(0.1, 4.0)
            opt_peak = rng.normal(1.8, 0.9)
            seis_freq = rng.uniform(1.0, 8.0)
            seis_snr = rng.normal(4, 3)
            seismic_crest = rng.normal(1.7, 0.5)
        else:
            inf_freq = rng.uniform(0.5, 7.0)
            inf_snr = rng.normal(10, 6)
            inf_crest = rng.normal(1.8, 0.7)
            opt_snr = rng.normal(8, 6)
            opt_duration = rng.uniform(0.1, 5.0)
            opt_peak = rng.normal(1.6, 0.8)
            seis_freq = rng.uniform(1.0, 14.0)
            seis_snr = rng.normal(10, 6)
            seismic_crest = rng.normal(2.0, 0.8)

        quality_base = rng.normal(78, 10)
        row = {
            "event_uid": f"synthetic-event-{seed}-{i:04d}",
            "label": label,
            "true_label": true_label,
            "seismic_frequency": _clip(seis_freq, 0.1, 30) if has_seismic else np.nan,
            "seismic_snr": _clip(seis_snr, 0, 40) if has_seismic else np.nan,
            "seismic_quality": _clip(quality_base + rng.normal(0, 8), 0, 100) if has_seismic else np.nan,
            "seismic_crest": _clip(seismic_crest, 0.8, 8) if has_seismic else np.nan,
            "infrasound_frequency": _clip(inf_freq, 0.05, 15) if has_infra else np.nan,
            "infrasound_snr": _clip(inf_snr, 0, 40) if has_infra else np.nan,
            "infrasound_quality": _clip(quality_base + rng.normal(0, 9), 0, 100) if has_infra else np.nan,
            "infrasound_crest": _clip(inf_crest, 0.8, 8) if has_infra else np.nan,
            "optical_snr": _clip(opt_snr, 0, 40) if has_optical else np.nan,
            "optical_duration": _clip(opt_duration, 0.05, 20) if has_optical else np.nan,
            "optical_quality": _clip(quality_base + rng.normal(0, 7), 0, 100) if has_optical else np.nan,
            "optical_peakiness": _clip(opt_peak, 0.2, 8) if has_optical else np.nan,
            "modalities_present": int(has_seismic) + int(has_infra) + int(has_optical),
        }
        if rng.random() < label_noise_rate:
            row["label"] = LABELS[int(rng.integers(0, len(LABELS)))]
        rows.append(row)
        true_labels.append(true_label)
    # Stable dataset hash over ordered event rows.
    canonical = json.dumps(rows, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(canonical.encode()).hexdigest()
    return {
        "rows": rows,
        "labels": LABELS,
        "true_label_distribution": dict(Counter(true_labels)),
        "observed_label_distribution": dict(Counter(r["label"] for r in rows)),
        "hash": digest,
        "seed": seed,
        "missing_modality_rate": missing_modality_rate,
        "label_noise_rate": label_noise_rate,
        "synthetic": True,
        "generation": (
            "Seeded synthetic class-conditional feature generator; distributions are illustrative "
            "and are not calibrated to any real sensor network."
        ),
    }


def _make_model(model_name: str, seed: int):
    if model_name == "logistic_regression":
        return Pipeline([
            ("imputer", SimpleImputer(strategy="median", add_indicator=True)),
            ("scaler", StandardScaler()),
            ("model", LogisticRegression(max_iter=3000, class_weight="balanced", random_state=seed)),
        ])
    if model_name == "random_forest":
        return Pipeline([
            ("imputer", SimpleImputer(strategy="median", add_indicator=True)),
            ("model", RandomForestClassifier(
                n_estimators=80, min_samples_leaf=3, class_weight="balanced_subsample",
                random_state=seed, n_jobs=-1,
            )),
        ])
    if model_name == "gradient_boosting":
        return Pipeline([
            ("imputer", SimpleImputer(strategy="median", add_indicator=True)),
            ("model", HistGradientBoostingClassifier(
                max_iter=80, learning_rate=0.08, max_leaf_nodes=15, random_state=seed,
            )),
        ])
    raise ValueError(f"Unknown model: {model_name}")


def _expected_calibration_error(y_true_idx: np.ndarray, probs: np.ndarray, n_bins: int = 10) -> float:
    confidence = probs.max(axis=1)
    predictions = probs.argmax(axis=1)
    correctness = (predictions == y_true_idx).astype(float)
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    for i in range(n_bins):
        mask = (confidence > bins[i]) & (confidence <= bins[i + 1])
        if np.any(mask):
            ece += (mask.sum() / len(confidence)) * abs(correctness[mask].mean() - confidence[mask].mean())
    return float(ece)


def _macro_specificity(y_true_idx: np.ndarray, y_pred_idx: np.ndarray, n_classes: int) -> float:
    values = []
    for c in range(n_classes):
        tn = np.sum((y_true_idx != c) & (y_pred_idx != c))
        fp = np.sum((y_true_idx != c) & (y_pred_idx == c))
        values.append(tn / (tn + fp) if (tn + fp) else 0.0)
    return float(np.mean(values))


def _macro_fpr(y_true_idx: np.ndarray, y_pred_idx: np.ndarray, n_classes: int) -> float:
    values = []
    for c in range(n_classes):
        fp = np.sum((y_true_idx != c) & (y_pred_idx == c))
        tn = np.sum((y_true_idx != c) & (y_pred_idx != c))
        values.append(fp / (fp + tn) if (fp + tn) else 0.0)
    return float(np.mean(values))


def _bootstrap_ci(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    metric_fn,
    seed: int,
    iterations: int = 100,
) -> list[float]:
    rng = np.random.default_rng(seed)
    n = len(y_true)
    if n == 0:
        return [0.0, 0.0]
    values = []
    for _ in range(iterations):
        idx = rng.integers(0, n, n)
        try:
            values.append(metric_fn(y_true[idx], y_pred[idx]))
        except ValueError:
            continue
    if not values:
        return [0.0, 0.0]
    return [round(float(np.percentile(values, 2.5)), 4), round(float(np.percentile(values, 97.5)), 4)]


def _normalized_entropy(probs: np.ndarray) -> np.ndarray:
    clipped = np.clip(probs, 1e-12, 1.0)
    entropy = -np.sum(clipped * np.log(clipped), axis=1)
    return entropy / math.log(clipped.shape[1])


def _apply_temperature(probs: np.ndarray, temperature: float) -> np.ndarray:
    logits = np.log(np.clip(probs, 1e-12, 1.0)) / max(float(temperature), 1e-6)
    logits = logits - np.max(logits, axis=1, keepdims=True)
    exp = np.exp(logits)
    return exp / np.sum(exp, axis=1, keepdims=True)


def _fit_temperature(probs: np.ndarray, y_idx: np.ndarray) -> float:
    """Fit one temperature parameter on a calibration split by minimizing NLL."""
    def objective(temperature: float) -> float:
        calibrated = _apply_temperature(probs, temperature)
        selected = calibrated[np.arange(len(y_idx)), y_idx]
        return float(-np.mean(np.log(np.clip(selected, 1e-12, 1.0))))

    result = minimize_scalar(objective, bounds=(0.05, 8.0), method="bounded", options={"xatol": 1e-5})
    return float(result.x)


def _probability_metrics(y_idx: np.ndarray, probs: np.ndarray) -> dict[str, Any]:
    predictions = probs.argmax(axis=1)
    confidence = probs.max(axis=1)
    correctness = (predictions == y_idx).astype(float)
    one_hot = np.eye(probs.shape[1])[y_idx]
    brier = float(np.mean(np.sum((probs - one_hot) ** 2, axis=1)))
    try:
        nll = float(log_loss(y_idx, probs, labels=list(range(probs.shape[1]))))
    except ValueError:
        nll = None
    ece = _expected_calibration_error(y_idx, probs)
    entropy = _normalized_entropy(probs)
    return {
        "accuracy": round(float(accuracy_score(y_idx, predictions)), 4),
        "brier_multiclass": round(brier, 4),
        "log_loss": round(nll, 4) if nll is not None else None,
        "ece": round(float(ece), 4),
        "mean_confidence": round(float(confidence.mean()), 4),
        "confidence_accuracy_gap": round(float(confidence.mean() - correctness.mean()), 4),
        "mean_normalized_entropy": round(float(entropy.mean()), 4),
        "high_confidence_share": round(float(np.mean(confidence >= 0.8)), 4),
        "n": int(len(y_idx)),
    }


def _reliability_bins(y_idx: np.ndarray, probs: np.ndarray, n_bins: int = 10) -> list[dict[str, Any]]:
    confidence = probs.max(axis=1)
    predictions = probs.argmax(axis=1)
    correctness = (predictions == y_idx).astype(float)
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    output = []
    for i in range(n_bins):
        lower, upper = float(bins[i]), float(bins[i + 1])
        mask = (confidence > lower) & (confidence <= upper)
        if i == 0:
            mask = (confidence >= lower) & (confidence <= upper)
        count = int(mask.sum())
        output.append({
            "bin_lower": round(lower, 2),
            "bin_upper": round(upper, 2),
            "count": count,
            "mean_confidence": round(float(confidence[mask].mean()), 4) if count else None,
            "accuracy": round(float(correctness[mask].mean()), 4) if count else None,
            "gap": round(float(confidence[mask].mean() - correctness[mask].mean()), 4) if count else None,
        })
    return output


def _permutation_importance(
    model,
    X_test: np.ndarray,
    y_test: np.ndarray,
    feature_names: list[str],
    seed: int,
    repeats: int = 3,
) -> list[dict[str, Any]]:
    """Model-agnostic importance measured on the held-out test split.

    This is an evaluation/explanation metric. It is never used to select or
    fit the model, which avoids test-set leakage into model selection.
    """
    rng = np.random.default_rng(seed)
    baseline = float(accuracy_score(y_test, model.predict(X_test)))
    results = []
    for column, name in enumerate(feature_names):
        drops = []
        for _ in range(repeats):
            shuffled = X_test.copy()
            shuffled[:, column] = shuffled[rng.permutation(shuffled.shape[0]), column]
            score = float(accuracy_score(y_test, model.predict(shuffled)))
            drops.append(baseline - score)
        results.append({"feature": name, "importance": round(float(np.mean(drops)), 4)})
    results.sort(key=lambda item: item["importance"], reverse=True)
    return results


def _local_occlusion_explanations(
    model,
    X_test: np.ndarray,
    y_test: np.ndarray,
    feature_names: list[str],
    train_medians: np.ndarray,
    rows: list[dict[str, Any]],
    test_idx: np.ndarray,
    max_examples: int = 6,
) -> list[dict[str, Any]]:
    """Local, model-agnostic feature occlusion explanations for held-out events.

    The feature is replaced with its training median and the drop in the
    predicted-class probability is reported. This is a decision aid, not a
    causal explanation.
    """
    labels = list(model.classes_)
    picked: list[int] = []
    seen_labels: set[str] = set()
    for position, source_idx in enumerate(test_idx):
        label = str(y_test[position])
        if label not in seen_labels:
            picked.append(position)
            seen_labels.add(label)
        if len(picked) >= max_examples:
            break
    while len(picked) < min(max_examples, len(test_idx)):
        position = len(picked)
        if position not in picked:
            picked.append(position)
        else:
            break

    def predict_one(values: np.ndarray) -> tuple[int, float]:
        proba = model.predict_proba(values.reshape(1, -1))[0]
        index = int(np.argmax(proba))
        return index, float(proba[index])

    explanations = []
    for position in picked:
        sample = X_test[position : position + 1].copy()
        predicted_index, baseline_probability = predict_one(sample[0])
        contributions = []
        for column, name in enumerate(feature_names):
            occluded = sample.copy()
            original = occluded[0, column]
            occluded[0, column] = train_medians[column]
            _, probability = predict_one(occluded[0])
            contributions.append({
                "feature": name,
                "original_value": None if not np.isfinite(original) else round(float(original), 4),
                "occluded_value": None if not np.isfinite(train_medians[column]) else round(float(train_medians[column]), 4),
                "probability_drop": round(float(baseline_probability - probability), 4),
            })
        contributions.sort(key=lambda item: item["probability_drop"], reverse=True)
        source_idx = int(test_idx[position])
        explanations.append({
            "event_uid": rows[source_idx]["event_uid"],
            "pipeline_label": labels[predicted_index],
            "true_label": str(y_test[position]),
            "predicted_probability": round(baseline_probability, 4),
            "confidence_interpretation": "Calibrated confidence is not shown for this example; this is raw model probability.",
            "top_contributors": contributions[:4],
            "note": "Occlusion shows which features the fitted model relied on; it does not prove physical causation.",
        })
    return explanations



def run_benchmark(
    *,
    seed: int = 42,
    n_events: int = 240,
    test_size: float = 0.3,
    missing_modality_rate: float = 0.0,
    label_noise_rate: float = 0.0,
) -> dict[str, Any]:
    started = time.perf_counter()
    dataset = generate_synthetic_events(n_events, seed, missing_modality_rate, label_noise_rate)
    rows = dataset["rows"]
    X_all = np.array([[row.get(feature, np.nan) for feature in ALL_FEATURES] for row in rows], dtype=float)
    y = np.array([row["label"] for row in rows])
    # Split EVENT rows. Each event contributes one row and appears in only one side.
    indices = np.arange(len(rows))
    train_idx, test_idx = train_test_split(
        indices, test_size=test_size, random_state=seed, stratify=y
    )
    if set(rows[i]["event_uid"] for i in train_idx) & set(rows[i]["event_uid"] for i in test_idx):
        raise AssertionError("Event-level leakage detected")
    feature_index = {feature: i for i, feature in enumerate(ALL_FEATURES)}
    experiments: list[dict[str, Any]] = []
    primary_model_object = None
    primary_feature_names: list[str] = []
    for combo_name, modalities in MODE_COMBINATIONS.items():
        feature_names = [f for m in modalities for f in FEATURE_GROUPS[m]]
        cols = [feature_index[f] for f in feature_names]
        X = X_all[:, cols]
        for model_name in ["logistic_regression", "random_forest", "gradient_boosting"]:
            model = _make_model(model_name, seed)
            model.fit(X[train_idx], y[train_idx])
            if combo_name == "multimodal" and model_name == "random_forest":
                primary_model_object = model
                primary_feature_names = list(feature_names)
            predictions = model.predict(X[test_idx])
            if hasattr(model, "predict_proba"):
                probs = model.predict_proba(X[test_idx])
            else:
                probs = None
            present_labels = list(model.classes_)
            f1_macro = f1_score(y[test_idx], predictions, average="macro", zero_division=0)
            metrics = {
                "accuracy": round(float(accuracy_score(y[test_idx], predictions)), 4),
                "precision_macro": round(float(precision_score(y[test_idx], predictions, average="macro", zero_division=0)), 4),
                "recall_macro": round(float(recall_score(y[test_idx], predictions, average="macro", zero_division=0)), 4),
                "f1_macro": round(float(f1_macro), 4),
                "f1_weighted": round(float(f1_score(y[test_idx], predictions, average="weighted", zero_division=0)), 4),
                "brier_multiclass": None,
                "log_loss": None,
                "ece": None,
            }
            if probs is not None:
                class_to_idx = {label: i for i, label in enumerate(present_labels)}
                y_true_idx = np.array([LABELS.index(lbl) for lbl in y[test_idx]])
                prob_full = np.zeros((len(test_idx), len(LABELS)))
                for local_i, lbl in enumerate(present_labels):
                    prob_full[:, LABELS.index(lbl)] = probs[:, local_i]
                brier = float(np.mean(np.sum((prob_full - np.eye(len(LABELS))[y_true_idx]) ** 2, axis=1)))
                metrics["brier_multiclass"] = round(brier, 4)
                try:
                    metrics["log_loss"] = round(float(log_loss(y[test_idx], probs, labels=present_labels)), 4)
                except ValueError:
                    metrics["log_loss"] = None
                metrics["ece"] = round(_expected_calibration_error(y_true_idx, prob_full), 4)
            y_pred_idx = np.array([LABELS.index(p) for p in predictions])
            y_true_for_cm = np.array([LABELS.index(label) for label in y[test_idx]])
            cm = confusion_matrix(y_true_for_cm, y_pred_idx, labels=range(len(LABELS))).tolist()
            specificity = _macro_specificity(y_true_for_cm, y_pred_idx, len(LABELS))
            fpr = _macro_fpr(y_true_for_cm, y_pred_idx, len(LABELS))
            accuracy_ci = _bootstrap_ci(
                y[test_idx], predictions,
                lambda a, b: accuracy_score(a, b), seed=seed + 11
            )
            f1_ci = _bootstrap_ci(
                y[test_idx], predictions,
                lambda a, b: f1_score(a, b, average="macro", zero_division=0), seed=seed + 29
            )
            feature_importance: list[dict[str, Any]] = []
            if model_name == "logistic_regression":
                coef = model.named_steps["model"].coef_
                importance = np.mean(np.abs(coef), axis=0)
                # Imputer may append missing indicators; pair names plausibly.
                for name, value in zip(feature_names, importance[: len(feature_names)]):
                    feature_importance.append({"feature": name, "importance": round(float(value), 4)})
            elif model_name == "random_forest":
                importance = model.named_steps["model"].feature_importances_
                for name, value in zip(feature_names, importance[: len(feature_names)]):
                    feature_importance.append({"feature": name, "importance": round(float(value), 4)})
            feature_importance.sort(key=lambda item: item["importance"], reverse=True)
            experiments.append({
                "combination": combo_name,
                "modalities": modalities,
                "model": model_name,
                "n_train_events": int(len(train_idx)),
                "n_test_events": int(len(test_idx)),
                "metrics": {
                    **metrics,
                    "specificity_macro": round(float(specificity), 4),
                    "false_positive_rate_macro": round(float(fpr), 4),
                    "accuracy_ci95": accuracy_ci,
                    "f1_macro_ci95": f1_ci,
                },
                "confusion_matrix": cm,
                "labels": LABELS,
                "feature_importance": feature_importance,
                "calibration_method": "none; raw classifier probabilities",
                "test_event_ids": [rows[i]["event_uid"] for i in test_idx][:20],
            })
    test_class_balance = dict(Counter(y[test_idx]))
    train_class_balance = dict(Counter(y[train_idx]))

    # ------------------------------------------------------------------
    # Calibration, confidence estimation and explainability.
    # A dedicated three-way split is used so the temperature parameter is
    # fitted on data that is disjoint from both the calibration model's
    # training data and the final test split. This prevents calibration
    # leakage into the reported test metrics.
    # ------------------------------------------------------------------
    calibration_fit_idx, calibration_idx = train_test_split(
        train_idx,
        test_size=0.25,
        random_state=seed + 101,
        stratify=y[train_idx],
    )
    fit_groups = {rows[i]["event_uid"] for i in calibration_fit_idx}
    cal_groups = {rows[i]["event_uid"] for i in calibration_idx}
    test_groups = {rows[i]["event_uid"] for i in test_idx}
    train_groups = {rows[i]["event_uid"] for i in train_idx}
    if fit_groups & cal_groups or fit_groups & test_groups or cal_groups & test_groups:
        raise AssertionError("Calibration/split leakage detected")

    calibration_model = _make_model("random_forest", seed)
    calibration_model.fit(X_all[calibration_fit_idx], y[calibration_fit_idx])
    calibration_present_labels = list(calibration_model.classes_)
    calibration_class_index = {label: i for i, label in enumerate(LABELS)}
    cal_raw_local = calibration_model.predict_proba(X_all[calibration_idx])
    cal_raw_full = np.zeros((len(calibration_idx), len(LABELS)))
    for local_i, label in enumerate(calibration_present_labels):
        cal_raw_full[:, calibration_class_index[label]] = cal_raw_local[:, local_i]
    cal_y_idx = np.array([calibration_class_index[label] for label in y[calibration_idx]])
    test_raw_local = calibration_model.predict_proba(X_all[test_idx])
    test_raw_full = np.zeros((len(test_idx), len(LABELS)))
    for local_i, label in enumerate(calibration_present_labels):
        test_raw_full[:, calibration_class_index[label]] = test_raw_local[:, local_i]
    test_y_idx = np.array([calibration_class_index[label] for label in y[test_idx]])
    temperature = _fit_temperature(cal_raw_full, cal_y_idx)
    calibrated_test_probs = _apply_temperature(test_raw_full, temperature)
    raw_metrics = _probability_metrics(test_y_idx, test_raw_full)
    calibrated_metrics = _probability_metrics(test_y_idx, calibrated_test_probs)
    calibration_analysis = {
        "method": "post-hoc multiclass temperature scaling",
        "temperature": round(temperature, 6),
        "split_policy": (
            "Training events were split into calibration-fit and calibration subsets. "
            "Temperature was fitted only on the calibration subset; test events were untouched."
        ),
        "counts": {
            "calibration_fit_events": int(len(calibration_fit_idx)),
            "calibration_events": int(len(calibration_idx)),
            "test_events": int(len(test_idx)),
        },
        "uncalibrated_test_metrics": raw_metrics,
        "calibrated_test_metrics": calibrated_metrics,
        "reliability_uncalibrated": _reliability_bins(test_y_idx, test_raw_full),
        "reliability_calibrated": _reliability_bins(test_y_idx, calibrated_test_probs),
        "confidence_estimation": {
            "definition": "maximum calibrated class probability for the predicted label",
            "mean_calibrated_confidence": calibrated_metrics["mean_confidence"],
            "confidence_accuracy_gap": calibrated_metrics["confidence_accuracy_gap"],
            "mean_normalized_entropy": calibrated_metrics["mean_normalized_entropy"],
            "high_confidence_share_at_0_8": calibrated_metrics["high_confidence_share"],
            "caveat": (
                "Confidence is a calibrated model output on synthetic validation data, not a frequentist "
                "confidence interval and not a real-world probability of a meteor."
            ),
        },
        "caveats": [
            "Temperature scaling changes probability magnitudes but not argmax class predictions.",
            "Calibration quality is measured on synthetic event rows and does not transfer automatically to real sensors.",
            "The calibration model is fit on a subset of the training events, so its raw accuracy can differ from the primary model trained on the full training split.",
        ],
    }

    permutation_importance = _permutation_importance(
        primary_model_object,
        X_all[test_idx] if primary_model_object else np.empty((0, len(ALL_FEATURES))),
        y[test_idx],
        ALL_FEATURES,
        seed + 313,
    ) if primary_model_object is not None else []
    group_importance: dict[str, float] = {group: 0.0 for group in FEATURE_GROUPS}
    for item in permutation_importance:
        for group, names in FEATURE_GROUPS.items():
            if item["feature"] in names:
                group_importance[group] += float(item["importance"])
                break
    train_medians = np.nanmedian(X_all[train_idx], axis=0)
    local_explanations = _local_occlusion_explanations(
        primary_model_object,
        X_all[test_idx],
        y[test_idx],
        ALL_FEATURES,
        train_medians,
        rows,
        test_idx,
        max_examples=6,
    ) if primary_model_object is not None else []
    explainability = {
        "global_permutation_importance": permutation_importance,
        "global_group_importance": {
            group: round(value, 4) for group, value in sorted(group_importance.items(), key=lambda item: item[1], reverse=True)
        },
        "local_occlusion_examples": local_explanations,
        "methods": {
            "global": "Test-set permutation importance (3 repeats, accuracy drop). Evaluation only; never used for model selection.",
            "local": "Replace one feature with its training median and report the predicted-class probability drop.",
        },
        "caveats": [
            "Feature importance describes model behaviour on synthetic data, not causal physical importance.",
            "Correlated features can split or mask importance.",
            "Occlusion explanations are local approximations and may not be stable across resamples.",
        ],
    }
    leakage_audit = {
        "passed": True,
        "policy": "One row per synthetic event; unique event identifiers; event-disjoint train/test and calibration splits.",
        "unique_groups": {
            "train": len(train_groups),
            "test": len(test_groups),
            "calibration_fit": len(fit_groups),
            "calibration": len(cal_groups),
        },
        "overlap_counts": {
            "train_test": len(train_groups & test_groups),
            "calibration_fit_test": len(fit_groups & test_groups),
            "calibration_test": len(cal_groups & test_groups),
            "calibration_fit_calibration": len(fit_groups & cal_groups),
        },
        "label_excluded_from_features": "label" not in ALL_FEATURES and "true_label" not in ALL_FEATURES,
        "imputation_scope": "All imputers and scalers are inside sklearn Pipelines fitted only on training folds.",
        "test_usage": "Test events are used for final evaluation, permutation importance and local explanations only.",
        "status": "passed",
    }
    model_card = {
        "name": "SKYQUAKE synthetic multimodal benchmark primary random forest",
        "model_family": "random_forest",
        "purpose": "Exercise event-level multimodal classification code paths and transparent evaluation.",
        "training_data": f"{len(train_idx)} synthetic events; generated with seed {seed}.",
        "features": ALL_FEATURES,
        "feature_groups": FEATURE_GROUPS,
        "calibration": "Temperature scaling fitted on an internal calibration split disjoint from test.",
        "intended_use": "Software testing, method demonstration and classroom-style experimentation.",
        "not_intended_for": [
            "Operational meteor or earthquake detection",
            "Real-world accuracy claims",
            "Triage of actual events without human review",
        ],
        "monitoring": "Benchmark history and synthetic feature-drift diagnostics are exposed by the monitoring API.",
        "version": "benchmark-1.1",
    }

    test_class_balance = dict(Counter(y[test_idx]))
    train_class_balance = dict(Counter(y[train_idx]))
    modality_availability = {
        group: round(float(np.mean(~np.isnan(X_all[:, [feature_index[f] for f in feats]]).all(axis=1))), 4)
        for group, feats in FEATURE_GROUPS.items()
    }
    return {
        "synthetic": True,
        "data_class": "SYNTHETIC BENCHMARK — not real-world performance",
        "dataset": {
            "hash": dataset["hash"],
            "n_events": n_events,
            "n_train": int(len(train_idx)),
            "n_test": int(len(test_idx)),
            "test_fraction": test_size,
            "class_balance_train": train_class_balance,
            "class_balance_test": test_class_balance,
            "true_label_distribution": dataset["true_label_distribution"],
            "observed_label_distribution": dataset["observed_label_distribution"],
            "missing_modality_rate": missing_modality_rate,
            "label_noise_rate": label_noise_rate,
            "modality_availability": modality_availability,
            "generation": dataset["generation"],
            "split_policy": "One row per synthetic event; unique event IDs; event-disjoint train/test split.",
            "leakage_check": "passed",
        },
        "experiments": experiments,
        "primary_model": next(e for e in experiments if e["combination"] == "multimodal" and e["model"] == "random_forest"),
        "calibration": calibration_analysis,
        "explainability": explainability,
        "leakage_audit": leakage_audit,
        "model_card": model_card,
        "not_evaluated": {
            "detection_latency": "Not measured: this benchmark uses extracted features and has no calibrated real-time detector.",
            "real_world_generalization": "Not measured: feature distributions are synthetic and illustrative.",
            "cross_dataset_validation": "No real labeled multimodal event set was frozen for this run.",
        },
        "limitations": [
            "All metrics are measured on synthetic data and cannot be cited as real-world accuracy.",
            "The generator is illustrative and its class distributions are not calibrated to operational sensors.",
            "No temporal windows from the same event are split across train and test; one row represents one event.",
            "Class balance and missing-modality behavior are controlled by the benchmark configuration.",
            "Model hyperparameters were selected a priori for transparency, not tuned on the test set.",
            "Probability calibration is reported in the dedicated calibration analysis; the raw experiment table remains uncalibrated.",
            "Permutation importance and local occlusion explain model behaviour, not physical causation.",
            "Confidence outputs are calibrated on synthetic data and are not operational probabilities.",
        ],
        "reproducibility": {
            "seed": seed,
            "config_hash": hashlib.sha256(json.dumps({
                "seed": seed, "n_events": n_events, "test_size": test_size,
                "missing_modality_rate": missing_modality_rate, "label_noise_rate": label_noise_rate,
            }, sort_keys=True).encode()).hexdigest()[:20],
            "runtime_ms": round((time.perf_counter() - started) * 1000, 2),
        },
        "dataset_provenance": {
            "type": "synthetic",
            "real_measurements_used": False,
            "note": "Metrics here validate code paths and experimental design, not SKYQUAKE's real-world skill.",
        },
    }


_BENCHMARK_CACHE: dict[tuple[Any, ...], dict[str, Any]] = {}


def run_benchmark_cached(
    *,
    seed: int = 42,
    n_events: int = 240,
    test_size: float = 0.3,
    missing_modality_rate: float = 0.0,
    label_noise_rate: float = 0.0,
) -> dict[str, Any]:
    """In-process cache for expensive benchmark fits.

    The cache stores the exact configuration and returns the same synthetic
    result for repeat requests. It does not cache or imply real-world results.
    """
    key = (int(seed), int(n_events), float(test_size), float(missing_modality_rate), float(label_noise_rate))
    if key not in _BENCHMARK_CACHE:
        _BENCHMARK_CACHE[key] = run_benchmark(
            seed=seed,
            n_events=n_events,
            test_size=test_size,
            missing_modality_rate=missing_modality_rate,
            label_noise_rate=label_noise_rate,
        )
    return _BENCHMARK_CACHE[key]
