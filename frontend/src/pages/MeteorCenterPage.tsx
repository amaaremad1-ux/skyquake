import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Activity,
  Boxes,
  Download,
  FileText,
  Globe2,
  History,
  Play,
  Radar,
  RefreshCw,
  RotateCcw,
  Satellite,
  Trash2,
  Waves,
  Zap,
} from 'lucide-react'
import { api, downloadUrl, getToken } from '../lib/api'
import type {
  ResourceEntry,
  ResourcesPayload,
  SimulationChart,
  SimulationCompareRow,
  SimulationConfig,
  SimulationParameter,
  SimulationPreset,
  SimulationResult,
  SimulationRun,
  SimulationRunResponse,
  SimulationRunSummary,
} from '../lib/simulation'
import { LabChartView } from '../components/charts'
import { MeteorEarth3D } from '../components/MeteorEarth3D'
import {
  Alert,
  Badge,
  Button,
  Card,
  DataTable,
  EmptyState,
  ErrorBox,
  Field,
  JsonBlock,
  KeyValue,
  Loading,
  Modal,
  PageHeader,
  ProgressBar,
  Select,
  StatCard,
  Tabs,
} from '../components/ui'

type TabKey = 'mission' | 'physics' | 'signals' | 'localization' | 'resources' | 'history'

const SCENARIO_LABELS: Record<string, string> = {
  meteor: 'Meteor entry / airburst',
  earthquake: 'Earthquake comparison',
  background: 'Background noise',
}

function num(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return '—'
  return Number(value).toFixed(digits)
}

function sci(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return '—'
  return Number(value).toExponential(3)
}

function pct(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return '—'
  return `${(Number(value) * 100).toFixed(digits)}%`
}

function defaultParams(config: SimulationConfig | null): Record<string, number | string> {
  if (!config) return {}
  const output: Record<string, number | string> = {}
  for (const parameter of config.parameters) output[parameter.key] = parameter.default
  return output
}

function shortLabel(value: string | undefined | null): string {
  if (!value) return '—'
  return value.replaceAll('_', ' ')
}

async function fetchBlob(path: string, method: 'GET' | 'POST'): Promise<Blob> {
  const token = getToken()
  const response = await fetch(downloadUrl(path), {
    method,
    headers: token ? { Authorization: `Bearer ${token}` } : undefined,
  })
  if (!response.ok) {
    const text = await response.text()
    throw new Error(text || `Request failed with status ${response.status}`)
  }
  return response.blob()
}

function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = filename
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  URL.revokeObjectURL(url)
}

