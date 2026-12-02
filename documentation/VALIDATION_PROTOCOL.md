# SKYQUAKE X — Validation and Verification Protocol

> How scientific results are validated and verified in the SKYQUAKE platform.

## 1. Validation Philosophy

SKYQUAKE X follows scientific validation standards:
- Reproducibility: Every experiment uses fixed seeds and recorded configurations.
- Transparency: Results include assumptions, limitations, and provenance.
- No fabrication: Synthetic data is never presented as real.
- Honest reporting: Failed tests and limitations are documented, not hidden.

## 2. Signal Processing Validation

### 2.1 Numerical Reference Tests
- Impulse response verification vs. known analytical solutions.
- Pure tone generation and FFT validation.
- Band-pass filtering with known cutoff frequencies.
- PSD normalization tests.

### 2.2 Unit Tests
- All functions validate input shapes and ranges.
- Nyquist validation for filters.
- NaN handling and gap detection.

## 3. Physical Model Validation

### 3.1 Meteor Entry
- Simplified trajectory validated against textbook meteor ablation equations.
- Energy deposition uses parameterized equations.
- Limitations documented in SIMULATION_MODELS.md.

### 3.2 Earthquakes
- Travel-time calculations verified against known velocity models.
- Geometric spreading and attenuation are simplified.

### 3.3 Infrasound
- Celerity approximations validated against standard atmospheric sound speeds.
- Absorption parameters are heuristic scaling factors.

## 4. Benchmark Validation

### 4.1 Event-Level Separation
- No event's records appear in both training and testing.
- Fixed seeds ensure repeatability.
- Leakage audit included with every benchmark run.

### 4.2 Ablation Studies
- Compare single-modality vs. multimodal performance.
- Report incremental contribution honestly.
- No claim that adding modalities always improves results.

### 4.3 Calibration
- ECE, Brier score, confidence-accuracy gap reported.
- Calibrated metrics separated from uncalibrated metrics.

## 5. Counterfactual and Sensitivity Analysis

### 5.1 Counterfactual Tests
- Remove a modality and measure output change.
- Add clock offset and measure association conflict.
- Increase noise and measure SNR degradation.

### 5.2 Parameter Sensitivity
- Vary key parameters across ranges.
- Generate sensitivity plots.
- Identify failure modes.

## 6. Reproducibility Standards

| Experiment Type | Reproducibility Requirement |
| Physical lab | Fixed seed, params, config hash |
| Benchmark | Fixed seed, n_events, test_size, missing_modality_rate |
| Workflow | Graph snapshot, input data, seed |
| Lab experiment | Lab key, params, seed, config hash |

All experiments record: seed, parameters, config hash, model version, and timestamp.

## 7. Provenance Criteria

For every result:
- Source data recorded (real or synthetic).
- Processing configuration stored.
- Model version documented.
- Assumptions listed.
- Limitations stated.

## 8. Data Provenance Chain

Source Data -> Validation -> Signal Processing -> Feature Extraction -> Classification -> Evidence Graph -> Scientific Review -> Final Report

Every step is recorded in the database.
