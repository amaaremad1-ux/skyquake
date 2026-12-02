export type Role = 'administrator' | 'researcher' | 'analyst' | 'reviewer' | 'viewer'

export interface User {
  id: number
  email: string
  display_name: string
  role: Role
  is_active: boolean
  created_at?: string
}

export interface AuthResponse {
  access_token: string
  token_type: string
  expires_in_minutes: number
  user: User
  notice: string
}

export interface Paginated<T> {
  items: T[]
  total: number
  limit?: number
  offset?: number
  facets?: {
    event_types?: { value: string; count: number }[]
    has_real?: boolean
  }
}

export interface EventSummary {
  id: number
  event_code: string
  title: string
  event_type: string
  status: string
  origin_time: string
  latitude: number | null
  longitude: number | null
  altitude_km: number | null
  depth_km: number | null
  energy_joules: number | null
  magnitude: number | null
  summary: string
  modalities: string[]
  detection_score: number
  classification_confidence: number
  data_quality: number
  uncertainty: number
  review_status: string
  is_synthetic: boolean
  source: string
  source_url: string
  provenance: Record<string, unknown>
  created_at: string
  observation_count?: number
  real_observation_count?: number
  synthetic_observation_count?: number
  provenance_label?: string
}

export interface WaveformRef {
  id: number
  observation_id: number
  file_format: string
  n_samples: number
  sample_rate_hz: number
  checksum_sha256: string
  is_immutable: boolean
}

export interface Observation {
  id: number
  observation_uid: string
  event_id: number | null
  event_code?: string | null
  event_title?: string | null
  station_id: number | null
  station_code?: string | null
  station_name?: string | null
  station_latitude?: number | null
  station_longitude?: number | null
  sensor_id: number | null
  sensor_code?: string | null
  sensor_type?: string | null
  modality: string
  observed_at: string
  start_time: string
  end_time: string
  sampling_rate_hz: number
  duration_s: number
  amplitude: number
  amplitude_unit: string
  dominant_frequency_hz: number
  snr_db: number
  quality_score: number
  detection_score: number
  direction_deg: number | null
  apparent_velocity_m_s: number | null
  is_synthetic: boolean
  provenance: Record<string, unknown>
  metadata_json: Record<string, unknown>
  processing_status: string
  created_at: string
  waveform?: WaveformRef | null
  has_waveform?: boolean
  provenance_label?: string
}

export interface Station {
  id: number
  station_code: string
  name: string
  network: string
  latitude: number
  longitude: number
  elevation_m: number
  country: string
  station_kind: string
  modalities: string[]
  status: string
  operator: string
  time_accuracy_ms: number
  is_synthetic: boolean
  is_virtual: boolean
  description: string
  metadata_json: Record<string, unknown>
  created_at: string
  sensors?: Sensor[]
  sensor_count?: number
  observation_count?: number
  provenance_label?: string
}

export interface Sensor {
  id: number
  station_id: number
  station_code?: string
  station_name?: string
  latitude?: number
  longitude?: number
  sensor_code: string
  sensor_type: string
  manufacturer: string
  model: string
  sample_rate_hz: number
  units: string
  frequency_min_hz: number
  frequency_max_hz: number
  calibration_factor: number
  calibration_uncertainty_pct: number
  calibration_date: string | null
  status: string
  is_synthetic: boolean
  metadata_json: Record<string, unknown>
  created_at: string
}

export interface SensorHealth {
  id: number
  sensor_id: number
  sensor_code?: string | null
  sensor_type?: string | null
  station_id?: number | null
  recorded_at: string
  status: string
  battery_pct: number | null
  temperature_c: number | null
  clock_offset_ms: number
  data_loss_pct: number
  latency_ms: number
  message: string
}

export interface LabParam {
  key: string
  label: string
  default: number | string | boolean
  unit?: string
  description?: string
  type: 'number' | 'integer' | 'boolean' | 'select' | 'text'
  min?: number
  max?: number
  step?: number
  options?: string[]
}