export function MeteorCenterPage() {
  const [config, setConfig] = useState<SimulationConfig | null>(null)
  const [configError, setConfigError] = useState<unknown>(null)
  const [params, setParams] = useState<Record<string, number | string>>({})
  const [advanced, setAdvanced] = useState<Record<string, number>>({})
  const [scenarioType, setScenarioType] = useState<'meteor' | 'earthquake' | 'background'>('meteor')
  const [earthquake, setEarthquake] = useState({ magnitude: 5.2, depth_km: 12 })
  const [seed, setSeed] = useState(42)
  const [name, setName] = useState('Chelyabinsk-like airburst')
  const [presetKey, setPresetKey] = useState('chelyabinsk_like')
  const [showAdvanced, setShowAdvanced] = useState(false)
  const [showTrajectory, setShowTrajectory] = useState(true)
  const [showRays, setShowRays] = useState(true)
  const [result, setResult] = useState<SimulationResult | null>(null)
  const [activeRun, setActiveRun] = useState<SimulationRun | null>(null)
  const [history, setHistory] = useState<SimulationRun[]>([])
  const [historyError, setHistoryError] = useState<unknown>(null)
  const [resources, setResources] = useState<ResourcesPayload | null>(null)
  const [resourcesError, setResourcesError] = useState<unknown>(null)
  const [compareRows, setCompareRows] = useState<SimulationCompareRow[] | null>(null)
  const [compareNote, setCompareNote] = useState<string | null>(null)
  const [selectedRuns, setSelectedRuns] = useState<number[]>([])
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [tab, setTab] = useState<TabKey>('mission')
  const [deleteTarget, setDeleteTarget] = useState<SimulationRun | null>(null)

  const loadHistory = useCallback(async () => {
    try {
      const data = await api.get<{ items: SimulationRun[] }>('/simulation-center/runs?limit=50')
      setHistory(data.items)
      setHistoryError(null)
    } catch (caught) {
      setHistoryError(caught)
    }
  }, [])

  const loadResources = useCallback(async () => {
    try {
      const data = await api.get<ResourcesPayload>('/simulation-center/resources')
      setResources(data)
      setResourcesError(null)
    } catch (caught) {
      setResourcesError(caught)
    }
  }, [])

  useEffect(() => {
    let active = true
    api
      .get<SimulationConfig>('/simulation-center/config')
      .then((data) => {
        if (!active) return
        setConfig(data)
        setParams(defaultParams(data))
        setAdvanced({ ...data.advanced_defaults })
        setConfigError(null)
      })
      .catch((caught) => active && setConfigError(caught))
    void loadHistory()
    void loadResources()
    return () => {
      active = false
    }
  }, [loadHistory, loadResources])

  const groups = useMemo(() => {
    if (!config) return []
    const seen: string[] = []
    for (const parameter of config.parameters) {
      if (!seen.includes(parameter.group)) seen.push(parameter.group)
    }
    return seen.map((group) => ({
      group,
      parameters: config.parameters.filter((parameter) => parameter.group === group),
    }))
  }, [config])

  const summary: SimulationRunSummary | null = activeRun?.summary ?? null
  const localization = result?.localization ?? null
  const classification = result?.classification ?? null
  const estimate = localization?.status === 'estimated' ? localization.estimate : null

  function applyPreset(key: string): void {
    setPresetKey(key)
    const preset: SimulationPreset | undefined = config?.presets.find((item) => item.key === key)
    if (!preset || !config) return
    setParams({ ...defaultParams(config), ...preset.params })
    setScenarioType(preset.scenario_type)
    if (preset.earthquake) setEarthquake({ ...preset.earthquake })
    setName(preset.name)
    setResult(null)
    setActiveRun(null)
    setNotice(null)
  }

  async function runScenario(): Promise<void> {
    setBusy('run')
    setError(null)
    setNotice(null)
    try {
      const payload = {
        scenario_type: scenarioType,
        name: name.trim() || undefined,
        params,
        advanced,
        earthquake: scenarioType === 'earthquake' ? earthquake : null,
        seed,
      }
      const response = await api.post<SimulationRunResponse>('/simulation-center/run', payload)
      setResult(response.result)
      setActiveRun({ ...response.run, result: response.result })
      setTab('mission')
      setNotice(`Run ${response.run_code} completed in ${num(response.runtime_ms, 0)} ms and was persisted.`)
      void loadHistory()
    } catch (caught) {
      setError(caught)
    } finally {
      setBusy(null)
    }
  }

  async function openRun(run: SimulationRun): Promise<void> {
    setBusy(`load-${run.id}`)
    setError(null)
    try {
      const data = await api.get<{ run: SimulationRun }>(`/simulation-center/runs/${run.id}`)
      if (!data.run.result) throw new Error('The stored run has no result payload.')
      setResult(data.run.result)
      setActiveRun(data.run)
      setParams({ ...defaultParams(config), ...data.run.parameters })
      setAdvanced({ ...(config?.advanced_defaults ?? {}), ...data.run.advanced })
      setScenarioType(data.run.scenario_type as 'meteor' | 'earthquake' | 'background')
      setSeed(data.run.seed)
      if (data.run.earthquake) setEarthquake({ ...data.run.earthquake })
      setName(data.run.name)
      setTab('mission')
      setNotice(`Loaded ${data.run.run_code}. Parameters reflect the stored run.`)
    } catch (caught) {
      setError(caught)
    } finally {
      setBusy(null)
    }
  }

  async function reproduceRun(run: SimulationRun): Promise<void> {
    setBusy(`reproduce-${run.id}`)
    setError(null)
    try {
      const response = await api.post<SimulationRunResponse>(`/simulation-center/runs/${run.id}/reproduce`)
      setResult(response.result)
      setActiveRun({ ...response.run, result: response.result })
      setTab('mission')
      setNotice(
        `Reproduced ${response.source_run_code} as ${response.run_code}. Deterministic ground truth: ${
          response.result.ground_truth.utc
        }.`,
      )
      void loadHistory()
    } catch (caught) {
      setError(caught)
    } finally {
      setBusy(null)
    }
  }

  async function deleteRun(run: SimulationRun): Promise<void> {
    setBusy(`delete-${run.id}`)
    setError(null)
    try {
      await api.delete(`/simulation-center/runs/${run.id}`)
      if (activeRun?.id === run.id) {
        setActiveRun(null)
        setResult(null)
      }
      setDeleteTarget(null)
      setNotice(`Deleted ${run.run_code}.`)
      void loadHistory()
    } catch (caught) {
      setError(caught)
    } finally {
      setBusy(null)
    }
  }

  async function downloadReport(run: SimulationRun): Promise<void> {
    setBusy(`report-${run.id}`)
    setError(null)
    try {
      const blob = await fetchBlob(`/simulation-center/runs/${run.id}/report`, 'POST')
      saveBlob(blob, `${run.run_code}_simulation_report.pdf`)
      setNotice(`PDF report generated for ${run.run_code}.`)
    } catch (caught) {
      setError(caught)
    } finally {
      setBusy(null)
    }
  }

  async function downloadJson(run: SimulationRun): Promise<void> {
    setBusy(`export-${run.id}`)
    setError(null)
    try {
      const blob = await fetchBlob(`/simulation-center/runs/${run.id}/export`, 'GET')
      saveBlob(blob, `${run.run_code}.json`)
    } catch (caught) {
      setError(caught)
    } finally {
      setBusy(null)
    }
  }

  async function probeResources(): Promise<void> {
    setBusy('probe')
    setError(null)
    try {
      const response = await api.post<{ items: unknown[]; count: number }>('/simulation-center/resources/probe', {
        resource_keys: null,
      })
      setNotice(
        `Probed ${response.count} approved resources. Reachability metadata is REAL_OBSERVATION only at metadata level; no dataset was ingested.`,
      )
      await loadResources()
    } catch (caught) {
      setError(caught)
    } finally {
      setBusy(null)
    }
  }

  async function loadCompare(): Promise<void> {
    if (selectedRuns.length < 2) return
    setBusy('compare')
    setError(null)
    try {
      const data = await api.get<{ items: SimulationCompareRow[]; count: number; note?: string }>(
        `/simulation-center/compare?run_ids=${selectedRuns.join(',')}`,
      )
      setCompareRows(data.items)
      setCompareNote(data.note ?? null)
      setTab('localization')
    } catch (caught) {
      setError(caught)
    } finally {
      setBusy(null)
    }
  }

  const tabs = [
    { key: 'mission', label: <><Globe2 size={13} /> Mission control</> },
    { key: 'physics', label: <><Zap size={13} /> Physics & charts</> },
    { key: 'signals', label: <><Waves size={13} /> Signals</> },
    { key: 'localization', label: <><Radar size={13} /> Localization</> },
    { key: 'resources', label: <><Satellite size={13} /> Resource audit</>, count: resources?.approved_count ?? 13 },
    { key: 'history', label: <><History size={13} /> Run history</>, count: history.length },
  ]

  return (
    <div className="sim-page">
      <PageHeader
        eyebrow="Meteor Impact & Multi-Physics Simulation Center"
        title="Mission control"
        subtitle={
          <>
            Numerical entry, fragmentation and energy deposition drive a virtual infrasound/seismic network. The
            localization estimator sees only station coordinates and picked arrivals — never the simulation ground truth.{' '}
            <Badge tone="synthetic">SYNTHETIC_SIMULATION</Badge>
          </>
        }
        actions={
          <>
            <Button variant="secondary" onClick={() => void loadHistory()} loading={busy === 'history'}>
              <RefreshCw size={13} /> Refresh history
            </Button>
            <Button onClick={() => void runScenario()} loading={busy === 'run'}>
              <Play size={13} /> Run scenario
            </Button>
          </>
        }
      />

      {configError ? <ErrorBox error={configError} /> : null}
      {error ? <Alert tone="danger" title="Simulation center error"><div>{error instanceof Error ? error.message : String(error)}</div></Alert> : null}
      {notice ? <Alert tone="success" title="Status" onDismiss={() => setNotice(null)}>{notice}</Alert> : null}

      {!config ? (
        <Loading label="Loading 24-parameter scenario schema…" />
      ) : (
        <>
          <div className="grid grid-4 sim-stat-row">
            <StatCard
              label="Scenario"
              value={SCENARIO_LABELS[result?.scenario.type ?? scenarioType] ?? '—'}
              hint={`${config.parameter_count} parameters · seed ${activeRun?.seed ?? seed}`}
              tone="cyan"
              icon={<Globe2 size={14} />}
            />
            <StatCard
              label="Classification"
              value={classification?.label ?? 'No run loaded'}
              hint={
                classification
                  ? `class conf ${pct(classification.confidence)} · detect ${pct(classification.detection_confidence)}`
                  : 'Run or load a scenario'
              }
              tone="violet"
              icon={<Activity size={14} />}
            />
            <StatCard
              label="Localization error"
              value={localization?.errors?.horizontal_error_km != null ? `${num(localization.errors.horizontal_error_km, 2)} km` : '—'}
              hint={
                estimate
                  ? `origin-time error ${num(localization?.errors?.time_error_s, 1)} s`
                  : localization?.status === 'inconclusive'
                    ? 'Insufficient detected arrivals'
                    : 'No independent estimate'
              }
              tone="amber"
              icon={<Radar size={14} />}
            />
            <StatCard
              label="95% horizontal uncertainty"
              value={
                localization?.uncertainty?.horizontal_95pct_km != null
                  ? `${num(localization.uncertainty.horizontal_95pct_km, 1)} km`
                  : '—'
              }
              hint={activeRun ? `runtime ${num(activeRun.runtime_ms, 0)} ms · ${activeRun.run_code}` : 'Estimator output with model floor'}
              tone="green"
              icon={<Boxes size={14} />}
            />
          </div>

          <div className="sim-layout">
            <aside className="sim-controls">
              <Card
                title="Scenario builder"
                eyebrow={`${config.parameter_count} parameters · validated server-side`}
                actions={<Badge tone="synthetic">SYNTHETIC</Badge>}
              >
                <div className="stack">
                  <Field label="Preset" hint={config.presets.find((item) => item.key === presetKey)?.description}>
                    <Select
                      value={presetKey}
                      onChange={applyPreset}
                      options={config.presets.map((preset) => ({ value: preset.key, label: preset.name }))}
                    />
                  </Field>
                  <div className="grid grid-2">
                    <Field label="Scenario type">
                      <Select
                        value={scenarioType}
                        onChange={(value) => setScenarioType(value as 'meteor' | 'earthquake' | 'background')}
                        options={[
                          { value: 'meteor', label: 'Meteor entry' },
                          { value: 'earthquake', label: 'Earthquake' },
                          { value: 'background', label: 'Background noise' },
                        ]}
                      />
                    </Field>
                    <Field label="Random seed">
                      <input
                        className="input"
                        type="number"
                        min="0"
                        max="2147483647"
                        value={seed}
                        onChange={(event) => setSeed(Number(event.target.value) || 0)}
                      />
                    </Field>
                  </div>
                  <Field label="Run name">
                    <input className="input" value={name} onChange={(event) => setName(event.target.value)} />
                  </Field>
                  {scenarioType === 'earthquake' ? (
                    <div className="grid grid-2">
                      <Field label="Magnitude">
                        <input
                          className="input"
                          type="number"
                          min="0"
                          max="10"
                          step="0.1"
                          value={earthquake.magnitude}
                          onChange={(event) => setEarthquake({ ...earthquake, magnitude: Number(event.target.value) })}
                        />
                      </Field>
                      <Field label="Depth (km)">
                        <input
                          className="input"
                          type="number"
                          min="0"
                          max="700"
                          step="1"
                          value={earthquake.depth_km}
                          onChange={(event) => setEarthquake({ ...earthquake, depth_km: Number(event.target.value) })}
                        />
                      </Field>
                    </div>
                  ) : null}

                  <div className="sim-param-groups">
                    {groups.map(({ group, parameters }) => (
                      <details key={group} className="sim-param-group" open={group === 'Geometry' || group === 'Body'}>
                        <summary>
                          <span>{group}</span>
                          <span className="dim">{parameters.length}</span>
                        </summary>
                        <div className="sim-param-grid">
                          {parameters.map((parameter) => (
                            <ParameterInput
                              key={parameter.key}
                              parameter={parameter}
                              value={params[parameter.key]}
                              onChange={(value) => setParams((current) => ({ ...current, [parameter.key]: value }))}
                            />
                          ))}
                        </div>
                      </details>
                    ))}
                  </div>

                  <button className="json-toggle" onClick={() => setShowAdvanced((value) => !value)}>
                    <span>Advanced efficiencies ({Object.keys(advanced).length})</span>
                    <span>{showAdvanced ? '−' : '+'}</span>
                  </button>
                  {showAdvanced ? (
                    <div className="sim-param-grid">
                      {Object.keys(config.advanced_defaults).map((key) => (
                        <Field key={key} label={shortLabel(key)}>
                          <input
                            className="input"
                            type="number"
                            step="any"
                            value={advanced[key] ?? 0}
                            onChange={(event) =>
                              setAdvanced((current) => ({ ...current, [key]: Number(event.target.value) }))
                            }
                          />
                        </Field>
                      ))}
                    </div>
                  ) : null}

                  <Button onClick={() => void runScenario()} loading={busy === 'run'} className="w-full">
                    <Play size={13} /> Run numerical scenario
                  </Button>
                  <p className="small dim">
                    Runtime is typically 1–4 s. Results are persisted with a config hash so runs are reproducible.
                  </p>
                </div>
              </Card>
            </aside>

            <div className="sim-main">
              <Card
                title="Unified mission display"
                eyebrow={
                  activeRun
                    ? `${activeRun.run_code} · ${SCENARIO_LABELS[activeRun.scenario_type] ?? activeRun.scenario_type}`
                    : '3D Earth · trajectory · estimate · station network'
                }
                actions={
                  activeRun ? (
                    <div className="row" style={{ gap: 8 }}>
                      <Button variant="secondary" size="sm" onClick={() => void downloadReport(activeRun)} loading={busy === `report-${activeRun.id}`}>
                        <FileText size={12} /> PDF
                      </Button>
                      <Button variant="secondary" size="sm" onClick={() => void downloadJson(activeRun)} loading={busy === `export-${activeRun.id}`}>
                        <Download size={12} /> JSON
                      </Button>
                    </div>
                  ) : (
                    <Badge tone="synthetic">No run</Badge>
                  )
                }
              >
                <div className="sim-toggle-row">
                  <label className="checkbox-row">
                    <input type="checkbox" checked={showTrajectory} onChange={(event) => setShowTrajectory(event.target.checked)} />
                    Entry trajectory
                  </label>
                  <label className="checkbox-row">
                    <input type="checkbox" checked={showRays} onChange={(event) => setShowRays(event.target.checked)} />
                    Detection rays
                  </label>
                  <span className="dim small">Drag to orbit. The globe is generated locally; no external tiles are fetched.</span>
                </div>
                <MeteorEarth3D result={result} showTrajectory={showTrajectory} showRays={showRays} />
              </Card>

              <div className="tabs sim-tabs">
                <Tabs tabs={tabs} active={tab} onChange={(key) => setTab(key as TabKey)} />
              </div>

              {tab === 'mission' ? (
                <MissionTab result={result} summary={summary} activeRun={activeRun} />
              ) : null}
              {tab === 'physics' ? <PhysicsTab result={result} /> : null}
              {tab === 'signals' ? <SignalsTab result={result} /> : null}
              {tab === 'localization' ? (
                <LocalizationTab
                  result={result}
                  compareRows={compareRows}
                  compareNote={compareNote}
                  selectedRuns={selectedRuns}
                  history={history}
                  onToggleSelected={(id) =>
                    setSelectedRuns((current) =>
                      current.includes(id) ? current.filter((item) => item !== id) : [...current, id].slice(-8),
                    )
                  }
                  onCompare={() => void loadCompare()}
                  comparing={busy === 'compare'}
                />
              ) : null}
              {tab === 'resources' ? (
                <ResourcesTab
                  resources={resources}
                  error={resourcesError}
                  onProbe={() => void probeResources()}
                  probing={busy === 'probe'}
                />
              ) : null}
              {tab === 'history' ? (
                <HistoryTab
                  runs={history}
                  error={historyError}
                  activeRunId={activeRun?.id ?? null}
                  busy={busy}
                  selectedRuns={selectedRuns}
                  onToggleSelected={(id) =>
                    setSelectedRuns((current) =>
                      current.includes(id) ? current.filter((item) => item !== id) : [...current, id].slice(-8),
                    )
                  }
                  onOpen={(run) => void openRun(run)}
                  onReproduce={(run) => void reproduceRun(run)}
                  onReport={(run) => void downloadReport(run)}
                  onExport={(run) => void downloadJson(run)}
                  onDelete={(run) => setDeleteTarget(run)}
                  onCompare={() => void loadCompare()}
                />
              ) : null}
            </div>
          </div>
        </>
      )}

      <Modal
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        title="Delete simulation run"
        footer={
          <>
            <Button variant="ghost" onClick={() => setDeleteTarget(null)}>Cancel</Button>
            <Button variant="danger" onClick={() => deleteTarget && void deleteRun(deleteTarget)} loading={Boolean(busy?.startsWith('delete-'))}>
              <Trash2 size={13} /> Delete permanently
            </Button>
          </>
        }
      >
        <p>
          Delete <strong>{deleteTarget?.run_code}</strong> ({deleteTarget?.name})? The run result and its parameter set
          are removed from the database. Existing laboratory experiments and observed events are not affected.
        </p>
      </Modal>
    </div>
  )
}

