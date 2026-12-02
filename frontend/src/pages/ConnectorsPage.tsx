import { useEffect, useMemo, useState } from 'react'
import { AlertTriangle, CloudDownload, ExternalLink, Globe2, Play, Radio, RefreshCw, ServerCog } from 'lucide-react'
import { api } from '../lib/api'
import type { Connector } from '../lib/types'
import { formatDate, formatInt } from '../lib/format'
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
  Loading,
  PageHeader,
  StatCard,
  Tabs,
  useAsync,
} from '../components/ui'

interface ConnectorList {
  items: Connector[]
  total: number
  notice: string
}

interface ImportJob {
  id: number
  source_key: string
  status: string
  request_json: Record<string, unknown>
  records_received: number
  records_imported: number
  message: string
  result_json: Record<string, unknown> | null
  requested_at: string
  completed_at: string | null
}

interface TestResponse {
  connector: Connector
  result: {
    source_key: string
    source_name: string
    status: string
    ok: boolean
    endpoint: string
    retrieved_at: string
    license: string
    records: Record<string, unknown>[]
    warnings: string[]
    metadata: Record<string, unknown>
  }
  notice: string
}

type ParamValues = Record<string, string | boolean>

const TABS = [
  { key: 'connectors', label: 'Live sources' },
  { key: 'jobs', label: 'Import jobs' },
]

function defaultsFor(connector: Connector): ParamValues {
  const values: ParamValues = {}
  connector.parameters.forEach((parameter) => {
    values[parameter.key] = typeof parameter.default === 'boolean' ? parameter.default : String(parameter.default ?? '')
  })
  return values
}

function recordColumns(records: Record<string, unknown>[]): string[] {
  const keys: string[] = []
  records.slice(0, 5).forEach((record) => {
    Object.keys(record).forEach((key) => {
      if (!keys.includes(key)) keys.push(key)
    })
  })
  return keys.slice(0, 12)
}

function cell(value: unknown): string {
  if (value === null || value === undefined) return '—'
  if (Array.isArray(value)) return value.join(', ')
  if (typeof value === 'object') return JSON.stringify(value)
  const text = String(value)
  return text.length > 90 ? `${text.slice(0, 87)}…` : text
}

