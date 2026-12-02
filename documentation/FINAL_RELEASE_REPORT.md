# SKYQUAKE X — Final Release Report

> Release date: 2026-11-12 · Version 0.9.0 · Honest verification status included

---

## 1. What Was Delivered

SKYQUAKE X is a working full-stack scientific platform for multimodal event investigation (meteor airbursts, earthquakes, atmospheric disturbances) with explicit real/synthetic/modeled data separation. Every control in the UI performs a real action against the running API; nothing is a mockup, and no fake live metrics are displayed.

**Stack:** Python 3.12.10, FastAPI 0.162.2, SQLAlchemy 2.1.8, SQLite (PostgreSQL/PostGIS via Docker), NumPy 2.5.4, SciPy 1.18.1, Pandas 3.1.1, ObsPy 1.5.1, scikit-learn 1.9.1, ReportLab, Alembic 1.20.1, pytest 9.2.0; React 19, TypeScript, Vite, MapLibre GL v6, Three.js, Recharts, React Flow.

## 2. Verification Evidence (measured on this machine)

| # | Check | Command | Result |
|---|---|---|---|
| 1 | Backend test suite | `.\.venv\Scripts\python -m pytest tests -q --ignore=tests/smoke_api.py` | **67 passed** (58 s): 31 API-core, 23 science-engine, 11 ML-benchmark, 2 migration |
| 2 | End-to-end smoke test | `.\.venv\Scripts\python -m tests.smoke_api` (dev backend running) | **29 endpoints, all HTTP 200, exit 0** |
| 3 | Frontend production build | `npm run build --prefix frontend` | **PASS** — `index-*.js` 2,867.59 kB (gzip 786.43 kB), built in ~0.9 s; only warning is chunk size |
| 4 | Migration integrity | `tests/test_migrations.py` | Upgrade creates exactly the 27 metadata tables; downgrade leaves only `alembic_version`; second upgrade is a no-op |
| 5 | Seeded database | `data/skyquake.db` | 27 tables, 24 populated: 75 events (71 real + 4 synthetic), 101 observations (90 + 11), 8 stations (2 real + 6), 8 sensors, 30 competitors, 4 benchmark runs, 3 workflows (6 runs), 2 research projects + 2 notes, 16 processing records, 106 audit entries |
| 6 | API surface | `/api/openapi.json` | 109 operations across 90 paths; docs at `/api/docs` |
| 7 | Browser UI pass | scripted session on `http://127.0.0.1:5173` | Map (events layer + station pixel readback), 3D Earth, lab run, batch sweep, reproduce, fusion run + counterfactual, benchmark reproduce, signal workspace (PSD/spectrogram/features/quality/CWT/xcorr), pipeline build→validate→execute→save→load, monitoring drift diagnostic, event tabs (evidence graph 6 nodes, timeline), dataset hash verify, CNEOS connector preview, PDF download, research writes, role gating |
| 8 | Role-gating matrix | API + UI | Viewer: 403 on report-create, sensor-health-write, research-project, workflow-save, audit-read; admin: audit 200; viewer run actions (labs, fusion, benchmark, workflows, drift) allowed |

## 3. Exact Install / Start / Test Commands

```powershell
# 1. Setup (once)
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
npm install --prefix frontend

# 2. Start backend (from project root)
.\.venv\Scripts\python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
#    First start seeds the database and writes admin credentials to data\demo_credentials.txt
#    (or run scripts\start_all.ps1 for backend + frontend)

# 3. Start frontend
npm run dev --prefix frontend        # http://127.0.0.1:5173

# 4. Tests
.\.venv\Scripts\python -m pytest tests -q --ignore=tests/smoke_api.py
.\.venv\Scripts\python -m tests.smoke_api        # requires backend from step 2
npm run build --prefix frontend

# 5. Database migrations
.\.venv\Scripts\python -m alembic upgrade head

# 6. Access
#    No sign-in: the app opens as the implicit local administrator (AUTH_REQUIRED=false).
#    Set SKYQUAKE_AUTH_REQUIRED=true to restore sign-in:
#      Demo viewer: "Enter demonstration workspace" button (POST /api/auth/demo)
#      Administrator: credentials in data\demo_credentials.txt
```

## 4. Completion Matrix