function ParameterInput({
  parameter,
  value,
  onChange,
}: {
  parameter: SimulationParameter
  value: number | string | undefined
  onChange: (value: number | string) => void
}) {
  return (
    <Field label={`${parameter.label}${parameter.unit ? ` (${parameter.unit})` : ''}`}>
      {parameter.type === 'select' ? (
        <Select
          value={String(value ?? parameter.default)}
          onChange={onChange}
          options={(parameter.options ?? []).map((option) => ({ value: option, label: shortLabel(option) }))}
        />
      ) : parameter.type === 'number' ? (
        <input
          className="input"
          type="number"
          min={parameter.min}
          max={parameter.max}
          step={parameter.step ?? 'any'}
          value={value === undefined ? '' : String(value)}
          onChange={(event) => onChange(Number(event.target.value))}
        />
      ) : (
        <input className="input" value={String(value ?? '')} onChange={(event) => onChange(event.target.value)} />
      )}
    </Field>
  )
}

function MissionTab({
  result,
  summary,
  activeRun,
}: {
  result: SimulationResult | null
  summary: SimulationRunSummary | null
  activeRun: SimulationRun | null
}) {
  if (!result) {
    return (
      <Card>
        <EmptyState
          title="No scenario in the mission display"
          detail="Choose a preset, adjust the 24 parameters, and run the numerical scenario. Stored runs can be loaded from the history tab."
          icon={<Globe2 size={26} />}
        />
      </Card>
    )
  }
  const truth = result.ground_truth
  return (
    <div className="grid grid-2 sim-mission-grid">
      <Card title="Ground truth vs independent estimate" eyebrow="Truth is simulation output; the estimator never sees it">
        <KeyValue
          rows={[
            { label: 'Scenario', value: SCENARIO_LABELS[result.scenario.type] ?? result.scenario.type },
            { label: 'Event type', value: truth.event_type },
            { label: 'Truth position', value: `${num(truth.latitude, 4)}, ${num(truth.longitude, 4)}`, mono: true },
            {
              label: truth.event_type === 'airburst' ? 'Burst altitude' : truth.event_type === 'earthquake' ? 'Hypocentre depth' : 'Altitude',
              value: `${num(truth.event_type === 'earthquake' ? truth.depth_km : truth.altitude_km, 2)} km`,
              mono: true,
            },
            { label: 'Truth UTC', value: truth.utc, mono: true },
            { label: 'Deposited energy', value: `${sci(truth.total_deposited_energy_j)} J`, mono: true },
            {
              label: 'Estimate',
              value: result.localization.status === 'estimated' ? `${num(result.localization.estimate?.latitude, 4)}, ${num(result.localization.estimate?.longitude, 4)}` : result.localization.status,
              mono: true,
            },
            { label: 'Estimate UTC', value: result.localization.estimate?.utc ?? '—', mono: true },
            { label: 'Horizontal error', value: `${num(result.localization.errors?.horizontal_error_km, 2)} km`, mono: true },
            { label: 'Origin-time error', value: `${num(result.localization.errors?.time_error_s, 2)} s`, mono: true },
            {
              label: '95% radius',
              value: `${num(result.localization.uncertainty?.horizontal_95pct_km, 2)} km`,
              mono: true,
            },
            { label: 'Effective celerity', value: `${num(result.localization.estimate?.celerity_m_s, 1)} m/s`, mono: true },
          ]}
        />
        {result.localization.status !== 'estimated' ? (
          <Alert tone="warning" title="No independent localization">
            {result.localization.reason ?? 'The estimator did not receive enough detected arrivals. It has not been replaced with a fabricated estimate.'}
          </Alert>
        ) : null}
      </Card>

      <Card title="Timeline" eyebrow="Driven by engine outputs">
        <ol className="sim-timeline">
          {result.timeline.map((event, index) => (
            <li key={`${event.label}-${index}`}>
              <div className={`sim-timeline-dot sim-kind-${event.kind}`} />
              <div>
                <div className="sim-timeline-head">
                  <strong>{event.label}</strong>
                  <span className="mono dim">{event.time_s === null ? '—' : `${num(event.time_s, 2)} s`}</span>
                </div>
                <div className="dim small">{event.detail}</div>
                <div className="mono small">{event.utc}</div>
              </div>
            </li>
          ))}
        </ol>
      </Card>

      <Card title="Energy budget" eyebrow="Model-derived partitions">
        <KeyValue
          rows={Object.entries(result.energy_budget).map(([key, value]) => ({
            label: shortLabel(key),
            value: typeof value === 'number' ? sci(value) : String(value ?? '—'),
            mono: true,
          }))}
        />
      </Card>

      <Card title="Run provenance" eyebrow="What this result is, and is not">
        <KeyValue
          rows={[
            { label: 'Provenance', value: <Badge tone="synthetic">{result.provenance.label}</Badge> },
            { label: 'Model version', value: result.model_version, mono: true },
            { label: 'Run code', value: activeRun?.run_code ?? 'not persisted', mono: true },
            { label: 'Config hash', value: activeRun?.config_hash?.slice(0, 16) ?? '—', mono: true },
            { label: 'Runtime', value: `${num(activeRun?.runtime_ms ?? summary?.runtime_ms, 0)} ms` },
            { label: 'Station network', value: `${result.network.station_count} virtual stations · ${result.network.preset}` },
            { label: 'Parameter count', value: String(result.scenario.parameter_count) },
            { label: 'Estimator input', value: 'Station coordinates, picked arrivals, pick uncertainties only' },
          ]}
        />
        <p className="small dim">{result.provenance.note}</p>
        <JsonBlock value={result} label="Full simulation result JSON" />
      </Card>
    </div>
  )
}

