import { useMemo, useState } from 'react'
import {
  Activity,
  CheckCircle2,
  Gauge,
  Map as MapIcon,
  Plus,
  Radio,
  RefreshCw,
  ShieldAlert,
  Wrench,
} from 'lucide-react'
import { api } from '../lib/api'
import type { Sensor, SensorHealth, Station } from '../lib/types'
import { formatDate, formatInt, formatNumber, formatPercent, titleCase } from '../lib/format'
import { useAuth } from '../context/AuthContext'
import {
  Alert,
  Badge,
  Button,
  Card,
  DataTable,
  ErrorBox,
  Field,
  JsonBlock,
  KeyValue,
  Loading,
  Modal,
  PageHeader,
  ProgressBar,
  Select,
  SourceBadge,
  StatCard,
  Tabs,
  useAsync,
} from '../components/ui'
import { LineSeriesChart } from '../components/charts'

interface StationList {
  items: Station[]
  total: number
  counts: { real_metadata: number; synthetic: number; active: number }
  note: string
}

interface HealthList {
  items: SensorHealth[]
  total: number
  note: string
}

interface SensorDetail {
  sensor: Sensor
  health: SensorHealth[]
  calibrations: Record<string, any>[]
}

interface CoverageResponse {
  coverage: {
    cells: { latitude: number; longitude: number; station_count_within_radius: number; nearest_station_km: number; modalities_covering: string[]; covered: boolean }[]
    summary: Record<string, any>
  }
  stations: Record<string, any>[]
  note: string
}

interface DriftAlert {
  id: number
  sensor_id: number | null
  metric: string
  baseline_value: number
  current_value: number
  z_score: number
  severity: string
  message: string
  acknowledged: boolean
  created_at: string
}

const TABS = [
  { key: 'network', label: 'Network inventory' },
  { key: 'health', label: 'Health & calibration' },
  { key: 'incidents', label: 'Incidents & drift' },
  { key: 'coverage', label: 'Coverage geometry' },
]

