"""Machine-learning benchmark tests.

Verifies the three-way event-disjoint split, calibration behavior, leakage
audit and explainability artifacts of the synthetic benchmark. All metrics are
computed from real scikit-learn fits on generated data and are explicitly
synthetic; nothing in this file asserts real-world performance.
"""
from __future__ import annotations

import numpy as np

from machine_learning.benchmark import (
    _apply_temperature,
    _expected_calibration_error,
    _fit_temperature,
    _normalized_entropy,
    generate_synthetic_events,
    run_benchmark,
)


def test_generate_synthetic_events_is_reproducible():
    first = generate_synthetic_events(n_events=60, seed=11)
    second = generate_synthetic_events(n_events=60, seed=11)
    assert first["hash"] == second["hash"]
    assert len(first["rows"]) == 60
    # Different seeds must produce different datasets.
    third = generate_synthetic_events(n_events=60, seed=12)
    assert third["hash"] != first["hash"]


def test_generate_events_unique_event_ids():
    dataset = generate_synthetic_events(n_events=80, seed=5)
    event_ids = [row["event_uid"] for row in dataset["rows"]]
    assert len(event_ids) == len(set(event_ids)), "one row per event: no duplicated event identifiers"


def test_temperature_scaling_normalizes_probabilities():
    rng = np.random.default_rng(3)
    raw = rng.dirichlet(np.ones(4), size=50)
    temperature = 0.5
    scaled = _apply_temperature(raw, temperature)
    np.testing.assert_allclose(scaled.sum(axis=1), 1.0, rtol=1e-9)
    # Temperature < 1 sharpens probabilities; temperature > 1 flattens them.
    assert scaled.max() >= raw.max() - 1e-9


def test_normalized_entropy_bounds():
    rng = np.random.default_rng(4)
    probs = rng.dirichlet(np.ones(5), size=100)
    entropy = _normalized_entropy(probs)
    assert np.all(entropy >= -1e-9)
    assert np.all(entropy <= 1.0 + 1e-9)


def test_ece_bounds_and_perfect_prediction():
    y = np.array([0, 1, 2, 0, 1, 2])
    perfect = np.zeros((6, 3))
    for i, label in enumerate(y):
        perfect[i, label] = 1.0
    assert _expected_calibration_error(y, perfect) == 0.0
    worst = np.full((6, 3), 1 / 3)
    value = _expected_calibration_error(y, worst)
    assert 0.0 <= value <= 1.0


def test_fit_temperature_improves_nll_on_holdout():
    """Fitting temperature on a held-out split must not increase NLL there."""
    rng = np.random.default_rng(5)
    n = 400
    y = rng.integers(0, 3, n)
    # Over-confident wrong predictions: high logits for a wrong class.
    logits = np.log(rng.dirichlet(np.array([2.0, 1.0, 1.0]), size=n) + 1e-9)
    probs = np.exp(logits - logits.max(axis=1, keepdims=True))
    probs = probs / probs.sum(axis=1, keepdims=True)

    def nll(p, labels):
        return float(-np.mean(np.log(np.clip(p[np.arange(len(labels)), labels], 1e-12, 1.0))))

    before = nll(probs, y)
    temperature = _fit_temperature(probs, y)
    after = nll(_apply_temperature(probs, temperature), y)
    assert temperature > 0
    assert after <= before + 1e-6, "fitted temperature must not worsen NLL on its own split"


def test_run_benchmark_leakage_audit_passes():
    result = run_benchmark(seed=13, n_events=120, test_size=0.3)
    audit = result["leakage_audit"]
    assert audit["status"] == "passed" and audit["passed"] is True
    overlaps = audit["overlap_counts"]
    for key in ["train_test", "calibration_fit_test", "calibration_test", "calibration_fit_calibration"]:
        assert overlaps[key] == 0, f"split {key} must be event-disjoint"
    assert audit["label_excluded_from_features"] is True
    groups = audit["unique_groups"]
    assert groups["train"] > 0 and groups["test"] > 0 and groups["calibration"] > 0


def test_run_benchmark_calibration_artifacts():
    result = run_benchmark(seed=13, n_events=120, test_size=0.3)
    calibration = result["calibration"]
    assert calibration["method"] == "post-hoc multiclass temperature scaling"
    temperature = calibration["temperature"]
    assert temperature > 0
    raw = calibration["uncalibrated_test_metrics"]
    calibrated = calibration["calibrated_test_metrics"]
    assert 0.0 <= raw["ece"] <= 1.0 and 0.0 <= calibrated["ece"] <= 1.0
    counts = calibration["counts"]
    assert counts["calibration_fit_events"] > 0 and counts["calibration_events"] > 0 and counts["test_events"] > 0
    assert counts["calibration_fit_events"] + counts["calibration_events"] == result["dataset"]["n_train"]
    assert calibration["reliability_uncalibrated"] and calibration["reliability_calibrated"]
    confidence = calibration["confidence_estimation"]
    assert 0.0 <= confidence["mean_calibrated_confidence"] <= 1.0
    assert "not a" in confidence["caveat"]


def test_run_benchmark_deterministic_metrics():
    first = run_benchmark(seed=21, n_events=100, test_size=0.3)
    second = run_benchmark(seed=21, n_events=100, test_size=0.3)
    assert first["dataset"]["hash"] == second["dataset"]["hash"]
    assert first["primary_model"]["metrics"]["accuracy"] == second["primary_model"]["metrics"]["accuracy"]
    assert first["calibration"]["temperature"] == second["calibration"]["temperature"]


def test_run_benchmark_metrics_are_probabilities_and_labels_synthetic():
    result = run_benchmark(seed=31, n_events=100, test_size=0.3)
    assert result["data_class"] == "SYNTHETIC BENCHMARK — not real-world performance"
    accuracy = result["primary_model"]["metrics"]["accuracy"]
    assert 0.0 <= float(accuracy) <= 1.0
    explainability = result["explainability"]
    importance = explainability["global_permutation_importance"]
    assert importance, "permutation importances must be reported"
    assert len(importance) >= 5
    assert explainability["global_group_importance"], "feature-group importance must aggregate"
    assert explainability["local_occlusion_examples"], "local occlusion explanations must be reported"


def test_run_benchmark_declares_not_evaluated_limits():
    result = run_benchmark(seed=41, n_events=90, test_size=0.3)
    not_evaluated = result["not_evaluated"]
    assert "Not measured" in str(not_evaluated["detection_latency"])
    assert "synthetic" in str(not_evaluated["real_world_generalization"]).lower()
    assert result["limitations"], "limitations list must be present"