function PhysicsTab({ result }: { result: SimulationResult | null }) {
  if (!result) return <Card><EmptyState title="No physics result" detail="Run a meteor or earthquake scenario first." /></Card>
  const charts: SimulationChart[] = result.charts ?? []
  const trajectory = result.entry?.trajectory ?? []
  return (
    <div className="stack">
      <div className="grid grid-3">
        <StatCard label="Initial kinetic energy" value={sci(result.entry?.initial_kinetic_energy_j)} unit="J" tone="cyan" />
        <StatCard label="Peak deposition power" value={sci(result.ground_truth.peak_deposition_power_w)} unit="W" tone="amber" />
        <StatCard label="Fragmentation state" value={shortLabel(result.ground_truth.fragmentation_state)} tone="violet" />
      </div>
      {result.entry?.numerical_warning ? (
        <Alert tone="warning" title="Numerical warning">
          The integrator reported a numerical warning. Treat the trajectory with additional caution.
        </Alert>
      ) : null}
      <div className="result-chart-grid">
        {charts.map((chart, index) => (
          <div className="result-chart-card" key={`${chart.title}-${index}`}>
            <h3>{chart.title}</h3>
            <LabChartView chart={chart} height={chart.kind === 'heatmap' ? 300 : 250} />
            {chart.note ? <div className="chart-note">{chart.note}</div> : null}
          </div>
        ))}
      </div>
      {trajectory.length ? (
        <Card title="Entry trajectory samples" eyebrow={`${trajectory.length} RK4 samples`}>
          <DataTable columns={['Time (s)', 'Altitude (km)', 'Velocity (km/s)', 'Mass (kg)', 'Downrange (km)', 'Latitude', 'Longitude', 'Cumulative energy (J)']} dense>
            {trajectory
              .filter((_, index) => index % Math.max(1, Math.floor(trajectory.length / 24)) === 0)
              .map((sample) => (
                <tr key={sample.time_s}>
                  <td className="mono">{num(sample.time_s, 2)}</td>
                  <td className="mono">{num(sample.altitude_km, 2)}</td>
                  <td className="mono">{num(sample.velocity_km_s, 3)}</td>
                  <td className="mono">{num(sample.mass_kg, 2)}</td>
                  <td className="mono">{num(sample.downrange_km, 2)}</td>
                  <td className="mono">{num(sample.latitude, 4)}</td>
                  <td className="mono">{num(sample.longitude, 4)}</td>
                  <td className="mono">{sci(sample.cumulative_energy_j)}</td>
                </tr>
              ))}
          </DataTable>
        </Card>
      ) : null}
      <div className="grid grid-2">
        <Card title="Assumptions" eyebrow="Engine-declared">
          <ul className="sim-list">{result.assumptions.map((item) => <li key={item}>{item}</li>)}</ul>
        </Card>
        <Card title="Limitations" eyebrow="Engine-declared">
          <ul className="sim-list">{result.limitations.map((item) => <li key={item}>{item}</li>)}</ul>
        </Card>
      </div>
    </div>
  )
}