export function ConnectorsPage() {
  const { canWrite } = useAuth()
  const connectors = useAsync<ConnectorList>(() => api.get('/connectors'))
  const jobs = useAsync<{ items: ImportJob[]; total: number }>(() => api.get('/connectors/import-jobs'))
  const [tab, setTab] = useState('connectors')
  const [selectedKey, setSelectedKey] = useState('')
  const [paramValues, setParamValues] = useState<Record<string, ParamValues>>({})
  const [importEvents, setImportEvents] = useState(true)
  const [limit, setLimit] = useState('10')
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [testResult, setTestResult] = useState<TestResponse | null>(null)
  const [importResult, setImportResult] = useState<Record<string, any> | null>(null)

  const items = connectors.data?.items ?? []
  const selected = items.find((item) => item.key === selectedKey) ?? items[0] ?? null

  useEffect(() => {
    if (!items.length) return
    setParamValues((current) => {
      const next = { ...current }
      items.forEach((connector) => {
        if (!next[connector.key]) next[connector.key] = defaultsFor(connector)
      })
      return next
    })
    if (!selectedKey) setSelectedKey(items[0].key)
  }, [items, selectedKey])

  const values = selected ? paramValues[selected.key] ?? defaultsFor(selected) : {}

  const setValue = (key: string, value: string | boolean) => {
    if (!selected) return
    setParamValues((current) => ({
      ...current,
      [selected.key]: { ...(current[selected.key] ?? defaultsFor(selected)), [key]: value },
    }))
  }

  const payloadParams = useMemo(() => {
    if (!selected) return {}
    const payload: Record<string, unknown> = {}
    Object.entries(values).forEach(([key, value]) => {
      if (typeof value === 'boolean') {
        if (value) payload[key] = true
        return
      }
      if (value !== '') payload[key] = value
    })
    return payload
  }, [selected, values])

  const runTest = async () => {
    if (!selected) return
    setBusy('test')
    setError(null)
    setNotice(null)
    setTestResult(null)
    setImportResult(null)
    try {
      const response = await api.post<TestResponse>(`/connectors/${selected.key}/test`, { params: payloadParams })
      setTestResult(response)
      setNotice(`Connector responded with ${response.result.records.length} preview record(s). Testing does not import anything.`)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause))
    } finally {
      setBusy(null)
    }
  }

  const runImport = async () => {
    if (!selected) return
    setBusy('import')
    setError(null)
    setNotice(null)
    setImportResult(null)
    try {
      const response = await api.post<Record<string, any>>(`/connectors/${selected.key}/import`, {
        limit: Number(limit) || 20,
        import_events: importEvents,
        params: payloadParams,
      })
      setImportResult(response)
      setNotice(`Import job ${String(response.job?.id ?? '')} finished with status “${String(response.job?.status ?? 'unknown')}”. ${String(response.job?.message ?? '')}`)
      jobs.reload()
      connectors.reload()
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause))
    } finally {
      setBusy(null)
    }
  }

  if (connectors.loading || jobs.loading) return <Loading label="Loading external connector registry…" />
  if (connectors.error) return <ErrorBox error={connectors.error} onRetry={connectors.reload} />
  if (jobs.error) return <ErrorBox error={jobs.error} onRetry={jobs.reload} />

  const previewColumns = testResult ? recordColumns(testResult.result.records) : []

  return (
    <>
      <PageHeader
        eyebrow="External data"
        title="Live connectors"
        subtitle="Query real public catalog and metadata services on demand, with explicit errors and no synthetic substitution. A successful request proves reachability, not scientific validation or continuous ingestion."
        actions={
          <>
            <Button variant="secondary" onClick={() => { connectors.reload(); jobs.reload() }}><RefreshCw size={14} /> Refresh</Button>
            <Button onClick={runTest} loading={busy === 'test'} disabled={!selected}><Play size={14} /> Test connector</Button>
          </>
        }
      />

      <Alert tone="warning" title="External data boundary">{connectors.data?.notice}</Alert>

      <div className="grid grid-4 mt-16" style={{ marginBottom: 16 }}>
        <StatCard label="Connectors" value={formatInt(connectors.data?.total ?? 0)} hint="Documented public endpoints" tone="cyan" icon={<Globe2 size={13} />} />
        <StatCard label="Import-capable" value={formatInt(items.filter((item) => item.import_supported).length)} hint="Catalog events or station metadata" tone="violet" icon={<CloudDownload size={13} />} />
        <StatCard label="Import jobs" value={formatInt(jobs.data?.total ?? 0)} hint="Recorded requests with outcomes" tone="green" icon={<ServerCog size={13} />} />
        <StatCard label="Requires network" value={formatInt(items.filter((item) => item.requires_network).length)} hint="No offline fallback data is fabricated" tone="amber" icon={<Radio size={13} />} />
      </div>

      {!canWrite && <Alert tone="info" title="Read-only session">Testing is available to any signed-in role. Importing external records requires an analyst, researcher or administrator role.</Alert>}
      {error && <div style={{ marginTop: 12 }}><Alert tone="danger" title="Connector request failed" onDismiss={() => setError(null)}>{error}</Alert></div>}
      {notice && <div style={{ marginTop: 12 }}><Alert tone="success" onDismiss={() => setNotice(null)}>{notice}</Alert></div>}

      <Tabs tabs={TABS.map((item) => ({ ...item, count: item.key === 'connectors' ? items.length : jobs.data?.total }))} active={tab} onChange={setTab} />

      {tab === 'connectors' && (
        <div className="connector-layout">
          <Card title="Connector registry" eyebrow={`${items.length} sources`} compact>
            <div className="project-list">
              {items.map((connector) => (
                <button key={connector.key} className={`project-list-item ${connector.key === selected?.key ? 'active' : ''}`} onClick={() => { setSelectedKey(connector.key); setTestResult(null); setImportResult(null) }}>
                  <span className="project-title">{connector.name}</span>
                  <span className="tiny dim">{connector.category} · {connector.data_type}</span>
                  <div className="row" style={{ gap: 4 }}>
                    {connector.real_data && <Badge tone="real">REAL</Badge>}
                    {connector.import_supported && <Badge tone="info">import</Badge>}
                    {connector.last_job && <Badge tone={connector.last_job.status === 'completed' ? 'ok' : 'warn'}>{String(connector.last_job.status)}</Badge>}
                  </div>
                </button>
              ))}
            </div>
          </Card>

          <div className="stack" style={{ minWidth: 0 }}>
            {selected && (
              <>
                <Card
                  title={selected.name}
                  eyebrow={`${selected.category} · ${selected.endpoint}`}
                  actions={<div className="row" style={{ gap: 5 }}>{selected.real_data && <Badge tone="real">REAL EXTERNAL</Badge>}{selected.requires_network && <Badge tone="neutral">network</Badge>}</div>}
                >
                  <p className="small" style={{ lineHeight: 1.6 }}>{selected.description}</p>
                  <div className="row" style={{ gap: 8, marginTop: 8, flexWrap: 'wrap' }}>
                    <a className="btn btn-ghost btn-sm" href={selected.documentation} target="_blank" rel="noopener noreferrer">Documentation <ExternalLink size={11} /></a>
                    <a className="btn btn-ghost btn-sm" href={selected.endpoint} target="_blank" rel="noopener noreferrer">Endpoint <ExternalLink size={11} /></a>
                    <span className="tiny dim">{selected.license}</span>
                  </div>
                  <div className="divider" />
                  <div className="grid grid-2">
                    <div>
                      <div className="eyebrow">Request parameters</div>
                      <div className="stack" style={{ gap: 8 }}>
                        {selected.parameters.map((parameter) => (
                          <Field key={parameter.key} label={`${parameter.key}${parameter.type === 'number' ? ' (number)' : parameter.type === 'boolean' ? ' (flag)' : ''}`} hint={parameter.min !== undefined || parameter.max !== undefined ? `range ${parameter.min ?? '—'} – ${parameter.max ?? '—'}` : undefined}>
                            {parameter.type === 'boolean' ? (
                              <label className="checkbox-row">
                                <input type="checkbox" checked={Boolean(values[parameter.key])} onChange={(event) => setValue(parameter.key, event.target.checked)} />
                                enabled
                              </label>
                            ) : (
                              <input
                                className="input"
                                type={parameter.type === 'number' ? 'number' : 'text'}
                                min={parameter.min}
                                max={parameter.max}
                                value={String(values[parameter.key] ?? '')}
                                onChange={(event) => setValue(parameter.key, event.target.value)}
                                placeholder={parameter.type === 'text' ? 'optional' : undefined}
                              />
                            )}
                          </Field>
                        ))}
                      </div>
                    </div>
                    <div>
                      <div className="eyebrow">Actions</div>
                      <div className="row" style={{ gap: 8, marginBottom: 10 }}>
                        <Button onClick={runTest} loading={busy === 'test'}><Play size={13} /> Test only</Button>
                        <Button variant="secondary" onClick={runImport} loading={busy === 'import'} disabled={!canWrite || !selected.import_supported} title={selected.import_supported ? 'Import external records' : 'This connector does not import domain records'}>
                          <CloudDownload size={13} /> Import
                        </Button>
                      </div>
                      <Field label="Import limit" hint="Requests more records from the external service; response preview remains bounded.">
                        <input className="input" type="number" min={1} max={200} value={limit} onChange={(event) => setLimit(event.target.value)} />
                      </Field>
                      <label className="checkbox-row" style={{ marginTop: 8 }}>
                        <input type="checkbox" checked={importEvents} onChange={(event) => setImportEvents(event.target.checked)} />
                        Import returned records into the local database
                      </label>
                      <div className="tiny dim" style={{ marginTop: 8 }}>
                        Import is supported for CNEOS fireballs, USGS earthquakes and FDSN station metadata. Unchecking import means the request is inspection-only. No synthetic fallback is used.
                      </div>
                    </div>
                  </div>
                  <div className="divider" />
                  <div className="eyebrow">Documented limitations</div>
                  <ul className="honesty-list">{selected.limitations.map((item) => <li key={item}>{item}</li>)}</ul>
                </Card>

                {testResult && (
                  <Card title="Connector test result" eyebrow={`${testResult.result.source_name} · ${testResult.result.status} · ${formatDate(testResult.result.retrieved_at)}`} actions={<Badge tone={testResult.result.ok ? 'ok' : 'danger'}>{testResult.result.ok ? 'responded' : testResult.result.status}</Badge>}>
                    <div className="row" style={{ gap: 12, flexWrap: 'wrap', marginBottom: 8 }}>
                      <span className="small"><span className="dim">Endpoint:</span> <span className="mono tiny">{testResult.result.endpoint}</span></span>
                      <span className="small"><span className="dim">License:</span> {testResult.result.license}</span>
                    </div>
                    {testResult.result.warnings.length > 0 && <Alert tone="warning" title="Connector warnings">{testResult.result.warnings.join(' · ')}</Alert>}
                    {testResult.result.records.length > 0 ? (
                      <DataTable columns={previewColumns} dense>
                        {testResult.result.records.map((record, index) => (
                          <tr key={index}>
                            {previewColumns.map((column) => <td key={column} className="small">{cell(record[column])}</td>)}
                          </tr>
                        ))}
                      </DataTable>
                    ) : <p className="small muted">The connector returned no records. This is reported as an empty result, not filled with synthetic records.</p>}
                    <div className="tiny dim" style={{ marginTop: 8 }}>{testResult.notice}</div>
                    <JsonBlock value={{ result: testResult.result, metadata: testResult.result.metadata }} label="Connector response JSON" />
                  </Card>
                )}

                {importResult && (
                  <Card title="Import outcome" eyebrow={`Job ${String(importResult.job?.id ?? '')} · ${String(importResult.job?.status ?? '')}`}>
                    <div className="grid grid-3">
                      <div className="metric-tile"><div className="label">Records received</div><div className="value">{formatInt(Number(importResult.job?.records_received ?? 0))}</div></div>
                      <div className="metric-tile"><div className="label">Records imported</div><div className="value">{formatInt(Number(importResult.job?.records_imported ?? 0))}</div></div>
                      <div className="metric-tile"><div className="label">Status</div><div className="value" style={{ fontSize: 15 }}>{String(importResult.job?.status ?? '—')}</div></div>
                    </div>
                    <p className="small" style={{ marginTop: 8 }}>{String(importResult.job?.message ?? importResult.message ?? '')}</p>
                    <JsonBlock value={importResult} label="Import payload" />
                  </Card>
                )}
              </>
            )}
          </div>
        </div>
      )}

      {tab === 'jobs' && (
        <Card title="Import job history" eyebrow={`${jobs.data?.total ?? 0} recorded jobs`}>
          {(jobs.data?.items.length ?? 0) > 0 ? (
            <DataTable columns={['Job', 'Source', 'Status', 'Received', 'Imported', 'Requested', 'Completed', 'Message']} dense>
              {jobs.data?.items.map((job) => (
                <tr key={job.id}>
                  <td className="num">{job.id}</td>
                  <td className="mono tiny">{job.source_key}</td>
                  <td><Badge tone={job.status === 'completed' ? 'ok' : job.status === 'failed' ? 'danger' : 'warn'}>{job.status}</Badge></td>
                  <td className="num">{formatInt(job.records_received)}</td>
                  <td className="num">{formatInt(job.records_imported)}</td>
                  <td className="small nowrap">{formatDate(job.requested_at)}</td>
                  <td className="small nowrap">{formatDate(job.completed_at)}</td>
                  <td className="small">{job.message || '—'}</td>
                </tr>
              ))}
            </DataTable>
          ) : <p className="small muted">No connector requests recorded. Testing does not create an import job; only the import action does.</p>}
          <div className="tiny dim" style={{ marginTop: 8 }}>Failed jobs remain visible with their error message. Re-running is a new explicit request.</div>
        </Card>
      )}

      <div className="mt-16 grid grid-2">
        <Card title="External dependency policy" eyebrow="What happens when a source is down">
          <ul className="honesty-list">
            <li>A failed request returns an explicit error; no synthetic records are substituted.</li>
            <li>Catalog metadata is not a waveform, detection or validated measurement by SKYQUAKE.</li>
            <li>Retrieved records preserve source URL, license and retrieval time where the connector supplies them.</li>
            <li>Tests require network access and may be rate-limited by the external provider.</li>
          </ul>
        </Card>
        <Card title="Operational boundary" eyebrow="Not a live feed">
          <div className="row" style={{ gap: 6, marginBottom: 8 }}><AlertTriangle size={14} className="dim" /><span className="small">Connectors are request/response integrations, not continuously streaming ingestion.</span></div>
          <ul className="honesty-list">
            <li>No background polling scheduler is running.</li>
            <li>No external service is monitored for availability between requests.</li>
            <li>No credential or API key is bundled for restricted providers.</li>
            <li>Imported real metadata does not create synthetic observations or waveforms.</li>
          </ul>
          <div className="pill-row" style={{ marginTop: 8 }}>
            <span className="badge badge-neutral">NASA CNEOS</span>
            <span className="badge badge-neutral">USGS</span>
            <span className="badge badge-neutral">EarthScope</span>
            <span className="badge badge-neutral">GEOFON</span>
            <span className="badge badge-neutral">NOAA</span>
          </div>
        </Card>
      </div>
    </>
  )
}
