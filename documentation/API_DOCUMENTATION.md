# SKYQUAKE X — API Documentation

> Full REST API reference for the SKYQUAKE X backend.

## 1. Base URL
- Development: http://127.0.0.1:8000/api
- Production: (configured at deploy)

## 2. Authentication
All endpoints except /api/auth/ require a Bearer token in the Authorization header.
- POST /auth/login — Email/password login
- POST /auth/demo — Get a demo viewer token (no password)
- GET /auth/me — Current user profile

## 3. System
GET /system/health — Health check
GET /system/dashboard — Mission control dashboard
GET /system/performance — Process memory, request metrics
GET /system/limitations — Scientific limitations

## 4. Events
GET /events — Query events (q, event_type, modality, synthetic, review_status, min_confidence, start, end, sort, limit, offset)
GET /events/{id} — Full detail for a single event
GET /events/{id}/passport — Complete scientific record
GET /events/{id}/evidence-graph — Causal evidence graph
GET /events/geojson — GeoJSON FeatureCollection
POST /events — Create event (write_access)
POST /events/{id}/recompute — Recompute fusion classification
POST /events/{id}/reviews — Add scientific review

## 5. Stations and Sensors
GET /stations — Query stations (q, modality, synthetic, status, include_sensors)
POST /stations — Create station (write_access)
GET /stations/{id} — Station detail with sensors
GET /sensors — Query sensors (station_id, sensor_type, status)
GET /sensors/health — Query sensor health records

## 6. Observations
GET /observations — Query observations (event_id, station_id, modality, synthetic)
GET /observations/{id} — Observation detail with waveform
GET /observations/{id}/waveform — Stored waveform samples
POST /observations/{id}/process — Signal processing (filter, FFT, PSD, STFT, features)
POST /observations/{id}/wavelet — Continuous Wavelet Transform
POST /cross-correlation — Cross-correlate two observations

## 7. Sensor Fusion
GET /fusion/methodology — Fusion model documentation
POST /fusion/run — Evidence fusion on an event
POST /fusion/counterfactual — Recalculate fusion under perturbations

## 8. Laboratories (24 labs)
GET /labs — Lab catalog
GET /labs/{key} — Single lab detail
POST /labs/run — Run a laboratory
GET /experiments — Query experiment records

## 9. Workflows (Visual Pipeline Builder)
GET /workflows — Query saved workflows
GET /workflows/node-types — Node type catalog
POST /workflows/run — Execute a workflow

## 10. Benchmarks
GET /benchmarks — Query benchmark runs
POST /benchmarks — Run a benchmark
POST /benchmarks/{id}/reproduce — Reproduce a benchmark

## 11. Monitoring
GET /monitoring/overview — Latest benchmark + sensor drift
GET /monitoring/benchmark-history — Benchmark history with trend
POST /monitoring/feature-drift — Compare benchmark populations

## 12. Data Connectors
GET /connectors — Data connector status
GET /datasets — Dataset registry with provenance
GET /datasets/provenance-ledger — Dataset provenance ledger

## 13. Research
GET /research/summary — Research projects summary
GET /research/projects — Query research projects

## 14. Reports
GET /reports — Query generated reports
POST /reports — Generate a new report

## 15. Meteor Impact & Multi-Physics Simulation Center

All simulation endpoints live under `/api/simulation-center`. Results are always
provenanced `SYNTHETIC_SIMULATION`; the localization estimator never receives the
simulation ground truth.

- `GET /simulation-center/config` — 24-parameter schema, presets, advanced defaults
- `POST /simulation-center/run` — Run and persist a scenario (`meteor`, `earthquake`, `background`)
- `GET /simulation-center/runs` — List persisted runs (`limit`, `offset`)
- `GET /simulation-center/runs/{id}` — Full stored run and result
- `POST /simulation-center/runs/{id}/reproduce` — Re-run deterministically with the same seed
- `GET /simulation-center/runs/{id}/export` — Download the complete result JSON
- `POST /simulation-center/runs/{id}/report` — Generate a PDF report (`%PDF-`)
- `DELETE /simulation-center/runs/{id}` — Delete a stored run
- `GET /simulation-center/compare?run_ids=1,2` — Compare stored runs
- `GET /simulation-center/resources` — The 13 approved external resources and audit status
- `POST /simulation-center/resources/probe` — Live reachability probe (metadata only)
- `GET /simulation-center/resources/{key}/history` — Probe history for one resource

Runtime writes are stored in the deployment's ephemeral `/tmp` on Vercel; the
bundled SQLite snapshot is copied at cold start and never mutated in place.
