import { useEffect, useMemo, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import {
  Activity,
  ArrowLeft,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  Download,
  FileText,
  GitBranch,
  Network,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react'
import { api } from '../lib/api'
import { useAuth } from '../context/AuthContext'
import type { FusionResult } from '../lib/types'
import { formatDate, formatInt, formatNumber, formatPercent, safeJson, sortedEntries, titleCase } from '../lib/format'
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
  ProgressBar,
  Select,
  SourceBadge,
  StatCard,
  Tabs,
  useAsync,
} from '../components/ui'
import { EvidenceGraphView } from '../components/EvidenceGraphView'
import { HistogramBars } from '../components/charts'

interface Passport {
  event: Record<string, any>
  observations: Record<string, any>[]
  stations: Record<string, any>[]
  evidence: Record<string, any>[]
  classification: Record<string, any> | null
  classification_history: Record<string, any>[]
  reviews: Record<string, any>[]
  annotations: Record<string, any>[]
  fusion: FusionResult | null
  fusion_error: string | null
  evidence_graph: any
  timeline: Record<string, any>[]
  provenance: Record<string, any>
  limitations: string[]
}

const TABS = [
  { key: 'overview', label: 'Overview' },
  { key: 'observations', label: 'Observations' },
  { key: 'fusion', label: 'Evidence fusion' },
  { key: 'evidence', label: 'Evidence graph' },
  { key: 'passport', label: 'Passport & provenance' },
  { key: 'timeline', label: 'Timeline' },
  { key: 'reviews', label: 'Review & annotations' },
]

export function EventDetailPage() {
  const { id } = useParams()
  const [searchParams, setSearchParams] = useSearchParams()
  const { user, canWrite } = useAuth()
  const eventId = Number(id)
  const passport = useAsync<Passport>(() => api.get(`/events/${eventId}/passport`), [eventId])
  const [tab, setTab] = useState(searchParams.get('tab') ?? 'overview')
  const [busy, setBusy] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [reportOpen, setReportOpen] = useState(false)
  const [reportTitle, setReportTitle] = useState('')
  const [reportResult, setReportResult] = useState<{ report: Record<string, any>; download_url: string } | null>(null)
  const [reviewOpen, setReviewOpen] = useState(false)
  const [review, setReview] = useState({ reviewer: user?.display_name ?? '', status: 'approved', decision: 'Evidence reviewed', comments: '' })
  const [counterfactual, setCounterfactual] = useState({ remove_modalities: [] as string[], clock_offset_ms: 0, noise_factor: 1, unavailable_station_codes: [] as string[] })
  const [counterfactualResult, setCounterfactualResult] = useState<Record<string, any> | null>(null)

  useEffect(() => {
    setTab(searchParams.get('tab') ?? 'overview')
  }, [searchParams])

  const data = passport.data
  const event = data?.event
  useEffect(() => {
    if (event) setReportTitle(`Event passport — ${event.event_code}`)
  }, [event])

  const probabilities = useMemo(() => sortedEntries(data?.classification?.probabilities), [data])
  const fusion = data?.fusion

  if (passport.loading) return <Loading label="Assembling event passport…" />
  if (passport.error) return <ErrorBox error={passport.error} onRetry={passport.reload} />
  if (!data || !event) return <ErrorBox error={new Error('Event not found')} />

  const changeTab = (key: string) => {
    setTab(key)
    setSearchParams(key === 'overview' ? {} : { tab: key }, { replace: true })
  }

  const runAction = async (label: string, action: () => Promise<unknown>, successMessage: string) => {
    setBusy(label)
    setActionError(null)
    setNotice(null)
    try {
      await action()
      setNotice(successMessage)
      passport.reload()
    } catch (error) {
      setActionError(error instanceof Error ? error.message : String(error))
    } finally {
      setBusy(null)
    }
  }

  const generateReport = async () => {
    setBusy('report')
    setActionError(null)
    try {
      const response = await api.post<{ report: Record<string, any>; download_url: string }>(`/reports/event/${eventId}`, {
        title: reportTitle,
        subject_id: event.event_code,
      })
      setReportResult(response)
      setReportOpen(false)
      setNotice('PDF report generated from stored records. Mixed real/synthetic evidence is labeled inside the report.')
    } catch (error) {
      setActionError(error instanceof Error ? error.message : String(error))
    } finally {
      setBusy(null)
    }
  }

  const submitReview = async () => {
    setBusy('review')
    setActionError(null)
    try {
      await api.post(`/events/${eventId}/reviews`, review)
      setReviewOpen(false)
      setNotice('Review recorded and event review status updated.')
      passport.reload()
    } catch (error) {
      setActionError(error instanceof Error ? error.message : String(error))
    } finally {
      setBusy(null)
    }
  }

  const runCounterfactual = async () => {
    setBusy('counterfactual')
    setActionError(null)
    try {
      const response = await api.post<{ counterfactual: Record<string, any> }>('/fusion/counterfactual', {
        event_id: eventId,
        ...counterfactual,
      })
      setCounterfactualResult(response.counterfactual)
    } catch (error) {
      setActionError(error instanceof Error ? error.message : String(error))
    } finally {
      setBusy(null)
    }
  }

  const synthesizedModalities = Array.from(new Set((data.observations ?? []).map((obs) => String(obs.modality))))

  return (
    <>
      <div className="event-header">
        <div>
          <Link to="/events" className="btn btn-ghost btn-sm" style={{ marginBottom: 6 }}><ArrowLeft size={12} /> Event explorer</Link>
          <div className="row" style={{ gap: 8 }}>
            <span className="event-code">{event.event_code}</span>
            <SourceBadge synthetic={event.is_synthetic} />
            <Badge tone={event.review_status === 'approved' ? 'ok' : event.review_status === 'rejected' ? 'danger' : 'warn'}>{titleCase(event.review_status)}</Badge>
            <Badge tone="neutral">{event.status}</Badge>
          </div>
          <h1 className="event-title">{event.title}</h1>
          <div className="row small muted" style={{ marginTop: 6, gap: 12 }}>
            <span>{event.event_type}</span>
            <span>{formatDate(event.origin_time)}</span>
            <span className="mono">{event.latitude?.toFixed(4)}, {event.longitude?.toFixed(4)}</span>
            <span>{formatInt(data.observations.length)} observations</span>
          </div>
        </div>
        <div className="page-actions">
          <Button variant="secondary" onClick={() => runAction('recompute', () => api.post(`/events/${eventId}/recompute`), 'Evidence fusion recomputed and persisted.')} loading={busy === 'recompute'} disabled={!canWrite} title={canWrite ? 'Recompute fusion' : 'Viewer role cannot recompute'}>
            <RefreshCw size={13} /> Recompute
          </Button>
          <Button variant="secondary" onClick={() => setReviewOpen(true)} disabled={!canWrite}>
            <ShieldCheck size={13} /> Review decision
          </Button>
          <Button onClick={() => setReportOpen(true)} disabled={!canWrite} title={canWrite ? 'Generate PDF report' : 'Viewer role cannot generate reports'}>
            <FileText size={13} /> Generate PDF
          </Button>
        </div>
      </div>

      {!canWrite && (
        <div style={{ marginBottom: 12 }}>
          <Alert tone="info" title="Read-only session">The demo viewer can inspect every record and run public computations including fusion counterfactuals. Write controls (recompute, review, report) require an analyst, researcher or administrator role.</Alert>
        </div>
      )}
      {actionError && <div style={{ marginBottom: 12 }}><Alert tone="danger" title="Action failed" onDismiss={() => setActionError(null)}>{actionError}</Alert></div>}
      {notice && <div style={{ marginBottom: 12 }}><Alert tone="success" onDismiss={() => setNotice(null)}>{notice}</Alert></div>}
      {reportResult && (
        <div style={{ marginBottom: 12 }}>
          <Alert tone="info" title="Report ready">
            <div className="row-between">
              <span>{reportResult.report.title}</span>
              <a className="btn btn-secondary btn-sm" href={reportResult.download_url} target="_blank" rel="noreferrer"><Download size={12} /> Download PDF</a>
            </div>
          </Alert>
        </div>
      )}

      <div className="grid grid-4" style={{ marginBottom: 16 }}>
        <StatCard label="Classification" value={data.classification?.label ?? 'Not classified'} hint={`confidence ${formatPercent(data.classification?.confidence)}`} tone="cyan" icon={<Network size={13} />} />
        <StatCard label="Uncertainty" value={formatPercent(data.classification?.uncertainty)} hint={`evidence completeness ${formatPercent(data.classification?.evidence_completeness)}`} tone="amber" icon={<ShieldAlert size={13} />} />
        <StatCard label="Detection score" value={data.fusion ? formatNumber(data.fusion.detection.detection_score, 3) : '—'} hint="Uncalibrated heuristic, not a probability" tone="violet" icon={<Activity size={13} />} />
        <StatCard label="Modalities" value={formatInt(data.fusion?.modalities_present.length ?? synthesizedModalities.length)} hint={data.fusion?.modalities_present.join(' · ') || 'No live fusion'} tone="green" icon={<GitBranch size={13} />} />
      </div>

      <Tabs tabs={TABS.map((item) => ({ ...item, count: item.key === 'observations' ? data.observations.length : item.key === 'evidence' ? data.evidence.length : item.key === 'reviews' ? data.reviews.length : undefined }))} active={tab} onChange={changeTab} />

      {tab === 'overview' && (
        <div className="grid grid-2">
          <div className="stack">
            <Card title="Event summary" eyebrow="Stored record">
              <p className="small" style={{ lineHeight: 1.65 }}>{event.summary || 'No summary stored.'}</p>
              <div className="divider" />
              <KeyValue
                rows={[
                  { label: 'Event code', value: event.event_code, mono: true },
                  { label: 'Origin time', value: formatDate(event.origin_time) },
                  { label: 'Latitude', value: event.latitude ?? '—', mono: true },
                  { label: 'Longitude', value: event.longitude ?? '—', mono: true },
                  { label: 'Altitude', value: event.altitude_km ? `${formatNumber(event.altitude_km, 2)} km` : '—' },
                  { label: 'Energy', value: event.energy_joules ? `${formatNumber(event.energy_joules, 2)} J` : '—' },
                  { label: 'Data quality', value: formatPercent(event.data_quality, 1, true) },
                  { label: 'Source', value: event.source || '—' },
                  { label: 'Source URL', value: event.source_url ? <a href={event.source_url} target="_blank" rel="noreferrer">{event.source_url}</a> : '—' },
                ]}
              />
            </Card>
            <Card title="Classification probabilities" eyebrow={data.classification?.model_version ?? 'No classification'}>
              {probabilities.length ? (
                <>
                  <HistogramBars values={probabilities.map(([label, value]) => ({ label, value }))} />
                  <div className="tiny dim" style={{ marginTop: 10 }}>
                    Rule-based fusion heuristic. Labels indicate compatibility, not confirmed physical origin. Confidence is not a calibrated posterior.
                  </div>
                </>
              ) : (
                <p className="small muted">No classification stored for this event.</p>
              )}
            </Card>
          </div>
          <div className="stack">
            <Card title="Evidence completeness" eyebrow="Fusion input">
              <div className="stack" style={{ gap: 11 }}>
                <div>
                  <div className="row-between small"><span className="muted">Completeness</span><strong className="mono-text">{formatPercent(data.classification?.evidence_completeness)}</strong></div>
                  <ProgressBar value={(data.classification?.evidence_completeness ?? 0) * 100} tone="cyan" />
                </div>
                <div>
                  <div className="row-between small"><span className="muted">Confidence</span><strong className="mono-text">{formatPercent(data.classification?.confidence)}</strong></div>
                  <ProgressBar value={(data.classification?.confidence ?? 0) * 100} tone="green" />
                </div>
                <div>
                  <div className="row-between small"><span className="muted">Uncertainty</span><strong className="mono-text">{formatPercent(data.classification?.uncertainty)}</strong></div>
                  <ProgressBar value={(data.classification?.uncertainty ?? 0) * 100} tone="amber" />
                </div>
              </div>
              <div className="divider" />
              <div className="section-title" style={{ fontSize: 11 }}>Provenance</div>
              <ul className="honesty-list">
                <li>{String(data.provenance.label)} record from {data.provenance.source || 'unspecified source'}.</li>
                <li>Raw waveform archive bundled: {data.provenance.real_records_are_raw_waveforms === false ? 'no' : 'not applicable / synthetic'}.</li>
                <li>Every real event remains a summary-table record; no synthetic waveform is substituted.</li>
              </ul>
            </Card>
            <Card title="Scientific limitations" eyebrow="Read before interpreting">
              <ul className="honesty-list">
                {data.limitations.map((item) => <li key={item}>{item}</li>)}
              </ul>
            </Card>
            <Card title="Linked stations" eyebrow={`${data.stations.length} station records`}>
              {data.stations.length ? (
                <div className="stack" style={{ gap: 7 }}>
                  {data.stations.map((station) => (
                    <div key={station.id} className="row-between">
                      <div>
                        <div className="small">{station.name}</div>
                        <div className="mono tiny dim">{station.station_code} · {station.latitude?.toFixed(3)}, {station.longitude?.toFixed(3)}</div>
                      </div>
                      <SourceBadge synthetic={station.is_synthetic} />
                    </div>
                  ))}
                </div>
              ) : (
                <p className="small muted">No station metadata linked to the stored observations.</p>
              )}
            </Card>
          </div>
        </div>
      )}

      {tab === 'observations' && (
        <Card title="Observations" eyebrow={`${data.observations.length} records`}>
          <DataTable columns={['UID', 'Modality', 'Station', 'Observed', 'Amplitude', 'SNR', 'Quality', 'Waveform', 'Provenance', '']}>
            {data.observations.map((obs) => (
              <tr key={obs.id}>
                <td className="mono" style={{ fontSize: 10 }}>{obs.observation_uid}</td>
                <td><span className={`modality-dot modality-${obs.modality}`} />{obs.modality}</td>
                <td className="small">{obs.station_code ?? '—'}</td>
                <td className="small nowrap">{formatDate(obs.observed_at)}</td>
                <td className="num">{formatNumber(obs.amplitude, 3)} {obs.amplitude_unit}</td>
                <td className="num">{formatNumber(obs.snr_db, 1)} dB</td>
                <td className="num">{formatPercent(obs.quality_score, 0, true)}</td>
                <td>
                  {obs.has_waveform ? <Badge tone="synthetic">Synthetic CSV</Badge> : <Badge tone="neutral">No raw file</Badge>}
                </td>
                <td><SourceBadge synthetic={obs.is_synthetic} /></td>
                <td className="actions-cell">
                  {obs.has_waveform ? (
                    <Link to={`/signals?observation=${obs.id}`} className="btn btn-ghost btn-sm">Analyze <ArrowRight size={12} /></Link>
                  ) : (
                    <span className="tiny dim">Summary only</span>
                  )}
                </td>
              </tr>
            ))}
          </DataTable>
          {data.observations.length === 0 && <p className="small muted">No observations are linked to this event.</p>}
          <div className="tiny dim" style={{ marginTop: 10 }}>
            Real summary-table observations do not have waveform files in this deployment. The Signal Workspace only opens stored synthetic waveforms; it never fabricates a replacement for a missing real record.
          </div>
        </Card>
      )}

      {tab === 'fusion' && (
        <div className="stack">
          {data.fusion_error && <Alert tone="danger" title="Live fusion failed">{data.fusion_error}</Alert>}
          {fusion ? (
            <>
              <div className="decision-banner">
                <div>
                  <div className="tiny dim">Transparent fusion label</div>
                  <div className="decision-label">{fusion.classification.label}</div>
                  <div className="tiny dim">raw top label: {fusion.classification.raw_top_label}</div>
                </div>
                <div className="decision-metric"><span>Confidence</span><strong>{formatPercent(fusion.classification.confidence)}</strong></div>
                <div className="decision-metric"><span>Uncertainty</span><strong>{formatPercent(fusion.classification.uncertainty)}</strong></div>
                <div className="decision-metric"><span>Completeness</span><strong>{formatPercent(fusion.classification.evidence_completeness)}</strong></div>
                <div className="decision-metric"><span>Observations</span><strong>{fusion.observation_count}</strong></div>
                <Badge tone={fusion.classification.requires_human_review ? 'warn' : 'ok'}>
                  {fusion.classification.requires_human_review ? 'Human review required' : 'No review flag'}
                </Badge>
              </div>

              <div className="grid grid-2">
                <Card title="Hypothesis probabilities" eyebrow={fusion.model_version}>
                  <HistogramBars values={sortedEntries(fusion.classification.probabilities).map(([label, value]) => ({ label, value }))} />
                  {fusion.classification.review_reasons.length > 0 && (
                    <>
                      <div className="divider" />
                      <div className="section-title" style={{ fontSize: 11 }}>Review reasons</div>
                      <ul className="honesty-list">{fusion.classification.review_reasons.map((item) => <li key={item}>{item}</li>)}</ul>
                    </>
                  )}
                </Card>
                <Card title="Modality summaries" eyebrow="Stored observation aggregates">
                  <DataTable columns={['Modality', 'Count', 'Median SNR', 'Median quality', 'Transient', 'Synthetic']} dense>
                    {fusion.modality_summaries.map((item) => (
                      <tr key={item.modality}>
                        <td><span className={`modality-dot modality-${item.modality}`} />{item.modality}</td>
                        <td className="num">{item.count}</td>
                        <td className="num">{formatNumber(item.median_snr_db, 1)}</td>
                        <td className="num">{formatPercent(item.median_quality, 0, true)}</td>
                        <td className="num">{formatPercent(item.transient_fraction, 0)}</td>
                        <td>{item.synthetic ? <Badge tone="synthetic">SYN</Badge> : <Badge tone="real">REAL</Badge>}</td>
                      </tr>
                    ))}
                  </DataTable>
                </Card>
              </div>

              <div className="grid grid-3">
                {(['supports', 'contradicts', 'neutral'] as const).map((direction) => (
                  <div className="evidence-column" key={direction}>
                    <div className={`evidence-column-head ${direction}`}>
                      <span>{direction}</span>
                      <span>{fusion.evidence[direction].length}</span>
                    </div>
                    {fusion.evidence[direction].length === 0 && <div className="evidence-item dim">No {direction} evidence rule fired.</div>}
                    {fusion.evidence[direction].map((item, index) => (
                      <div className="evidence-item" key={`${direction}-${index}`}>
                        <div className="row-between">
                          <strong>{item.hypothesis}</strong>
                          <span className="evidence-weight">w={formatNumber(item.weight, 2)}</span>
                        </div>
                        <div className="tiny dim">{item.modality} · {item.method}</div>
                        <p>{item.explanation}</p>
                        {item.caveat && <div className="caveat">{item.caveat}</div>}
                      </div>
                    ))}
                  </div>
                ))}
              </div>

              <div className="grid grid-2">
                <Card title="Ablation sensitivity" eyebrow="Decision-level only">
                  {fusion.ablation.length ? (
                    <DataTable columns={['Removed / retained', 'Label', 'Confidence', 'Δ uncertainty', 'Completeness', 'Obs']} dense>
                      {fusion.ablation.map((item) => {
                        const base = fusion.ablation[0]
                        return (
                          <tr key={item.modalities.join('-') || 'none'}>
                            <td className="small">{item.modalities.join(' + ') || 'all modalities'}</td>
                            <td className="small">{item.label}</td>
                            <td className="num">{formatPercent(item.confidence)}</td>
                            <td className="num">{formatNumber(item.uncertainty - (base?.uncertainty ?? 0), 3)}</td>
                            <td className="num">{formatPercent(item.evidence_completeness)}</td>
                            <td className="num">{item.observation_count}</td>
                          </tr>
                        )
                      })}
                    </DataTable>
                  ) : <p className="small muted">No ablation variants were generated.</p>}
                  <div className="tiny dim" style={{ marginTop: 8 }}>Ablation removes modality evidence before decision scoring. It is not a waveform re-propagation or retraining experiment.</div>
                </Card>
                <Card title="Counterfactual decision probe" eyebrow="Analyst tool">
                  <div className="stack" style={{ gap: 9 }}>
                    <Field label="Unavailable modalities">
                      <Select
                        value=""
                        onChange={(value) => value && setCounterfactual((state) => ({ ...state, remove_modalities: [...new Set([...state.remove_modalities, value])] }))}
                        placeholder="Remove a modality…"
                        options={synthesizedModalities.map((value) => ({ value, label: value }))}
                      />
                    </Field>
                    {counterfactual.remove_modalities.length > 0 && (
                      <div className="pill-row">
                        {counterfactual.remove_modalities.map((value) => (
                          <button key={value} className="chip active" onClick={() => setCounterfactual((state) => ({ ...state, remove_modalities: state.remove_modalities.filter((item) => item !== value) }))}>
                            {value} ×
                          </button>
                        ))}
                      </div>
                    )}
                    <div className="grid grid-2">
                      <Field label="Clock offset (ms)">
                        <input className="input" type="number" value={counterfactual.clock_offset_ms} onChange={(event) => setCounterfactual({ ...counterfactual, clock_offset_ms: Number(event.target.value) })} />
                      </Field>
                      <Field label="Noise factor">
                        <input className="input" type="number" step="0.1" min="0.1" max="10" value={counterfactual.noise_factor} onChange={(event) => setCounterfactual({ ...counterfactual, noise_factor: Number(event.target.value) })} />
                      </Field>
                    </div>
                    <Button onClick={runCounterfactual} loading={busy === 'counterfactual'}>
                      <GitBranch size={13} /> Run counterfactual
                    </Button>
                    {counterfactualResult && (
                      <div className="metric-tile">
                        <div className="label">Counterfactual outcome</div>
                        <div className="value">{counterfactualResult.classification?.label ?? counterfactualResult.label ?? '—'}</div>
                        <div className="note">
                          confidence {formatPercent(counterfactualResult.classification?.confidence ?? counterfactualResult.confidence)} ·
                          uncertainty {formatPercent(counterfactualResult.classification?.uncertainty ?? counterfactualResult.uncertainty)}
                        </div>
                        <JsonBlock value={counterfactualResult} label="Full counterfactual payload" />
                      </div>
                    )}
                  </div>
                </Card>
              </div>

              <div className="grid grid-2">
                <Card title="Assumptions" eyebrow="Stated explicitly">
                  <ul className="honesty-list">{fusion.assumptions.map((item) => <li key={item}>{item}</li>)}</ul>
                </Card>
                <Card title="Limitations" eyebrow="Do not overclaim">
                  <ul className="honesty-list">{fusion.limitations.map((item) => <li key={item}>{item}</li>)}</ul>
                </Card>
              </div>
              {fusion.conflicts.length > 0 && (
                <Card title="Detected conflicts" eyebrow="Evidence tension">
                  <DataTable columns={['Type', 'Message', 'Observations']} dense>
                    {fusion.conflicts.map((item, index) => (
                      <tr key={index}>
                        <td>{item.type ?? 'conflict'}</td>
                        <td className="small">{item.message}</td>
                        <td className="small">{(item.observations ?? []).join(', ')}</td>
                      </tr>
                    ))}
                  </DataTable>
                </Card>
              )}
            </>
          ) : (
            <Card title="No fusion result"><p className="small muted">This event has no observations or fusion could not be computed.</p></Card>
          )}
        </div>
      )}

      {tab === 'evidence' && (
        <div className="stack">
          <Card title="Evidence graph" eyebrow="Stored relationships only" actions={<Badge tone="info">{data.evidence_graph.nodes.length} nodes · {data.evidence_graph.edges.length} edges</Badge>}>
            <EvidenceGraphView graph={data.evidence_graph} />
            <div className="tiny dim" style={{ marginTop: 8 }}>{data.evidence_graph.note}</div>
          </Card>
          <Card title="Stored evidence items" eyebrow={`${data.evidence.length} records`}>
            {data.evidence.length ? (
              <DataTable columns={['Hypothesis', 'Direction', 'Weight', 'Explanation', 'Method', 'Model']} dense>
                {data.evidence.map((item) => (
                  <tr key={item.id}>
                    <td className="small">{item.hypothesis}</td>
                    <td><Badge tone={item.direction === 'supports' ? 'ok' : item.direction === 'contradicts' ? 'danger' : 'info'}>{item.direction}</Badge></td>
                    <td className="num">{formatNumber(item.weight, 3)}</td>
                    <td className="small">{item.explanation}</td>
                    <td className="small">{item.method}</td>
                    <td className="mono tiny">{item.model_version}</td>
                  </tr>
                ))}
              </DataTable>
            ) : (
              <p className="small muted">No persisted evidence rows exist. The live fusion tab shows rules computed on request.</p>
            )}
          </Card>
        </div>
      )}

      {tab === 'passport' && (
        <div className="grid grid-2">
          <div className="stack">
            <Card title="Provenance record" eyebrow="Passport">
              <KeyValue
                rows={[
                  { label: 'Label', value: <SourceBadge synthetic={event.is_synthetic} label={String(data.provenance.label)} /> },
                  { label: 'Source', value: data.provenance.source || '—' },
                  { label: 'Source URL', value: data.provenance.source_url ? <a href={data.provenance.source_url} target="_blank" rel="noreferrer">{data.provenance.source_url}</a> : '—' },
                  { label: 'Raw waveforms', value: data.provenance.real_records_are_raw_waveforms === false ? 'Not bundled for reviewed records' : 'Synthetic or not applicable' },
                  { label: 'Event code', value: event.event_code, mono: true },
                  { label: 'Stored at', value: formatDate(event.created_at) },
                ]}
              />
              <JsonBlock value={data.provenance.details} label="Full provenance JSON" />
            </Card>
            <Card title="Passport limitations" eyebrow="Human reading required">
              <ul className="honesty-list">{data.limitations.map((item) => <li key={item}>{item}</li>)}</ul>
            </Card>
          </div>
          <div className="stack">
            <Card title="Classification history" eyebrow={`${data.classification_history.length} persisted results`}>
              {data.classification_history.length ? (
                <DataTable columns={['Label', 'Confidence', 'Uncertainty', 'Model', 'Provenance', 'Created']} dense>
                  {data.classification_history.map((item) => (
                    <tr key={item.id}>
                      <td className="small">{item.label}</td>
                      <td className="num">{formatPercent(item.confidence)}</td>
                      <td className="num">{formatPercent(item.uncertainty)}</td>
                      <td className="mono tiny">{item.model_version}</td>
                      <td>{item.is_synthetic ? <Badge tone="synthetic">SYN</Badge> : <Badge tone="real">REAL</Badge>}</td>
                      <td className="small nowrap">{formatDate(item.created_at)}</td>
                    </tr>
                  ))}
                </DataTable>
              ) : <p className="small muted">No persisted classification history.</p>}
            </Card>
            <Card title="Annotations" eyebrow={`${data.annotations.length} records`}>
              {data.annotations.length ? data.annotations.map((item) => (
                <div className="research-note" key={item.id}>
                  <h4>{titleCase(item.kind)}</h4>
                  <p>{item.text}</p>
                  <div className="meta">{item.author} · {formatDate(item.created_at)}</div>
                </div>
              )) : <p className="small muted">No annotations attached.</p>}
            </Card>
          </div>
        </div>
      )}

      {tab === 'timeline' && (
        <Card title="Event timeline" eyebrow="Origin, observations, classifications and reviews">
          <div className="timeline">
            {data.timeline.map((item, index) => (
              <div className="timeline-item" key={`${item.at}-${index}`}>
                <div className="timeline-time">{formatDate(item.at)} · {item.kind}</div>
                <div className="timeline-title">
                  {item.title} {item.is_synthetic ? <Badge tone="synthetic">SYN</Badge> : null}
                </div>
                <div className="timeline-detail">{item.detail}</div>
              </div>
            ))}
          </div>
        </Card>
      )}

      {tab === 'reviews' && (
        <div className="grid grid-2">
          <Card title="Human reviews" eyebrow={`${data.reviews.length} recorded`} actions={canWrite ? <Button size="sm" variant="secondary" onClick={() => setReviewOpen(true)}><ShieldCheck size={12} /> Add review</Button> : undefined}>
            {data.reviews.length ? data.reviews.map((item) => (
              <div className="research-note" key={item.id}>
                <h4>{item.reviewer} · {titleCase(item.status)}</h4>
                <p>{item.comments || 'No comment'}</p>
                <div className="meta">{item.decision || 'No decision text'} · {formatDate(item.created_at)}</div>
              </div>
            )) : <p className="small muted">No human review has been recorded. Automated fusion never substitutes for review.</p>}
          </Card>
          <Card title="Annotations" eyebrow="Collaboration notes">
            {data.annotations.length ? data.annotations.map((item) => (
              <div className="research-note" key={item.id}>
                <h4>{titleCase(item.kind)}</h4>
                <p>{item.text}</p>
                <div className="meta">{item.author} · {formatDate(item.created_at)}</div>
              </div>
            )) : <p className="small muted">No annotations attached.</p>}
            <div className="divider" />
            <Link to="/research" className="btn btn-secondary btn-sm"><BookOpen size={12} /> Open research workspace</Link>
          </Card>
        </div>
      )}

      <Modal
        open={reportOpen}
        onClose={() => setReportOpen(false)}
        title="Generate event PDF report"
        footer={<><Button variant="ghost" onClick={() => setReportOpen(false)}>Cancel</Button><Button onClick={generateReport} loading={busy === 'report'}><FileText size={13} /> Generate</Button></>}
      >
        <Alert tone="info" title="Stored evidence only">The report is assembled from this event's stored passport, including explicit real/synthetic labels. It is not an authoritative bulletin.</Alert>
        <div style={{ marginTop: 12 }}>
          <Field label="Report title" required>
            <input className="input" value={reportTitle} onChange={(event) => setReportTitle(event.target.value)} />
          </Field>
        </div>
      </Modal>

      <Modal
        open={reviewOpen}
        onClose={() => setReviewOpen(false)}
        title="Record human review"
        footer={<><Button variant="ghost" onClick={() => setReviewOpen(false)}>Cancel</Button><Button onClick={submitReview} loading={busy === 'review'}><CheckCircle2 size={13} /> Save review</Button></>}
      >
        <div className="stack">
          <Alert tone="warning" title="Human decision required">A review records analyst judgment; it does not convert heuristic probabilities into calibrated truth.</Alert>
          <div className="form-grid">
            <Field label="Reviewer">
              <input className="input" value={review.reviewer} onChange={(event) => setReview({ ...review, reviewer: event.target.value })} />
            </Field>
            <Field label="Decision status">
              <Select
                value={review.status}
                onChange={(value) => setReview({ ...review, status: value })}
                options={[
                  { value: 'approved', label: 'Approved' },
                  { value: 'rejected', label: 'Rejected' },
                  { value: 'needs_changes', label: 'Needs changes' },
                  { value: 'in_review', label: 'In review' },
                  { value: 'pending', label: 'Pending' },
                ]}
              />
            </Field>
          </div>
          <Field label="Decision"><input className="input" value={review.decision} onChange={(event) => setReview({ ...review, decision: event.target.value })} /></Field>
          <Field label="Comments"><textarea className="textarea" value={review.comments} onChange={(event) => setReview({ ...review, comments: event.target.value })} /></Field>
        </div>
      </Modal>

      <div className="mt-16 row" style={{ gap: 8 }}>
        <Link to="/events" className="btn btn-ghost btn-sm"><ArrowLeft size={12} /> Back to explorer</Link>
        <Link to="/fusion" className="btn btn-ghost btn-sm"><Network size={12} /> Fusion methodology</Link>
        <Link to="/reports" className="btn btn-ghost btn-sm"><FileText size={12} /> Reports library</Link>
        <span className="tiny dim" style={{ marginLeft: 'auto' }}>Passport source: stored database records. {safeJson(event.provenance).slice(0, 0)}</span>
      </div>
    </>
  )
}
