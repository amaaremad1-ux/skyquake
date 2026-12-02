import { useEffect, useMemo, useState } from 'react'
import { Activity, Cpu, Database, FileWarning, RefreshCw, ScrollText, ShieldCheck, Timer, Wifi } from 'lucide-react'
import { api } from '../lib/api'
import { formatBytes, formatDate, formatInt, formatNumber } from '../lib/format'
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
  PageHeader,
  StatCard,
  Tabs,
  useAsync,
} from '../components/ui'

interface Health {
  status: string
  app: string
  version: string
  environment: string
  database: string
  time: string
  synthetic_labs: number
  notice: string
}

interface Performance {
  process: { pid: number; cpu_percent: number; rss_mb: number; vms_mb: number; threads: number; python: string }
  host: { platform: string; cpu_count: number; load_percent: number; memory_used_percent: number }
  storage: { data_dir_bytes: number; database_bytes: number | null; disk_total_bytes: number; disk_free_bytes: number }
  request_metrics: {
    started_at: string
    uptime_seconds: number
    total_requests: number
    server_error_count: number
    requests_per_minute: number
    latency_ms: { p50: number | null; p95: number | null; samples: number }
    status_counts: Record<string, number>
    top_paths: [string, number][]
    recent: { method: string; path: string; status_code: number; duration_ms: number; at: string }[]
    provenance: string
  }
  database: { engine: string; events: number; observations: number; experiments: number }
  measured: boolean
  note: string
}

interface Limitations {
  scientific: string[]
  data: string[]
  operations: string[]
}

interface AuditRow {
  id: number
  user_email: string
  action: string
  subject: string
  detail_json: Record<string, unknown>
  created_at: string
}

interface AuditResponse {
  items: AuditRow[]
  total: number
}

const TABS = [
  { key: 'overview', label: 'System status' },
  { key: 'performance', label: 'Measured performance' },
  { key: 'limitations', label: 'Limitations' },
  { key: 'audit', label: 'Audit log' },
]

function duration(seconds: number): string {
  if (!Number.isFinite(seconds)) return '—'
  if (seconds < 120) return `${seconds.toFixed(0)} s`
  if (seconds < 7200) return `${(seconds / 60).toFixed(1)} min`
  return `${(seconds / 3600).toFixed(2)} h`
}