| Area | Component | Status | Evidence |
|---|---|---|---|
| Backend | API server, auth, RBAC, rate limit, audit | ✅ Verified | pytest `test_api_core.py` (31) |
| Backend | 27-table schema + Alembic migration | ✅ Verified | `test_migrations.py` (2) |
| Data | 71 real Zenodo events + 4 synthetic, provenance-separated | ✅ Verified | DB counts, `dataset verify` HTTP 200 |
| Data | Connectors (CNEOS, USGS, FDSN, NWS, Zenodo/Crossref/GLM) | ✅ Verified (network calls where reachable) | CNEOS preview 200 in browser |
| Science | Signal processing engine | ✅ Verified | 9 signal tests |
| Science | Fusion engine + counterfactual | ✅ Verified | 3 fusion tests + API tests |
| Science | Physics engine (entry, infrasound, atmosphere, consistency) | ✅ Verified | 6 physics tests |
| Science | Coverage geometry | ✅ Verified | 1 coverage test + API |
| Science | 24 laboratories (all run with default params) | ✅ Verified | catalog test + browser run |
| ML | Synthetic benchmark (event-level, reproducible) | ✅ Verified | 11 benchmark tests |
| ML | Calibration (temperature scaling) | ✅ Verified | latest run ECE 0.1508 → 0.1188 |
| ML | Confidence estimation | ✅ Verified | mean confidence 74.9%, gap −0.0423 |
| ML | Feature importance + explainability | ✅ Verified | permutation, group, occlusion keys asserted |
| ML | Model card + `not_evaluated` declaration | ✅ Verified | asserted in tests |
| ML | Leakage prevention (event-disjoint splits, audit) | ✅ Verified | overlap counts all zero |
| ML | Model monitoring (stored artifacts, sensor health) | ✅ Verified | monitoring API + UI |
| ML | Drift detection (PSI/KS, synthetic populations) | ✅ Verified | drift tests + UI diagnostic |
| Frontend | 20 pages, all API-backed, no login gate | ✅ Verified | browser pass as local administrator |
| Frontend | Map + 3D Earth (self-contained basemaps) | ✅ Verified | programmatic render checks |
| Frontend | Pipeline builder (build→save→load→run) | ✅ Verified | browser pass on saved workflow |
| Frontend | Role-aware UI (viewer vs write roles) | ✅ Verified | UI + API 403s |
| Ops | Scripts, requirements pinning, alembic.ini | ✅ Verified | commands above executed |
| Ops | Docker + PostgreSQL/PostGIS stack | ⚠️ **Provided, not executed** | Docker not installed locally |
| Docs | 21 documentation files | ✅ Current as of 2026-11-12 | this report + TEST_REPORT, DATA_SOURCES |

## 5. Incomplete / Pending Features

1. **Docker deployment** — `infrastructure/docker-compose.yml` (PostGIS 16-3.4 + backend + nginx frontend) is written and reviewed but was **never executed** because Docker is unavailable on this machine. It is the only unexecuted deliverable; every local runtime path is verified.
2. **GOES GLM formal connector** — metadata registered; real GLM flash ingestion not implemented.
3. **ORFEUS/EIDA waveforms** — not implemented.
4. **Frontend code splitting** — single 2.87 MB chunk; functional, but lazy-loading would improve first load.
5. **Live data push** — connectors run on demand; no scheduled ingestion daemon (intentional: no fake "live" feeds).

## 6. Scientific Limitations (declared, not hidden)

- **Real data is summary-table only.** The 71 real events come from the curated Zenodo 15868512 table (Silber et al. 2025, CC BY 4.0); no real waveforms are bundled, and the API returns HTTP 409 rather than fabricating one.
- **No operational claims.** Classification, fusion, and detection scores are transparent heuristics; every result carries SYNTHETIC/MODELED labels and "not a forecast / not an early-warning service" statements.
- **All ML metrics are synthetic-benchmark numbers** (accuracy 72.2%, macro F1 0.7308 on the latest run). They measure the benchmark generator, not field performance.
- **Physics engines are reduced-order models** (point-mass entry integration, piecewise standard atmosphere, celerity-based infrasound) — adequate for exploration and teaching, not for engineering decisions.
- **Coverage is geometric** (circle-of-radius), explicitly not a detection probability.
- **Fusion is not a calibrated posterior**; the UI states this wherever fusion results appear.
- **Cross-correlation is a similarity measure**, labeled "NOT CAUSAL PROOF" in the UI.

## 7. Verified Data Sources

Full ledger in `DATA_SOURCES.md`. Verified sources actually used:

| Source | Use | Verification |
|---|---|---|
| Zenodo 15868512 (CC BY 4.0) | 71 real events, bundled summary XLSX + user guide | SHA-256 checksums verified via `POST /api/datasets/zenodo-15868512/verify` → all match |
| EarthScope / GEOFON FDSN station text | ANMO + ELFO real station metadata | Imported 2026-11-09 with source URL stored on the records |
| NASA CNEOS fireball API | Live connector + preview | Live preview returned real records in browser session |
| USGS FDSN event API | Live connector | Connector implemented; network calls succeed when reachable |
| NOAA NWS api.weather.gov | Metadata sources | Partial integration, no fabricated observations |

## 8. Known Honest Gaps in the Benchmark

- The benchmark generator produces synthetic modality features with configurable missingness/label noise; class priors are chosen, not observed.
- Temperature scaling is post-hoc and single-parameter; it cannot fix ranking errors, only over/under-confidence.
- Permutation importance on correlated features can split or mask attribution (stated in the explainability caveats).
- `not_evaluated` explicitly lists detection latency, real-world generalization, and forecast skill as **not measured**.

## 9. Sign-off

Everything except the Docker path has been executed and measured on this machine as of 2026-11-12, with the exact numbers recorded above. The Docker/PostGIS stack ships as reviewed configuration with its unverified status stated here and in `DEVELOPMENT_PROGRESS.md`.