function SignalsTab({ result }: { result: SimulationResult | null }) {
  if (!result) return <Card><EmptyState title="No signal result" detail="Run a scenario to synthesize the virtual network." /></Card>
  const infrasound = result.infrasound
  const seismic = result.seismic
  const probabilities = Object.entries(result.classification.probabilities ?? {}).sort((a, b) => b[1] - a[1])
  return (
    <div className="stack">
      <div className="grid grid-2">
        <Card title="Infrasound channel" eyebrow={`${infrasound.mode} · ${infrasound.summary.station_count ?? 0} stations`}>
          <div className="grid grid-3 mb-16">
            <StatCard label="Detected" value={`${infrasound.summary.detected_count ?? 0}`} unit="stations" tone="cyan" />
            <StatCard label="Median SNR" value={num(infrasound.summary.median_snr_db, 1)} unit="dB" />
            <StatCard label="Max peak" value={num(infrasound.summary.max_peak_pa, 3)} unit="Pa" />
          </div>
          <DetectionTable stations={infrasound.stations} mode="infrasound" />
        </Card>
        <Card title="Seismic channel" eyebrow={`${seismic.mode} · ${seismic.summary.station_count ?? 0} stations`}>
          <div className="grid grid-3 mb-16">
            <StatCard label="Detected" value={`${seismic.summary.detected_count ?? 0}`} unit="stations" tone="violet" />
            <StatCard label="Median S−P" value={num(seismic.summary.median_s_minus_p_s, 2)} unit="s" />
            <StatCard label="Max SNR" value={num(seismic.summary.max_snr_db, 1)} unit="dB" />
          </div>
          <DetectionTable stations={seismic.stations} mode="seismic" />
        </Card>
      </div>

      <div className="grid grid-2">
        <Card title="Evidence-based classification" eyebrow="Separate confidence metrics">
          <div className="sim-prob-list">
            {probabilities.map(([label, value]) => (
              <div key={label}>
                <div className="row-between">
                  <span>{label}</span>
                  <span className="mono">{pct(value, 1)}</span>
                </div>
                <ProgressBar value={Number(value) * 100} tone={label === result.classification.label ? 'green' : 'cyan'} />
              </div>
            ))}
          </div>
          <KeyValue
            rows={[
              { label: 'Detection confidence', value: pct(result.classification.detection_confidence, 1) },
              { label: 'Classification confidence', value: pct(result.classification.classification_confidence, 1) },
              { label: 'Data quality', value: pct(result.classification.data_quality, 1) },
              { label: 'Detections', value: `${result.classification.detection_count} / ${result.classification.station_count}` },
            ]}
          />
          <p className="small dim">{result.classification.metrics_note}</p>
        </Card>
        <Card title="Evidence table" eyebrow="Observation → direction">
          <DataTable columns={['Observation', 'Value', 'Direction', 'Weight']} dense>
            {result.classification.evidence.map((item, index) => (
              <tr key={`${item.observation}-${index}`}>
                <td>{item.observation}</td>
                <td className="mono">{item.value}</td>
                <td><Badge tone={item.direction === 'positive' ? 'ok' : item.direction === 'negative' ? 'warn' : 'neutral'}>{item.direction}</Badge></td>
                <td className="mono">{num(item.weight, 2)}</td>
              </tr>
            ))}
          </DataTable>
        </Card>
      </div>

      <div className="grid grid-2">
        <Card title="Infrasound model notes" eyebrow="Declared by the engine">
          <ul className="sim-list">{infrasound.assumptions.map((item) => <li key={item}>{item}</li>)}</ul>
          <ul className="sim-list">{infrasound.limitations.map((item) => <li key={item}>{item}</li>)}</ul>
        </Card>
        <Card title="Seismic model notes" eyebrow="Declared by the engine">
          <ul className="sim-list">{seismic.assumptions.map((item) => <li key={item}>{item}</li>)}</ul>
          <ul className="sim-list">{seismic.limitations.map((item) => <li key={item}>{item}</li>)}</ul>
        </Card>
      </div>
    </div>
  )
}