export interface LabDefinition {
  id: number
  key: string
  title: string
  category: string
  icon: string
  tagline: string
  description: string
  modalities: string[]
  scientific_status: string
  presets: { name: string; params: Record<string, unknown> }[]
  params: LabParam[]
  provenance: string
}

export interface LabChartSeries {
  name: string
  x: (number | string)[]
  y: (number | string)[]
  kind?: string
  color?: string
}

export interface LabChart {
  kind: string
  title: string
  x_label?: string
  y_label?: string
  series?: LabChartSeries[]
  x?: (number | string)[]
  y?: (number | string)[]
  z?: number[][]
  note?: string
  options?: Record<string, unknown>
}

export interface LabTable {
  title: string
  columns: string[]
  rows: unknown[][]
  note?: string
}

export interface LabMetric {
  label: string
  value: number | string
  unit?: string
  note?: string
}

export interface LabResult {
  lab_key: string
  status: string
  provenance: { label: string; note: string; synthetic: boolean }
  seed: number
  config_hash: string
  parameters: Record<string, unknown>
  metrics: LabMetric[]
  charts: LabChart[]
  tables: LabTable[]
  payload: Record<string, unknown>
  interpretation: string[]
  limitations: string[]
  runtime_ms?: number
}

export interface Experiment {
  id: number
  experiment_code: string
  lab_key: string
  name: string
  seed: number
  config_hash: string
  status: string
  config: { params?: Record<string, unknown>; seed?: number }
  results?: LabResult
  is_synthetic: boolean
  duration_ms: number
  created_by: string
  created_at: string
}

export interface WorkflowNode {
  id: string
  type: string
  label?: string
  config?: Record<string, unknown>
}

export interface WorkflowEdge {
  source: string
  target: string
}

export interface WorkflowGraph {
  nodes: WorkflowNode[]
  edges: WorkflowEdge[]
}

export interface Workflow {
  id: number
  workflow_code: string
  name: string
  description: string
  version: number
  graph: WorkflowGraph
  created_by: string
  created_at: string
  updated_at: string
  node_count?: number
  edge_count?: number
}

export interface WorkflowRun {
  id: number
  workflow_id: number | null
  status: string
  graph_snapshot: WorkflowGraph
  node_results: Record<string, Record<string, unknown>>
  error: string
  started_at: string
  finished_at: string | null
}

export interface BenchmarkHeadline {
  dataset_events: number | null
  primary_model: string | null
  macro_f1: number | null
  accuracy: number | null
  experiments: number
}

export interface BenchmarkRun {
  id: number
  run_code: string
  name: string
  seed: number
  status: string
  synthetic: boolean
  config: Record<string, unknown>
  dataset_hash: string
  created_at: string
  headline?: BenchmarkHeadline
  metrics?: Record<string, any>
}

export interface DatasetVersion {
  id: number
  dataset_id: number
  version: string
  checksum_sha256: string
  size_bytes: number
  row_count: number
  imported_at: string
  metadata_json: Record<string, unknown>
}

export interface Dataset {
  id: number
  slug: string
  name: string
  source: string
  dataset_type: string
  description: string
  license: string
  url: string
  citation: string
  is_synthetic: boolean
  status: string
  access_notes: string
  created_at: string
  versions: DatasetVersion[]
  version_count: number
  provenance_label: string
}

export interface Competitor {
  id: number
  slug: string
  name: string
  acronym: string
  category: string
  country_or_scope: string
  scientific_purpose: string
  capabilities: string[]
  modalities: string[]
  observation_methods: string[]
  coverage: string
  data_architecture: string
  data_availability: string
  public_api: boolean
  api_notes: string
  publications: string[]
  documented_limitations: string[]
  operational_challenges: string[]
  strengths: string[]
  lessons: string[]
  integration_opportunities: string[]
  relationships: string
  official_url: string
  references: { title?: string; url?: string; note?: string }[] | string[]
  research_status: string
  last_verified: string
}

export interface Connector {
  key: string
  name: string
  category: string
  data_type: string
  real_data: boolean
  import_supported: boolean
  import_kind: string
  requires_network: boolean
  license: string
  documentation: string
  endpoint: string
  parameters: {
    key: string
    type: string
    default: unknown
    min?: number
    max?: number
    options?: string[]
  }[]
  description: string
  limitations: string[]
  last_job: Record<string, unknown> | null
}

