# SKYQUAKE X — Database Schema

> Reference for the 19-table SQLite database.

## 1. Schema Overview

`
Tables:
  users, stations, sensors, sensor_calibrations, sensor_health,
  events, observations, waveforms, evidence, classification_results,
  reviews, datasets, dataset_versions, import_jobs, processing_records,
  experiments, benchmark_runs, competitors, workflows, workflow_runs,
  reports, research_projects, annotations, research_notes,
  failure_records, drift_alerts, audit_logs
`

## 2. Core Tables

### 2.1 users
| Column | Type | Purpose |
| id | int PK | User ID |
| email | string | Login email |
| display_name | string | Display name |
| role | string | administrator, researcher, analyst, reviewer, viewer |
| password_hash | string | PBKDF2-HMAC-SHA256 hash |
| password_salt | string | Salt for hash |
| is_active | bool | Account active flag |

### 2.2 stations
| Column | Type | Purpose |
| id | int PK | Station ID |
| station_code | string | Unique code (e.g., ELFO, IU-ANMO) |
| name | string | Human-readable name |
| network | string | Network affiliation |
| latitude | float | Latitude |
| longitude | float | Longitude |
| station_kind | string | array | single | camera | virtual |
| modalities | JSON list | infrasound, seismic, optical, etc. |
| status | string | active, degraded, offline |
| is_synthetic | bool | Synthetic station flag |
| is_virtual | bool | Virtual sensor flag |

### 2.3 sensors
| Column | Type | Purpose |
| id | int PK | Sensor ID |
| station_id | FK | Parent station |
| sensor_code | string | Sensor code |
| sensor_type | string | infrasound, seismic, optical, satellite, environmental, magnetic, gnss, radar |
| sample_rate_hz | float | Sampling rate |
| frequency_min_hz | float | Lower frequency band |
| frequency_max_hz | float | Upper frequency band |
| calibration_factor | float | Calibration multiplier |
| calibration_uncertainty_pct | float | Calibration uncertainty % |

### 2.4 events
| Column | Type | Purpose |
| id | int PK | Event ID |
| event_code | string | Unique event code (e.g., SYN-2026-001) |
| title | string | Event title |
| event_type | string | Meteor Airburst-like, Earthquake-like, etc. |
| origin_time | datetime | UTC event time |
| latitude | float | Epicenter latitude |
| longitude | float | Epicenter longitude |
| altitude_km | float | Altitude |
| depth_km | float | Depth (for earthquakes) |
| energy_joules | float | Energy release |
| magnitude | float | Magnitude (for earthquakes) |
| is_synthetic | bool | Synthetic event flag |
| review_status | string | unreviewed, needs_review, approved, rejected |

### 2.5 observations
| Column | Type | Purpose |
| id | int PK | Observation ID |
| event_id | FK | Parent event |
| station_id | FK | Parent station |
| sensor_id | FK | Parent sensor |
| observation_uid | string | Unique observation ID |
| modality | string | infrasound, seismic, optical, satellite, environmental, magnetic |
| observed_at | datetime | UTC observation time |
| sampling_rate_hz | float | Sample rate |
| is_synthetic | bool | Synthetic observation flag |

### 2.6 waveforms
| Column | Type | Purpose |
| id | int PK | Waveform ID |
| observation_id | FK | Parent observation |
| file_path | string | Path to immutable CSV file |
| sample_rate_hz | float | Sample rate |
| checksum_sha256 | string | SHA-256 checksum |
| is_immutable | bool | Frozen after creation |

### 2.7 evidence
| Column | Type | Purpose |
| id | int PK | Evidence ID |
| event_id | FK | Parent event |
| hypothesis | string | Meteor Airburst-like, Earthquake-like, etc. |
| direction | string | supports, contradicts, neutral |
| weight | float | Evidence weight [0,1] |
| explanation | text | Human-readable explanation |
| method | string | Rule name |

### 2.8 classification_results
| Column | Type | Purpose |
| id | int PK | Classification result ID |
| event_id | FK | Parent event |
| label | string | Final classification |
| confidence | float | Confidence [0,1] |
| probabilities | JSON | Softmax-style hypothesis weights |
| uncertainty | float | Uncertainty estimate |
| evidence_completeness | float | Completeness score |
| model_version | string | Model version |

### 2.9 research_projects, research_notes, annotations, reviews
| Table | Purpose |
| research_projects | User-created research projects |
| research_notes | Notes within projects |
| annotations | Event/project annotations |
| reviews | Scientific review records |

### 2.10 datasets, dataset_versions, import_jobs
| Table | Purpose |
| datasets | Dataset registry |
| dataset_versions | Versioned dataset copies |
| import_jobs | Data import history |

### 2.11 benchmark_runs, workflow_runs, experiments, failure_records, drift_alerts, audit_logs
| Table | Purpose |
| benchmark_runs | ML benchmark executions |
| workflow_runs | Pipeline executions |
| experiments | Lab experiment records |
| failure_records | Failure/incident log |
| drift_alerts | Drift warnings |
| audit_logs | Audit trail |
