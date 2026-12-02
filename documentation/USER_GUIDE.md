# SKYQUAKE X — User Guide

> How to use the SKYQUAKE X platform.

---

## 1. Opening the App (Authentication Bypassed)

1. Open the application at `http://localhost:5173`.
2. The dashboard loads immediately as **Local Administrator** (role `administrator`). There is no login screen and no email verification step.

This build sets `AUTH_REQUIRED=false` by default: requests without a bearer token are resolved to the local administrator account. The header shows the active identity, and write controls (register sensor, generate report, run laboratory, etc.) are enabled.

To restore sign-in, set `AUTH_REQUIRED=true` (env `SKYQUAKE_AUTH_REQUIRED`) and restart the backend. The login and demo endpoints remain available in that mode; accounts are seeded on first run into `data/demo_credentials.txt`:
- **Admin:** `admin@skyquake.local`
- **Demo Viewer:** `demo@skyquake.local`
- **Researcher:** `researcher@skyquake.local`

---

## 2. Dashboard (Mission Control)

The dashboard shows:

| Widget | What it shows |
|---|---|
| Events | Total events (real + synthetic) |
| Observations | Total observations, real vs synthetic |
| Stations | Total stations, real metadata vs synthetic |
| Laboratories | 24 labs + stored experiments |
| Benchmark runs | ML benchmark executions |
| Provenance ledger | Real vs synthetic catalog composition |
| Quick launch | Links to labs, signal workspace, fusion, competitors |

---

## 3. Global Map (Menu: Global Monitoring)

The interactive 2D map shows:

- **Events** — plotted as markers, colored by real (green) or synthetic (amber).
- **Stations** — plotted as markers with geographic coordinates.
- **Filtering** — by mode (real/synthetic), modality, event type, search.
- **Layer controls** — toggle station visibility, filters.
- **Event selection** — click an event to see details.

---

## 4. Event Explorer (Menu: Event Explorer)

The event database provides:

- **Search** — by title, code, type, or modality.
- **Filtering** — by event type, synthetic/real, review status.
- **Sorting** — by newest, oldest, confidence, uncertainty, quality.
- **Pagination** — page through results.
- **Event detail** — click any event to see:
  - Full details (title, time, location, modalities)
  - Observation list (real vs synthetic)
  - Evidence items
  - Classification (label, confidence, uncertainty)
  - Review status
  - Provenance information

### Registering a New Event

1. Click "Register a synthetic candidate event" (researcher/admin only).
2. Enter event code, title, type, origin time, coordinates, summary.
3. Optionally upload waveform files.
4. The event is stored with explicit `is_synthetic: true` labeling.

---

## 5. Signal Workspace (Menu: Signal Workspace)

The signal workspace provides:

- **Waveform viewing** — original unprocessed signal.
- **Processing controls** — detrend, demean, bandpass, FFT, PSD, STFT, CWT.
- **Parameter panels** — cutoff frequencies, window type, segment length.
- **Output panels** — feature table with SNR, quality, spectral features.
- **Cross-correlation** — correlate two observations and view lag.

---

## 6. Sensor Network (Menu: Sensor Network)

- **Station management** — view, add, edit, delete stations.
- **Sensor configuration** — view and manage sensors per station.
- **Calibration records** — view calibration factors and uncertainties.
- **Sensor health** — view status, battery, clock offset, data loss.

---

## 7. Simulation Universe (Menu: 24 Laboratories)

The Simulation Universe provides 24 interactive labs:

### Categories

- **Physical Event Labs** — Meteor Entry, Earthquake, Infrasound, Seismic, etc.
- **Signal & Sensor Labs** — Environmental Noise, Sensor Network, Signal Processing, etc.
- **Intelligence Labs** — Earth Digital Twin, Multimodal Fusion, Benchmark Arena, Mission Replay.
- **Advanced Experiment Labs** — Scenario Composer, Sensor Failure Injection, Environmental Replay, Parameter Sensitivity.

### Using a Laboratory

1. Select a lab from the catalog.
2. Adjust parameters (sliders, dropdowns).
3. Click "Run Lab".
4. View results: charts, metrics, data tables.
5. Reproduce: use "Reproduce Experiment" to rerun with same seed + params.

---

## 8. Visual Pipeline Builder (Menu: Pipelines)

The visual workflow editor allows drag-and-drop connection of nodes:

- **Node types:** Dataset Input, Waveform Input, Filter, FFT, PSD, Features, Fusion, Review Gate, etc.
- **Connections:** Drag from output port to input port.
- **Execution:** Click "Run Workflow".
- **History:** View previous runs and their outputs.
- **Save/Load:** Save workflows for future use.

---

## 9. Competitor Intelligence (Menu: Competitor Intelligence)

- **Dashboard:** Overview of the 30 systems.
- **Search:** Search by system name or keyword.
- **Comparison matrix:** Side-by-side comparison.
- **Sensor modality comparison:** Optical, radar, seismic, infrasound.
- **Geographic coverage:** Comparison by region.

---

## 10. Benchmark Arena (Menu: Benchmark Arena)

- **Run benchmarks:** Configure events, seeds, missing modality rate.
- **View results:** Precision, recall, F1, confusion matrix, calibration.
- **Compare models:** Logistic regression, random forest, gradient boosting, majority baseline.
- **Reproduce:** Rerun a benchmark with the same seed.

---

## 11. Research Center (Menu: Research Center)

- **Projects:** Create and manage research projects.
- **Notes:** Add notes to projects.
- **Annotations:** Annotate events with research comments.
- **Reviews:** Scientific review workflow for events.

---

## 12. Settings (Menu: Settings)

- **Identity:** Read-only; shows the implicit local administrator while authentication is bypassed.
- **Demo credentials:** Retained for `AUTH_REQUIRED=true` mode; unused by the UI while bypassed.
- **Data:** Import and manage datasets.
- **System:** View performance, logs, and limitations.

---

## 13. Reports (Menu: Reports)

- **Generate reports:** Select title and subject (event, workflow, benchmark).
- **Export:** PDF and CSV formats.
- **Content:** Actual results from the platform, not placeholders.
