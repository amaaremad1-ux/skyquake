export interface SimulationParameter {
  key: string
  label: string
  unit?: string
  type: string
  default: number | string
  min?: number
  max?: number
  step?: number
  options?: string[]
  group: string
}

export interface SimulationPreset {
  key: string
  name: string
  description: string
  scenario_type: 'meteor' | 'earthquake' | 'background'
  params: Record<string, number | string>
  earthquake?: { magnitude: number; depth_km: number } | null
}

export interface SimulationConfig {
  model_version: string
  provenance: { label: string; note: string }
  scenario_types: string[]
  parameter_count: number
  parameters: SimulationParameter[]
  advanced_defaults: Record<string, number>
  network_presets: Record<string, { count: number; min_km: number; max_km: number }>
  presets: SimulationPreset[]
  capabilities: string[]
  limitations: string[]
}

export interface SimulationStation {
  station_code: string
  name: string
  latitude: number
  longitude: number
  station_kind: string
  modalities: string[]
  sample_rate_hz?: number
  noise_pa?: number
  noise_um_s?: number
  detection_threshold_db?: number
  time_accuracy_ms?: number
  available?: boolean
}

export interface SimulationGroundTruth {
  event_type: string
  latitude: number
  longitude: number
  altitude_km: number | null
  depth_km?: number | null
  utc: string
  time_s?: number
  velocity_km_s?: number
  total_deposited_energy_j?: number
  deposited_energy_to_peak_j?: number
  initial_kinetic_energy_j?: number
  peak_deposition_power_w?: number
  duration_s?: number
  fragmentation_state?: string
  fragmentation_events?: { time_s: number; altitude_km: number; dynamic_pressure_pa: number; velocity_km_s: number; mass_kg: number }[]
  magnitude?: number
  magnitude_type?: string
}

export interface SimulationEstimate {
  latitude: number
  longitude: number
  altitude_km: number | null
  altitude_note?: string
  utc: string
  celerity_m_s?: number
  origin_time_s?: number
}

export interface SimulationUncertainty {
  latitude_std_deg?: number
  longitude_std_deg?: number
  origin_time_std_s?: number
  celerity_std_m_s?: number
  wind_east_std_m_s?: number
  wind_north_std_m_s?: number
  horizontal_sigma_km?: number
  horizontal_95pct_km?: number
  bootstrap_samples?: number
  note?: string
}

export interface SimulationLocalization {
  status: 'estimated' | 'inconclusive' | string
  modality?: string | null
  method?: string
  reason?: string
  estimate?: SimulationEstimate | null
  errors?: {
    latitude_error_deg?: number
    longitude_error_deg?: number
    horizontal_error_km?: number | null
    altitude_error_km?: number | null
    time_error_s?: number
    first_detection_latency_s?: number | null
    rms_arrival_residual_s?: number
  } | null
  uncertainty?: SimulationUncertainty | null
  confidence?: number
  observation_count?: number
  azimuthal_gap_deg?: number
  residuals?: {
    station_code: string
    modality: string
    observed_arrival_s: number
    predicted_arrival_s: number
    residual_s: number
    normalized_residual: number
    sigma_s: number
    snr_db: number
  }[]
  station_contributions?: { station_code: string; modality: string; influence: number }[]
  candidates?: { latitude: number; longitude: number; score: number; celerity_m_s: number }[]
  assumptions?: string[]
  limitations?: string[]
}

export interface SimulationClassification {
  label: string
  confidence: number
  probabilities: Record<string, number>
  evidence: { observation: string; value: string; direction: string; weight: number }[]
  detection_confidence: number
  classification_confidence: number
  data_quality: number
  localization_uncertainty?: SimulationUncertainty | null
  detection_count: number
  station_count: number
  metrics_note: string
  assumptions: string[]
  limitations: string[]
}

export interface SimulationChart {
  kind: string
  title: string
  x_label?: string
  y_label?: string
  z_label?: string
  series?: { name: string; x: (number | string)[]; y: (number | string)[]; kind?: string; color?: string }[]
  x?: (number | string)[]
  y?: (number | string)[]
  z?: number[][]
  station_code?: string
  note?: string
}

export interface SimulationTimelineEvent {
  time_s: number | null
  utc: string
  label: string
  kind: string
  detail: string
}

