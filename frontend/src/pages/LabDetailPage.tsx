import { useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, ChevronRight, FlaskConical, Play, RotateCcw, SlidersHorizontal } from 'lucide-react'
import { api } from '../lib/api'
import type { Experiment, LabChart, LabDefinition, LabMetric, LabResult } from '../lib/types'
import { formatInt, formatNumber } from '../lib/format'
import {
  Alert,
  Badge,
  Button,
  Card,
  DataTable,
  ErrorBox,
  Field,
  JsonBlock,
  Loading,
  PageHeader,
  Select,
  StatCard,
  useAsync,
} from '../components/ui'
import { LabChartView, LineSeriesChart } from '../components/charts'

interface LabDetailResponse {
  lab: LabDefinition
}

interface ExperimentList {
  items: Experiment[]
  total: number
}

interface BatchRun {
  value: number
  result: LabResult
}

export function LabDetailPage() {
  const { labKey } = useParams()
  const labQuery = useAsync<LabDetailResponse>(() => api.get(`/labs/${labKey}`), [labKey])
  const experiments = useAsync<ExperimentList>(() => api.get(`/experiments?lab_key=${labKey}&limit=20`), [labKey])
  const [params, setParams] = useState<Record<string, unknown>>({})
  const [seed, setSeed] = useState(42)
  const [name, setName] = useState('')
  const [result, setResult] = useState<LabResult | null>(null)
  const [experimentMeta, setExperimentMeta] = useState<Record<string, any> | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [batchParameter, setBatchParameter] = useState('')
  const [batchValues, setBatchValues] = useState('')
  const [batchRuns, setBatchRuns] = useState<BatchRun[] | null>(null)
  const [batchMetric, setBatchMetric] = useState('0')

  const lab = labQuery.data?.lab
  useEffect(() => {
    if (!lab) return
    const defaults: Record<string, unknown> = {}
    lab.params.forEach((param) => {
      defaults[param.key] = param.default
    })
    setParams(defaults)
    setName(lab.title)
    const firstNumeric = lab.params.find((param) => param.type === 'number' || param.type === 'integer')
    setBatchParameter(firstNumeric?.key ?? '')
    setBatchRuns(null)
    setResult(null)
  }, [lab])

  const numericParams = useMemo(() => (lab?.params ?? []).filter((param) => param.type === 'number' || param.type === 'integer'), [lab])

  const run = async () => {
    setBusy('run')
    setError(null)
    setNotice(null)
    try {
      const response = await api.post<{ experiment_id: number; experiment_code: string; duration_ms: number; config_hash: string; params: Record<string, unknown>; seed: number; result: LabResult }>('/labs/run', {
        lab_key: labKey,
        params,
        seed,
        name: name || lab?.title,
      })
      setResult(response.result)
      setExperimentMeta(response)
      setNotice(`Experiment ${response.experiment_code} stored (${formatNumber(response.duration_ms, 1)} ms).`)
      experiments.reload()
      setBatchRuns(null)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause))
    } finally {
      setBusy(null)
    }
  }

  const runBatch = async () => {
    const values = batchValues.split(',').map((value) => Number(value.trim())).filter((value) => Number.isFinite(value))
    if (values.length < 2) {
      setError('Enter at least two comma-separated numeric values for the sensitivity sweep.')
      return
    }
    setBusy('batch')
    setError(null)
    setNotice(null)
    try {
      const response = await api.post<{ experiment_code: string; parameter: string; values: number[]; runs: BatchRun[]; provenance: string; duration_ms: number }>('/labs/batch', {
        lab_key: labKey,
        base_params: params,
        parameter: batchParameter,
        values,
        seed,
      })
      setBatchRuns(response.runs)
      setNotice(`Batch ${response.experiment_code} completed: ${response.runs.length} parameter points in ${formatNumber(response.duration_ms, 1)} ms.`)
      experiments.reload()
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause))
    } finally {
      setBusy(null)
    }
  }

  const reproduce = async (experimentId: number) => {
    setBusy(`reproduce-${experimentId}`)
    setError(null)
    setNotice(null)
    try {
      const response = await api.post<{ experiment_code: string; config_hash_match: boolean; result: LabResult; provenance: string }>(`/experiments/${experimentId}/reproduce`)
      setResult(response.result)
      setExperimentMeta(response)
      setNotice(`Reproduction ${response.experiment_code} completed. Config hash match: ${response.config_hash_match ? 'yes' : 'no'}.`)
      experiments.reload()
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause))
    } finally {
      setBusy(null)
    }
  }

  const viewExperiment = async (experimentId: number) => {
    setBusy(`view-${experimentId}`)
    setError(null)
    try {
      const response = await api.get<{ experiment: Experiment }>(`/experiments/${experimentId}`)
      const stored = response.experiment.results
      if (stored && !('batch' in stored)) {
        setResult(stored as unknown as LabResult)
        setExperimentMeta({ experiment_code: response.experiment.experiment_code, duration_ms: response.experiment.duration_ms, config_hash: response.experiment.config_hash, seed: response.experiment.seed })
        if (stored.parameters) setParams(stored.parameters)
        setSeed(response.experiment.seed)
      } else {
        setNotice('This experiment is a batch sweep; its stored aggregate is visible in the experiment record, but the single-run result view is not available.')
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause))
    } finally {
      setBusy(null)
    }
  }

  const batchSeries = useMemo(() => {
    if (!batchRuns?.length) return []
    const firstMetrics = batchRuns[0].result.metrics ?? []
    const metricIndex = Number(batchMetric)
    const metric = firstMetrics[metricIndex]
    if (!metric) return []
    return [
      {
        name: `${metric.label}${metric.unit ? ` (${metric.unit})` : ''}`,
        x: batchRuns.map((run) => run.value),
        y: batchRuns.map((run) => {
          const value = run.result.metrics?.[metricIndex]?.value
          return typeof value === 'number' ? value : Number.NaN
        }),
        color: '#22d3ee',
      },
    ]
  }, [batchRuns, batchMetric])

  const batchMetricOptions = useMemo(() => {
    const metrics = batchRuns?.[0]?.result.metrics ?? []
    return metrics.map((metric, index) => ({ value: String(index), label: `${metric.label}${metric.unit ? ` (${metric.unit})` : ''}` }))
  }, [batchRuns])

  if (labQuery.loading) return <Loading label="Loading laboratory definition…" />
  if (labQuery.error) return <ErrorBox error={labQuery.error} onRetry={labQuery.reload} />
  if (!lab) return <ErrorBox error={new Error('Laboratory not found')} />

  return (
    <>
      <PageHeader
        eyebrow={`${lab.category} · ${lab.provenance}`}
        title={lab.title}
        subtitle={lab.description}
        actions={
          <>
            <Link to="/labs" className="btn btn-secondary btn-md"><ArrowLeft size={14} /> All laboratories</Link>
            <Button onClick={run} loading={busy === 'run'} title="Run the synthetic laboratory">
              <Play size={14} /> Run experiment
            </Button>
          </>
        }
      />

      <Alert tone="info" title="Synthetic laboratory compute">Every signed-in role may execute labs. Runs are stored as SYNTHETIC experiments with their parameters, seed and config hash. Viewer sessions cannot modify event records, stations or reports.</Alert>
      <div style={{ marginTop: 12 }}>
        <Alert tone="warning" title="Scientific status"><strong>{lab.scientific_status}</strong> All results are SYNTHETIC/model outputs and are never presented as observations.</Alert>
      </div>
      {error && <div style={{ marginTop: 12 }}><Alert tone="danger" title="Laboratory action failed" onDismiss={() => setError(null)}>{error}</Alert></div>}
      {notice && <div style={{ marginTop: 12 }}><Alert tone="success" onDismiss={() => setNotice(null)}>{notice}</Alert></div>}

      <div className="lab-layout mt-16">
        <aside className="lab-sidebar">
          <Card title="Parameters" eyebrow="Validated by the API" compact actions={<SlidersHorizontal size={13} />}>
            <div className="preset-row">
              {lab.presets.map((preset) => (
                <button key={preset.name} className="preset-btn" onClick={() => setParams({ ...params, ...preset.params })} title="Apply preset">
                  {preset.name}
                </button>
              ))}
            </div>
            <div className="lab-params">
              {lab.params.map((param) => (
                <Field key={param.key} label={`${param.label}${param.unit ? ` (${param.unit})` : ''}`} hint={param.description}>
                  {param.type === 'boolean' ? (
                    <label className="checkbox-row">
                      <input type="checkbox" checked={Boolean(params[param.key])} onChange={(event) => setParams({ ...params, [param.key]: event.target.checked })} />
                      enabled
                    </label>
                  ) : param.type === 'select' ? (
                    <Select
                      value={String(params[param.key] ?? param.default)}
                      onChange={(value) => setParams({ ...params, [param.key]: value })}
                      options={(param.options ?? []).map((value) => ({ value, label: value }))}
                    />
                  ) : param.type === 'number' || param.type === 'integer' ? (
                    <input
                      className="input"
                      type="number"
                      min={param.min}
                      max={param.max}
                      step={param.step ?? (param.type === 'integer' ? 1 : 'any')}
                      value={String(params[param.key] ?? param.default)}
                      onChange={(event) => setParams({ ...params, [param.key]: param.type === 'integer' ? Number.parseInt(event.target.value || '0', 10) : Number(event.target.value) })}
                    />
                  ) : (
                    <input className="input" value={String(params[param.key] ?? '')} onChange={(event) => setParams({ ...params, [param.key]: event.target.value })} />
                  )}
                </Field>
              ))}
              <Field label="Random seed">
                <input className="input" type="number" min="0" max="2147483647" value={seed} onChange={(event) => setSeed(Number(event.target.value))} />
              </Field>
              <Field label="Experiment name">
                <input className="input" value={name} onChange={(event) => setName(event.target.value)} />
              </Field>
            </div>
            <Button onClick={run} loading={busy === 'run'} className="w-full"><Play size={13} /> Run experiment</Button>
            <div className="tiny dim" style={{ marginTop: 8 }}>Configurations are hashed and stored. Re-running with the same parameters and seed reproduces the same output for deterministic labs.</div>
          </Card>
        </aside>

        <div className="stack">
          {result ? (
            <>
              <Card
                title={result.status === 'SYNTHETIC' ? 'Synthetic result' : 'Laboratory result'}
                eyebrow={experimentMeta?.experiment_code ? `${experimentMeta.experiment_code} · ${formatNumber(experimentMeta.duration_ms, 1)} ms` : result.provenance.label}
                actions={<Badge tone="synthetic">{result.provenance.label}</Badge>}
              >
                <div className="metric-grid">
                  {(result.metrics ?? []).map((metric: LabMetric, index) => (
                    <div className="metric-tile" key={`${metric.label}-${index}`}>
                      <div className="label">{metric.label}</div>
                      <div className="value">
                        {typeof metric.value === 'number' ? formatNumber(metric.value, 4) : String(metric.value)}
                        {metric.unit && <span className="unit"> {metric.unit}</span>}
                      </div>
                      {metric.note && <div className="note">{metric.note}</div>}
                    </div>
                  ))}
                </div>
                <div className="tiny dim" style={{ marginTop: 8 }}>{result.provenance.note}</div>
              </Card>

              <div className="result-chart-grid">
                {(result.charts ?? []).map((chart: LabChart, index) => (
                  <div className="result-chart-card" key={`${chart.title}-${index}`}>
                    <h3>{chart.title}</h3>
                    <LabChartView chart={chart} height={250} />
                    {chart.note && <div className="chart-note">{chart.note}</div>}
                  </div>
                ))}
              </div>

              {(result.tables ?? []).map((table, index) => (
                <Card key={`${table.title}-${index}`} title={table.title} eyebrow={table.note}>
                  <DataTable columns={table.columns} dense>
                    {table.rows.map((row, rowIndex) => (
                      <tr key={rowIndex}>
                        {row.map((cell, cellIndex) => (
                          <td key={cellIndex} className={typeof cell === 'number' ? 'num' : 'small'}>
                            {typeof cell === 'number' ? formatNumber(cell, 3) : String(cell ?? '—')}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </DataTable>
                </Card>
              ))}

              <div className="grid grid-2">
                <Card title="Interpretation" eyebrow="What the model says">
                  <ul className="honesty-list">{(result.interpretation ?? []).map((item) => <li key={item}>{item}</li>)}</ul>
                </Card>
                <Card title="Limitations" eyebrow="What it does not say">
                  <ul className="honesty-list">{(result.limitations ?? []).map((item) => <li key={item}>{item}</li>)}</ul>
                  <JsonBlock value={{ config_hash: result.config_hash, seed: result.seed, parameters: result.parameters }} label="Stored configuration" />
                </Card>
              </div>
            </>
          ) : (
            <Card title="Ready to compute" eyebrow="No result in this session">
              <div className="empty-state" style={{ padding: 36 }}>
                <FlaskConical size={26} />
                <h3>Configure parameters and run the laboratory</h3>
                <p className="small">The API validates ranges and executes the real computation. Result charts and tables appear here, labeled SYNTHETIC.</p>
              </div>
            </Card>
          )}

          <Card title="Batch sensitivity" eyebrow="One parameter sweeps, real repeated runs">
            <div className="grid grid-3">
              <Field label="Parameter">
                <Select value={batchParameter} onChange={setBatchParameter} options={numericParams.map((param) => ({ value: param.key, label: `${param.label}${param.unit ? ` (${param.unit})` : ''}` }))} />
              </Field>
              <Field label="Values (comma separated)" className="search-field">
                <input className="input" value={batchValues} onChange={(event) => setBatchValues(event.target.value)} placeholder="e.g. 10, 20, 40, 80" />
              </Field>
              <div style={{ display: 'flex', alignItems: 'flex-end' }}>
                <Button onClick={runBatch} loading={busy === 'batch'} disabled={!batchParameter} className="w-full"><ChevronRight size={13} /> Run sweep</Button>
              </div>
            </div>
            {batchRuns && batchRuns.length > 0 && (
              <>
                <div className="divider" />
                <Field label="Chart metric">
                  <Select value={batchMetric} onChange={setBatchMetric} options={batchMetricOptions} />
                </Field>
                <LineSeriesChart series={batchSeries} xLabel={batchParameter} yLabel={batchMetricOptions.find((item) => item.value === batchMetric)?.label} height={240} />
                <DataTable columns={['Parameter value', 'Status', ...(batchRuns[0].result.metrics ?? []).slice(0, 4).map((metric) => metric.label)]} dense>
                  {batchRuns.map((run) => (
                    <tr key={run.value}>
                      <td className="num">{run.value}</td>
                      <td><Badge tone="synthetic">{run.result.status}</Badge></td>
                      {(run.result.metrics ?? []).slice(0, 4).map((metric, index) => (
                        <td key={index} className="num">{typeof metric.value === 'number' ? formatNumber(metric.value, 3) : String(metric.value)}</td>
                      ))}
                    </tr>
                  ))}
                </DataTable>
              </>
            )}
          </Card>

          <Card title="Experiment history" eyebrow={`${experiments.data?.total ?? 0} stored runs for this lab`}>
            <div className="row" style={{ justifyContent: 'flex-end', marginBottom: 8 }}>
              <Button variant="ghost" size="sm" onClick={() => experiments.reload()}><RotateCcw size={12} /> Refresh</Button>
            </div>
            {experiments.loading ? (
              <Loading label="Loading experiments…" inline />
            ) : experiments.error ? (
              <ErrorBox error={experiments.error} onRetry={experiments.reload} />
            ) : (experiments.data?.items.length ?? 0) > 0 ? (
              <DataTable columns={['Code', 'Name', 'Seed', 'Hash', 'Status', 'Duration', 'Created', 'Actions']} dense>
                {experiments.data?.items.map((experiment) => (
                  <tr key={experiment.id}>
                    <td className="mono tiny">{experiment.experiment_code}</td>
                    <td className="small">{experiment.name}</td>
                    <td className="num">{experiment.seed}</td>
                    <td className="mono tiny">{experiment.config_hash.slice(0, 12)}…</td>
                    <td><Badge tone={experiment.status === 'completed' ? 'ok' : 'warn'}>{experiment.status}</Badge></td>
                    <td className="num">{formatNumber(experiment.duration_ms, 1)} ms</td>
                    <td className="small nowrap">{new Date(experiment.created_at).toLocaleString()}</td>
                    <td className="actions-cell">
                      <button className="btn btn-ghost btn-sm" onClick={() => viewExperiment(experiment.id)} disabled={busy === `view-${experiment.id}`}>View</button>
                      <button className="btn btn-ghost btn-sm" onClick={() => reproduce(experiment.id)} disabled={busy === `reproduce-${experiment.id}`}>Reproduce</button>
                    </td>
                  </tr>
                ))}
              </DataTable>
            ) : (
              <p className="small muted">No experiments have been stored for this laboratory yet.</p>
            )}
            <div className="tiny dim" style={{ marginTop: 8 }}>Batch sweeps are stored too; batch reproduction requires re-running the stored sweep, which the API reports explicitly.</div>
          </Card>
        </div>
      </div>

      <div className="mt-16">
        <Card title="Result integrity" eyebrow="Hash comparison">
          <div className="grid grid-3">
            <StatCard label="Config hash" value={result ? String(result.config_hash).slice(0, 16) : '—'} hint="SHA-256-based deterministic lab config hash" tone="cyan" />
            <StatCard label="Seed" value={String(result?.seed ?? seed)} hint="Controls stochastic components" tone="violet" />
            <StatCard label="Status" value={result?.status ?? 'not run'} hint="SYNTHETIC label is mandatory" tone="green" />
          </div>
        </Card>
      </div>

      <div className="mt-16 row" style={{ gap: 8 }}>
        <Link to="/labs" className="btn btn-ghost btn-sm"><ArrowLeft size={12} /> Laboratory catalog</Link>
        <Link to="/pipelines" className="btn btn-ghost btn-sm">Open pipeline builder</Link>
        <span className="tiny dim" style={{ marginLeft: 'auto' }}>Stored run count: {formatInt(experiments.data?.total ?? 0)} · results served by FastAPI</span>
      </div>
    </>
  )
}
