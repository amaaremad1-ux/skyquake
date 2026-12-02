# SKYQUAKE X — Simulation Models

> Documentation for the physics-based simulation models used in the 24 laboratories.

## 1. Shared Simulation Orchestrator

All laboratories use a shared orchestrator that:
1. Validates parameters against declared schemas.
2. Computes a configuration hash from params + seed.
3. Dispatches to the registered handler.
4. Tags all output with provenance: SYNTHETIC.

### Reproducibility
- Every run records: seed, params, config_hash, model_version.
- Same seed + params = same output.

## 2. Physical Event Labs

### 2.1 Meteor Entry Laboratory
- **Purpose:** Simulate atmospheric entry, deceleration, energy deposition, airburst.
- **Inputs:** entry_mass_kg, entry_velocity_km_s, entry_angle_deg, energy_deposition_kt, atmospheric_profile.
- **Outputs:** Airburst altitude, peak energy time, airburst region, infrasound strength, virtual station observations.
- **Assumptions:** Single non-fragmenting body, isothermal exponential atmosphere (scale height 8 km), constant drag/ablation coefficients.
- **Limitations:** No fragmentation, no meteorite fall location, no exact shock overpressure prediction.

### 2.2 Earthquake Source Laboratory
- **Purpose:** Simulate seismic wave generation and station observations.
- **Inputs:** origin_lat, origin_lon, depth_km, magnitude, time_shift_s, noise_level.
- **Outputs:** Source location, arrival times, waveform changes, noise effects, detection outcomes.
- **Assumptions:** Homogeneous elastic half-space, fixed P/S velocities, simplified attenuation, Gaussian pulse source-time function.
- **Limitations:** No 3D Earth structure, no finite-fault rupture, no site effects.

### 2.3 Infrasound Propagation Laboratory
- **Purpose:** Model infrasound propagation from source to stations.
- **Inputs:** source_lat, source_lon, altitude_km, wind_speed_m_s, wind_dir_deg, freq_hz, distance_km.
- **Outputs:** Arrival times at multiple stations, amplitude attenuation, frequency-dependent absorption.
- **Assumptions:** Effective celerity from sound speed + wind projection, simple exponential absorption, no ducting/shadow zones.
- **Limitations:** No atmospheric refraction, no terrain effects, approximate arrival times only.

### 2.4 Seismic Waveform Laboratory
- **Purpose:** Generate synthetic seismic waveforms at stations.
- **Inputs:** source_lat, source_lon, depth_km, magnitude, station_lat, station_lon, noise_level, duration_s.
- **Outputs:** P-wave arrival time, S-wave arrival time, waveform time series, noise overlay.
- **Assumptions:** Homogeneous half-space, geometric spreading, quality-factor attenuation.
- **Limitations:** No 3D velocity structure, no site amplification.

### 2.5 Atmospheric Conditions Laboratory
- **Purpose:** Provide environmental conditions for propagation modeling.
- **Inputs:** mean_temp_c, wind_speed_m_s, wind_direction_deg, humidity_pct, pressure_hpa.
- **Outputs:** Sound speed estimates, refraction index profiles, wind advection effects.
- **Assumptions:** Standard atmospheric profile approximation.

### 2.6 Optical Observation Laboratory
- **Purpose:** Simulate camera-based optical observations.
- **Inputs:** camera_lat, camera_lon, camera_alt_m, field_of_view_deg, object_alt_km, object_mag, observation_time.
- **Outputs:** Apparent position, magnitude estimate, field of view shadow.
- **Assumptions:** Idealized camera model, no atmospheric extinction.

### 2.7 Magnetic Observation Laboratory
- **Purpose:** Simulate magnetometer observations.
- **Inputs:** sensor_lat, sensor_lon, sensor_alt_m, event_lat, event_lon, event_magnitude, time.
- **Outputs:** Magnetic field perturbation, signal magnitude and direction.
- **Assumptions:** Simplified dipole source model, no real magnetometer response.
- **Limitations:** Magnetic anomalies are NOT direct evidence of meteor origin.

### 2.8 Satellite Observation Laboratory
- **Purpose:** Simulate satellite-based observation metadata.
- **Inputs:** sensor_lat, sensor_lon, instrument_type, observation_time, ground_track.
- **Outputs:** Coverage footprint, observation metadata, instrument status.
- **Assumptions:** Idealized orbital model.

## 3. Signal & Sensor Labs

### 3.1 Environmental Noise Laboratory
- **Purpose:** Simulate environmental interference categories.
- **Inputs:** wind_speed_m_s, temperature_c, industrial_noise_level, category.
- **Outputs:** Noise power spectra, SNR degradation, signal quality score.
- **Categories:** wind, atmospheric background, industrial, other.

### 3.2 Sensor Network Laboratory
- **Purpose:** Show station coverage and network effects.
- **Inputs:** station_count, distribution (random, uniform, clustered), missing_rate.
- **Outputs:** Coverage map, redundancy analysis, missing station count.
- **Assumptions:** Equal nominal sensitivity across stations.