function DetectionTable({
  stations,
  mode,
}: {
  stations: SimulationResult['infrasound']['stations']
  mode: 'infrasound' | 'seismic'
}) {
  const rows = stations ?? []
  if (!rows.length) return <p className="dim small">No stations were available for this channel.</p>
  return (
    <DataTable columns={['Station', 'Kind', 'Dist (km)', 'SNR (dB)', 'Status', mode === 'infrasound' ? 'Arrival (s)' : 'P arrival (s)', 'σ (s)']} dense>
      {rows.map((station) => (
        <tr key={`${mode}-${station.station_code}`}>
          <td><strong>{station.station_code}</strong></td>
          <td>{station.station_kind}</td>
          <td className="mono">{num(station.distance_km, 0)}</td>
          <td className="mono">{num(station.snr_db, 1)}</td>
          <td>
            {station.detected ? <Badge tone="ok">detected</Badge> : <Badge tone="neutral">no pick</Badge>}
            {!station.detected && station.reason ? <div className="small dim">{station.reason}</div> : null}
          </td>
          <td className="mono">{mode === 'infrasound' ? num(station.picked_arrival_s, 2) : num(station.picked_p_arrival_s, 2)}</td>
          <td className="mono">{num(station.arrival_uncertainty_s, 2)}</td>
        </tr>
      ))}
    </DataTable>
  )
}

