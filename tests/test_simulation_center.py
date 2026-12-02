"""Tests for the Meteor Impact & Multi-Physics Simulation Center.

The suite covers numerical determinism, reduced-order physics sanity, estimator
independence from ground truth, classification behaviour, the 13-resource
registry and the persisted API surface. No live network probe runs here.
"""

from __future__ import annotations

import inspect

import pytest

from simulation_engine.meteor_center import localization
from simulation_engine.meteor_center.engine import run_simulation
from simulation_engine.meteor_center.resources import RESOURCES, RESOURCE_BY_KEY, registry_payload


@pytest.fixture(scope="module")
def regional_meteor() -> dict:
    return run_simulation({"network_preset": "regional"}, seed=42)


@pytest.fixture(scope="module")
def background_scenario() -> dict:
    return run_simulation({"network_preset": "regional"}, scenario_type="background", seed=42)


@pytest.fixture(scope="module")
def earthquake_scenario() -> dict:
    return run_simulation(
        {"network_preset": "regional", "initial_latitude_deg": 36.2, "initial_longitude_deg": 140.1},
        scenario_type="earthquake",
        seed=42,
        earthquake={"magnitude": 5.2, "depth_km": 12.0},
    )


def test_engine_is_deterministic_for_a_fixed_seed(regional_meteor: dict) -> None:
    repeated = run_simulation({"network_preset": "regional"}, seed=42)
    assert repeated["ground_truth"] == regional_meteor["ground_truth"]
    assert repeated["localization"]["estimate"] == regional_meteor["localization"]["estimate"]
    assert [station["latitude"] for station in repeated["network"]["stations"]] == [
        station["latitude"] for station in regional_meteor["network"]["stations"]
    ]


def test_different_seeds_change_network_and_observations(regional_meteor: dict) -> None:
    other = run_simulation({"network_preset": "regional"}, seed=7)
    assert other["network"]["stations"] != regional_meteor["network"]["stations"]
    assert other["ground_truth"]["utc"] == regional_meteor["ground_truth"]["utc"]


def test_entry_physics_is_sane(regional_meteor: dict) -> None:
    entry = regional_meteor["entry"]
    assert entry is not None
    trajectory = entry["trajectory"]
    assert len(trajectory) > 20
    altitudes = [sample["altitude_km"] for sample in trajectory]
    assert altitudes[0] > 90.0
    # The simulated burst altitude is part of the ground truth produced by the
    # entry model, not a hardcoded target.
    assert min(altitudes) <= entry["ground_truth"]["altitude_km"] + 1.0
    assert altitudes[-1] <= altitudes[0] - 30.0
    assert regional_meteor["ground_truth"]["total_deposited_energy_j"] > 0
    assert regional_meteor["ground_truth"]["peak_deposition_power_w"] > 0
    budget = regional_meteor["energy_budget"]
    assert budget["initial_kinetic_energy_j"] > budget["deposited_energy_j"] >= 0


def test_localization_estimator_receives_no_ground_truth() -> None:
    parameters = set(inspect.signature(localization.localize).parameters)
    assert "ground_truth" not in parameters
    assert {"infrasound", "seismic", "stations"}.issubset(parameters)
    # Error scoring is a separate, post-hoc step that cannot change the estimate.
    evaluation = set(inspect.signature(localization.evaluate_localization).parameters)
    assert {"result", "ground_truth"}.issubset(evaluation)


def test_background_run_reports_no_source(background_scenario: dict) -> None:
    assert background_scenario["classification"]["label"] == "Background noise"
    assert background_scenario["localization"]["status"] == "inconclusive"
    assert background_scenario["ground_truth"]["event_type"] == "background_noise"
    assert background_scenario["charts"], "Noise-only runs must still expose a waveform/spectrogram chart"


def test_earthquake_comparison_classifies_as_earthquake(earthquake_scenario: dict) -> None:
    assert earthquake_scenario["ground_truth"]["event_type"] == "earthquake"
    assert earthquake_scenario["classification"]["label"] == "Earthquake"
    assert earthquake_scenario["classification"]["confidence"] > 0.5
    assert earthquake_scenario["seismic"]["summary"]["detected_count"] >= 4
    assert earthquake_scenario["localization"]["status"] == "estimated"


