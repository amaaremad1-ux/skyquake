import { Link } from 'react-router-dom'
import {
  Activity,
  ArrowRight,
  BarChart3,
  Database,
  FlaskConical,
  Globe2,
  Radio,
  ShieldCheck,
  Telescope,
  Users,
} from 'lucide-react'
import { api } from '../lib/api'
import type { DashboardData } from '../lib/types'
import { formatDate, formatInt, formatPercent } from '../lib/format'
import { Card, ErrorBox, Loading, PageHeader, ProgressBar, SourceBadge, StatCard, useAsync } from '../components/ui'
import { NetworkBars } from '../components/charts'

export function DashboardPage() {
  const dashboard = useAsync<DashboardData>(() => api.get('/system/dashboard'))
  const performance = useAsync<Record<string, any>>(() => api.get('/system/performance'))

  if (dashboard.loading) return <Loading label="Loading observatory state…" />
  if (dashboard.error) return <ErrorBox error={dashboard.error} onRetry={dashboard.reload} />
  if (!dashboard.data) return null
  const data = dashboard.data
  const counts = data.counts
  const provenance = data.provenance
  const realEvents = Number(provenance.real_event_records ?? counts.real_events ?? 0)
  const syntheticEvents = Number(provenance.synthetic_event_records ?? counts.synthetic_events ?? 0)
  const totalEvents = realEvents + syntheticEvents || 1
  const realShare = (realEvents / totalEvents) * 100
  const perf = performance.data
  const requestMetrics = perf?.request_metrics as Record<string, any> | undefined
  const latency = requestMetrics?.latency_ms as Record<string, number> | undefined

  return (
    <>
      <PageHeader
        eyebrow="Mission control"
        title="Observatory overview"
        subtitle="A provenance-first view of the event catalog, multimodal observations, laboratories and fitted models."
        actions={
          <>
            <Link to="/map" className="btn btn-secondary btn-md"><Globe2 size={14} /> Open geo map</Link>
            <Link to="/events" className="btn btn-primary btn-md"><Telescope size={14} /> Explore events</Link>
          </>
        }
      />

      <div className="grid grid-5">
        <StatCard label="Events" value={formatInt(counts.events)} hint={`${formatInt(realEvents)} real · ${formatInt(syntheticEvents)} synthetic`} tone="cyan" icon={<Telescope size={13} />} />
        <StatCard label="Observations" value={formatInt(counts.observations)} hint={`${formatInt(counts.real_observations)} real · ${formatInt(counts.synthetic_observations)} synthetic`} tone="amber" icon={<Activity size={13} />} />
        <StatCard label="Stations" value={formatInt(counts.stations)} hint={`${formatInt(counts.real_stations)} real metadata · ${formatInt(counts.synthetic_stations)} synthetic`} tone="violet" icon={<Radio size={13} />} />
        <StatCard label="Laboratories" value={formatInt(counts.labs ?? 24)} hint={`${formatInt(counts.experiments)} stored experiments`} tone="green" icon={<FlaskConical size={13} />} />
        <StatCard label="Benchmark runs" value={formatInt(counts.benchmark_runs)} hint="Synthetic event-level evaluation" tone="cyan" icon={<BarChart3 size={13} />} />
      </div>

      <div className="dashboard-grid mt-16">
        <div className="stack">
          <Card title="Provenance ledger" eyebrow="Data honesty" actions={<Link to="/datasets" className="btn btn-ghost btn-sm">Ledger <ArrowRight size={12} /></Link>}>
            <div className="row-between">
              <div>
                <div style={{ fontSize: 22, fontWeight: 600 }}>{formatPercent(realShare, 1, true)}</div>
                <div className="small muted">catalog events are real curated records</div>
              </div>
              <div className="right">
                <div className="mono-text">{formatInt(realEvents)} real / {formatInt(syntheticEvents)} synthetic</div>
                <div className="tiny dim">No real event receives a substituted waveform</div>
              </div>
            </div>
            <div className="provenance-bar">
              <div className="provenance-real" style={{ width: `${realShare}%` }} />
              <div className="provenance-synthetic" style={{ width: `${100 - realShare}%` }} />
            </div>
            <div className="legend-row">
              <span><span className="legend-swatch" style={{ background: '#34d399' }} />REAL / PUBLIC DATA</span>
              <span><span className="legend-swatch" style={{ background: '#fbbf24' }} />SYNTHETIC</span>
              <span className="dim">Statement: {String(provenance.statement)}</span>
            </div>

            <div className="divider" />
            <div className="grid grid-2">
              <div>
                <div className="section-title">Observation modalities</div>
                <NetworkBars data={data.modalities.map((item) => ({ label: item.modality, value: item.total / Math.max(1, counts.observations) }))} />
              </div>
              <div>
                <div className="section-title">Event families</div>
                <div className="stack" style={{ gap: 8 }}>
                  {data.event_types.map((item) => (
                    <div key={item.event_type} className="metric-bar-row">
                      <span className="truncate" title={item.event_type}>{item.event_type}</span>
                      <div className="metric-bar-track"><div style={{ width: `${(item.count / Math.max(1, counts.events)) * 100}%` }} /></div>
                      <strong>{formatInt(item.count)}</strong>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </Card>

          <Card title="Recent catalog activity" eyebrow="Event stream" actions={<Link className="btn btn-ghost btn-sm" to="/events">All events <ArrowRight size={12} /></Link>}>
            <div className="activity-list">
              {data.recent_events.slice(0, 7).map((event) => (
                <div className="activity-item" key={event.id}>
                  <div className="activity-mark"><Telescope size={13} /></div>
                  <div className="activity-body">
                    <Link to={`/events/${event.id}`} className="activity-title">
                      <span>{event.title}</span>
                      <SourceBadge synthetic={event.is_synthetic} />
                    </Link>
                    <div className="activity-meta">
                      <span className="mono">{event.event_code}</span>
                      <span>{event.event_type}</span>
                      <span>{formatDate(event.origin_time)}</span>
                      <span>{event.modalities.join(' · ')}</span>
                    </div>
                  </div>
                  <div className="right" style={{ minWidth: 90 }}>
                    <div className="mono-text">{formatPercent(event.classification_confidence, 0)}</div>
                    <div className="tiny dim">confidence</div>
                  </div>
                </div>
              ))}
            </div>
          </Card>

          <div className="grid grid-2">
            <Card title="Pending human review" eyebrow="Review queue" actions={<span className="badge badge-warn">{data.review_queue.length} queued</span>}>
              {data.review_queue.length === 0 ? (
                <p className="small muted">No events currently require review.</p>
              ) : (
                <div className="activity-list">
                  {data.review_queue.slice(0, 4).map((event) => (
                    <div className="activity-item" key={event.id}>
                      <div className="activity-mark" style={{ color: 'var(--amber)' }}><ShieldCheck size={13} /></div>
                      <div className="activity-body">
                        <Link to={`/events/${event.id}`} className="activity-title">{event.event_code}</Link>
                        <div className="activity-meta">
                          <span>{event.event_type}</span>
                          <span>uncertainty {formatPercent(event.uncertainty, 0)}</span>
                          <SourceBadge synthetic={event.is_synthetic} />
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Card>

            <Card title="Latest synthetic benchmark" eyebrow="Model evaluation" actions={<Link to="/benchmark" className="btn btn-ghost btn-sm">Details <ArrowRight size={12} /></Link>}>
              {data.latest_benchmark ? (
                <div className="stack" style={{ gap: 9 }}>
                  <div className="row-between">
                    <span className="small muted">{String(data.latest_benchmark.run_code)}</span>
                    <span className="badge badge-synthetic">SYNTHETIC</span>
                  </div>
                  <div style={{ fontSize: 20, fontWeight: 600 }}>
                    {formatInt(Number(data.latest_benchmark.experiment_count ?? 0))} <span style={{ fontSize: 11, color: 'var(--muted)', fontWeight: 400 }}>fitted experiments</span>
                  </div>
                  <div className="small muted">{String(data.latest_benchmark.dataset_events ?? '—')} synthetic events · {String(data.latest_benchmark.name)}</div>
                  <div className="tiny dim">Metrics are software-behavior measurements, not real-world validation.</div>
                </div>
              ) : (
                <p className="small muted">No benchmark has been run.</p>
              )}
            </Card>
          </div>
        </div>

        <div className="stack">
          <Card title="Scientific guardrails" eyebrow="What is not claimed">
            <ul className="honesty-list">
              {((data.honesty.not_claimed as string[]) ?? []).map((item) => <li key={item}>{item}</li>)}
            </ul>
            <div className="divider" />
            <div className="section-title" style={{ fontSize: 11 }}>Real sources in use</div>
            <ul className="honesty-list">
              {((data.honesty.real_data as string[]) ?? []).map((item) => <li key={item}>{item}</li>)}
            </ul>
          </Card>

          <Card title="Platform health" eyebrow="Measured locally" actions={<Link to="/system" className="btn btn-ghost btn-sm">System <ArrowRight size={12} /></Link>}>
            {performance.loading ? <Loading inline label="Sampling process…" /> : performance.error ? <p className="small muted">Performance endpoint unavailable.</p> : perf ? (
              <div className="stack" style={{ gap: 10 }}>
                <div className="row-between">
                  <span className="small muted">Process RSS</span>
                  <span className="mono-text">{Number(perf.process?.rss_mb ?? 0).toFixed(1)} MB</span>
                </div>
                <div className="row-between">
                  <span className="small muted">CPU</span>
                  <span className="mono-text">{Number(perf.process?.cpu_percent ?? 0).toFixed(1)}%</span>
                </div>
                <div className="row-between">
                  <span className="small muted">Requests observed</span>
                  <span className="mono-text">{formatInt(requestMetrics?.total_requests ?? 0)}</span>
                </div>
                <div className="row-between">
                  <span className="small muted">p95 latency</span>
                  <span className="mono-text">{latency?.p95 !== undefined ? `${latency.p95.toFixed(1)} ms` : '—'}</span>
                </div>
                <div className="tiny dim">Database: {String(perf.database?.engine ?? '—')} · measured, not synthetic telemetry.</div>
              </div>
            ) : null}
          </Card>

          <Card title="Quick launch" eyebrow="Workspaces">
            <div className="stack" style={{ gap: 8 }}>
              <Link to="/labs" className="quick-link"><FlaskConical size={15} /><span><strong>Laboratory catalog</strong><small>24 reproducible synthetic experiments</small></span><ArrowRight size={13} /></Link>
              <Link to="/signals" className="quick-link"><Activity size={15} /><span><strong>Signal workspace</strong><small>Filter, spectrum, wavelet and correlation</small></span><ArrowRight size={13} /></Link>
              <Link to="/fusion" className="quick-link"><ShieldCheck size={15} /><span><strong>Evidence fusion</strong><small>Transparent hypothesis weights and ablation</small></span><ArrowRight size={13} /></Link>
              <Link to="/competitors" className="quick-link"><Users size={15} /><span><strong>Competitor atlas</strong><small>30 sourced systems and opportunities</small></span><ArrowRight size={13} /></Link>
              <Link to="/datasets" className="quick-link"><Database size={15} /><span><strong>Provenance ledger</strong><small>Real files, hashes and unsupported claims</small></span><ArrowRight size={13} /></Link>
            </div>
          </Card>

          <Card title="Catalog composition" eyebrow="Coverage">
            <div className="stack" style={{ gap: 9 }}>
              <div className="row-between"><span className="small muted">Real curated events</span><strong className="mono-text">{formatInt(realEvents)}</strong></div>
              <ProgressBar value={realShare} tone="green" label={`${realShare.toFixed(1)}%`} />
              <div className="row-between"><span className="small muted">Synthetic scenarios</span><strong className="mono-text">{formatInt(syntheticEvents)}</strong></div>
              <ProgressBar value={100 - realShare} tone="amber" label={`${(100 - realShare).toFixed(1)}%`} />
              <div className="row-between"><span className="small muted">Research projects</span><strong className="mono-text">{formatInt(counts.research_projects)}</strong></div>
              <div className="row-between"><span className="small muted">Workflows</span><strong className="mono-text">{formatInt(counts.workflows)}</strong></div>
              <div className="row-between"><span className="small muted">Failure records</span><strong className="mono-text">{formatInt(counts.failures)}</strong></div>
            </div>
          </Card>
        </div>
      </div>
    </>
  )
}