export interface ResearchProject {
  id: number
  title: string
  objective: string
  status: string
  owner: string
  linked_event_codes: string[]
  created_at: string
  note_count: number
  annotation_count: number
  linked_event_count: number
}

export interface ResearchNote {
  id: number
  project_id: number | null
  title: string
  body: string
  author: string
  created_at: string
}

export interface Annotation {
  id: number
  event_id: number | null
  project_id: number | null
  author: string
  kind: string
  text: string
  created_at: string
}

export interface Report {
  id: number
  title: string
  report_type: string
  subject_id: string
  file_path: string
  format: string
  summary: Record<string, unknown>
  created_by: string
  created_at: string
  file_exists?: boolean
}

export interface FusionResult {
  model_version: string
  event_code: string
  classification: {
    label: string
    raw_top_label: string
    confidence: number
    probabilities: Record<string, number>
    uncertainty: number
    evidence_completeness: number
    review_reasons: string[]
    requires_human_review: boolean
  }
  detection: { detection_score: number; interpretation: string }
  data_quality: number
  modalities_present: string[]
  modality_summaries: {
    modality: string
    count: number
    median_snr_db: number
    max_snr_db: number
    median_quality: number
    median_frequency_hz: number | null
    transient_fraction: number
    synthetic: boolean
  }[]
  evidence: {
    supports: FusionEvidenceItem[]
    contradicts: FusionEvidenceItem[]
    neutral: FusionEvidenceItem[]
  }
  conflicts: { type?: string; message?: string; observations?: string[] }[]
  timeline: {
    first_observation: string
    last_observation: string
    observations: {
      observation_uid: string
      modality: string
      observed_at: string
      station_code: string | null
      time_delay_s: number
      quality_score: number
      is_synthetic: boolean
    }[]
  }
  ablation: {
    modalities: string[]
    label: string
    confidence: number
    uncertainty: number
    evidence_completeness: number
    observation_count: number
  }[]
  missing_modalities: string[]
  assumptions: string[]
  limitations: string[]
  observation_count: number
  event: { id: number; event_code: string; title: string; is_synthetic: boolean; provenance: string }
  provenance: { label: string; mixed: boolean; note: string }
}

export interface FusionEvidenceItem {
  hypothesis: string
  direction: string
  weight: number
  explanation: string
  caveat?: string
  modality: string
  model_version: string
  method: string
}

export interface EvidenceGraphNode {
  id: string
  type: string
  position: { x: number; y: number }
  data: Record<string, unknown>
}

export interface EvidenceGraph {
  nodes: EvidenceGraphNode[]
  edges: { id: string; source: string; target: string; label: string }[]
  legend: Record<string, string>
  note: string
}

export interface DashboardData {
  counts: Record<string, number>
  provenance: Record<string, string | number>
  modalities: { modality: string; total: number; real: number; synthetic: number }[]
  event_types: { event_type: string; count: number }[]
  classification_labels: { label: string; count: number }[]
  recent_events: EventSummary[]
  review_queue: EventSummary[]
  latest_benchmark: Record<string, any> | null
  honesty: Record<string, unknown>
}

export interface MonitoringOverview {
  latest_benchmark: Record<string, any> | null
  model_card: Record<string, any> | null
  leakage_audit: Record<string, any> | null
  calibration: Record<string, any> | null
  sensor_drift: {
    open_alerts: number
    critical: number
    warning: number
    alerts: Record<string, any>[]
    method: string
  }
  benchmark_runs: number
  notice: string
}

export interface DashboardPerformance {
  process: { pid: number; rss_mb: number; cpu_percent: number; threads: number; uptime_s?: number }
  host: Record<string, number | string | null>
  storage: Record<string, number | string>
  request_metrics: { requests: number; errors: number; average_ms: number; p95_ms: number; by_path?: Record<string, unknown>[] }
  database: Record<string, number | string>
  measured: boolean | string
  note: string
}