def test_uncertainty_is_not_overconfident(regional_meteor: dict) -> None:
    localization_result = regional_meteor["localization"]
    if localization_result["status"] != "estimated":
        pytest.skip("Scenario did not produce a localization")
    uncertainty = localization_result["uncertainty"]
    assert uncertainty["horizontal_95pct_km"] >= uncertainty["horizontal_sigma_km"]
    assert uncertainty["origin_time_std_s"] >= 60.0
    assert uncertainty["horizontal_sigma_km"] >= 15.0


def test_resource_registry_is_exactly_thirteen() -> None:
    keys = [resource["key"] for resource in RESOURCES]
    assert len(keys) == 13
    assert len(set(keys)) == 13
    assert set(RESOURCE_BY_KEY) == set(keys)
    payload = registry_payload()
    assert payload["approved_count"] == 13
    assert payload["ingested_observational_datasets"] == 0
    assert payload["matching_data_found"] == 0
    for resource in RESOURCES:
        assert resource["integration_role"] in {
            "reference_only",
            "metadata_reference",
            "blocked",
        }
        assert resource["limitations"], resource["key"]


def test_api_run_lifecycle(client) -> None:
    config = client.get("/api/simulation-center/config")
    assert config.status_code == 200
    body = config.json()
    assert body["parameter_count"] == 24
    assert len(body["parameters"]) == 24
    assert body["presets"]

    invalid = client.post(
        "/api/simulation-center/run",
        json={"scenario_type": "meteor", "params": {"entry_angle_deg": 999}, "seed": 1},
    )
    assert invalid.status_code == 422

    created = client.post(
        "/api/simulation-center/run",
        json={
            "scenario_type": "meteor",
            "name": "pytest regional airburst",
            "params": {"network_preset": "regional"},
            "seed": 42,
        },
    )
    assert created.status_code == 200, created.text
    payload = created.json()
    run_id = payload["run_id"]
    assert payload["result"]["provenance"]["label"] == "SYNTHETIC_SIMULATION"
    assert payload["result"]["ground_truth"]["total_deposited_energy_j"] > 0

    listed = client.get("/api/simulation-center/runs")
    assert listed.status_code == 200
    assert any(item["id"] == run_id for item in listed.json()["items"])

    detail = client.get(f"/api/simulation-center/runs/{run_id}")
    assert detail.status_code == 200
    assert detail.json()["run"]["result"]["localization"]["method"]

    exported = client.get(f"/api/simulation-center/runs/{run_id}/export")
    assert exported.status_code == 200
    assert "attachment" in exported.headers.get("content-disposition", "")

    report = client.post(f"/api/simulation-center/runs/{run_id}/report")
    assert report.status_code == 200
    assert report.content.startswith(b"%PDF-")

    reproduced = client.post(f"/api/simulation-center/runs/{run_id}/reproduce")
    assert reproduced.status_code == 200, reproduced.text
    assert reproduced.json()["result"]["ground_truth"] == payload["result"]["ground_truth"]
    reproduced_id = reproduced.json()["run_id"]

    compared = client.get(f"/api/simulation-center/compare?run_ids={run_id},{reproduced_id}")
    assert compared.status_code == 200
    assert compared.json()["count"] == 2
    assert compared.json()["items"][0]["localization_error_km"] is not None

    deleted = client.delete(f"/api/simulation-center/runs/{run_id}")
    assert deleted.status_code == 200
    assert client.get(f"/api/simulation-center/runs/{run_id}").status_code == 404
    assert client.delete(f"/api/simulation-center/runs/{reproduced_id}").status_code == 200


def test_api_resources_registry(client) -> None:
    response = client.get("/api/simulation-center/resources")
    assert response.status_code == 200
    payload = response.json()
    assert payload["approved_count"] == 13
    assert payload["total"] == 13
    assert len(payload["items"]) == 13
    assert payload["ingested_observational_datasets"] == 0
    assert client.get("/api/simulation-center/resources/not_a_resource/history").status_code == 404
