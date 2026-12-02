# SKYQUAKE X

**Multimodal geophysical observatory and meteor-impact simulation platform.**

SKYQUAKE X combines curated meteor observations, infrasound and seismic signal
processing, evidence fusion, virtual sensor networks and a numerical
meteor-entry simulator in a single research workspace. It is built as a
FastAPI backend plus a React single-page application, and ships with 24
independent Simulation Labs and a unified Meteor Impact & Multi-Physics
Simulation Center.

> **Research software.** SKYQUAKE X is not an operational early-warning system.
> Simulation results are synthetic and are labeled as such everywhere.

---

## Table of contents

- [Overview](#overview)
- [Objectives](#objectives)
- [Feature highlights](#feature-highlights)
- [Meteor Impact & Multi-Physics Simulation Center](#meteor-impact--multi-physics-simulation-center)
- [Architecture](#architecture)
- [Technology stack](#technology-stack)
- [Repository layout](#repository-layout)
- [Data provenance and external resources](#data-provenance-and-external-resources)
- [Bundled data inventory](#bundled-data-inventory)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [API overview](#api-overview)
- [Testing](#testing)
- [Deployment](#deployment)
- [Security notes](#security-notes)
- [Scientific honesty and limitations](#scientific-honesty-and-limitations)
- [Documentation](#documentation)
- [Data attribution](#data-attribution)
- [نظرة عامة بالعربية](#نظرة-عامة-بالعربية)

---

## Overview

SKYQUAKE X explores how heterogeneous geophysical observations can be combined
to characterize atmospheric and seismic events. The platform keeps three kinds
of data strictly separated:

1. **Real observations** — curated published meteor events and their summary
   observations (Zenodo 15868512, Silber et al. 2025).
2. **Model-derived results** — fusion scores, classifications, localizations
   and signal products computed from observations.
3. **Synthetic simulations** — numerical meteor-entry scenarios, virtual
   station networks and generated waveforms.

Every record carries an explicit provenance label so that real measurements,
model outputs and simulations are never confused.

## Objectives

- Provide a reproducible, auditable workspace for multimodal event analysis.
- Preserve real published data without fabricating missing waveforms or fills.
- Make the physics of meteor entry, fragmentation, infrasound and seismic
  coupling inspectable through numerical simulation.
- Demonstrate a complete signal-to-decision pipeline: simulation → virtual
  network → detection → independent localization → classification → report.
- Keep every existing laboratory, dataset and API behavior intact while adding
  new capabilities additively.

## Feature highlights

| Area | Capabilities |
|---|---|
| **Events** | Search and filter 75 events, passport view, evidence graph, timeline, reviews, GeoJSON export |
| **Observations** | Summary observations, waveform retrieval, filtering, FFT/PSD/STFT, wavelet transform, cross-correlation |
| **Stations & sensors** | Station registry, sensor health, coverage analysis |
| **Evidence fusion** | Transparent multimodal fusion with counterfactual analysis and methodology documentation |
| **Signal workspace** | Interactive processing of stored waveforms with quality flags |
| **24 Simulation Labs** | Independent laboratories covering entry physics, infrasound, seismic, fusion, coverage and more |
| **Meteor Center** | 24-parameter numerical scenarios, 3D Earth mission control, 12 engine-generated charts, independent localization and exportable PDF/JSON reports |
| **Benchmarks & ML** | Synthetic multimodal benchmark, calibration, leakage audit, permutation importance, model monitoring |
| **Pipelines** | Visual workflow builder backed by a real execution engine |
| **Operations** | Reports, datasets and provenance ledger, connectors, competitors, research workspace, system monitor |
| **Provenance** | `REAL_OBSERVATION`, `MODEL_DERIVED`, `SYNTHETIC_SIMULATION`, `REFERENCE_ONLY` enforced throughout |

## Meteor Impact & Multi-Physics Simulation Center

The Meteor Center (`/simulation`) is a mission-control workspace driven entirely
by numerical simulation output.

- **24 validated scenario parameters** in seven groups: geometry, body,
  entry, atmosphere, fragmentation, energy and network.
- **Entry physics**: RK4 integration of drag, gravity, ablation and
  fragmentation. Ground truth (impact/airburst point, altitude, deposited
  energy, peak power) is derived from the simulated trajectory — never
  hard-coded.
- **Virtual station networks**: regional (10 stations, 150–1800 km) and dense
  local (9 stations, 40–550 km) presets with deterministic seeded geometry.
- **Infrasound**: arrival-time model with wind terms, waveform and spectrogram
  synthesis, detection thresholds and pick uncertainties.
- **Seismic**: gated airburst/earthquake source models, P/S arrivals and
  magnitude diagnostics.
- **Independent localization**: the estimator receives only station
  coordinates, picked arrivals and pick uncertainties. Ground truth is
  structurally absent from its signature; errors are attached afterwards by a
  separate evaluation function.
- **Honest uncertainty**: explicit model floors (15 km / 60 s for infrasound,
  2 km / 0.5 s for seismic) prevent overconfident 95 % radii.
- **Classification**: meteor airburst vs earthquake vs background noise, with
  detection confidence and classification confidence reported separately.
- **Exports**: full JSON result and a multi-page PDF report.

Example verified run (regional preset, seed 42): 28.58 km horizontal error,
59.0 s origin-time error, 47.1 km 95 % radius, classification confidence 0.992.

## Architecture

```text
┌──────────────────────────────────────────────────────────────┐
│                    React 19 + TypeScript SPA                 │
│  Dashboard · 3D Earth · Meteor Center · Geo Map · Events     │
│  Signals · Sensors · Fusion · Labs · Pipelines · Benchmarks  │
│  Monitoring · Competitors · Datasets · Connectors · Reports  │
└──────────────────────────────┬───────────────────────────────┘
                               │ REST /api/*
┌──────────────────────────────▼───────────────────────────────┐
│                     FastAPI application                       │
│  Routers: events, observations, stations, fusion, labs,      │
│  workflows, benchmarks, monitoring, datasets, connectors,    │
│  reports, research, competitors, coverage, system, auth,     │
│  simulation-center                                           │
├──────────────────────────────────────────────────────────────┤
│  Scientific engines        Simulation engines                 │
│  signal processing         meteor entry / ablation            │
│  fusion / coverage         infrasound / seismic               │
│  ML benchmark              localization / classification      │
├──────────────────────────────────────────────────────────────┤
│  SQLAlchemy models · SQLite (dev) · PostgreSQL/PostGIS ready  │
│  Alembic migrations · provenance ledger · audit log           │
└──────────────────────────────────────────────────────────────┘
```

The production Vercel deployment runs the backend as **one FastAPI function**
(`app.py`) that serves `/api/*` and the compiled SPA from `frontend/dist`.

## Technology stack

| Layer | Technologies |
|---|---|
| Backend | Python 3.12, FastAPI, Starlette, Pydantic v2, SQLAlchemy 2, Alembic |
| Science | NumPy, SciPy, pandas, scikit-learn, ObsPy, ReportLab |
| Database | SQLite (WAL) for local development; PostgreSQL + PostGIS via Docker |
| Frontend | React 19, TypeScript, Vite, React Router |
| Visualization | Three.js (3D Earth), MapLibre GL (maps), Recharts, React Flow, custom SVG charts |
| Styling | Hand-written CSS design system, Inter + JetBrains Mono |
| Deployment | Vercel (FastAPI function + static SPA), Docker Compose for self-hosting |
| Testing | pytest, TestClient, Alembic round-trip tests, oxlint, `tsc -b` |

## Repository layout

| Path | Purpose |
|---|---|
| `app.py` | Vercel entrypoint; prepares `/tmp` runtime and imports the FastAPI app |
| `backend/` | FastAPI application: routers, models, schemas, seeding, security, reporting |
| `backend/routers/` | 17 routers including `simulation_center.py` |
| `simulation_engine/` | Physics and simulation engines, including `meteor_center/` |
| `scientific_engine/` | Signal processing, fusion, coverage and physics helpers |
| `machine_learning/` | Synthetic benchmark, calibration, explainability, drift |
| `data_connectors/` | Approved-resource metadata/reachability connectors |
| `data/` | Runtime SQLite DB, waveform CSV files, generated report PDFs |
| `datasets/zenodo_15868512/` | Bundled curated meteor tables and user guide (CC BY 4.0) |
| `migrations/` | Alembic revisions (additive; no destructive resets) |
| `frontend/` | React SPA source (Vite); builds to `frontend/dist` |
| `tests/` | 77 backend tests covering APIs, science, ML, migrations and simulation |
| `documentation/` | Architecture, API, scientific methods, limitations and reports |
| `scripts/` | Setup, start, migration, test and snapshot helpers |
| `infrastructure/` | Dockerfiles, nginx config and Docker Compose (PostGIS) |
| `vercel.json` | Vercel build and function configuration |

## Data provenance and external resources

Thirteen external resources are whitelisted as reference sources. The registry
lives in `simulation_engine/meteor_center/resources.py` and exposes live
reachability probes in the UI.

| # | Resource | Integration role |
|---|---|---|
| 1 | NASA Giovanni (GES DISC) | Reference only |
| 2 | NASA Hydrology Time Series | Reference only |
| 3 | NASA AppEEARS / LP DAAC | Public product metadata |
| 4 | NOAA Climate Data Online | Credential blocked |
| 5 | NASA SeaWiFS report (NTRS) | Public document reference |
| 6 | KNMI Climate Explorer | Credential blocked / reference |
| 7 | Statistical trend-detection article (Medium) | Reference only |
| 8 | Statistical significance guide (Statsig) | Reference only |
| 9 | CSA RADARSAT Constellation Mission | Public metadata |
| 10 | GEO.ca | Metadata reference |
| 11 | CSA SWOT | Credential blocked / reference |
| 12 | CSA Ecosystem Monitoring from Space | Reference only |
| 13 | CSA SAR Python tutorial (GitHub) | Public code reference |

A separate **approved primary dataset**, Zenodo 15868512 (curated Southwestern
Ontario meteor events, Silber et al. 2025, CC BY 4.0), supplies the 71 real
curated meteor events bundled with the platform.

**Strict rules enforced by the project:**

- No external dataset is presented as SKYQUAKE-generated.
- No generated waveform is presented as a real measurement.
- When no matching data can be retrieved without credentials, the corresponding
  section is left unchanged and the resource is marked blocked.
- Probe results are `REAL_OBSERVATION` only at the reachability/metadata level;
  no observational dataset is ingested from the 13 reference resources.

## Bundled data inventory

Counts in the bundled database (`data/skyquake.db`) as shipped:

| Entity | Count |
|---|---|
| Events | 75 (71 real curated + 4 synthetic) |
| Observations | 101 (90 real summary + 11 synthetic) |
| Waveforms | 10 (all synthetic, SHA-256 checksummed) |
| Reports | 5 PDF |
| Stations / sensors | 8 / 8 |
| Simulation Labs | 24 |
| Simulation runs | 5 (`SYNTHETIC_SIMULATION`) |
| External-resource probes | 17 |
| Datasets | 8 |
| Benchmark runs | 5 |

Real events carry summary-table metadata only. No raw waveforms are bundled for
them, and the API returns **HTTP 409** rather than fabricating a waveform.

## Quick start

### Prerequisites

- Python 3.12
- Node.js 20+ (verified with Node 24)
- npm

### Install

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
npm install --prefix frontend
```

### Run the backend

```powershell
.\.venv\Scripts\python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

- API docs: <http://127.0.0.1:8000/api/docs>
- OpenAPI: <http://127.0.0.1:8000/api/openapi.json>

On first start the app seeds the database and writes generated demo credentials
to `data/demo_credentials.txt` (git-ignored).

### Run the frontend (development)

```powershell
npm run dev --prefix frontend
```

Vite serves the SPA at <http://127.0.0.1:5173> and proxies API calls to the
backend.

### Build the SPA

```powershell
npm run build --prefix frontend
```

The backend serves `frontend/dist` automatically when it exists, so a production
build can be exercised locally with a single backend process.

## Configuration

Configuration is read from environment variables or a local `.env` file
(never commit it). Common settings:

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `sqlite:///.../data/skyquake.db` | SQLAlchemy database URL |
| `DATA_DIR` | `data/` | Writable data directory |
| `ENVIRONMENT` | `development` | Runtime environment label |
| `AUTH_REQUIRED` | `false` | Set `true` to require bearer-token sign-in |
| `SECRET_KEY` | generated locally | Token signing key; required for durable auth |
| `AUTO_SEED` | `true` | Seed reference data on first start |
| `CORS_ORIGINS` | localhost origins | Comma-separated allowed origins |
| `LOG_LEVEL` | `INFO` | Logging level |

## API overview

The API exposes **121 operations across 101 paths**; the interactive reference
is at `/api/docs`.

Selected endpoints:

```text
GET    /api/system/health
GET    /api/system/dashboard
GET    /api/events
GET    /api/events/{id}/passport
GET    /api/events/{id}/evidence-graph
GET    /api/events/geojson
GET    /api/observations/{id}/waveform
POST   /api/observations/{id}/process
GET    /api/stations
GET    /api/labs
POST   /api/labs/run
POST   /api/fusion/run
GET    /api/benchmarks
GET    /api/monitoring/overview
GET    /api/datasets
GET    /api/reports
POST   /api/reports/event/{id}
GET    /api/simulation-center/config
POST   /api/simulation-center/run
GET    /api/simulation-center/runs
POST   /api/simulation-center/runs/{id}/reproduce
POST   /api/simulation-center/runs/{id}/report
GET    /api/simulation-center/runs/{id}/export
GET    /api/simulation-center/resources
POST   /api/simulation-center/resources/probe
```

## Testing

```powershell
.\.venv\Scripts\python -m pytest -q
```

Verified result: **77 passed**. The suite covers:

- system health, events, filters, passports, evidence graphs
- observations, HTTP 409 for real observations without waveforms
- report generation, PDF signatures, cross-correlation
- role gating and security
- benchmarks, ML calibration/leakage audit, science engines
- simulation determinism, estimator independence, uncertainty floors, the
  13-resource registry and the full simulation API lifecycle
- Alembic upgrade/downgrade round-trip and idempotency

Frontend quality gates:

```powershell
npm run build --prefix frontend   # tsc -b && vite build
npm run lint --prefix frontend    # oxlint
```

## Deployment

### Vercel (single function)

`vercel.json` builds the SPA and runs the FastAPI app as one function:

```json
{
  "buildCommand": "npm ci --prefix frontend && npm run build --prefix frontend",
  "functions": { "app.py": { "maxDuration": 300, "memory": 2048 } }
}
```

At cold start `app.py` copies `data/skyquake_snapshot.db` into `/tmp/skyquake`
and rewrites stored absolute paths, because Vercel's filesystem is read-only
outside `/tmp`.

**Important:** runtime writes on Vercel are ephemeral and per instance. Durable
multi-instance operation requires PostgreSQL and object storage.

### Docker

`infrastructure/` contains Dockerfiles, an nginx configuration and a Compose
file with PostgreSQL/PostGIS. The stack is provided but has not been verified in
every environment; see `documentation/INSTALLATION_GUIDE.md`.

## Security notes

- **Authentication is bypassed by default** (`AUTH_REQUIRED=false`): requests
  without a token act as the local administrator and no login screen is shown.
  Set `AUTH_REQUIRED=true` and a strong `SECRET_KEY` before any real deployment.
- `data/demo_credentials.txt`, `data/.local_secret`, `.env` files, API keys and
  private keys are excluded by `.gitignore` and are **not** part of this
  repository.
- The bundled database contains seeded demo accounts with **PBKDF2 password
  hashes only** — no plaintext passwords or API tokens.
- All write endpoints are role-gated; destructive simulation deletion is
  restricted to the owning run.
- Never commit real credentials or observation data that you are not licensed
  to redistribute.

## Scientific honesty and limitations

- Real events carry **summary metadata only**; raw waveforms are not bundled and
  are never fabricated.
- All machine-learning metrics are measured on **synthetic benchmarks**; no
  real-world performance is claimed.
- Fusion, classification and detection scores are transparent heuristics, not
  validated operational classifiers.
- Simulation outputs are `SYNTHETIC_SIMULATION` and are not reconstructions of
  real events.
- Credentialed sources (AppEEARS task data, NASA GES DISC/Giovanni data, NOAA
  CDO, KNMI, SWOT) remain blocked by account requirements.
- Docker/PostGIS operation is documented but not guaranteed in this snapshot.

## Documentation

Detailed material lives in `documentation/`:

- `ARCHITECTURE.md`, `SYSTEM_DESIGN.md`, `DATABASE_SCHEMA.md`
- `API_DOCUMENTATION.md`
- `SCIENTIFIC_FOUNDATION.md`, `SIMULATION_MODELS.md`
- `SIGNAL_PROCESSING_METHODS.md`, `SENSOR_FUSION_METHODS.md`
- `MACHINE_LEARNING_METHODS.md`, `VALIDATION_PROTOCOL.md`
- `SCIENTIFIC_LIMITATIONS.md`, `SECURITY.md`
- `DEVELOPMENT_PROGRESS.md`, `TEST_REPORT.md`, `PERFORMANCE_REPORT.md`
- `VERCEL_DEPLOYMENT.md`, `INSTALLATION_GUIDE.md`, `USER_GUIDE.md`

## Data attribution

The bundled curated meteor dataset is:

> Silber, E. A., et al. (2025). *Curated Southwestern Ontario meteor events
> with optical and infrasound observations.* Zenodo.
> DOI: [10.5281/zenodo.15868512](https://doi.org/10.5281/zenodo.15868512)
> License: CC BY 4.0.

The 71 real events derived from this dataset retain their DOI, license and table
checksums in the provenance metadata. No open-source license is declared for the
SKYQUAKE X source code unless the repository owner adds one.

---

## نظرة عامة بالعربية

**SKYQUAKE X** منصة بحثية متكاملة لمراقبة الأحداث الجيوفيزيائية ومحاكاة اصطدام
النيزك. تجمع بين بيانات نيزكية حقيقية منشورة (Zenodo 15868512)، ومعالجة إشارات
الأشعة تحت الصوتية والزلازل، ودمج الأدلة، وشبكات استشعار افتراضية، ومحاكي عددي
لدخول النيزك في الغلاف الجوي.

- **الخلفية:** FastAPI + SQLAlchemy + SQLite/PostgreSQL.
- **الواجهة:** React 19 + TypeScript + Vite + Three.js + MapLibre.
- **المختبرات:** 24 مختبر محاكاة مستقلًا محفوظًا كما هو.
- **مركز النيزك:** 24 معامل سيناريو، فيزياء دخول عددية، شبكة استشعار افتراضية،
  تحديد موقع مستقل لا يرى الحقيقة الأرضية، تقارير PDF/JSON، ومشاهد ثلاثية الأبعاد.
- **الشفافية:** كل سجل موسوم بـ `REAL_OBSERVATION` أو `MODEL_DERIVED` أو
  `SYNTHETIC_SIMULATION` أو `REFERENCE_ONLY`. لا يتم تلفيق بيانات أو ادعاء تكامل
  غير موجود.

يُشغَّل المشروع محليًا وفق قسم [Quick start](#quick-start)، وتُشغَّل الاختبارات عبر
`pytest` (النتيجة الموثقة: 77 اختبارًا ناجحًا).

---

**Status:** verified research build · **Version:** 0.9.0 · **Production:** [skyquake-x.vercel.app](https://skyquake-x.vercel.app)
