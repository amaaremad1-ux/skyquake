# SKYQUAKE X

**Scientific Multimodal Geophysical Monitoring & Simulation Platform**

A research-grade platform for investigating physical events — meteor airbursts, earthquakes, atmospheric disturbances, infrasound-generating events — by combining independent observation modalities with transparent uncertainty quantification.

---

## Quick Start

### 1. Start the backend

```powershell
cd e:\sky
# Create and activate a virtual environment, then:
python -m backend.main
```

The API runs at `http://127.0.0.1:8000` (OpenAPI docs at `http://127.0.0.1:8000/api/docs`).

### 2. Start the frontend

```powershell
cd e:\sky\frontend
npm install
npm run dev
```

The app runs at `http://localhost:5173`.

### 3. Access the app

Open the app — **no sign-in is required**. This build ships with authentication bypassed: every session is resolved to the local administrator, and the frontend has no login screen.

To restore token-based sign-in, set `AUTH_REQUIRED=true` (env `SKYQUAKE_AUTH_REQUIRED`) and restart the backend. Accounts are then seeded on first run:
- **Admin:** `admin@skyquake.local` / password in `data/demo_credentials.txt`
- **Demo viewer:** `demo@skyquake.local`
- **Researcher:** `researcher@skyquake.local`

---

## Directory Structure

```
SKYQUAKE/
├── backend/          # FastAPI backend
├── frontend/         # React + TypeScript + Vite frontend
├── scientific_engine/# Signal processing, physics, fusion, coverage
├── simulation_engine/# 24 interactive laboratories
├── data_connectors/  # NASA CNEOS, USGS, EarthScope, Zenodo, NWS
├── machine_learning/ # Benchmarking, drift detection
├── datasets/         # Curated real datasets (Zenodo 15868512)
├── data/             # SQLite database, observations, reports
├── tests/            # Smoke tests
├── documentation/    # Full documentation
```

---

## The Scientific Mission

SKYQUAKE X investigates whether multimodal observations (infrasound + seismic + optical + satellite + environmental + experimental) provide complementary information for:

1. **Meteor airbursts** — atmospheric shock waves + seismic signatures.
2. **Earthquakes** — seismic wave generation and ground motion.
3. **Atmospheric disturbances** — infrasound and environmental coupling.
4. **Unusual geophysical signals** — distinguishing real events from noise and false correlations.

Every result is explicitly labeled as **REAL**, **SYNTHETIC** (generated), or **MODELED** (computed). No unverified hypothesis is presented as established fact.

---

## Key Features

### 24 Interactive Simulation Laboratories
- Meteor Entry Laboratory
- Earthquake Laboratory
- Infrasound Laboratory
- Seismic Laboratory
- Atmospheric Conditions Laboratory
- Optical Observation Laboratory
- Magnetic Observation Laboratory
- Satellite Observation Laboratory
- Environmental Noise Laboratory
- Sensor Network Laboratory
- Signal Processing Laboratory
- Classification Laboratory
- Sensor Calibration Laboratory
- Multi-Event Separation Laboratory
- Signal Quality Laboratory
- Propagation Analysis Laboratory
- Earth Digital Twin Laboratory
- Multimodal Fusion Laboratory
- Benchmark Arena
- Mission Replay Center
- Scenario Composer
- Sensor Failure Injection Laboratory
- Environmental Replay Laboratory
- Parameter Sensitivity Laboratory

### Global Monitoring
- Interactive 2D map (MapLibre)
- 3D Earth (Three.js)
- Event markers with uncertainty regions
- Station coverage analysis
- Sensor status and metadata

### Scientific rigor
- Transparent evidence fusion with explainability
- Uncertainty quantification
- Counterfactual analysis
- Benchmarking with event-level train/test separation
- Data provenance tracking
- Synthetic data clearly labeled

---

## Technology Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy, SQLite |
| Frontend | React 19, TypeScript, Vite 8, MapLibre, Three.js, Recharts |
| Scientific computing | NumPy, SciPy, Pandas, ObsPy, scikit-learn |
| Build tools | npm, vite, Docker (optional) |

---

## Documentation

- `README.md` — this file
- `documentation/ARCHITECTURE.md` — system architecture
- `documentation/SCIENTIFIC_FOUNDATION.md` — scientific mission
- `documentation/SYSTEM_DESIGN.md` — system design
- `documentation/DATABASE_SCHEMA.md` — database schema
- `documentation/API_DOCUMENTATION.md` — API reference
- `documentation/SIGNAL_PROCESSING_METHODS.md` — signal processing docs
- `documentation/SENSOR_FUSION_METHODS.md` — fusion methods
- `documentation/MACHINE_LEARNING_METHODS.md` — ML methods
- `documentation/DATA_SOURCES.md` — external data sources
- `documentation/COMPETITOR_ANALYSIS.md` — competitor intelligence
- `documentation/SCIENTIFIC_LIMITATIONS.md` — limitations
- `documentation/VALIDATION_PROTOCOL.md` — validation strategy
- `documentation/SECURITY.md` — security
- `documentation/INSTALLATION_GUIDE.md` — installation
- `documentation/USER_GUIDE.md` — user guide
- `documentation/TEST_REPORT.md` — test results
- `documentation/PERFORMANCE_REPORT.md` — performance
- `documentation/FINAL_RELEASE_REPORT.md` — final release

---

## License

Research platform. See license file for details.
