# SKYQUAKE X — Test Report

> Updated: 2026-11-12 · All results measured on this machine

---

## 1. Test Execution Summary

| Suite | Command | Result | Duration |
|---|---|---|---|
| Backend pytest suite | `.\.venv\Scripts\python -m pytest tests -q --ignore=tests/smoke_api.py` | **67 passed** | 58 s |
| End-to-end smoke test | `.\.venv\Scripts\python -m tests.smoke_api` | **29 endpoints, all HTTP 200, exit 0** | ~2 s |
| Frontend production build | `npm run build --prefix frontend` | **PASS** (tsc + vite) | ~1 s |
| Migration round-trip | included in pytest (`test_migrations.py`) | **2 passed** | ~10 s |

## 2. Pytest Suite Composition (67 tests)

### `tests/test_api_core.py` — 31 tests (temp DB, seeded lifespan)

- Health, OpenAPI docs, dashboard counts (75/71/4 events, 101 observations), limitations labeling
- Event filters (`synthetic=false/true`, `event_type`), limit cap (301 → 422), passport + evidence graph, GeoJSON FeatureCollection
- Real observations reject substituted waveforms (HTTP 409, "No stored waveform")
- Labs: catalog = 24, all SYNTHETIC; deterministic run (same seed + params → same numbers, same config hash); unknown key/param rejected; batch sweep; reproduce endpoint
- Signal: deterministic processing, provenance label, PSD + spectrogram arrays, wavelet, cross-correlation
- Fusion: probabilities sum to 1, uncertainty bounds, human-review flag; counterfactual reports changes and recomputes probabilities
- Datasets: Zenodo checksum verify (all match), provenance ledger separates real/synthetic
- Monitoring: overview scope notice, feature-drift diagnostic labeled synthetic (PSI/KS per feature)
- Workflows: validation (DAG order), cycle rejected (422), viewer save denied (403), admin save 201, any-role execute with 4 completed nodes, cleanup
- Reports: viewer denied, admin creates PDF, `%PDF-` header verified, download + delete
- Role matrix: 5 write endpoints denied for viewer; 9 read paths allowed; audit read admin-only; demo token = viewer

### `tests/test_science.py` — 23 tests

- Signal: determinism + config hash, Welch PSD locates tone, band-pass attenuation, gap fill (missing_samples/gap_runs), finite features + detection score in [0,1], chirp cross-correlation recovers |lag| = 2.5 s (scipy sign convention), Ricker CWT shape, quality flags (flatline, saturation)
- Fusion: probabilities sum to 1 (4-decimal rounding), more modalities → lower uncertainty, conflicts surfaced
- Physics: haversine (Ottawa→London ≈ 5,361 km), sea-level density, meteor entry 27× energy scaling for 3× diameter, unphysical input rejected, infrasound travel time = distance/celerity (calm air), wind raises effective celerity and shortens travel time, consistency-check rules run
- Coverage: grid summary keys, ≥1 covered cell near each station, coverage_fraction bounds
- Drift: PSI identical = 0.0, PSI detects shift, drifted feature flagged high while untouched feature stays low, benchmark comparison labeled synthetic

### `tests/test_ml_benchmark.py` — 11 tests (real scikit-learn fits)

- Dataset generation reproducible by seed; one row per event (unique UIDs)
- Temperature scaling normalizes and sharpens; fitted temperature never worsens NLL on its own split
- Normalized entropy and ECE bounds; ECE = 0 for perfect prediction
- Leakage audit: status passed, all four overlap counts zero, label excluded from features, three non-empty splits
- Calibration artifacts: method string, counts sum to n_train, reliability curves, confidence-estimation block with caveat
- Deterministic metrics for identical seeds
- Data class string "SYNTHETIC BENCHMARK — not real-world performance"; explainability keys; model card; `not_evaluated` limitations

### `tests/test_migrations.py` — 2 tests

- `alembic upgrade head` → exactly the 27 metadata tables (no missing/extra); `downgrade base` → only `alembic_version`
- Second upgrade is a no-op (idempotent)

## 3. Smoke Test Coverage (`tests/smoke_api.py`, against the live dev backend)

demo auth · health · dashboard · labs(24) · events · event detail · passport · evidence graph · stations · sensors · sensor health · observations · datasets · dataset verify · competitors(30) · workflows · benchmarks(4) · monitoring overview/history · signal processing · waveform · wavelet · workflow run · fusion run · coverage analyze · research summary · system performance · system limitations · reports — **all 200**.

## 4. How to Run

```powershell
.\.venv\Scripts\python -m pytest tests -q --ignore=tests/smoke_api.py   # full unit/API suite (temp DB; dev data untouched)
.\.venv\Scripts\python -m tests.smoke_api                               # requires backend on :8000
npm run build --prefix frontend                                         # type-check + production build
.\.venv\Scripts\python -m pytest tests/test_migrations.py -q            # migration round-trip alone
```

Notes: the pytest suite sets `DATABASE_URL`/`DATA_DIR` to disposable temp directories before importing the backend, so the development database in `data/` is never mutated. Admin credentials for tests are read from the generated `demo_credentials.txt` in that temp dir.
