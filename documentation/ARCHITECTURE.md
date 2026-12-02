
## Layer Architecture

`
[Frontend React/Vite] --> [API Client] --> [FastAPI Backend] --> [Science Kernel] --> [Simulation Engine] --> [SQLite Data]
`

## Key Design Decisions

### 1. Monorepo
A single repository simplifies cross-cutting concerns. Shared contracts live in frontend/src/lib/types.ts and are mirrored in backend/schemas.py.

### 2. SQLite for Development, PostgreSQL for Production
SQLite is used in development for zero-configuration deployment. The ORM is interchangeable; postgresql+psycopg can be substituted via database_url.

### 3. Explicit Data Provenance
Every record carries is_synthetic flags. Real datasets (e.g., Zenodo 15868512) are imported as curated summary tables with checksums. No synthetic waveform is silently substituted for a real observation.

### 4. Transparent Fusion
Sensor fusion uses rule-based evidence weights rather than a black-box classifier. Every classification emits supporting/opposing evidence, uncertainty, and assumptions.

### 5. Synthetic-First Simulation
The 24 laboratories generate reproducible synthetic scenarios with explicit provenance labels. No synthetic waveform is presented as real data.

### 6. Event-Level Train/Test Separation
Machine-learning benchmarks split at the event level. No time windows or modality records from the same event appear in both training and testing sets.

## Data Flow

Sensor Data (CSV/JSON/CTEO files) -> Data Import (immutable storage, checksums) -> Validation (timestamp, sampling rate, gaps, outliers) -> Signal Preprocessing (detrend, filter, resample) -> Feature Extraction -> Event Detection -> Temporal Alignment & Propagation -> Sensor Fusion (evidence-based) -> Classification + Uncertainty -> Evidence Graph -> Scientific Review -> Final Report

## Database Schema Overview (27 Tables)

| Category | Tables |
|---|---|
| Authentication | users |
| Stations & Sensors | stations, sensors, sensor_calibrations, sensor_health |
| Events & Observations | events, observations, waveforms |
| Analysis Results | evidence, classification_results, reviews, processing_records, experiments |
| Datasets & Provenance | datasets, dataset_versions, import_jobs |
| Research & Reports | research_projects, research_notes, annotations, reports |
| Monitoring & Ops | benchmark_runs, drift_alerts, failure_records, audit_logs, workflows, workflow_runs |
| Competitor research | competitors |

## API Surface

| Prefix | Router | Purpose |
|---|---|---|
| /api/auth | auth | Login, demo, token refresh |
| /api/system | system | Health, dashboard, performance, limitations |
| /api/events | events | Event CRUD, filtering, sorting, pagination |
| /api/stations | stations | Station management, sensor config |
| /api/observations | observations | Observation CRUD, waveform, processing, cross-correlation |
| /api/fusion | fusion | Evidence fusion, ablation, counterfactual |
| /api/labs | labs | Lab catalog, run single experiments |
| /api/pipelines | workflows | Visual workflow builder, execution |
| /api/benchmarks | benchmarks | Benchmark runs, metrics, reproduction |
| /api/monitoring | monitoring | Benchmark history, drift watch |
| /api/connectors | connectors | Data connector status |
| /api/datasets | datasets | Provenance ledger |
| /api/competitors | competitors | 30-system intelligence |
| /api/research | research | Projects, notes, annotations, reviews |
| /api/reports | reports | Report generation |

## Deployment

- Development: Python virtual environment + npm run dev
- Production: Uvicorn/Gunicorn + Nginx reverse proxy, PostgreSQL, static file serving
- Docker: docker compose up -d (not yet configured; pending)

## Security Architecture

- Password hashing: PBKDF2-HMAC-SHA256
- Session: HMAC-signed JWT tokens (HS256)
- Rate limiting: fixed-window (in-process, production should use Redis)
- RBAC: administrator, researcher, analyst, reviewer, viewer
- CORS: configurable allow-list
- Security headers: X-Content-Type-Options, X-Frame-Options, Referrer-Policy, Permissions-Policy
- Secrets: environment variables or data/.local_secret
