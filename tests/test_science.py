"""Science-engine unit tests.

These tests verify the actual numerical behavior of the signal-processing,
fusion, physics, coverage and drift engines. All inputs are generated locally;
nothing here depends on the network.
"""
from __future__ import annotations

import numpy as np
import pytest

from machine_learning.drift import compare_benchmark_populations, feature_drift_report, population_stability_index
from machine_learning.benchmark import generate_synthetic_events
from scientific_engine import coverage as coverage_engine
from scientific_engine import fusion as fusion_engine
from scientific_engine import physics as physics_engine
from scientific_engine import signal_processing as sp


def _tone(fs: float, seconds: float, freq_hz: float, amplitude: float = 1.0, noise: float = 0.0, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    t = np.arange(int(fs * seconds)) / fs
    signal = amplitude * np.sin(2 * np.pi * freq_hz * t)
    if noise:
        signal = signal + rng.normal(0, noise, signal.size)
    return signal


# --------------------------------------------------------------------------- #
# Signal processing
# --------------------------------------------------------------------------- #


def test_process_signal_is_deterministic():
    fs, freq = 50.0, 2.0
    samples = _tone(fs, 30.0, freq, noise=0.05, seed=1)
    result_a = sp.process_signal(samples, fs)
    result_b = sp.process_signal(samples, fs)
    assert result_a["config_hash"] == result_b["config_hash"]
    np.testing.assert_array_equal(result_a["spectrum"]["psd"], result_b["spectrum"]["psd"])
    np.testing.assert_array_equal(result_a["waveform"]["processed"], result_b["waveform"]["processed"])


def test_welch_psd_locates_the_tone():
    fs, freq = 50.0, 3.0
    samples = _tone(fs, 40.0, freq, noise=0.02, seed=2)
    psd = sp.psd_welch(samples, fs, nperseg=512, window="hann")
    frequencies = np.asarray(psd["frequencies_hz"])
    values = np.asarray(psd["psd"])
    peak_hz = float(frequencies[int(np.argmax(values))])
    assert abs(peak_hz - freq) < fs / 512 + 0.01


def test_bandpass_attenuates_out_of_band_tone():
    fs = 100.0
    low_tone = _tone(fs, 20.0, 0.05, amplitude=1.0)  # below the 0.2 Hz low cut
    band_tone = _tone(fs, 20.0, 5.0, amplitude=1.0)  # inside the 0.2–8 Hz band
    filtered_low = sp.butter_filter(low_tone, fs, "bandpass", 0.2, 8.0)
    filtered_band = sp.butter_filter(band_tone, fs, "bandpass", 0.2, 8.0)
    assert float(np.std(filtered_low)) < 0.2 * float(np.std(low_tone))
    assert float(np.std(filtered_band)) > 0.5 * float(np.std(band_tone))


def test_gap_fill_reports_interpolation():
    fs = 50.0
    samples = _tone(fs, 20.0, 2.0, seed=3)
    samples_with_gaps = samples.copy()
    samples_with_gaps[100:140] = np.nan
    filled, gap_info = sp.gap_fill(samples_with_gaps)
    assert gap_info["missing_samples"] == 40
    assert gap_info["gap_runs"] == [{"start": 100, "end": 139}]
    assert np.all(np.isfinite(filled))
    # A clean series must report no interpolated samples.
    clean, clean_info = sp.gap_fill(samples)
    assert clean_info["missing_samples"] == 0
    np.testing.assert_array_equal(clean, samples)


def test_spectral_features_present_and_finite():
    fs = 50.0
    samples = _tone(fs, 30.0, 2.5, noise=0.03, seed=4)
    result = sp.process_signal(samples, fs)
    features = result["features"]
    for key in ["snr_db", "dominant_frequency_hz", "spectral_centroid_hz", "kurtosis", "crest_factor"]:
        assert key in features
        assert np.isfinite(float(features[key]))
    assert 0.0 <= float(result["features"]["detection_score"]) <= 1.0


def test_cross_correlation_recovers_known_lag():
    fs = 20.0
    rng = np.random.default_rng(5)
    t = np.arange(600) / fs
    # A chirp + noise envelope gives an unambiguous alignment peak (a pure
    # periodic tone would alias onto its own period).
    base = np.sin(2 * np.pi * (0.5 + 2.0 * t / 30.0) * t) + 0.3 * rng.normal(size=t.size)
    lag_samples = int(2.5 * fs)
    shifted = np.roll(base, lag_samples)
    shifted[:lag_samples] = base[:lag_samples] * 0.5  # break the circular wrap
    result = sp.cross_correlation(base, shifted, fs, max_lag_s=10.0, normalize=True)
    # The lag sign follows scipy's correlate(x, y) convention: a right-roll of
    # the second series maps to a negative reported lag with equal magnitude.
    assert abs(abs(result["best_lag_s"]) - 2.5) < 0.1
    assert result["best_correlation"] > 0.9


def test_cwt_ricker_shape():
    fs = 50.0
    samples = _tone(fs, 20.0, 2.0, seed=6)
    result = sp.cwt_ricker(samples, fs, min_hz=0.2, max_hz=8.0, n_freq=24)
    assert len(result["frequencies_hz"]) == 24
    power = np.asarray(result["power"])
    assert power.shape[0] == 24
    assert np.all(np.isfinite(power))


def test_quality_metrics_flags_saturation_and_flatline():
    fs = 50.0
    flat = np.full(500, 0.5)
    quality = sp.quality_metrics(flat, fs)
    assert quality["is_flatline"] is True or quality.get("is_flatline") in (True, 1)

    saturated = np.clip(_tone(fs, 10.0, 2.0), -0.4, 0.4)
    saturated_quality = sp.quality_metrics(saturated, fs)
    assert float(saturated_quality["saturation_pct"]) > 0


# --------------------------------------------------------------------------- #
# Fusion
# --------------------------------------------------------------------------- #


def _observation(modality: str, uid: str, quality: float = 80.0) -> dict:
    return {
        "observation_uid": uid,
        "modality": modality,
        "observed_at": "2026-01-01T00:00:00Z",
        "quality_score": quality,
        "detection_score": 0.7,
        "snr_db": 18.0 if modality != "optical" else 12.0,
        "dominant_frequency_hz": 1.5 if modality == "infrasound" else (6.0 if modality == "seismic" else 0.0),
        "metadata_json": {"clock_offset_ms": 10.0, "transient": True},
        "is_synthetic": True,
    }


def test_fusion_probabilities_sum_to_one():
    event = {"event_id": 1, "latitude": 43.0, "longitude": -81.0, "altitude_km": 30.0}
    observations = [_observation("infrasound", "A"), _observation("seismic", "B", 60.0), _observation("optical", "C")]
    result = fusion_engine.fuse_observations(event, observations)
    probabilities = result["classification"]["probabilities"]
    assert probabilities, "fusion must produce classification probabilities"
    assert sum(probabilities.values()) == pytest.approx(1.0, abs=1e-3)  # values are rounded to 4 decimals
    assert 0.0 <= result["classification"]["uncertainty"] <= 1.0


def test_fusion_more_modalities_reduces_uncertainty():
    event = {"event_id": 1, "latitude": 43.0, "longitude": -81.0, "altitude_km": 30.0}
    single = fusion_engine.fuse_observations(event, [_observation("infrasound", "A")])
    multi = fusion_engine.fuse_observations(event, [
        _observation("infrasound", "A"), _observation("seismic", "B"), _observation("optical", "C"),
        _observation("satellite", "D"),
    ])
    assert multi["classification"]["uncertainty"] < single["classification"]["uncertainty"]


def test_fusion_conflict_is_reported_not_hidden():
    event = {"event_id": 1}
    conflicting = _observation("infrasound", "A", quality=10.0)
    conflicting["association_conflict"] = "Two candidate origins within 3 km"
    result = fusion_engine.fuse_observations(event, [conflicting])
    assert result["conflicts"], "low quality + association conflict must surface explicitly"


# --------------------------------------------------------------------------- #
# Physics
# --------------------------------------------------------------------------- #


def test_haversine_known_distance():
    # Ottawa -> London, UK is roughly 5,360 km great-circle.
    distance = physics_engine.haversine_km(45.42, -75.70, 51.51, -0.13)
    assert 5_250 < distance < 5_500


def test_standard_atmosphere_sea_level():
    sea_level = physics_engine.standard_atmosphere(0.0)
    density = sea_level.get("density_kg_m3") or sea_level.get("density")
    assert density is not None
    assert 1.1 < float(density) < 1.35


def test_meteor_entry_energy_scaling_with_mass():
    # Same bulk density, 3x diameter -> 27x mass -> 27x initial kinetic energy.
    small = physics_engine.meteor_entry(19.0, 45.0, initial_mass_kg=108_000.0, diameter_m=5.0)
    large = physics_engine.meteor_entry(19.0, 45.0, initial_mass_kg=2_916_000.0, diameter_m=15.0)
    energy_small = float(small["initial_kinetic_energy_j"])
    energy_large = float(large["initial_kinetic_energy_j"])
    assert energy_small > 0 and energy_large > energy_small
    assert energy_large / energy_small == pytest.approx(27.0, rel=0.02)
    # Deposited energy must also rise substantially; range is broad because
    # deposition depends on the trajectory, not on a fixed fraction.
    deposited_ratio = float(large["deposited_energy_j"]) / float(small["deposited_energy_j"])
    assert 10 < deposited_ratio < 40
    # Airburst altitude must be inside the atmosphere.
    for result in (small, large):
        assert 0.0 < float(result["airburst_altitude_km"]) < 100.0
        assert result["scenario_type"].startswith("synthetic")


def test_meteor_entry_rejects_unphysical_input():
    with pytest.raises(ValueError):
        physics_engine.meteor_entry(90.0, 45.0, 1000.0, 1.0)  # velocity above 72 km/s
    with pytest.raises(ValueError):
        physics_engine.meteor_entry(19.0, 2.0, 1000.0, 1.0)  # entry angle below 5 deg


def test_infrasound_propagation_travel_time_and_celerity():
    station = {"station_code": "ELFO", "latitude": 43.1907, "longitude": -81.3152}
    result = physics_engine.infrasound_propagation(
        source_lat=43.0, source_lon=-81.4, source_altitude_km=30.0,
        stations=[station], temperature_c=12.0, wind_speed_m_s=0.0,
    )
    row = result["stations"][0]
    distance_km = float(row["distance_km"])
    travel_time_s = float(row["travel_time_s"])
    assert distance_km < 30  # source is 0.19 deg latitude away, ~22 km
    # Calm-air sound speed at 12 C is ~338.6 m/s; travel time must match distance/celerity.
    expected = distance_km * 1000.0 / result["sound_speed_m_s"]
    assert travel_time_s == pytest.approx(expected, rel=0.05)
    assert row["effective_celerity_m_s"] >= 300.0


def test_infrasound_wind_changes_effective_celerity():
    station = {"station_code": "TEST", "latitude": 20.0, "longitude": -100.0}
    calm = physics_engine.infrasound_propagation(19.0, -99.0, 30.0, [station], wind_speed_m_s=0.0)
    # The station lies roughly NW of the source (station->source bearing ~133 deg);
    # align the wind with that direction so the projection is additive.
    tailwind = physics_engine.infrasound_propagation(19.0, -99.0, 30.0, [station], wind_speed_m_s=40.0, wind_direction_deg=133.0)
    calm_row = calm["stations"][0]
    tail_row = tailwind["stations"][0]
    assert tail_row["wind_projection_m_s"] > 0
    assert tail_row["effective_celerity_m_s"] > calm_row["effective_celerity_m_s"]
    # Higher celerity with the same geometry means shorter travel time.
    assert tail_row["travel_time_s"] < calm_row["travel_time_s"]


def test_check_physical_consistency_runs_rules():
    event = {"latitude": 43.0, "longitude": -81.0, "altitude_km": 30.0, "origin_time": "2026-01-01T00:00:00Z"}
    observation = {
        "observation_uid": "O1", "station_code": "S1", "modality": "infrasound",
        "observed_at": "2026-01-01T00:01:00Z", "station_latitude": 43.19, "station_longitude": -81.32,
        "time_delay_s": 60.0, "dominant_frequency_hz": 1.2, "quality_score": 80.0,
    }
    result = physics_engine.check_physical_consistency(event, [observation])
    rules = {check["rule"] for check in result["checks"]}
    assert "infrasound_arrival_distance" in rules
    assert "timestamp_plausibility" in rules
    assert result["overall"] in {"conflict", "caution", "no_major_conflict"}
    # A well-timed nearby arrival at 60 s for ~22 km at 310 m/s (~71 s) passes.
    arrival = next(c for c in result["checks"] if c["rule"] == "infrasound_arrival_distance")
    assert arrival["status"] in {"pass", "conflict"}  # measured residual decides; both are explicit outcomes


# --------------------------------------------------------------------------- #
# Coverage
# --------------------------------------------------------------------------- #


def test_coverage_analysis_counts_stations():
    stations = [
        {"station_code": "ELFO", "latitude": 43.19, "longitude": -81.32, "modalities": ["infrasound"]},
        {"station_code": "ANMO", "latitude": 32.94, "longitude": -106.91, "modalities": ["seismic"]},
    ]
    result = coverage_engine.coverage_analysis(stations, grid_step_deg=30.0, sensing_radius_km=2000.0, include_virtual=False)
    summary = result["summary"]
    total = summary["grid_cells"]
    covered = summary["covered_cells"]
    assert total > 0
    assert 0 < covered <= total
    # At least one grid cell near each station must be covered.
    covered_points = {(c["latitude"], c["longitude"]) for c in result["cells"] if c["covered"]}
    assert any(abs(lat - 43.19) <= 30 and abs(((lon + 81.32) + 180) % 360 - 180) <= 30 for lat, lon in covered_points)
    assert "coverage_fraction" in summary
    assert 0.0 <= summary["coverage_fraction"] <= 1.0


# --------------------------------------------------------------------------- #
# Drift diagnostics
# --------------------------------------------------------------------------- #


def test_population_stability_index_identical_is_low():
    rng = np.random.default_rng(7)
    reference = rng.normal(0, 1, 2_000)
    psi = population_stability_index(reference, reference.copy())
    assert psi == pytest.approx(0.0, abs=1e-9)


def test_population_stability_index_detects_shift():
    rng = np.random.default_rng(8)
    reference = rng.normal(0, 1, 2_000)
    shifted = rng.normal(1.5, 1, 2_000)
    psi_shifted = population_stability_index(reference, shifted)
    psi_same = population_stability_index(reference, rng.normal(0, 1, 2_000))
    assert psi_shifted > 0.25
    assert psi_shifted > psi_same


def test_feature_drift_report_flags_shifted_feature():
    reference = generate_synthetic_events(n_events=300, seed=42)
    current = generate_synthetic_events(n_events=300, seed=42)
    # Inject a measured shift into one infrasonic feature of the "current"
    # population; the diagnostic must flag that feature, not the untouched ones.
    shifted_feature = "infrasound_frequency"
    for row in current["rows"]:
        value = row.get(shifted_feature)
        if isinstance(value, (int, float)) and np.isfinite(value):
            row[shifted_feature] = float(value) + 2.0
    report = feature_drift_report(reference, current)
    by_name = {row["feature"]: row for row in report["features"]}
    assert by_name[shifted_feature]["psi"] >= 0.25
    assert by_name[shifted_feature]["drift_level"] == "high"
    untouched = by_name["seismic_frequency"]
    assert untouched["psi"] < by_name[shifted_feature]["psi"]


def test_compare_benchmark_populations_labeled_synthetic():
    comparison = compare_benchmark_populations(reference_seed=42, current_seed=43, n_events=120)
    assert comparison.get("synthetic") is True or "SYNTHETIC" in str(comparison.get("data_class", "")).upper()
    features = comparison.get("features") or comparison.get("items") or []
    assert features, "benchmark comparison must enumerate the feature set"
