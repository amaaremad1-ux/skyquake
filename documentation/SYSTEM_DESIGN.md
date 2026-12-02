# SKYQUAKE X — System Design

> Modular architecture with clear separation of concerns.

## 1. Design Principles

### 1.1 Scientific Responsibility
- Reproducible workflows
- Transparent uncertainty
- Provenance tracking
- No fabricated results

### 1.2 Engineering Quality
- Modular, well-tested code
- Clear interfaces between layers
- Independent deployable components
- Documented APIs

### 1.3 Data Integrity
- Immutable original data
- Checksum-protected synthetic data
- Explicit real/synthetic labeling
- Audit logging

## 2. Module Architecture

SKYQUAKE/
├── backend/              # API + DB + auth
├── frontend/             # UI + 3D visualization
├── scientific_engine/    # Signal processing, physics, fusion, coverage
├── simulation_engine/    # 24 laboratories, scenario generation
├── data_connectors/      # External data APIs
├── machine_learning/     # Benchmarking, drift detection
├── datasets/             # Real curated data
├── documentation/        # Docs
└── tests/               # Automated tests

## 3. Module Responsibilities

### 3.1 Backend (backend/)
- REST API (FastAPI)
- SQLAlchemy ORM models
- Authentication and authorization
- Database migrations (offline)
- Seeding of synthetic and real data

### 3.2 Scientific Engine (scientific_engine/)
- Signal processing (NumPy/SciPy)
- Physical modeling (meteor entry, earthquake, infrasound)
- Sensor fusion rules
- Coverage analysis

### 3.3 Simulation Engine (simulation_engine/)
- 24 laboratory configurations
- Scenario generation
- Sensor failure injection
- Environmental replay
- Reproducible seeds

### 3.4 Data Connectors (data_connectors/)
- NASA CNEOS fireball API
- USGS earthquake catalog
- EarthScope FDSN station
- Zenodo dataset
- NOAA NWS weather

### 3.5 Machine Learning (machine_learning/)
- Event-level synthetic benchmark
- Baseline classifiers (LR, RF, Gradient Boosting)
- Calibration analysis
- Drift detection

### 3.6 Frontend (frontend/)
- React 19 + TypeScript + Vite 8
- MapLibre 2D map
- Three.js 3D globe
- Recharts for scientific visualization
- Canvas/D3 for charts

## 4. Key Architectural Patterns

### 4.1 Layered Architecture
- Each layer has clear responsibilities and interfaces.
- The backend does not know about the UI.
- The scientific engine does not know about the database.

### 4.2 Repository Pattern
- The backend exposes a clean API.
- All data access goes through repository functions.

### 4.3 Pipeline Pattern
- The scientific pipeline is a series of processing stages.
- Each stage has explicit inputs and outputs.

## 5. Data Model Summary

| Entity | Fields of Interest |
| Station | code, name, network, lat, lon, modalities, status |
| Sensor | station, type, sample_rate, frequency range |
| Event | code, title, type, location, time, modalities |
| Observation | event, station, sensor, modality, time, waveform |
| Waveform | observation, samples, checksum, immutable flag |
| Evidence | event, hypothesis, direction, weight |
| ClassificationResult | event, label, confidence, probabilities |

## 6. Performance Considerations

### 6.1 Database
- SQLite WAL mode for concurrent reads.
- Appropriate indexing on geo queries.

### 6.2 Frontend
- Lazy-loaded routes.
- Web Workers for simulation.
- Virtualized tables for large datasets.

### 6.3 Science Engine
- NumPy vectorized operations.
- SciPy optimized filters.
- Cached ML benchmark results.

## 7. Extensibility

### 7.1 Adding a New Data Connector
1. Inherit from ConnectorResult in data_connectors/base.py
2. Implement fetch_* function
3. Register in connector_registry.py
4. Add API endpoint in routers/connectors.py

### 7.2 Adding a New Laboratory
1. Add metadata to simulation_engine/catalog.py
2. Implement handler in appropriate handlers_*.py
3. Register in simulation_engine/labs.py
4. Frontend picks up new lab automatically.

## 8. Testing Strategy

| Level | Approach |
| Unit | Signal processing, physics models, ML metrics |
| Integration | API endpoints with TestClient |
| End-to-end | Smoke tests, benchmark reproduction |

## 9. Known Limitations

- SQLite (not PostgreSQL) in current setup.
- In-process rate limiting (no Redis).
- Frontend prod build has TypeScript compilation issues.
- Docker compose not yet configured.
- 3D Earth is partially implemented.
- Real data connectors may require rate-limit handling.