export function SystemPage() {
  const { user } = useAuth()
  const health = useAsync<Health>(() => api.get('/system/health'))
  const performance = useAsync<Performance>(() => api.get('/system/performance'))
  const limitations = useAsync<Limitations>(() => api.get('/system/limitations'))
  const canAudit = Boolean(user && ['administrator', 'researcher', 'reviewer'].includes(user.role))
  const audit = useAsync<AuditResponse | null>(
    () => (canAudit ? api.get('/system/audit?limit=200') : Promise.resolve(null)),
    [canAudit],
  )
  const [tab, setTab] = useState('overview')
  const [autoRefresh, setAutoRefresh] = useState(false)
  const [actionFilter, setActionFilter] = useState('')
  const [auditLoading, setAuditLoading] = useState(false)
  const [auditError, setAuditError] = useState<string | null>(null)
  const [auditRows, setAuditRows] = useState<AuditRow[] | null>(null)

  useEffect(() => {
    if (!autoRefresh) return
    const handle = window.setInterval(() => {
      health.reload()
      performance.reload()
      if (canAudit) audit.reload()
    }, 5000)
    return () => window.clearInterval(handle)
  }, [autoRefresh, canAudit, health, performance, audit])

  const runAuditQuery = async () => {
    if (!canAudit) return
    setAuditLoading(true)
    setAuditError(null)
    try {
      const response = await api.get<AuditResponse>(`/system/audit?limit=200${actionFilter.trim() ? `&action=${encodeURIComponent(actionFilter.trim())}` : ''}`)
      setAuditRows(response.items)
    } catch (cause) {
      setAuditError(cause instanceof Error ? cause.message : String(cause))
    } finally {
      setAuditLoading(false)
    }
  }

  const auditItems = auditRows ?? audit.data?.items ?? []
  const perf = performance.data
  const statusCounts = useMemo(() => Object.entries(perf?.request_metrics.status_counts ?? {}), [perf])

  if (health.loading || performance.loading || limitations.loading) return <Loading label="Reading measured system state…" />
  if (health.error) return <ErrorBox error={health.error} onRetry={health.reload} />
  if (performance.error) return <ErrorBox error={performance.error} onRetry={performance.reload} />
  if (limitations.error) return <ErrorBox error={limitations.error} onRetry={limitations.reload} />

  return (
    <>
      <PageHeader
        eyebrow="Operations"
        title="System monitor"
        subtitle="Process, host, storage, request latency, health and audit state measured from this running API instance. No synthetic live telemetry is displayed."
        actions={
          <>
            <label className="checkbox-row" style={{ marginRight: 8 }}>
              <input type="checkbox" checked={autoRefresh} onChange={(event) => setAutoRefresh(event.target.checked)} />
              Auto-refresh 5 s
            </label>
            <Button variant="secondary" onClick={() => { health.reload(); performance.reload(); limitations.reload(); if (canAudit) audit.reload() }}>
              <RefreshCw size={14} /> Refresh
            </Button>
          </>
        }
      />

      <Alert tone={health.data?.status === 'ok' ? 'success' : 'danger'} title={`API status: ${health.data?.status ?? 'unknown'}`}>
        {health.data?.notice} Measured at {formatDate(health.data?.time)}.
      </Alert>

      <div className="grid grid-4 mt-16" style={{ marginBottom: 16 }}>
        <StatCard label="API health" value={health.data?.status ?? '—'} hint={`${health.data?.app} v${health.data?.version} · ${health.data?.environment}`} tone={health.data?.status === 'ok' ? 'green' : 'red'} icon={<ShieldCheck size={13} />} />
        <StatCard label="Request p95" value={`${formatNumber(perf?.request_metrics.latency_ms.p95, 1)} ms`} hint={`${formatInt(perf?.request_metrics.latency_ms.samples)} timed requests`} tone="cyan" icon={<Timer size={13} />} />
        <StatCard label="Process RSS" value={`${formatNumber(perf?.process.rss_mb, 1)} MB`} hint={`PID ${perf?.process.pid} · ${formatInt(perf?.process.threads)} threads`} tone="violet" icon={<Cpu size={13} />} />
        <StatCard label="Server errors" value={formatInt(perf?.request_metrics.server_error_count)} hint={`${formatInt(perf?.request_metrics.total_requests)} total requests`} tone={perf?.request_metrics.server_error_count ? 'red' : 'green'} icon={<Activity size={13} />} />
      </div>

      <Tabs tabs={TABS.map((item) => ({ ...item, count: item.key === 'audit' ? (canAudit ? auditItems.length : undefined) : undefined }))} active={tab} onChange={setTab} />

      {tab === 'overview' && (
        <div className="stack">
          <div className="grid grid-2">
            <Card title="Runtime identity" eyebrow="Measured from the live process">
              <KeyValue rows={[
                { label: 'Application', value: `${health.data?.app} ${health.data?.version}` },
                { label: 'Environment', value: health.data?.environment ?? '—' },
                { label: 'Database', value: health.data?.database ?? '—' },
                { label: 'Database engine', value: perf?.database.engine ?? '—', mono: true },
                { label: 'Python', value: perf?.process.python ?? '—', mono: true },
                { label: 'Platform', value: perf?.host.platform ?? '—' },
                { label: 'Synthetic labs', value: formatInt(health.data?.synthetic_labs), mono: true },
                { label: 'Uptime', value: duration(perf?.request_metrics.uptime_seconds ?? 0), mono: true },
              ]} />
            </Card>
            <Card title="Database content" eyebrow="Stored record counts">
              <div className="grid grid-3">
                <div className="metric-tile"><div className="label">Events</div><div className="value">{formatInt(perf?.database.events)}</div></div>
                <div className="metric-tile"><div className="label">Observations</div><div className="value">{formatInt(perf?.database.observations)}</div></div>
                <div className="metric-tile"><div className="label">Experiments</div><div className="value">{formatInt(perf?.database.experiments)}</div></div>
              </div>
              <div className="divider" />
              <KeyValue rows={[
                { label: 'Database file', value: formatBytes(perf?.storage.database_bytes), mono: true },
                { label: 'Data directory', value: formatBytes(perf?.storage.data_dir_bytes), mono: true },
                { label: 'Disk free', value: formatBytes(perf?.storage.disk_free_bytes), mono: true },
                { label: 'Disk total', value: formatBytes(perf?.storage.disk_total_bytes), mono: true },
              ]} />
            </Card>
          </div>

          <Card title="HTTP status distribution" eyebrow="This process since start">
            <div className="pill-row">
              {statusCounts.map(([code, count]) => (
                <span className={`badge ${code.startsWith('2') ? 'badge-ok' : code.startsWith('4') ? 'badge-warn' : 'badge-danger'}`} key={code}>{code}: {formatInt(count)}</span>
              ))}
              {statusCounts.length === 0 && <span className="small muted">No requests recorded since process start.</span>}
            </div>
            <div className="divider" />
            <div className="grid grid-3">
              <div className="metric-tile"><div className="label">Requests / minute</div><div className="value">{formatNumber(perf?.request_metrics.requests_per_minute, 2)}</div><div className="note">Since process start, not a capacity claim</div></div>
              <div className="metric-tile"><div className="label">p50 latency</div><div className="value">{formatNumber(perf?.request_metrics.latency_ms.p50, 1)} <span className="unit">ms</span></div></div>
              <div className="metric-tile"><div className="label">p95 latency</div><div className="value">{formatNumber(perf?.request_metrics.latency_ms.p95, 1)} <span className="unit">ms</span></div></div>
            </div>
            <div className="tiny dim" style={{ marginTop: 8 }}>{perf?.request_metrics.provenance}</div>
          </Card>

          <div className="grid grid-2">
            <Card title="Top request paths" eyebrow="Counted in-process">
              {perf?.request_metrics.top_paths.length ? (
                <DataTable columns={['Path', 'Count']} dense>
                  {perf.request_metrics.top_paths.map(([path, count]) => (
                    <tr key={path}><td className="mono tiny">{path}</td><td className="num">{formatInt(count)}</td></tr>
                  ))}
                </DataTable>
              ) : <p className="small muted">No requests recorded yet.</p>}
            </Card>
            <Card title="Recent requests" eyebrow="Observed latency and status">
              {perf?.request_metrics.recent.length ? (
                <DataTable columns={['Time', 'Method', 'Path', 'Status', 'Duration']} dense>
                  {[...perf.request_metrics.recent].reverse().slice(0, 20).map((row, index) => (
                    <tr key={`${row.at}-${index}`}>
                      <td className="small nowrap">{formatDate(row.at)}</td>
                      <td className="mono tiny">{row.method}</td>
                      <td className="mono tiny">{row.path}</td>
                      <td><Badge tone={row.status_code < 400 ? 'ok' : 'danger'}>{row.status_code}</Badge></td>
                      <td className="num">{formatNumber(row.duration_ms, 1)} ms</td>
                    </tr>
                  ))}
                </DataTable>
              ) : <p className="small muted">No requests recorded yet.</p>}
            </Card>
          </div>
        </div>
      )}

      {tab === 'performance' && (
        <div className="stack">
          <Alert tone="info" title="Measurement scope">Host and process figures come from <span className="mono">psutil</span> for this machine. Request figures are collected by the SKYQUAKE in-process middleware. They describe this development instance only.</Alert>
          <div className="grid grid-2">
            <Card title="Process" eyebrow="Live measurement">
              <KeyValue rows={[
                { label: 'PID', value: formatInt(perf?.process.pid), mono: true },
                { label: 'CPU (process)', value: `${formatNumber(perf?.process.cpu_percent, 1)}%`, mono: true },
                { label: 'RSS', value: `${formatNumber(perf?.process.rss_mb, 1)} MB`, mono: true },
                { label: 'VMS', value: `${formatNumber(perf?.process.vms_mb, 1)} MB`, mono: true },
                { label: 'Threads', value: formatInt(perf?.process.threads), mono: true },
                { label: 'Python', value: perf?.process.python ?? '—', mono: true },
              ]} />
            </Card>
            <Card title="Host" eyebrow="Live measurement">
              <KeyValue rows={[
                { label: 'Platform', value: perf?.host.platform ?? '—' },
                { label: 'Logical CPUs', value: formatInt(perf?.host.cpu_count), mono: true },
                { label: 'Host CPU', value: `${formatNumber(perf?.host.load_percent, 1)}%`, mono: true },
                { label: 'Memory used', value: `${formatNumber(perf?.host.memory_used_percent, 1)}%`, mono: true },
                { label: 'Data directory', value: formatBytes(perf?.storage.data_dir_bytes), mono: true },
                { label: 'Database bytes', value: formatBytes(perf?.storage.database_bytes), mono: true },
              ]} />
            </Card>
          </div>
          <Card title="Storage and request snapshot" eyebrow="Raw measured payload">
            <JsonBlock value={perf} label="Full /api/system/performance response" />
            <div className="tiny dim">{perf?.note}</div>
          </Card>
          <Card title="Capacity caveat" eyebrow="What these numbers do not establish">
            <ul className="honesty-list">
              <li>Latency percentiles cover a small local sample and are not a load test.</li>
              <li>No multi-worker, queueing, saturation or production concurrency behavior is measured.</li>
              <li>SQLite results do not extrapolate to PostgreSQL/PostGIS performance.</li>
              <li>Auto-refresh adds its own requests to the counters shown.</li>
            </ul>
          </Card>
        </div>
      )}

      {tab === 'limitations' && (
        <div className="grid grid-3">
          <Card title="Scientific limitations" eyebrow="What the models cannot claim" actions={<FileWarning size={14} />}>
            <ul className="honesty-list">{limitations.data?.scientific.map((item) => <li key={item}>{item}</li>)}</ul>
          </Card>
          <Card title="Data limitations" eyebrow="Coverage and provenance" actions={<Database size={14} />}>
            <ul className="honesty-list">{limitations.data?.data.map((item) => <li key={item}>{item}</li>)}</ul>
          </Card>
          <Card title="Operational limitations" eyebrow="Deployment honesty" actions={<Wifi size={14} />}>
            <ul className="honesty-list">{limitations.data?.operations.map((item) => <li key={item}>{item}</li>)}</ul>
          </Card>
          <Card title="Bundled environment" eyebrow="Observed, not aspirational">
            <KeyValue rows={[
              { label: 'Backend', value: 'FastAPI + SQLAlchemy 2', mono: false },
              { label: 'Local DB', value: 'SQLite', mono: false },
              { label: 'Deployment target', value: 'PostgreSQL/PostGIS via Docker Compose (definitions provided; not executed here)', mono: false },
              { label: 'Auth', value: 'Local HMAC bearer tokens; development grade', mono: false },
              { label: 'Tests', value: 'API smoke + lab + backend tests in the repository', mono: false },
              { label: 'Docker verified', value: 'No — Docker is unavailable in this environment', mono: false },
            ]} />
          </Card>
          <Card title="Security posture" eyebrow="Development only">
            <ul className="honesty-list">
              <li>Passwords are hashed with PBKDF2-HMAC-SHA256 and per-user salts.</li>
              <li>Tokens expire; there is no refresh-token rotation or SSO.</li>
              <li>Rate limiting is an in-process fixed window, not distributed.</li>
              <li>CORS defaults to local development origins; configure before deployment.</li>
              <li>Write endpoints are role-gated and audited, but this is not a hardened production deployment.</li>
            </ul>
          </Card>
          <Card title="Completion matrix" eyebrow="See repository documentation">
            <p className="small" style={{ lineHeight: 1.6 }}>The authoritative feature matrix, verified-source ledger, exact start commands and incomplete items live in the repository markdown documentation. This page reports runtime state, not a completion claim.</p>
            <div className="pill-row" style={{ marginTop: 8 }}>
              <span className="badge badge-neutral">REAL</span>
              <span className="badge badge-synthetic">SYNTHETIC</span>
              <span className="badge badge-neutral">modeled</span>
            </div>
          </Card>
        </div>
      )}

      {tab === 'audit' && (
        <div className="stack">
          {!canAudit ? (
            <Card title="Audit access restricted" eyebrow="Role-gated">
              <p className="small muted">Your role can inspect public system health but not the audit log. Administrator, researcher and reviewer roles may read audit events.</p>
            </Card>
          ) : (
            <>
              <Card title="Audit query" eyebrow="Administrator, researcher and reviewer access">
                <div className="filter-bar">
                  <Field label="Action contains" className="search-field">
                    <input className="input" value={actionFilter} onChange={(event) => setActionFilter(event.target.value)} placeholder="e.g. report, fusion, connector" />
                  </Field>
                  <div style={{ alignSelf: 'end' }}>
                    <Button onClick={runAuditQuery} loading={auditLoading}><ScrollText size={13} /> Query audit log</Button>
                  </div>
                </div>
                {auditError && <Alert tone="danger" title="Audit query failed">{auditError}</Alert>}
              </Card>
              <Card title="Audit events" eyebrow={`${formatInt(auditItems.length)} newest events`}>
                {audit.loading && !auditRows ? <Loading inline label="Loading audit log…" /> : auditItems.length ? (
                  <DataTable columns={['Time', 'Actor', 'Action', 'Subject', 'Detail']} dense>
                    {auditItems.map((row) => (
                      <tr key={row.id}>
                        <td className="small nowrap">{formatDate(row.created_at)}</td>
                        <td className="small">{row.user_email}</td>
                        <td className="mono tiny">{row.action}</td>
                        <td className="small">{row.subject || '—'}</td>
                        <td className="small"><JsonBlock value={row.detail_json} label="Audit detail" /></td>
                      </tr>
                    ))}
                  </DataTable>
                ) : <p className="small muted">No audit events match the current query.</p>}
                <div className="tiny dim" style={{ marginTop: 8 }}>Audit rows are append-only through the application API. This is not tamper-evident storage against database-level edits.</div>
              </Card>
            </>
          )}
        </div>
      )}

      <div className="mt-16">
        <Card title="Repository verification" eyebrow="Commands reported in the release documentation">
          <div className="grid grid-3">
            <div className="metric-tile"><div className="label">Backend start</div><div className="value mono-text" style={{ fontSize: 12 }}>.\.venv\Scripts\python -m uvicorn backend.main:app --port 8000</div></div>
            <div className="metric-tile"><div className="label">Frontend dev</div><div className="value mono-text" style={{ fontSize: 12 }}>npm run dev --prefix frontend</div></div>
            <div className="metric-tile"><div className="label">Production build</div><div className="value mono-text" style={{ fontSize: 12 }}>npm run build --prefix frontend</div></div>
          </div>
          <div className="row" style={{ gap: 8, marginTop: 10 }}>
            <a className="btn btn-secondary btn-sm" href="/api/docs" target="_blank" rel="noreferrer">FastAPI docs</a>
            <span className="tiny dim">Measured status is from this process. The completion matrix is in DEVELOPMENT_PROGRESS.md.</span>
          </div>
        </Card>
      </div>
    </>
  )
}
