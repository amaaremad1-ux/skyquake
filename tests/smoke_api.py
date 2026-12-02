"""End-to-end API smoke test used during development.

Run with: .\\.venv\\Scripts\\python -m tests.smoke_api
"""
from __future__ import annotations

from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


def show(label: str, response, detail=None):
    body = response.json() if response.headers.get("content-type", "").startswith("application/json") else response.text[:200]
    extra = detail(body) if detail and response.status_code == 200 else ""
    print(f"{label:42s} {response.status_code} {extra}")
    return body


def main() -> None:
    demo = client.post("/api/auth/demo")
    print("demo", demo.status_code)
    token = demo.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    show("health", client.get("/api/system/health"), lambda b: b["status"])
    show("dashboard", client.get("/api/system/dashboard"), lambda b: list(b.keys())[:5])
    show("labs", client.get("/api/labs"), lambda b: len(b["items"]))
    show("events", client.get("/api/events?limit=5", headers=headers), lambda b: len(b["items"]))
    show("event detail", client.get("/api/events/3", headers=headers), lambda b: b["event"]["event_code"])
    show("event passport", client.get("/api/events/3/passport", headers=headers), lambda b: len(b["observations"]))
    show("evidence graph", client.get("/api/events/3/evidence-graph", headers=headers), lambda b: (len(b["nodes"]), len(b["edges"])))
    show("stations", client.get("/api/stations", headers=headers), lambda b: len(b["items"]))
    show("sensors", client.get("/api/sensors", headers=headers), lambda b: len(b["items"]))
    show("sensor health", client.get("/api/sensors/health", headers=headers), lambda b: len(b["items"]))
    show("observations", client.get("/api/observations?limit=200", headers=headers), lambda b: len(b["items"]))
    observations = client.get("/api/observations?limit=200", headers=headers).json()["items"]
    synthetic = [o for o in observations if o.get("has_waveform")]
    show("datasets", client.get("/api/datasets", headers=headers), lambda b: len(b["items"]))
    show("dataset verify", client.post("/api/datasets/zenodo-15868512/verify", headers=headers), lambda b: b["all_match"])
    show("competitors", client.get("/api/competitors?limit=50", headers=headers), lambda b: len(b["items"]))
    show("workflows", client.get("/api/workflows", headers=headers), lambda b: len(b["items"]))
    show("benchmarks", client.get("/api/benchmarks", headers=headers), lambda b: len(b["items"]))
    show("monitoring overview", client.get("/api/monitoring/overview", headers=headers), lambda b: b["benchmark_runs"])
    show("monitoring history", client.get("/api/monitoring/benchmark-history", headers=headers), lambda b: len(b["history"]))

    if synthetic:
        observation_id = synthetic[0]["id"]
        show(
            "signal processing",
            client.post(
                f"/api/observations/{observation_id}/process",
                headers=headers,
                json={
                    "observation_id": observation_id,
                    "detrend": "linear",
                    "demean": True,
                    "bandpass": True,
                    "low_cut_hz": 0.2,
                    "high_cut_hz": 8.0,
                    "window": "hann",
                    "nperseg": 512,
                },
            ),
            lambda b: b["result"]["features"]["snr_db"],
        )
        show(
            "waveform",
            client.get(f"/api/observations/{observation_id}/waveform", headers=headers),
            lambda b: len(b["amplitude"]),
        )
        show(
            "wavelet",
            client.post(
                f"/api/observations/{observation_id}/wavelet",
                headers=headers,
                json={"observation_id": observation_id, "wavelet": "ricker", "min_frequency_hz": 0.2, "max_frequency_hz": 8.0, "n_frequencies": 24},
            ),
            lambda b: len(b["frequencies_hz"]),
        )
        show(
            "workflow run",
            client.post("/api/workflows/1/run", headers=headers, json={"input_observation_id": observation_id, "seed": 42}),
            lambda b: b["run"]["status"],
        )

    show("fusion run", client.post("/api/fusion/run", headers=headers, json={"event_id": 1, "include_ablation": True}), lambda b: b["fusion"]["classification"]["label"])
    show(
        "coverage analyze",
        client.post(
            "/api/coverage/analyze",
            headers=headers,
            json={"grid_step_deg": 10, "sensing_radius_km": 2500, "include_virtual": True, "proposed_sites": []},
        ),
        lambda b: b["coverage"]["summary"]["coverage_fraction"],
    )
    show("research summary", client.get("/api/research/summary", headers=headers), lambda b: b["projects"])
    show("system performance", client.get("/api/system/performance", headers=headers), lambda b: b["process"]["rss_mb"])
    show("system limitations", client.get("/api/system/limitations"), lambda b: len(b["scientific"]))
    show("reports", client.get("/api/reports", headers=headers), lambda b: len(b["items"]))


if __name__ == "__main__":
    main()
