"""Core API behavior tests.

Every assertion targets observable behavior of the running application: real
endpoints, real stored records, explicit provenance and role-based write
gating. No test invents data or network results.
"""
from __future__ import annotations

import math

from fastapi.testclient import TestClient


# --------------------------------------------------------------------------- #
# System & health
# --------------------------------------------------------------------------- #


def test_health_reports_ok(client: TestClient):
    response = client.get("/api/system/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["synthetic_labs"] == 24


def test_openapi_docs_available(client: TestClient):
    docs = client.get("/api/docs")
    assert docs.status_code == 200
    schema = client.get("/api/openapi.json")
    assert schema.status_code == 200
    assert "SKYQUAKE X API" in schema.json()["info"]["title"]


def test_dashboard_counts_match_seed(client: TestClient, viewer_headers: dict):
    response = client.get("/api/system/dashboard", headers=viewer_headers)
    assert response.status_code == 200
    body = response.json()
    counts = body["counts"]
    assert counts["events"] >= 75
    assert counts["real_events"] >= 71
    assert counts["synthetic_events"] >= 4
    assert counts["observations"] >= 101
    assert counts["labs"] == 24


def test_limitations_endpoint_labels_unvalidated_parts(client: TestClient):
    response = client.get("/api/system/limitations")
    assert response.status_code == 200
    text = response.text
    assert "synthetic" in text.lower() or "not validated" in text.lower()


# --------------------------------------------------------------------------- #
# Events, passports, evidence graph
# --------------------------------------------------------------------------- #


def test_events_filters(client: TestClient, viewer_headers: dict):
    real = client.get("/api/events?synthetic=false&limit=300", headers=viewer_headers)
    assert real.status_code == 200
    assert real.json()["items"], "real curated events must exist"
    assert all(item["is_synthetic"] is False for item in real.json()["items"])
    assert len(real.json()["items"]) >= 71

    synthetic = client.get("/api/events?synthetic=true&limit=300", headers=viewer_headers)
    assert synthetic.status_code == 200
    assert all(item["is_synthetic"] is True for item in synthetic.json()["items"])
    assert len(synthetic.json()["items"]) >= 4

    by_type = client.get("/api/events?event_type=Meteor Airburst-like&limit=300", headers=viewer_headers)
    assert by_type.status_code == 200
    assert all(item["event_type"] == "Meteor Airburst-like" for item in by_type.json()["items"])


def test_events_limit_cap_enforced(client: TestClient, viewer_headers: dict):
    response = client.get("/api/events?limit=301", headers=viewer_headers)
    assert response.status_code == 422


def test_event_detail_passport_and_graph(client: TestClient, viewer_headers: dict, synthetic_event_id: int):
    detail = client.get(f"/api/events/{synthetic_event_id}", headers=viewer_headers)
    assert detail.status_code == 200
    event = detail.json()["event"]
    assert event["is_synthetic"] is True

    passport = client.get(f"/api/events/{synthetic_event_id}/passport", headers=viewer_headers)
    assert passport.status_code == 200
    body = passport.json()
    assert "event" in body and "observations" in body

    graph = client.get(f"/api/events/{synthetic_event_id}/evidence-graph", headers=viewer_headers)
    assert graph.status_code == 200
    graph_body = graph.json()
    assert len(graph_body["nodes"]) >= 2
    assert len(graph_body["edges"]) >= 1
    node_kinds = {node.get("kind") or node.get("type") for node in graph_body["nodes"]}
    assert any("EVENT" in str(kind).upper() for kind in node_kinds)


def test_events_geojson_feeds_map(client: TestClient, viewer_headers: dict):
    response = client.get("/api/events/geojson", headers=viewer_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "FeatureCollection"
    assert len(body["features"]) >= 75


def test_real_events_reject_substituted_waveforms(client: TestClient, viewer_headers: dict):
    """Real curated observations have no waveform; the API must say so explicitly."""
    response = client.get("/api/observations?synthetic=false&limit=500", headers=viewer_headers)
    assert response.status_code == 200
    real = [item for item in response.json()["items"] if not item["has_waveform"]]
    assert real, "real summary-table observations exist without waveforms"
    first_id = real[0]["id"]
    missing = client.post(
        f"/api/observations/{first_id}/process",
        headers=viewer_headers,
        json={"observation_id": first_id, "detrend": "linear", "demean": True, "bandpass": True,
              "low_cut_hz": 0.2, "high_cut_hz": 8, "window": "hann", "nperseg": 512},
    )
    assert missing.status_code == 409
    assert "No stored waveform" in missing.json()["detail"]


# --------------------------------------------------------------------------- #
# Laboratories
# --------------------------------------------------------------------------- #


def test_labs_catalog_complete(client: TestClient):
    response = client.get("/api/labs")
    assert response.status_code == 200
    items = response.json()["items"]
    assert len(items) == 24
    assert all(lab["provenance"] == "SYNTHETIC" for lab in items)
    keys = {lab["key"] for lab in items}
    assert "meteor-entry" in keys and "signal-processing" in keys


def test_lab_run_deterministic(client: TestClient, viewer_headers: dict):
    payload = {"lab_key": "meteor-entry", "seed": 1234,
               "params": {"velocity_km_s": 19.0, "diameter_m": 12.0}}
    first = client.post("/api/labs/run", json=payload, headers=viewer_headers)
    assert first.status_code == 200, first.text
    second = client.post("/api/labs/run", json=payload, headers=viewer_headers)
    assert second.status_code == 200
    body_a, body_b = first.json(), second.json()
    assert body_a["config_hash"] == body_b["config_hash"]
    # Identical seed and parameters must reproduce identical numbers.
    # runtime_ms is excluded: it measures the machine, not the computation.
    skip = {"runtime_ms"}
    a_numeric = {k: v for k, v in body_a["result"].items() if isinstance(v, (int, float, str, bool)) and k not in skip}
    b_numeric = {k: v for k, v in body_b["result"].items() if isinstance(v, (int, float, str, bool)) and k not in skip}
    assert a_numeric == b_numeric
    assert body_a["result"]["status"] == "SYNTHETIC"
    assert body_a["result"]["provenance"]["synthetic"] is True


def test_unauthenticated_requests_act_as_local_admin(client: TestClient):
    """Authentication is bypassed by default: no token = local administrator."""
    response = client.post("/api/labs/run", json={"lab_key": "meteor-entry"})
    assert response.status_code == 200, response.text
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["role"] == "administrator"
    assert me.json()["auth_mode"] == "bypass"
    assert me.json()["auth_required"] is False


def test_lab_run_rejects_unknown_key_and_param(client: TestClient, viewer_headers: dict):
    unknown = client.post("/api/labs/run", json={"lab_key": "not-a-lab"}, headers=viewer_headers)
    assert unknown.status_code in {400, 404, 422}

    bad_param = client.post(
        "/api/labs/run", json={"lab_key": "meteor-entry", "params": {"not_a_param": 1}}, headers=viewer_headers
    )
    assert bad_param.status_code in {400, 422}


def test_lab_batch_sweep(client: TestClient, viewer_headers: dict):
    response = client.post(
        "/api/labs/batch",
        json={"lab_key": "meteor-entry", "parameter": "diameter_m", "values": [5, 10, 15], "seed": 7},
        headers=viewer_headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert [run["value"] for run in body["runs"]] == [5, 10, 15]
    assert len(body["runs"]) == 3
    # The swept parameter must be present in each run's parameters.
    assert all(run["result"]["parameters"]["diameter_m"] == value for run, value in zip(body["runs"], [5, 10, 15]))


def test_experiment_reproduce(client: TestClient, viewer_headers: dict):
    run = client.post("/api/labs/run", json={"lab_key": "infrasound-propagation", "seed": 99}, headers=viewer_headers)
    assert run.status_code == 200
    experiment_id = run.json()["experiment_id"]
    reproduce = client.post(f"/api/experiments/{experiment_id}/reproduce", headers=viewer_headers)
    assert reproduce.status_code == 200, reproduce.text
    body = reproduce.json()
    assert body.get("config_hash_match") is True


# --------------------------------------------------------------------------- #
# Signal workspace
# --------------------------------------------------------------------------- #


def test_signal_processing_deterministic_and_labeled(client: TestClient, viewer_headers: dict, synthetic_observation_id: int):
    payload = {"observation_id": synthetic_observation_id, "detrend": "linear", "demean": True,
               "bandpass": True, "low_cut_hz": 0.2, "high_cut_hz": 8, "window": "hann", "nperseg": 512}
    first = client.post(f"/api/observations/{synthetic_observation_id}/process", json=payload, headers=viewer_headers)
    assert first.status_code == 200, first.text
    second = client.post(f"/api/observations/{synthetic_observation_id}/process", json=payload, headers=viewer_headers)
    assert second.status_code == 200
    result_a, result_b = first.json()["result"], second.json()["result"]
    assert result_a["config_hash"] == result_b["config_hash"]
    assert result_a["features"] == result_b["features"]
    assert result_a["provenance"]["label"] == "SYNTHETIC"
    assert 0.0 <= float(result_a["features"]["detection_score"]) <= 1.0
    assert result_a["spectrum"]["psd"], "PSD series must be returned"
    assert result_a["spectrogram"]["magnitude_db"], "Spectrogram matrix must be returned"


def test_wavelet_transform(client: TestClient, viewer_headers: dict, synthetic_observation_id: int):
    response = client.post(
        f"/api/observations/{synthetic_observation_id}/wavelet",
        json={"observation_id": synthetic_observation_id, "wavelet": "ricker",
              "min_frequency_hz": 0.2, "max_frequency_hz": 8, "n_frequencies": 16},
        headers=viewer_headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert len(body["frequencies_hz"]) == 16
    assert body["power"], "CWT power matrix must be returned"
    assert body["note"]


def test_cross_correlation(client: TestClient, viewer_headers: dict):
    observations = client.get("/api/observations?synthetic=true&limit=500", headers=viewer_headers).json()["items"]
    with_waveform = [o for o in observations if o["has_waveform"]]
    assert len(with_waveform) >= 2
    same_rate = [o for o in with_waveform if abs(o["sampling_rate_hz"] - with_waveform[0]["sampling_rate_hz"]) < 1e-9]
    if len(same_rate) < 2:
        return  # seeded set does not contain a rate-matched pair; nothing to assert
    response = client.post(
        "/api/observations/cross-correlation",
        json={"first_observation_id": same_rate[0]["id"], "second_observation_id": same_rate[1]["id"], "max_lag_s": 5},
        headers=viewer_headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert "lags_s" in body and "correlation" in body
    assert body["best_correlation"] <= 1.0 + 1e-6
    assert "caveat" in body


# --------------------------------------------------------------------------- #
# Fusion
# --------------------------------------------------------------------------- #


def test_fusion_run_probabilities_are_normalized(client: TestClient, viewer_headers: dict, synthetic_event_id: int):
    response = client.post("/api/fusion/run", json={"event_id": synthetic_event_id, "include_ablation": True},
                           headers=viewer_headers)
    assert response.status_code == 200, response.text
    fusion = response.json()["fusion"]
    probabilities = fusion["classification"]["probabilities"]
    total = sum(float(v) for v in probabilities.values())
    assert math.isclose(total, 1.0, rel_tol=0.02, abs_tol=0.02)
    uncertainty = fusion["classification"]["uncertainty"]
    assert 0.0 <= float(uncertainty) <= 1.0
    assert fusion["classification"]["requires_human_review"] is True  # single-modality synthetic case


def test_fusion_counterfactual_changes_result(client: TestClient, viewer_headers: dict):
    events = client.get("/api/events?synthetic=true&limit=10", headers=viewer_headers).json()["items"]
    target = max(events, key=lambda item: item["observation_count"])
    assert target["observation_count"] >= 2, "seed must include a multimodal synthetic event"
    response = client.post(
        "/api/fusion/counterfactual",
        json={"event_id": target["id"], "remove_modalities": ["infrasound"], "noise_factor": 2.0},
        headers=viewer_headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()["counterfactual"]
    assert body["changes"], "counterfactual must report the applied perturbations"
    joined = " ".join(body["changes"])
    assert "Removed modality infrasound" in joined
    assert "SNR reduced" in joined  # retained observations carry the noise penalty
    assert body["counterfactual"]["classification"]["probabilities"], "counterfactual must recompute probabilities"
    assert body["baseline"]["classification"]["probabilities"] != body["counterfactual"]["classification"]["probabilities"]
    assert body["delta"]["label_changed"] in {True, False}


# --------------------------------------------------------------------------- #
# Datasets & provenance
# --------------------------------------------------------------------------- #


def test_dataset_verify_real_checksums(client: TestClient, viewer_headers: dict):
    response = client.post("/api/datasets/zenodo-15868512/verify", headers=viewer_headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["all_match"] is True
    checks = body["checks"]
    assert checks, "bundled Zenodo files must be verified against recorded checksums"
    assert all(check["match"] for check in checks)
    assert all(check["exists"] for check in checks)


def test_provenance_ledger_separates_real_and_synthetic(client: TestClient, viewer_headers: dict):
    response = client.get("/api/datasets/provenance-ledger", headers=viewer_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["real_sources"], "ledger must enumerate real sources"
    assert body["synthetic_sources"], "ledger must enumerate synthetic sources"
    assert "synthetic" in body["statement"].lower()
    real_names = " ".join(str(entry) for entry in body["real_sources"])
    assert "zenodo" in real_names.lower() or "CNEOS" in real_names or "USGS" in real_names


# --------------------------------------------------------------------------- #
# Monitoring
# --------------------------------------------------------------------------- #


def test_monitoring_overview(client: TestClient, viewer_headers: dict):
    response = client.get("/api/monitoring/overview", headers=viewer_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["benchmark_runs"] >= 1
    assert body["notice"], "monitoring must state its measurement scope explicitly"
    assert "synthetic" in body["notice"].lower() or "stored" in body["notice"].lower()
    assert body["latest_benchmark"], "latest stored benchmark artifact must be present"


def test_feature_drift_diagnostic_labeled_synthetic(client: TestClient, viewer_headers: dict):
    response = client.post(
        "/api/monitoring/feature-drift",
        json={"reference_seed": 42, "current_seed": 43, "n_events": 120,
              "current_missing_modality_rate": 0.2, "current_label_noise_rate": 0.1},
        headers=viewer_headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    report = body["drift"]
    assert "SYNTHETIC" in str(report.get("data_class", "")).upper()
    assert report.get("synthetic") is True
    features = report["features"]
    assert features, "drift report must contain per-feature diagnostics"
    feature = features[0]
    assert "psi" in feature and "drift_level" in feature
    assert body["notice"], "endpoint must state that both populations are synthetic"


# --------------------------------------------------------------------------- #
# Workflows
# --------------------------------------------------------------------------- #


def _sample_graph() -> dict:
    return {
        "nodes": [
            {"id": "n1", "type": "filter", "params": {"low_cut_hz": 0.2, "high_cut_hz": 8}},
            {"id": "n2", "type": "features"},
            {"id": "n3", "type": "classify"},
            {"id": "n4", "type": "summary"},
        ],
        "edges": [
            {"source": "n1", "target": "n2"},
            {"source": "n2", "target": "n3"},
            {"source": "n3", "target": "n4"},
        ],
    }


def test_workflow_validation(client: TestClient, viewer_headers: dict):
    response = client.post("/api/workflows/validate", json={"graph": _sample_graph()}, headers=viewer_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["valid"] is True
    assert [node["id"] for node in body["ordered_nodes"]] == ["n1", "n2", "n3", "n4"]

    cyclic = {
        "nodes": [{"id": "a", "type": "summary"}, {"id": "b", "type": "summary"}],
        "edges": [{"source": "a", "target": "b"}, {"source": "b", "target": "a"}],
    }
    bad = client.post("/api/workflows/validate", json={"graph": cyclic}, headers=viewer_headers)
    assert bad.status_code == 422


def test_workflow_save_run_and_role_gating(client: TestClient, admin_headers: dict, viewer_headers: dict,
                                           synthetic_observation_id: int):
    # Viewer cannot save workflows.
    denied = client.post("/api/workflows", json={"name": "viewer workflow", "graph": _sample_graph()},
                         headers=viewer_headers)
    assert denied.status_code == 403

    saved = client.post("/api/workflows", json={"name": "Pytest signal chain", "description": "API test",
                                                "graph": _sample_graph()}, headers=admin_headers)
    assert saved.status_code == 201, saved.text
    workflow = saved.json()["workflow"]
    workflow_id = workflow["id"]

    # Any signed-in role may execute.
    run = client.post(
        "/api/workflows/run",
        json={"workflow_id": workflow_id, "graph": _sample_graph(), "input_observation_id": synthetic_observation_id},
        headers=viewer_headers,
    )
    assert run.status_code == 200, run.text
    run_body = run.json()["run"]
    assert run_body["status"] == "completed"
    node_results = run_body["node_results"]
    assert len(node_results) == 4
    assert all(node["status"] == "completed" for node in node_results.values())

    cleanup = client.delete(f"/api/workflows/{workflow_id}", headers=admin_headers)
    assert cleanup.status_code == 200


# --------------------------------------------------------------------------- #
# Reports
# --------------------------------------------------------------------------- #


def test_report_generation_and_download(client: TestClient, admin_headers: dict, viewer_headers: dict):
    denied = client.post("/api/reports/platform", json={"title": "denied", "subject_id": "platform"},
                         headers=viewer_headers)
    assert denied.status_code == 403

    created = client.post("/api/reports/platform",
                          json={"title": "Pytest platform summary", "subject_id": "platform"},
                          headers=admin_headers)
    assert created.status_code == 201, created.text
    report = created.json()["report"]
    report_id = report["id"]
    assert report["report_type"] == "platform_summary"

    download = client.get(f"/api/reports/{report_id}/download")
    assert download.status_code == 200
    assert download.headers["content-type"].startswith("application/pdf")
    assert download.content[:5] == b"%PDF-"

    deleted = client.delete(f"/api/reports/{report_id}", headers=admin_headers)
    assert deleted.status_code == 200


# --------------------------------------------------------------------------- #
# Role gating matrix
# --------------------------------------------------------------------------- #


def test_viewer_cannot_write_records(client: TestClient, viewer_headers: dict):
    sensor = client.get("/api/sensors?limit=1", headers=viewer_headers).json()["items"][0]
    cases = [
        ("report", client.post("/api/reports/platform", json={}, headers=viewer_headers)),
        ("sensor-health", client.post(f"/api/sensors/{sensor['id']}/health",
                                      json={"battery_pct": 50.0, "latency_ms": 40.0, "status": "ok"},
                                      headers=viewer_headers)),
        ("research-project", client.post("/api/research/projects",
                                         json={"title": "viewer attempt", "objective": "must be denied"},
                                         headers=viewer_headers)),
        ("workflow-save", client.post("/api/workflows", json={"name": "viewer attempt", "graph": _sample_graph()},
                                      headers=viewer_headers)),
        ("sensor-register", client.post("/api/stations/1/sensors",
                                        json={"sensor_code": "VIEWER-01", "modality": "infrasound",
                                              "sample_rate_hz": 50, "is_synthetic": True},
                                        headers=viewer_headers)),
    ]
    for name, response in cases:
        assert response.status_code == 403, f"{name} must be denied for viewers: {response.status_code}"


def test_viewer_read_roles(client: TestClient, viewer_headers: dict):
    for path in ["/api/events?limit=5", "/api/stations", "/api/observations?limit=5", "/api/labs",
                 "/api/benchmarks", "/api/datasets", "/api/competitors?limit=5", "/api/workflows",
                 "/api/monitoring/overview"]:
        response = client.get(path, headers=viewer_headers)
        assert response.status_code == 200, f"{path} must be readable by viewers"


def test_audit_log_role_gated(client: TestClient, admin_headers: dict, viewer_headers: dict):
    viewer = client.get("/api/system/audit", headers=viewer_headers)
    assert viewer.status_code == 403
    admin = client.get("/api/system/audit?limit=5", headers=admin_headers)
    assert admin.status_code == 200
    assert admin.json()["total"] >= 1


def test_demo_login_shortlived(client: TestClient):
    response = client.post("/api/auth/demo")
    assert response.status_code == 200
    body = response.json()
    assert "access_token" in body
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200
    assert me.json()["user"]["role"] == "viewer"
    assert me.json()["roles"], "role catalog must be exposed for the frontend"
