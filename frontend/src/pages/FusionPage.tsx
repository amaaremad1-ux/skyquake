import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Activity, GitBranch, Network, Play, ShieldAlert, ShieldCheck } from 'lucide-react'
import { api } from '../lib/api'
import type { EventSummary, FusionResult, Paginated } from '../lib/types'
import { formatNumber, formatPercent, sortedEntries } from '../lib/format'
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
  ProgressBar,
  Select,
  SourceBadge,
  StatCard,
  useAsync,
} from '../components/ui'
import { HistogramBars } from '../components/charts'

interface Methodology {
  model_version: string
  labels: string[]
  review_labels: string[]
  core_modalities: string[]
  modality_weights: Record<string, number>
  method: string
  not_claimed: string[]
  review_policy: string[]
}

export function FusionPage() {
  const events = useAsync<Paginated<EventSummary>>(() => api.get('/events?limit=300&sort=newest'))
  const methodology = useAsync<Methodology>(() => api.get('/fusion/methodology'))
  const [eventId, setEventId] = useState('')
  const [includeAblation, setIncludeAblation] = useState(true)
  const [result, setResult] = useState<FusionResult | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [counterfactual, setCounterfactual] = useState({ remove_modalities: [] as string[], clock_offset_ms: 0, noise_factor: 1 })
  const [counterfactualResult, setCounterfactualResult] = useState<Record<string, any> | null>(null)
  const [counterfactualBusy, setCounterfactualBusy] = useState(false)

  const eventList = events.data?.items ?? []
  useEffect(() => {
    if (!eventId && eventList.length) setEventId(String(eventList[0].id))
  }, [eventId, eventList])

  const selectedEvent = eventList.find((event) => event.id === Number(eventId)) ?? null
  const probabilities = useMemo(() => sortedEntries(result?.classification.probabilities), [result])

  const run = async () => {
    if (!eventId) return
    setBusy(true)
    setError(null)
    setCounterfactualResult(null)
    try {
      const response = await api.post<{ fusion: FusionResult }>('/fusion/run', {
        event_id: Number(eventId),
        include_ablation: includeAblation,
      })
      setResult(response.fusion)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause))
    } finally {
      setBusy(false)
    }
  }

  const runCounterfactual = async () => {
    if (!eventId) return
    setCounterfactualBusy(true)
    setError(null)
    try {
      const response = await api.post<{ counterfactual: Record<string, any> }>('/fusion/counterfactual', {
        event_id: Number(eventId),
        remove_modalities: counterfactual.remove_modalities,
        clock_offset_ms: counterfactual.clock_offset_ms,
        noise_factor: counterfactual.noise_factor,
      })
      setCounterfactualResult(response.counterfactual)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause))
    } finally {
      setCounterfactualBusy(false)
    }
  }

  if (events.loading || methodology.loading) return <Loading label="Loading fusion methodology…" />
  if (events.error) return <ErrorBox error={events.error} onRetry={events.reload} />
  if (methodology.error) return <ErrorBox error={methodology.error} onRetry={methodology.reload} />

  const meta = methodology.data!

  return (
    <>
      <PageHeader
        eyebrow="Evidence integration"
        title="Transparent evidence fusion"
        subtitle="Combine stored multimodal observations into explicit support, contradiction and neutral evidence rules. Outputs are heuristic decision aids, not calibrated posteriors."
        actions={
          <Button onClick={run} loading={busy} disabled={!eventId}>
            <Play size={14} /> Run fusion
          </Button>
        }
      />

      <Alert tone="warning" title="Scientific status">
        {meta.method} {meta.model_version}. The rule weights are expert-designed, not learned from the real curated events. Every output requires human interpretation.
      </Alert>

      <div className="filter-bar" style={{ marginTop: 14 }}>
        <Field label="Event" className="search-field">
          <Select
            value={eventId}
            onChange={setEventId}
            placeholder="Select an event"
            options={eventList.map((event) => ({ value: String(event.id), label: `${event.event_code} · ${event.title.slice(0, 52)}${event.is_synthetic ? ' [SYN]' : ''}` }))}
          />
        </Field>
        <label className="checkbox-row" style={{ alignSelf: 'end' }}>
          <input type="checkbox" checked={includeAblation} onChange={(event) => setIncludeAblation(event.target.checked)} /> Include ablation variants
        </label>
      </div>

      {error && <div style={{ marginBottom: 12 }}><Alert tone="danger" title="Fusion failed" onDismiss={() => setError(null)}>{error}</Alert></div>}

      {result ? (
        <div className="stack">
          <div className="decision-banner">
            <div>
              <div className="tiny dim">Transparent fusion label</div>
              <div className="decision-label">{result.classification.label}</div>
              <div className="tiny dim">raw top label: {result.classification.raw_top_label}</div>
            </div>
            <div className="decision-metric"><span>Confidence</span><strong>{formatPercent(result.classification.confidence)}</strong></div>
            <div className="decision-metric"><span>Uncertainty</span><strong>{formatPercent(result.classification.uncertainty)}</strong></div>
            <div className="decision-metric"><span>Completeness</span><strong>{formatPercent(result.classification.evidence_completeness)}</strong></div>
            <div className="decision-metric"><span>Observations</span><strong>{result.observation_count}</strong></div>
            <Badge tone={result.classification.requires_human_review ? 'warn' : 'ok'}>
              {result.classification.requires_human_review ? 'Human review required' : 'No review flag'}
            </Badge>
          </div>

          <div className="grid grid-4">
            <StatCard label="Detection score" value={formatNumber(result.detection.detection_score, 3)} hint="Uncalibrated heuristic, not a probability" tone="cyan" icon={<Activity size={13} />} />
            <StatCard label="Data quality" value={formatPercent(result.data_quality, 1, true)} hint="Aggregated from stored observations" tone="green" icon={<ShieldCheck size={13} />} />
            <StatCard label="Modalities present" value={result.modalities_present.length} hint={result.modalities_present.join(' · ') || 'None'} tone="violet" icon={<GitBranch size={13} />} />
            <StatCard label="Provenance" value={result.provenance.label} hint={result.provenance.mixed ? 'Mixed real and synthetic evidence' : result.provenance.note} tone={result.event.is_synthetic ? 'amber' : 'green'} icon={<Network size={13} />} />
          </div>

          <div className="grid grid-2">
            <Card title="Hypothesis scores" eyebrow={result.model_version} actions={<SourceBadge synthetic={result.event.is_synthetic} />}>
              <HistogramBars values={probabilities.map(([label, value]) => ({ label, value }))} />
              <div className="divider" />
              <div className="tiny dim">Scores are softmax-normalized evidence weights. They are not frequencies or validated probabilities.</div>
              {result.classification.review_reasons.length > 0 && (
                <>
                  <div className="section-title" style={{ fontSize: 11, marginTop: 10 }}>Review reasons</div>
                  <ul className="honesty-list">{result.classification.review_reasons.map((item) => <li key={item}>{item}</li>)}</ul>
                </>
              )}
            </Card>
            <Card title="Modality summaries" eyebrow="Stored observation aggregates">
              <DataTable columns={['Modality', 'Count', 'Median SNR', 'Quality', 'Transient', 'Provenance']} dense>
                {result.modality_summaries.map((item) => (
                  <tr key={item.modality}>
                    <td><span className={`modality-dot modality-${item.modality}`} />{item.modality}</td>
                    <td className="num">{item.count}</td>
                    <td className="num">{formatNumber(item.median_snr_db, 1)} dB</td>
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
                  <span>{result.evidence[direction].length}</span>
                </div>
                {result.evidence[direction].length === 0 && <div className="evidence-item dim">No {direction} evidence rule fired.</div>}
                {result.evidence[direction].map((item, index) => (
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
              {result.ablation.length ? (
                <DataTable columns={['Modalities retained', 'Label', 'Confidence', 'Uncertainty', 'Completeness', 'Obs']} dense>
                  {result.ablation.map((item) => (
                    <tr key={item.modalities.join('-') || 'none'}>
                      <td className="small">{item.modalities.join(' + ') || 'all modalities'}</td>
                      <td className="small">{item.label}</td>
                      <td className="num">{formatPercent(item.confidence)}</td>
                      <td className="num">{formatNumber(item.uncertainty, 3)}</td>
                      <td className="num">{formatPercent(item.evidence_completeness)}</td>
                      <td className="num">{item.observation_count}</td>
                    </tr>
                  ))}
                </DataTable>
              ) : <p className="small muted">No ablation variants were generated.</p>}
            </Card>
            <Card title="Counterfactual probe" eyebrow="Remove evidence, not waveforms">
              <div className="stack" style={{ gap: 9 }}>
                <Field label="Remove modality">
                  <Select
                    value=""
                    onChange={(value) => value && setCounterfactual((state) => ({ ...state, remove_modalities: [...new Set([...state.remove_modalities, value])] }))}
                    placeholder="Choose a modality…"
                    options={result.modalities_present.map((value) => ({ value, label: value }))}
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
                <Button onClick={runCounterfactual} loading={counterfactualBusy} variant="secondary"><GitBranch size={13} /> Run counterfactual</Button>
                {counterfactualResult && (
                  <div className="metric-tile">
                    <div className="label">Counterfactual classification</div>
                    <div className="value">{counterfactualResult.classification?.label ?? counterfactualResult.label ?? '—'}</div>
                    <div className="note">confidence {formatPercent(counterfactualResult.classification?.confidence ?? counterfactualResult.confidence)} · uncertainty {formatPercent(counterfactualResult.classification?.uncertainty ?? counterfactualResult.uncertainty)}</div>
                    <JsonBlock value={counterfactualResult} label="Counterfactual payload" />
                  </div>
                )}
              </div>
            </Card>
          </div>

          <div className="grid grid-2">
            <Card title="Assumptions" eyebrow="Stated explicitly">
              <ul className="honesty-list">{result.assumptions.map((item) => <li key={item}>{item}</li>)}</ul>
            </Card>
            <Card title="Limitations" eyebrow="Do not overclaim">
              <ul className="honesty-list">{result.limitations.map((item) => <li key={item}>{item}</li>)}</ul>
            </Card>
          </div>

          <div className="row" style={{ gap: 8 }}>
            <Link to={`/events/${result.event.id}?tab=fusion`} className="btn btn-secondary btn-sm">Open event passport</Link>
            <Link to="/benchmark" className="btn btn-ghost btn-sm">See synthetic benchmark</Link>
            <span className="tiny dim" style={{ marginLeft: 'auto' }}>Fusion run is persisted with audit metadata; results are reproducible from stored observations.</span>
          </div>
        </div>
      ) : (
        <Card title="No fusion run yet" eyebrow={selectedEvent ? selectedEvent.event_code : 'Select an event'}>
          <div className="empty-state" style={{ padding: 34 }}>
            <Network size={26} />
            <h3>Choose an event and run evidence fusion</h3>
            <p className="small">The API combines observations already stored for that event. It does not synthesize missing modalities.</p>
            <Button onClick={run} loading={busy} disabled={!eventId}><Play size={13} /> Run fusion</Button>
          </div>
        </Card>
      )}

      <div className="grid grid-2 mt-16">
        <Card title="Method & weights" eyebrow={meta.model_version}>
          <div className="row small" style={{ gap: 8, flexWrap: 'wrap' }}>
            {meta.labels.map((label) => <span className="badge badge-neutral" key={label}>{label}</span>)}
          </div>
          <div className="divider" />
          <DataTable columns={['Modality', 'Declared weight']} dense>
            {Object.entries(meta.modality_weights).map(([modality, weight]) => (
              <tr key={modality}><td>{modality}</td><td className="num">{formatNumber(weight, 2)}</td></tr>
            ))}
          </DataTable>
          <div className="tiny dim" style={{ marginTop: 8 }}>Weights express analyst-designed evidence strength. They were not optimized against field outcomes.</div>
        </Card>
        <Card title="Review policy & non-claims" eyebrow="Governance">
          <div className="section-title" style={{ fontSize: 11 }}>Human-review triggers</div>
          <ul className="honesty-list">{meta.review_policy.map((item) => <li key={item}>{item}</li>)}</ul>
          <div className="divider" />
          <div className="section-title" style={{ fontSize: 11 }}><ShieldAlert size={12} style={{ verticalAlign: -1 }} /> Explicit non-claims</div>
          <ul className="honesty-list">{meta.not_claimed.map((item) => <li key={item}>{item}</li>)}</ul>
          <div className="divider" />
          <div className="section-title" style={{ fontSize: 11 }}>Review label families</div>
          <div className="pill-row">{meta.review_labels.map((item) => <span className="badge badge-info" key={item}>{item}</span>)}</div>
        </Card>
      </div>

      {!result && (
        <div className="mt-16">
          <ProgressBar value={0} label="No fusion computed in this session" />
        </div>
      )}
    </>
  )
}