export interface SimulationResult {
  model_version: string
  provenance: { label: string; note: string; synthetic: boolean }
  scenario: {
    name: string
    type: string
    seed: number
    params: Record<string, number | string>
    composition_defaults?: Record<string, number>
    advanced: Record<string, number>
    parameter_count: number
    earthquake?: { magnitude: number; depth_km: number } | null
  }
  network: {
    preset: string
    stations: SimulationStation[]
    station_count: number
    infrasound_station_count: number
    seismic_station_count: number
  }
  entry?: {
    model_version: string
    status: string
    numerical_warning: boolean
    initial_kinetic_energy_j: number
    ground_truth: SimulationGroundTruth
    trajectory: {
      time_s: number
      altitude_km: number
      velocity_km_s: number
      mass_kg: number
      downrange_km: number
      latitude: number
      longitude: number
      density_kg_m3: number
      drag_power_w: number
      cumulative_energy_j: number
    }[]
    energy_deposition_series: { time_s: number[]; power_w: number[]; cumulative_energy_j: number[] }
    density_consistency: Record<string, unknown>
    assumptions: string[]
    limitations: string[]
  } | null
  ground_truth: SimulationGroundTruth
  infrasound: {
    model_version: string
    mode: string
    source: Record<string, unknown>
    stations: SimulationDetection[]
    best_waveform?: Record<string, unknown> | null
    spectrogram?: SimulationChart | null
    summary: Record<string, number>
    assumptions: string[]
    limitations: string[]
  }
  seismic: {
    model_version: string
    mode: string
    source: Record<string, unknown>
    stations: SimulationDetection[]
    best_waveform?: Record<string, unknown> | null
    summary: Record<string, number>
    assumptions: string[]
    limitations: string[]
  }
  localization: SimulationLocalization
  classification: SimulationClassification
  energy_budget: Record<string, number | null | string>
  charts: SimulationChart[]
  timeline: SimulationTimelineEvent[]
  assumptions: string[]
  limitations: string[]
  units: Record<string, string>
}

export interface SimulationDetection {
  station_code: string
  name: string
  latitude: number
  longitude: number
  station_kind: string
  modalities: string[]
  distance_km?: number
  azimuth_deg?: number
  detected?: boolean
  status?: string
  reason?: string
  snr_db?: number
  predicted_snr_db?: number
  peak_pa?: number
  rms_pa?: number
  noise_pa?: number
  noise_um_s?: number
  dominant_frequency_hz?: number
  picked_arrival_s?: number
  picked_arrival_utc?: string
  picked_p_arrival_s?: number
  picked_p_arrival_utc?: string
  arrival_uncertainty_s?: number
  model_uncertainty_s?: number
  effective_celerity_m_s?: number
  predicted_amplitude_um_s?: number
  p_arrival_s?: number
  s_arrival_s?: number
  surface_arrival_s?: number
  s_minus_p_s?: number
  data_quality?: number
  waveform_preview?: Record<string, unknown>
}

export interface SimulationRunSummary {
  runtime_ms: number
  ground_truth: {
    event_type?: string
    latitude?: number
    longitude?: number
    altitude_km?: number | null
    depth_km?: number | null
    utc?: string
    total_deposited_energy_j?: number
  }
  localization: {
    status?: string
    modality?: string | null
    estimate?: SimulationEstimate | null
    errors?: SimulationLocalization['errors']
    uncertainty?: SimulationUncertainty | null
    confidence?: number
  }
  classification: {
    label?: string
    confidence?: number
    detection_confidence?: number
    data_quality?: number
    probabilities?: Record<string, number>
  }
  detections: {
    infrasound_stations?: number
    infrasound_detected?: number
    seismic_stations?: number
    seismic_detected?: number
  }
  network: {
    preset?: string
    station_count?: number
    infrasound_station_count?: number
    seismic_station_count?: number
  }
  charts: string[]
  timeline_events: number
}

export interface SimulationRun {
  id: number
  run_code: string
  name: string
  scenario_type: string
  seed: number
  config_hash: string
  status: string
  parameters: Record<string, number | string>
  advanced: Record<string, number>
  earthquake?: { magnitude: number; depth_km: number } | null
  summary: SimulationRunSummary
  result?: SimulationResult
  provenance: { label?: string; note?: string; synthetic?: boolean }
  provenance_label?: string
  runtime_ms: number
  engine_version: string
  is_synthetic: boolean
  created_by: string
  created_at: string
}

export interface SimulationRunResponse {
  run_id: number
  run_code: string
  runtime_ms: number
  config_hash: string
  run: SimulationRun
  result: SimulationResult
  source_run_code?: string
}

export interface SimulationCompareRow {
  run_id: number
  run_code: string
  name: string
  scenario_type: string
  seed: number
  created_at: string | null
  event_type?: string
  latitude?: number
  longitude?: number
  altitude_km?: number | null
  deposited_energy_j?: number
  localization_status?: string
  localization_error_km?: number
  localization_time_error_s?: number
  localization_95pct_km?: number
  localization_confidence?: number
  classification?: string
  classification_confidence?: number
  infrasound_detected?: number
  seismic_detected?: number
  runtime_ms?: number
}

export interface ResourceProbe {
  id: number
  resource_key: string
  name: string
  url: string
  reachable: boolean
  status_code: number | null
  content_type: string
  content_bytes: number | null
  latency_ms: number
  access_status: string
  data_available: boolean
  tls_verified: boolean
  detail: Record<string, unknown>
  error: string
  checked_at: string
}

export interface ResourceEntry {
  key: string
  name: string
  provider: string
  category: string
  url: string
  access_status: string
  public_metadata_available: boolean
  observational_data_available: boolean
  integration_role: string
  matching_data_found: boolean
  used_in_platform: string
  limitations: string[]
  verified_notes: string
  latest_probe?: ResourceProbe | null
}

export interface ResourcesPayload {
  items: ResourceEntry[]
  total: number
  approved_count: number
  access_summary: Record<string, number>
  matching_data_found: number
  ingested_observational_datasets: number
  policy: string
  note: string
  probed_resources: number
  latest_probe_at?: string | null
}