### 3.3 Signal Processing Laboratory
- **Purpose:** Demonstrate filtering, FFT, PSD, STFT.
- **Inputs:** signal_type (impulse, tone, transient), snr_db, noise_level, bandpass_low, bandpass_high, fs.
- **Outputs:** Original vs processed waveform, spectrogram, dominant frequency, SNR, quality score.
- **Assumptions:** Uniform sampling, gap-filled.

### 3.4 Classification Laboratory
- **Purpose:** Demonstrate classification logic and explainability.
- **Inputs:** modality, snr_db, frequency, quality_score, evidence_support, evidence_contradict.
- **Outputs:** Classification label, confidence score, uncertainty estimate, review recommendation.
- **Assumptions:** Transparent rule-based classifier (not a trained ML model).

### 3.5 Sensor Calibration Laboratory
- **Purpose:** Demonstrate calibration and uncertainty.
- **Inputs:** calibration_factor, calibration_uncertainty_pct, sample_rate_hz.
- **Outputs:** Calibration record, uncertainty propagation.
- **Assumptions:** Single-channel calibration.

### 3.6 Multi-Event Separation Laboratory
- **Purpose:** Demonstrate separation of overlapping events.
- **Inputs:** event_count, separation_time, overlap_level, signal_type.
- **Outputs:** Separated event list, ambiguity report.
- **Assumptions:** Simplified separation heuristic.

### 3.7 Signal Quality Laboratory
- **Purpose:** Score signal quality and detect issues.
- **Inputs:** noise_level, gaps_pct, outliers_pct, saturation, duration_s.
- **Outputs:** Quality score [0,100], gap analysis, outlier count, saturation flag.
- **Assumptions:** Heuristic thresholds.

### 3.8 Propagation Analysis Laboratory
- **Purpose:** Analyze arrival-time differences and propagation delays.
- **Inputs:** source_lat, source_lon, stations, freq_hz, wind, temp.
- **Outputs:** Arrival time matrix, slowness estimates, propagation delay analysis.
- **Assumptions:** Simplified arrival-time modeling.

## 4. Intelligence Labs

### 4.1 Earth Digital Twin Laboratory
- **Purpose:** 3D visualization of stations, events, trajectories.
- **Inputs:** event_codes, station_codes, time_range.
- **Outputs:** 3D globe with layers, event trajectories, uncertainty regions.
- **Assumptions:** Visualization only; no exact 3D propagation paths unless model supports them.

### 4.2 Multimodal Fusion Laboratory
- **Purpose:** Combine modalities and show ablation.
- **Inputs:** modality_set, event_id.
- **Outputs:** Modality summaries, fusion classification, ablation comparison, evidence supporting/contradicting.
- **Assumptions:** Decision-level fusion rule-based engine.

### 4.3 Benchmark Arena Laboratory
- **Purpose:** Run benchmark comparisons across modalities.
- **Inputs:** seed, n_events, test_size, missing_modality_rate, label_noise_rate.
- **Outputs:** Precision/Recall/F1 per modality, confusion matrix, calibration metrics, ablation study.
- **Assumptions:** Synthetic event-level benchmark (not real-world performance).

### 4.4 Mission Replay Center
- **Purpose:** Replay historical event timelines.
- **Inputs:** event_codes, time_start, time_end.
- **Outputs:** Timeline view, observation playback, station status over time.
- **Assumptions:** Pre-recorded event archive.

## 5. Advanced Experiment Labs

### 5.1 Scenario Composer
- **Purpose:** Compose custom scenarios combining multiple labs.
- **Inputs:** lab_sequence, parameters.
- **Outputs:** Composed scenario results, execution history.
- **Assumptions:** Linear composition of labs.

### 5.2 Sensor Failure Injection Laboratory
- **Purpose:** Measure impact of sensor failures.
- **Inputs:** failure_types (missing, downtime, clock_offset, calibration_error, noise_increase, sampling_problem), failure_probabilities.
- **Outputs:** Detection score change, classification label change, uncertainty change.
- **Assumptions:** Synthetic scenario with injected failures.

### 5.3 Environmental Replay Laboratory
- **Purpose:** Replay events under different environmental conditions.
- **Inputs:** environmental_parameters, event_code.
- **Outputs:** Detection with current environment, detection with modified environment, sensitivity metrics.
- **Assumptions:** Simplified atmospheric model.

### 5.4 Parameter Sensitivity and Automated Stress Testing
- **Purpose:** Test parameter ranges and find failure modes.
- **Inputs:** parameters_to_vary, ranges, n_samples.
- **Outputs:** Sensitivity plots, failure atlas, optimal parameter ranges.
- **Assumptions:** Statistical sampling of parameter space.

## 6. Scientific Status Key

| Status | Meaning |
| experimental | Model not validated; research in progress |
| illustrative | Teaching model; not operational |
| baseline | Simple but well-understood method |
| validated | Tested against reference data |
| production | Proven for operational use |

All SKYQUAKE models are either experimental or illustrative. No model is presented as production.