function LocalizationTab({
  result,
  compareRows,
  compareNote,
  selectedRuns,
  history,
  onToggleSelected,
  onCompare,
  comparing,
}: {
  result: SimulationResult | null
  compareRows: SimulationCompareRow[] | null
  compareNote: string | null
  selectedRuns: number[]
  history: SimulationRun[]
  onToggleSelected: (id: number) => void
  onCompare: () => void
  comparing: boolean
}) {
  const localization = result?.localization
  return (
    <div className="stack">
      <Card title="Independent source localization" eyebrow="Grid search + robust least squares + bootstrap">
        {!localization ? (
          <EmptyState title="No localization result" detail="Run a scenario to exercise the estimator." />
        ) : (
          <>
            <div className="grid grid-3 mb-16">
              <StatCard label="Status" value={localization.status} tone={localization.status === 'estimated' ? 'green' : 'amber'} />
              <StatCard label="Observations" value={String(localization.observation_count ?? 0)} unit="picks" tone="cyan" />
              <StatCard label="Azimuthal gap" value={num(localization.azimuthal_gap_deg, 1)} unit="deg" tone="violet" />
            </div>
            {localization.status === 'estimated' ? (
              <div className="grid grid-2">
                <div>
                  <KeyValue
                    rows={[
                      { label: 'Modality', value: localization.modality ?? '—' },
                      { label: 'Latitude', value: num(localization.estimate?.latitude, 5), mono: true },
                      { label: 'Longitude', value: num(localization.estimate?.longitude, 5), mono: true },
                      { label: 'Origin UTC', value: localization.estimate?.utc ?? '—', mono: true },
                      { label: 'Celerity', value: `${num(localization.estimate?.celerity_m_s, 1)} m/s`, mono: true },
                      { label: 'Horizontal error', value: `${num(localization.errors?.horizontal_error_km, 2)} km`, mono: true },
                      { label: 'Time error', value: `${num(localization.errors?.time_error_s, 2)} s`, mono: true },
                      { label: 'First detection latency', value: `${num(localization.errors?.first_detection_latency_s, 1)} s`, mono: true },
                      { label: 'RMS residual', value: `${num(localization.errors?.rms_arrival_residual_s, 3)} s`, mono: true },
                      { label: 'Estimator confidence', value: pct(localization.confidence, 1) },
                    ]}
                  />
                </div>
                <div>
                  <KeyValue
                    rows={[
                      { label: 'Latitude σ', value: `${num(localization.uncertainty?.latitude_std_deg, 4)} deg`, mono: true },
                      { label: 'Longitude σ', value: `${num(localization.uncertainty?.longitude_std_deg, 4)} deg`, mono: true },
                      { label: 'Origin-time σ', value: `${num(localization.uncertainty?.origin_time_std_s, 1)} s`, mono: true },
                      { label: 'Celerity σ', value: `${num(localization.uncertainty?.celerity_std_m_s, 1)} m/s`, mono: true },
                      { label: 'Wind east σ', value: `${num(localization.uncertainty?.wind_east_std_m_s, 1)} m/s`, mono: true },
                      { label: 'Wind north σ', value: `${num(localization.uncertainty?.wind_north_std_m_s, 1)} m/s`, mono: true },
                      { label: '1σ horizontal', value: `${num(localization.uncertainty?.horizontal_sigma_km, 2)} km`, mono: true },
                      { label: '95% horizontal', value: `${num(localization.uncertainty?.horizontal_95pct_km, 2)} km`, mono: true },
                      { label: 'Bootstrap samples', value: String(localization.uncertainty?.bootstrap_samples ?? '—') },
                    ]}
                  />
                  <p className="small dim">{localization.uncertainty?.note}</p>
                </div>
              </div>
            ) : (
              <Alert tone="warning" title="Estimator returned no source">
                {localization.reason ?? 'Insufficient or inconsistent detections.'}
              </Alert>
            )}
            <p className="small dim">{localization.method}</p>
            {localization.residuals?.length ? (
              <DataTable columns={['Station', 'Modality', 'Observed (s)', 'Predicted (s)', 'Residual (s)', 'Normalized', 'σ (s)', 'SNR (dB)']} dense>
                {localization.residuals.map((residual) => (
                  <tr key={`${residual.modality}-${residual.station_code}`}>
                    <td><strong>{residual.station_code}</strong></td>
                    <td>{residual.modality}</td>
                    <td className="mono">{num(residual.observed_arrival_s, 2)}</td>
                    <td className="mono">{num(residual.predicted_arrival_s, 2)}</td>
                    <td className="mono">{num(residual.residual_s, 3)}</td>
                    <td className="mono">{num(residual.normalized_residual, 2)}</td>
                    <td className="mono">{num(residual.sigma_s, 2)}</td>
                    <td className="mono">{num(residual.snr_db, 1)}</td>
                  </tr>
                ))}
              </DataTable>
            ) : null}
          </>
        )}
      </Card>

      <Card
        title="Scenario comparison"
        eyebrow="Synthetic scenarios only — not validation against real events"
        actions={
          <Button size="sm" onClick={onCompare} loading={comparing} disabled={selectedRuns.length < 2}>
            Compare {selectedRuns.length} selected
          </Button>
        }
      >
        {history.length === 0 ? (
          <p className="dim small">No stored runs yet.</p>
        ) : (
          <div className="sim-compare-picker">
            {history.slice(0, 12).map((run) => (
              <label key={run.id} className="checkbox-row">
                <input
                  type="checkbox"
                  checked={selectedRuns.includes(run.id)}
                  onChange={() => onToggleSelected(run.id)}
                />
                {run.name}
              </label>
            ))}
          </div>
        )}
        {compareNote ? <Alert tone="info" title="Comparison note">{compareNote}</Alert> : null}
        {compareRows?.length ? (
          <DataTable columns={['Run', 'Type', 'Truth', 'Estimate error (km)', '95% (km)', 'Time error (s)', 'Classification', 'Runtime (ms)']} dense>
            {compareRows.map((row) => (
              <tr key={row.run_id}>
                <td><strong>{row.name}</strong><div className="small dim mono">{row.run_code}</div></td>
                <td>{row.scenario_type}</td>
                <td className="mono">{num(row.latitude, 3)}, {num(row.longitude, 3)}</td>
                <td className="mono">{num(row.localization_error_km, 2)}</td>
                <td className="mono">{num(row.localization_95pct_km, 2)}</td>
                <td className="mono">{num(row.localization_time_error_s, 2)}</td>
                <td>{row.classification ?? '—'}<div className="small dim">{pct(row.classification_confidence, 1)}</div></td>
                <td className="mono">{num(row.runtime_ms, 0)}</td>
              </tr>
            ))}
          </DataTable>
        ) : null}
      </Card>
    </div>
  )
}