export function SensorsPage() {
  const { canWrite } = useAuth()
  const stations = useAsync<StationList>(() => api.get('/stations?include_sensors=true'))
  const sensors = useAsync<{ items: Sensor[]; total: number }>(() => api.get('/sensors'))
  const health = useAsync<HealthList>(() => api.get('/sensors/health?limit=400'))
  const failures = useAsync<{ items: Record<string, any>[]; total: number; notice: string }>(() => api.get('/operations/failures'))
  const drift = useAsync<{ items: DriftAlert[]; total: number }>(() => api.get('/operations/drift'))
  const [tab, setTab] = useState('network')
  const [modality, setModality] = useState('')
  const [provenance, setProvenance] = useState('')
  const [search, setSearch] = useState('')
  const [selectedSensorId, setSelectedSensorId] = useState<number | null>(null)
  const [healthOpen, setHealthOpen] = useState(false)
  const [calibrationOpen, setCalibrationOpen] = useState(false)
  const [sensorOpen, setSensorOpen] = useState(false)
  const [busy, setBusy] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [healthForm, setHealthForm] = useState({
    status: 'ok',
    battery_pct: '100',
    temperature_c: '21',
    clock_offset_ms: '0',
    data_loss_pct: '0',
    latency_ms: '40',
    message: 'Manual health observation',
  })
  const [calibrationForm, setCalibrationForm] = useState({ factor: '1.0', uncertainty_pct: '2.0', reference: 'manual calibration entry', notes: '' })
  const [sensorForm, setSensorForm] = useState({
    station_id: '',
    sensor_code: '',
    sensor_type: 'infrasound',
    manufacturer: 'SKYQUAKE synthetic development sensor',
    model: 'dev-model',
    sample_rate_hz: '20',
    units: 'Pa',
    frequency_min_hz: '0.02',
    frequency_max_hz: '10',
  })
  const [coverageForm, setCoverageForm] = useState({ grid_step_deg: 15, sensing_radius_km: 2500, include_virtual: true })
  const [coverage, setCoverage] = useState<CoverageResponse | null>(null)

  const sensorList = sensors.data?.items ?? []
  const stationList = stations.data?.items ?? []
  const selectedSensor = sensorList.find((item) => item.id === selectedSensorId) ?? sensorList[0] ?? null
  const detail = useAsync<SensorDetail>(
    () => (selectedSensor ? api.get(`/sensors/${selectedSensor.id}`) : Promise.resolve(null as unknown as SensorDetail)),
    [selectedSensor?.id],
  )

  const filteredStations = useMemo(
    () =>
      stationList.filter((station) => {
        if (modality && !station.modalities.includes(modality)) return false
        if (provenance === 'real' && station.is_synthetic) return false
        if (provenance === 'synthetic' && !station.is_synthetic) return false
        if (search.trim()) {
          const needle = search.trim().toLowerCase()
          if (!`${station.station_code} ${station.name} ${station.operator} ${station.country}`.toLowerCase().includes(needle)) return false
        }
        return true
      }),
    [stationList, modality, provenance, search],
  )

  const openAlerts = (drift.data?.items ?? []).filter((item) => !item.acknowledged)
  const healthSeries = useMemo(() => {
    const rows = [...(detail.data?.health ?? [])].reverse()
    return {
      clock: rows.map((row, index) => ({ x: index + 1, y: row.clock_offset_ms })),
      latency: rows.map((row, index) => ({ x: index + 1, y: row.latency_ms })),
      loss: rows.map((row, index) => ({ x: index + 1, y: row.data_loss_pct })),
    }
  }, [detail.data])

  const runAction = async (key: string, action: () => Promise<unknown>, message: string) => {
    setBusy(key)
    setActionError(null)
    setNotice(null)
    try {
      await action()
      setNotice(message)
    } catch (error) {
      setActionError(error instanceof Error ? error.message : String(error))
    } finally {
      setBusy(null)
    }
  }

  const recordHealth = async () => {
    if (!selectedSensor) return
    await runAction(
      'health',
      async () => {
        await api.post(`/sensors/${selectedSensor.id}/health`, {
          status: healthForm.status,
          battery_pct: healthForm.battery_pct ? Number(healthForm.battery_pct) : null,
          temperature_c: healthForm.temperature_c ? Number(healthForm.temperature_c) : null,
          clock_offset_ms: Number(healthForm.clock_offset_ms),
          data_loss_pct: Number(healthForm.data_loss_pct),
          latency_ms: Number(healthForm.latency_ms),
          message: healthForm.message,
        })
        setHealthOpen(false)
        health.reload()
        sensors.reload()
        detail.reload()
      },
      'Measured health record stored. Seeded demonstration health series remain labeled synthetic where applicable.',
    )
  }

  const submitCalibration = async () => {
    if (!selectedSensor) return
    await runAction(
      'calibration',
      async () => {
        await api.post(`/sensors/${selectedSensor.id}/calibrations`, {
          factor: Number(calibrationForm.factor),
          uncertainty_pct: Number(calibrationForm.uncertainty_pct),
          reference: calibrationForm.reference,
          notes: calibrationForm.notes,
        })
        setCalibrationOpen(false)
        sensors.reload()
        detail.reload()
      },
      `Calibration recorded for ${selectedSensor.sensor_code}. The sensor calibration factor was updated.`,
    )
  }

  const createSensor = async () => {
    if (!sensorForm.station_id) {
      setActionError('Select a station first.')
      return
    }
    await runAction(
      'sensor',
      async () => {
        await api.post(`/stations/${sensorForm.station_id}/sensors`, {
          station_id: Number(sensorForm.station_id),
          sensor_code: sensorForm.sensor_code,
          sensor_type: sensorForm.sensor_type,
          manufacturer: sensorForm.manufacturer,
          model: sensorForm.model,
          sample_rate_hz: Number(sensorForm.sample_rate_hz),
          units: sensorForm.units,
          frequency_min_hz: Number(sensorForm.frequency_min_hz),
          frequency_max_hz: Number(sensorForm.frequency_max_hz),
          is_synthetic: true,
          metadata_json: { label: 'SYNTHETIC', note: 'Analyst-created development sensor record.' },
        })
        setSensorOpen(false)
        sensors.reload()
        stations.reload()
      },
      'Synthetic sensor record created. It is labeled SYNTHETIC and does not represent deployed hardware.',
    )
  }

  const evaluateDrift = async () => {
    await runAction(
      'drift',
      async () => {
        await api.post('/operations/drift/evaluate')
        drift.reload()
      },
      'Measured sensor-health series evaluated. Alerts are created only from stored health records.',
    )
  }

  const acknowledgeAlert = async (alertId: number) => {
    await runAction(
      `ack-${alertId}`,
      async () => {
        await api.post(`/operations/drift/${alertId}/acknowledge`)
        drift.reload()
      },
      'Drift alert acknowledged. The underlying record is preserved.',
    )
  }

  const analyzeCoverage = async () => {
    await runAction(
      'coverage',
      async () => {
        const response = await api.post<CoverageResponse>('/coverage/analyze', coverageForm)
        setCoverage(response)
      },
      'Geometric coverage computed from stored station coordinates. This is a distance model, not a probability of detection.',
    )
  }

  if (stations.loading || sensors.loading) return <Loading label="Loading sensor network…" />
  if (stations.error) return <ErrorBox error={stations.error} onRetry={stations.reload} />
  if (sensors.error) return <ErrorBox error={sensors.error} onRetry={sensors.reload} />

  const summary = coverage?.coverage.summary
  const uncovered = (coverage?.coverage.cells ?? []).filter((cell) => !cell.covered).slice(0, 18)

  return (
    <>
      <PageHeader
        eyebrow="Sensor network"
        title="Instruments & operations"
        subtitle="Station metadata, measured health records, calibration history, failure modes and geometric coverage. Real station metadata never implies raw data ingestion."
        actions={
          <>
            <Button variant="secondary" onClick={evaluateDrift} loading={busy === 'drift'} title="Evaluate stored health series for drift">
              <RefreshCw size={14} /> Evaluate drift
            </Button>
            {canWrite ? (
              <Button onClick={() => setSensorOpen(true)}><Plus size={14} /> Register sensor</Button>
            ) : (
              <Button disabled title="Viewer role cannot create sensors"><Plus size={14} /> Register sensor</Button>
            )}
          </>
        }
      />

      {!canWrite && (
        <div style={{ marginBottom: 12 }}>
          <Alert tone="info" title="Read-only session">Health entry, calibration and drift acknowledgement require an analyst, researcher or administrator role.</Alert>
        </div>
      )}
      {actionError && <div style={{ marginBottom: 12 }}><Alert tone="danger" title="Action failed" onDismiss={() => setActionError(null)}>{actionError}</Alert></div>}
      {notice && <div style={{ marginBottom: 12 }}><Alert tone="success" onDismiss={() => setNotice(null)}>{notice}</Alert></div>}

      <div className="grid grid-4" style={{ marginBottom: 16 }}>
        <StatCard label="Stations" value={formatInt(stations.data?.total ?? 0)} hint={`${formatInt(stations.data?.counts.real_metadata ?? 0)} real metadata / ${formatInt(stations.data?.counts.synthetic ?? 0)} synthetic`} tone="cyan" icon={<Radio size={13} />} />
        <StatCard label="Sensors" value={formatInt(sensors.data?.total ?? 0)} hint="Instrument records, not necessarily streaming" tone="violet" icon={<Gauge size={13} />} />
        <StatCard label="Measured health rows" value={formatInt(health.data?.total ?? 0)} hint="Stored health records across all sensors" tone="green" icon={<Activity size={13} />} />
        <StatCard label="Open drift alerts" value={formatInt(openAlerts.length)} hint={`${formatInt(openAlerts.filter((item) => item.severity === 'critical').length)} critical / ${formatInt(openAlerts.filter((item) => item.severity === 'warning').length)} warning`} tone={openAlerts.length ? 'red' : 'default'} icon={<ShieldAlert size={13} />} />
      </div>

      <Tabs tabs={TABS.map((item) => ({ ...item, count: item.key === 'incidents' ? (failures.data?.total ?? 0) + (drift.data?.total ?? 0) : undefined }))} active={tab} onChange={setTab} />

      {tab === 'network' && (
        <div className="stack">
          <div className="filter-bar">
            <Field label="Search" className="search-field">
              <input className="input" placeholder="Station code, name, operator…" value={search} onChange={(event) => setSearch(event.target.value)} />
            </Field>
            <Field label="Modality">
              <Select value={modality} onChange={setModality} placeholder="All modalities" options={['infrasound', 'seismic', 'optical', 'satellite', 'environmental', 'magnetic', 'gnss', 'radar'].map((value) => ({ value, label: titleCase(value) }))} />
            </Field>
            <Field label="Provenance">
              <Select value={provenance} onChange={setProvenance} placeholder="All records" options={[{ value: 'real', label: 'Real / public metadata' }, { value: 'synthetic', label: 'Synthetic' }]} />
            </Field>
            <span className="small muted" style={{ marginLeft: 'auto' }}>{formatInt(filteredStations.length)} stations shown</span>
          </div>

          <div className="grid grid-3">
            {filteredStations.map((station) => (
              <Card key={station.id} title={station.station_code} eyebrow={station.network || 'No network'} actions={<SourceBadge synthetic={station.is_synthetic} label={station.provenance_label} />} compact>
                <h3 style={{ fontSize: 13, marginBottom: 4 }}>{station.name}</h3>
                <div className="tiny dim">{station.operator || 'No operator'} · {station.country || 'No country'}</div>
                <div className="stack" style={{ gap: 4, marginTop: 9 }}>
                  <div className="row-between small"><span className="dim">Coordinates</span><span className="mono">{station.latitude.toFixed(3)}, {station.longitude.toFixed(3)}</span></div>
                  <div className="row-between small"><span className="dim">Elevation</span><span className="mono">{formatNumber(station.elevation_m, 0)} m</span></div>
                  <div className="row-between small"><span className="dim">Time accuracy</span><span className="mono">{formatNumber(station.time_accuracy_ms, 1)} ms</span></div>
                  <div className="row-between small"><span className="dim">Observations</span><span className="mono">{formatInt(station.observation_count ?? 0)}</span></div>
                  <div className="row-between small"><span className="dim">Status</span><Badge tone={station.status === 'active' ? 'ok' : 'warn'}>{station.status}</Badge></div>
                </div>
                <div className="pill-row" style={{ marginTop: 8 }}>
                  {station.modalities.map((item) => <span className="badge badge-neutral" key={item}>{item}</span>)}
                  {station.is_virtual && <Badge tone="info">virtual</Badge>}
                </div>
                {station.sensors && station.sensors.length > 0 && (
                  <div style={{ marginTop: 9 }}>
                    <div className="eyebrow">Sensors · {station.sensors.length}</div>
                    {station.sensors.map((sensor) => (
                      <div className="row-between small" key={sensor.id} style={{ marginTop: 4 }}>
                        <span className="mono tiny">{sensor.sensor_code}</span>
                        <span className="tiny dim">{sensor.sensor_type} · {formatNumber(sensor.sample_rate_hz, 0)} Hz</span>
                      </div>
                    ))}
                  </div>
                )}
                <div className="tiny dim" style={{ marginTop: 9 }}>{station.description || 'No description stored.'}</div>
              </Card>
            ))}
          </div>
          {filteredStations.length === 0 && <Card title="No matching stations"><p className="small muted">Change the filters to see station records.</p></Card>}
        </div>
      )}

      {tab === 'health' && (
        <div className="grid grid-2">
          <Card title="Select instrument" eyebrow={`${sensorList.length} sensors`} compact>
            <Select
              value={String(selectedSensor?.id ?? '')}
              onChange={(value) => setSelectedSensorId(Number(value))}
              options={sensorList.map((sensor) => ({ value: String(sensor.id), label: `${sensor.sensor_code} · ${sensor.station_code ?? 'no station'} · ${sensor.sensor_type}` }))}
            />
            {selectedSensor && (
              <>
                <KeyValue
                  rows={[
                    { label: 'Station', value: selectedSensor.station_code ?? '—', mono: true },
                    { label: 'Type', value: selectedSensor.sensor_type },
                    { label: 'Manufacturer', value: selectedSensor.manufacturer || '—' },
                    { label: 'Model', value: selectedSensor.model || '—' },
                    { label: 'Sample rate', value: `${formatNumber(selectedSensor.sample_rate_hz, 1)} Hz`, mono: true },
                    { label: 'Band', value: `${formatNumber(selectedSensor.frequency_min_hz, 3)} – ${formatNumber(selectedSensor.frequency_max_hz, 1)} Hz`, mono: true },
                    { label: 'Calibration factor', value: formatNumber(selectedSensor.calibration_factor, 4), mono: true },
                    { label: 'Calibration uncertainty', value: formatPercent(selectedSensor.calibration_uncertainty_pct / 100, 2) },
                    { label: 'Last calibration', value: selectedSensor.calibration_date ? formatDate(selectedSensor.calibration_date) : 'Never recorded' },
                    { label: 'Status', value: <Badge tone={selectedSensor.status === 'online' ? 'ok' : selectedSensor.status === 'offline' ? 'danger' : 'warn'}>{selectedSensor.status}</Badge> },
                    { label: 'Provenance', value: <SourceBadge synthetic={selectedSensor.is_synthetic} /> },
                  ]}
                />
                <div className="row" style={{ gap: 7, marginTop: 10 }}>
                  <Button size="sm" onClick={() => setHealthOpen(true)} disabled={!canWrite}><Activity size={12} /> Record health</Button>
                  <Button size="sm" variant="secondary" onClick={() => setCalibrationOpen(true)} disabled={!canWrite}><Wrench size={12} /> Calibrate</Button>
                </div>
              </>
            )}
          </Card>

          <div className="stack">
            <Card title="Measured health series" eyebrow={`${detail.data?.health.length ?? 0} stored records`}>
              {detail.loading ? (
                <Loading label="Reading health records…" inline />
              ) : detail.error ? (
                <ErrorBox error={detail.error} onRetry={detail.reload} />
              ) : (detail.data?.health.length ?? 0) > 0 ? (
                <>
                  <LineSeriesChart
                    series={[
                      { name: 'Clock offset (ms)', x: healthSeries.clock.map((point) => point.x), y: healthSeries.clock.map((point) => point.y), color: '#22d3ee' },
                      { name: 'Latency (ms)', x: healthSeries.latency.map((point) => point.x), y: healthSeries.latency.map((point) => point.y), color: '#a78bfa' },
                      { name: 'Data loss (%)', x: healthSeries.loss.map((point) => point.x), y: healthSeries.loss.map((point) => point.y), color: '#f59e0b' },
                    ]}
                    xLabel="record (oldest → newest)"
                    yLabel="measured value"
                    height={250}
                  />
                  <div className="tiny dim" style={{ marginTop: 6 }}>Series are stored health records, not interpolated or synthetic live telemetry.</div>
                </>
              ) : (
                <div className="empty-state" style={{ padding: 30 }}>
                  <Activity size={24} />
                  <h3>No measured health records</h3>
                  <p className="small">Record a health measurement to populate the series. Nothing is fabricated here.</p>
                </div>
              )}
            </Card>
            <Card title="Calibration history" eyebrow={`${detail.data?.calibrations.length ?? 0} entries`}>
              {(detail.data?.calibrations.length ?? 0) > 0 ? (
                <DataTable columns={['Performed', 'Factor', 'Uncertainty', 'Reference', 'Notes']} dense>
                  {detail.data?.calibrations.map((row) => (
                    <tr key={row.id}>
                      <td className="small nowrap">{formatDate(row.performed_at)}</td>
                      <td className="num">{formatNumber(row.factor, 4)}</td>
                      <td className="num">{formatPercent(row.uncertainty_pct / 100, 2)}</td>
                      <td className="small">{row.reference}</td>
                      <td className="small">{row.notes || '—'}</td>
                    </tr>
                  ))}
                </DataTable>
              ) : (
                <p className="small muted">No calibration has been recorded for this instrument. A factor of 1.0 is a placeholder, not a calibration.</p>
              )}
            </Card>
          </div>

          <Card title="Latest aggregate health records" eyebrow="All sensors, newest first" >
            {(health.data?.items.length ?? 0) > 0 ? (
              <DataTable columns={['Recorded', 'Sensor', 'Type', 'Status', 'Battery', 'Clock offset', 'Data loss', 'Latency', 'Message']} dense>
                {health.data?.items.slice(0, 40).map((row) => (
                  <tr key={row.id}>
                    <td className="small nowrap">{formatDate(row.recorded_at)}</td>
                    <td className="mono tiny">{row.sensor_code}</td>
                    <td className="small">{row.sensor_type}</td>
                    <td><Badge tone={row.status === 'ok' ? 'ok' : row.status === 'critical' ? 'danger' : 'warn'}>{row.status}</Badge></td>
                    <td className="num">{row.battery_pct === null ? '—' : `${formatNumber(row.battery_pct, 0)}%`}</td>
                    <td className="num">{formatNumber(row.clock_offset_ms, 1)} ms</td>
                    <td className="num">{formatNumber(row.data_loss_pct, 1)}%</td>
                    <td className="num">{formatNumber(row.latency_ms, 0)} ms</td>
                    <td className="small">{row.message || '—'}</td>
                  </tr>
                ))}
              </DataTable>
            ) : (
              <p className="small muted">No health records exist yet. Health series are intentionally empty rather than populated with fake live metrics.</p>
            )}
          </Card>
        </div>
      )}

      {tab === 'incidents' && (
        <div className="stack">
          <Card title="Drift alerts" eyebrow={`${openAlerts.length} open / ${drift.data?.total ?? 0} total`}>
            {(drift.data?.items.length ?? 0) > 0 ? (
              <DataTable columns={['Created', 'Metric', 'Baseline', 'Current', 'z', 'Severity', 'Message', 'State', '']} dense>
                {drift.data?.items.map((alert) => (
                  <tr key={alert.id}>
                    <td className="small nowrap">{formatDate(alert.created_at)}</td>
                    <td className="mono tiny">{alert.metric}</td>
                    <td className="num">{formatNumber(alert.baseline_value, 3)}</td>
                    <td className="num">{formatNumber(alert.current_value, 3)}</td>
                    <td className="num">{formatNumber(alert.z_score, 2)}</td>
                    <td><Badge tone={alert.severity === 'critical' ? 'danger' : 'warn'}>{alert.severity}</Badge></td>
                    <td className="small" style={{ maxWidth: 380 }}>{alert.message}</td>
                    <td>{alert.acknowledged ? <Badge tone="ok">acknowledged</Badge> : <Badge tone="warn">open</Badge>}</td>
                    <td className="actions-cell">
                      {!alert.acknowledged && (
                        <Button size="sm" variant="secondary" onClick={() => acknowledgeAlert(alert.id)} loading={busy === `ack-${alert.id}`} disabled={!canWrite}>
                          <CheckCircle2 size={12} /> Acknowledge
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </DataTable>
            ) : <p className="small muted">No drift alerts recorded.</p>}
          </Card>

          <Card title="Failure records" eyebrow={`${failures.data?.total ?? 0} documented modes`}>
            {Boolean(failures.error) && <ErrorBox error={failures.error} onRetry={failures.reload} />}
            {!failures.error && (failures.data?.items.length ?? 0) > 0 ? (
              <>
                <DataTable columns={['Code', 'Category', 'Event', 'Description', 'Root cause', 'Impact', 'Remediation', 'Provenance']} dense>
                  {failures.data?.items.map((row) => (
                    <tr key={row.id}>
                      <td className="mono tiny">{row.failure_code}</td>
                      <td className="small">{row.category}</td>
                      <td className="mono tiny">{row.event_code || '—'}</td>
                      <td className="small">{row.description}</td>
                      <td className="small">{row.root_cause}</td>
                      <td className="small">{row.impact}</td>
                      <td className="small">{row.remediation}</td>
                      <td><SourceBadge synthetic={row.is_synthetic} /></td>
                    </tr>
                  ))}
                </DataTable>
                <div className="tiny dim" style={{ marginTop: 8 }}>{failures.data?.notice}</div>
              </>
            ) : !failures.loading && <p className="small muted">No failure records exist.</p>}
          </Card>
        </div>
      )}

      {tab === 'coverage' && (
        <div className="grid grid-2">
          <Card title="Coverage parameters" eyebrow="Geometric distance model" compact>
            <div className="grid grid-2">
              <Field label="Grid step (deg)">
                <input className="input" type="number" min="2" max="30" value={coverageForm.grid_step_deg} onChange={(event) => setCoverageForm({ ...coverageForm, grid_step_deg: Number(event.target.value) })} />
              </Field>
              <Field label="Sensing radius (km)">
                <input className="input" type="number" min="100" max="12000" value={coverageForm.sensing_radius_km} onChange={(event) => setCoverageForm({ ...coverageForm, sensing_radius_km: Number(event.target.value) })} />
              </Field>
            </div>
            <label className="checkbox-row" style={{ marginTop: 8 }}>
              <input type="checkbox" checked={coverageForm.include_virtual} onChange={(event) => setCoverageForm({ ...coverageForm, include_virtual: event.target.checked })} />
              Include virtual stations
            </label>
            <Button onClick={analyzeCoverage} loading={busy === 'coverage'} className="w-full" style={{ marginTop: 10 }}><MapIcon size={13} /> Compute coverage</Button>
            <div className="tiny dim" style={{ marginTop: 8 }}>Coverage counts a grid cell as covered when at least one station lies inside the nominal radius. It ignores terrain, wind, noise and detection physics.</div>
            {summary && (
              <>
                <div className="divider" />
                <KeyValue
                  rows={[
                    { label: 'Grid step', value: `${formatNumber(summary.grid_step_deg, 0)}°`, mono: true },
                    { label: 'Radius', value: `${formatNumber(summary.sensing_radius_km, 0)} km`, mono: true },
                    { label: 'Stations included', value: formatInt(summary.stations_included) },
                    { label: 'Grid cells', value: formatInt(summary.grid_cells) },
                    { label: 'Covered cells', value: formatInt(summary.covered_cells) },
                    { label: 'Blind cells', value: formatInt(summary.blind_cells) },
                  ]}
                />
                <ProgressBar value={Number(summary.coverage_fraction) * 100} label={`${formatPercent(summary.coverage_fraction, 1)} covered`} />
              </>
            )}
          </Card>
          <Card title="Uncovered sample cells" eyebrow={coverage ? `${coverage.coverage.cells.length} total cells` : 'Run coverage analysis'}>
            {coverage ? (
              uncovered.length ? (
                <DataTable columns={['Latitude', 'Longitude', 'Nearest station', 'Within radius']} dense>
                  {uncovered.map((cell) => (
                    <tr key={`${cell.latitude}-${cell.longitude}`}>
                      <td className="num">{cell.latitude.toFixed(1)}</td>
                      <td className="num">{cell.longitude.toFixed(1)}</td>
                      <td className="num">{formatNumber(cell.nearest_station_km, 0)} km</td>
                      <td className="num">{cell.station_count_within_radius}</td>
                    </tr>
                  ))}
                </DataTable>
              ) : <p className="small muted">Every sampled cell is within the nominal radius.</p>
            ) : (
              <p className="small muted">Coverage has not been computed in this session. No default percentage is displayed.</p>
            )}
            <JsonBlock value={coverage?.coverage.summary} label="Coverage summary JSON" />
          </Card>
        </div>
      )}

      <Modal
        open={healthOpen}
        onClose={() => setHealthOpen(false)}
        title={`Record health · ${selectedSensor?.sensor_code ?? ''}`}
        footer={<><Button variant="ghost" onClick={() => setHealthOpen(false)}>Cancel</Button><Button onClick={recordHealth} loading={busy === 'health'}>Save measurement</Button></>}
      >
        <Alert tone="info" title="Measured values only">Enter actual observed or simulated sensor-health values. Do not enter invented “live” telemetry.</Alert>
        <div className="form-grid" style={{ marginTop: 12 }}>
          <Field label="Status">
            <Select value={healthForm.status} onChange={(value) => setHealthForm({ ...healthForm, status: value })} options={['ok', 'warning', 'critical', 'offline'].map((value) => ({ value, label: value }))} />
          </Field>
          <Field label="Battery (%)"><input className="input" type="number" min="0" max="100" value={healthForm.battery_pct} onChange={(event) => setHealthForm({ ...healthForm, battery_pct: event.target.value })} /></Field>
          <Field label="Temperature (°C)"><input className="input" type="number" step="0.1" value={healthForm.temperature_c} onChange={(event) => setHealthForm({ ...healthForm, temperature_c: event.target.value })} /></Field>
          <Field label="Clock offset (ms)"><input className="input" type="number" step="0.1" value={healthForm.clock_offset_ms} onChange={(event) => setHealthForm({ ...healthForm, clock_offset_ms: event.target.value })} /></Field>
          <Field label="Data loss (%)"><input className="input" type="number" min="0" max="100" step="0.1" value={healthForm.data_loss_pct} onChange={(event) => setHealthForm({ ...healthForm, data_loss_pct: event.target.value })} /></Field>
          <Field label="Latency (ms)"><input className="input" type="number" min="0" step="1" value={healthForm.latency_ms} onChange={(event) => setHealthForm({ ...healthForm, latency_ms: event.target.value })} /></Field>
        </div>
        <div style={{ marginTop: 10 }}>
          <Field label="Message"><input className="input" value={healthForm.message} onChange={(event) => setHealthForm({ ...healthForm, message: event.target.value })} /></Field>
        </div>
      </Modal>

      <Modal
        open={calibrationOpen}
        onClose={() => setCalibrationOpen(false)}
        title={`Calibration · ${selectedSensor?.sensor_code ?? ''}`}
        footer={<><Button variant="ghost" onClick={() => setCalibrationOpen(false)}>Cancel</Button><Button onClick={submitCalibration} loading={busy === 'calibration'}>Save calibration</Button></>}
      >
        <Alert tone="info" title="Calibration record">This stores a declared factor and uncertainty. It does not verify the instrument against a traceable reference.</Alert>
        <div className="form-grid" style={{ marginTop: 12 }}>
          <Field label="Factor" required><input className="input" type="number" step="0.0001" value={calibrationForm.factor} onChange={(event) => setCalibrationForm({ ...calibrationForm, factor: event.target.value })} /></Field>
          <Field label="Uncertainty (%)"><input className="input" type="number" min="0" max="100" step="0.01" value={calibrationForm.uncertainty_pct} onChange={(event) => setCalibrationForm({ ...calibrationForm, uncertainty_pct: event.target.value })} /></Field>
        </div>
        <div style={{ marginTop: 10 }}>
          <Field label="Reference"><input className="input" value={calibrationForm.reference} onChange={(event) => setCalibrationForm({ ...calibrationForm, reference: event.target.value })} /></Field>
        </div>
        <div style={{ marginTop: 10 }}>
          <Field label="Notes"><textarea className="textarea" value={calibrationForm.notes} onChange={(event) => setCalibrationForm({ ...calibrationForm, notes: event.target.value })} /></Field>
        </div>
      </Modal>

      <Modal
        open={sensorOpen}
        onClose={() => setSensorOpen(false)}
        title="Register a synthetic sensor"
        wide
        footer={<><Button variant="ghost" onClick={() => setSensorOpen(false)}>Cancel</Button><Button onClick={createSensor} loading={busy === 'sensor'} disabled={!sensorForm.station_id || !sensorForm.sensor_code}>Create sensor</Button></>}
      >
        <Alert tone="warning" title="Synthetic development record">Sensors created here are labeled SYNTHETIC and must not be presented as deployed hardware.</Alert>
        <div className="form-grid" style={{ marginTop: 12 }}>
          <Field label="Station" required>
            <Select value={sensorForm.station_id} onChange={(value) => setSensorForm({ ...sensorForm, station_id: value })} placeholder="Select station" options={stationList.map((station) => ({ value: String(station.id), label: `${station.station_code} · ${station.name}` }))} />
          </Field>
          <Field label="Sensor code" required><input className="input" value={sensorForm.sensor_code} onChange={(event) => setSensorForm({ ...sensorForm, sensor_code: event.target.value })} placeholder="e.g. SYN-INF-09" /></Field>
          <Field label="Sensor type">
            <Select value={sensorForm.sensor_type} onChange={(value) => setSensorForm({ ...sensorForm, sensor_type: value })} options={['infrasound', 'seismic', 'optical', 'satellite', 'environmental', 'magnetic', 'gnss', 'radar'].map((value) => ({ value, label: value }))} />
          </Field>
          <Field label="Sample rate (Hz)"><input className="input" type="number" step="0.1" value={sensorForm.sample_rate_hz} onChange={(event) => setSensorForm({ ...sensorForm, sample_rate_hz: event.target.value })} /></Field>
          <Field label="Units"><input className="input" value={sensorForm.units} onChange={(event) => setSensorForm({ ...sensorForm, units: event.target.value })} /></Field>
          <Field label="Manufacturer"><input className="input" value={sensorForm.manufacturer} onChange={(event) => setSensorForm({ ...sensorForm, manufacturer: event.target.value })} /></Field>
          <Field label="Model"><input className="input" value={sensorForm.model} onChange={(event) => setSensorForm({ ...sensorForm, model: event.target.value })} /></Field>
          <Field label="Min frequency (Hz)"><input className="input" type="number" step="0.001" value={sensorForm.frequency_min_hz} onChange={(event) => setSensorForm({ ...sensorForm, frequency_min_hz: event.target.value })} /></Field>
          <Field label="Max frequency (Hz)"><input className="input" type="number" step="0.1" value={sensorForm.frequency_max_hz} onChange={(event) => setSensorForm({ ...sensorForm, frequency_max_hz: event.target.value })} /></Field>
        </div>
      </Modal>
    </>
  )
}