function ResourcesTab({
  resources,
  error,
  onProbe,
  probing,
}: {
  resources: ResourcesPayload | null
  error: unknown
  onProbe: () => void
  probing: boolean
}) {
  if (error) return <ErrorBox error={error} onRetry={onProbe} />
  if (!resources) return <Loading label="Loading approved resource registry…" />
  return (
    <div className="stack">
      <Card
        title="Approved external resources"
        eyebrow={`${resources.approved_count} approved · ${resources.matching_data_found} with matching observational data`}
        actions={
          <Button size="sm" onClick={onProbe} loading={probing}>
            <Satellite size={12} /> Probe all live
          </Button>
        }
      >
        <Alert tone="info" title="Integration policy">
          {resources.policy} <strong>{resources.ingested_observational_datasets}</strong> observational datasets were
          ingested. Probe metadata is REAL_OBSERVATION only at the reachability/metadata level.
        </Alert>
        <div className="grid grid-4">
          <StatCard label="Approved" value={String(resources.approved_count)} tone="cyan" />
          <StatCard label="Public metadata" value={String(resources.items.filter((item) => item.public_metadata_available).length)} tone="green" />
          <StatCard label="Credential blocked" value={String(resources.access_summary.credential_required ?? 0)} tone="amber" />
          <StatCard label="Probed resources" value={String(resources.probed_resources)} hint={resources.latest_probe_at ?? 'never'} tone="violet" />
        </div>
        <DataTable columns={['Resource', 'Provider', 'Role', 'Access', 'Live probe', 'Matching data', 'Used in platform']} dense>
          {resources.items.map((item: ResourceEntry) => (
            <tr key={item.key}>
              <td>
                <strong>{item.name}</strong>
                <div className="small dim mono">{item.key}</div>
              </td>
              <td>{item.provider}</td>
              <td>{shortLabel(item.integration_role)}</td>
              <td><Badge tone={item.access_status === 'public' ? 'ok' : item.access_status === 'public_metadata_only' ? 'info' : item.access_status === 'credential_required' ? 'warn' : 'neutral'}>{shortLabel(item.access_status)}</Badge></td>
              <td>
                {item.latest_probe ? (
                  <span className="mono small">
                    {item.latest_probe.status_code ?? 'ERR'} · {num(item.latest_probe.latency_ms, 0)} ms
                    {!item.latest_probe.tls_verified ? ' · TLS unverified' : ''}
                  </span>
                ) : (
                  <span className="dim small">not probed</span>
                )}
              </td>
              <td>{item.matching_data_found ? <Badge tone="ok">yes</Badge> : <Badge tone="neutral">none found</Badge>}</td>
              <td className="small">{item.used_in_platform}</td>
            </tr>
          ))}
        </DataTable>
        <p className="small dim">{resources.note}</p>
      </Card>
      <Card title="Resource verification notes" eyebrow="Audited public evidence">
        <ul className="sim-list">
          {resources.items.map((item) => (
            <li key={item.key}>
              <strong>{item.name}:</strong> {item.verified_notes}
              {item.limitations.length ? <span className="dim"> Limits: {item.limitations.join(' ')}</span> : null}
            </li>
          ))}
        </ul>
      </Card>
    </div>
  )
}

function HistoryTab({
  runs,
  error,
  activeRunId,
  busy,
  selectedRuns,
  onToggleSelected,
  onOpen,
  onReproduce,
  onReport,
  onExport,
  onDelete,
  onCompare,
}: {
  runs: SimulationRun[]
  error: unknown
  activeRunId: number | null
  busy: string | null
  selectedRuns: number[]
  onToggleSelected: (id: number) => void
  onOpen: (run: SimulationRun) => void
  onReproduce: (run: SimulationRun) => void
  onReport: (run: SimulationRun) => void
  onExport: (run: SimulationRun) => void
  onDelete: (run: SimulationRun) => void
  onCompare: () => void
}) {
  if (error) return <ErrorBox error={error} />
  if (!runs.length) {
    return (
      <Card>
        <EmptyState
          title="No stored simulation runs"
          detail="Every run is persisted with its parameters, seed, config hash and full result. Run one from the mission-control panel."
          icon={<History size={26} />}
        />
      </Card>
    )
  }
  return (
    <Card
      title="Persisted simulation runs"
      eyebrow={`${runs.length} most recent · all SYNTHETIC_SIMULATION`}
      actions={
        <Button size="sm" variant="secondary" onClick={onCompare} disabled={selectedRuns.length < 2}>
          Compare selected
        </Button>
      }
    >
      <DataTable columns={['', 'Run', 'Scenario', 'Created', 'Classification', 'Loc. error', 'Runtime', 'Actions']} dense>
        {runs.map((run) => (
          <tr key={run.id} className={run.id === activeRunId ? 'sim-active-row' : ''}>
            <td>
              <input
                type="checkbox"
                aria-label={`Select ${run.run_code}`}
                checked={selectedRuns.includes(run.id)}
                onChange={() => onToggleSelected(run.id)}
              />
            </td>
            <td>
              <strong>{run.name}</strong>
              <div className="small dim mono">{run.run_code}</div>
            </td>
            <td>{SCENARIO_LABELS[run.scenario_type] ?? run.scenario_type}<div className="small dim">seed {run.seed}</div></td>
            <td className="mono small">{run.created_at?.replace('T', ' ').slice(0, 19) ?? '—'}</td>
            <td>
              {run.summary.classification.label ?? '—'}
              <div className="small dim">{pct(run.summary.classification.confidence, 1)}</div>
            </td>
            <td className="mono">{num(run.summary.localization.errors?.horizontal_error_km, 2)} km</td>
            <td className="mono">{num(run.runtime_ms, 0)} ms</td>
            <td>
              <div className="row sim-actions">
                <Button size="sm" variant="secondary" onClick={() => onOpen(run)} loading={busy === `load-${run.id}`} title="Load into mission control">
                  <Globe2 size={11} />
                </Button>
                <Button size="sm" variant="ghost" onClick={() => onReproduce(run)} loading={busy === `reproduce-${run.id}`} title="Reproduce with the same seed">
                  <RotateCcw size={11} />
                </Button>
                <Button size="sm" variant="ghost" onClick={() => onReport(run)} loading={busy === `report-${run.id}`} title="Generate PDF report">
                  <FileText size={11} />
                </Button>
                <Button size="sm" variant="ghost" onClick={() => onExport(run)} loading={busy === `export-${run.id}`} title="Export JSON">
                  <Download size={11} />
                </Button>
                <Button size="sm" variant="ghost" onClick={() => onDelete(run)} title="Delete run">
                  <Trash2 size={11} />
                </Button>
              </div>
            </td>
          </tr>
        ))}
      </DataTable>
    </Card>
  )
}
