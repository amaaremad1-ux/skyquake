import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, BarChart3, BrainCircuit, FlaskConical, Play } from 'lucide-react'
import { api } from '../lib/api'
import type { BenchmarkRun } from '../lib/types'
import { formatDate, formatInt, formatNumber } from '../lib/format'
import {
  Alert,
  Button,
  Card,
  DataTable,
  ErrorBox,
  Field,
  Loading,
  PageHeader,
  StatCard,
  useAsync,
} from '../components/ui'

interface BenchmarkList {
  items: BenchmarkRun[]
  total: number
  notice: string
}

interface Methodology {
  labels: string[]
  feature_groups: Record<string, string[]>
  models: { key: string; name: string }[]
  validation: string[]
  limitations: string[]
}

export function BenchmarksPage() {
  const runs = useAsync<BenchmarkList>(() => api.get('/benchmarks'))
  const methodology = useAsync<Methodology>(() => api.get('/benchmarks/methodology'))
  const [form, setForm] = useState({ name: 'SKYQUAKE synthetic multimodal benchmark', seed: 42, n_events: 240, test_size: 0.3, missing_modality_rate: 0, label_noise_rate: 0 })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [lastRun, setLastRun] = useState<BenchmarkRun | null>(null)

  const runBenchmark = async () => {
    setBusy(true)
    setError(null)
    setNotice(null)
    setLastRun(null)
    try {
      const response = await api.post<{ benchmark: BenchmarkRun; duration_ms: number }>('/benchmarks/run', form)
      setLastRun(response.benchmark)
      setNotice(`Benchmark ${response.benchmark.run_code} completed in ${formatNumber(response.duration_ms, 1)} ms. Synthetic results only.`)
      runs.reload()
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause))
    } finally {
      setBusy(false)
    }
  }

  if (runs.loading || methodology.loading) return <Loading label="Loading benchmark center…" />
  if (runs.error) return <ErrorBox error={runs.error} onRetry={runs.reload} />
  if (methodology.error) return <ErrorBox error={methodology.error} onRetry={methodology.reload} />

  const items = runs.data?.items ?? []
  const latest = lastRun ?? items[0] ?? null

  return (
    <>
      <PageHeader
        eyebrow="Model evaluation"
        title="Benchmark center"
        subtitle="Run seeded event-level multimodal experiments with real scikit-learn fits, calibrated probabilities, permutation importance and event-disjoint leakage checks. All data is synthetic."
        actions={<Button onClick={runBenchmark} loading={busy}><Play size={14} /> Run benchmark</Button>}
      />

      <Alert tone="warning" title="Interpretation boundary">{runs.data?.notice}</Alert>

      <div className="grid grid-4 mt-16" style={{ marginBottom: 16 }}>
        <StatCard label="Stored runs" value={formatInt(runs.data?.total ?? 0)} hint="Full result artifacts retained" tone="cyan" icon={<BarChart3 size={13} />} />
        <StatCard label="Latest dataset events" value={formatInt(latest?.headline?.dataset_events ?? 0)} hint="Synthetic events, one row per event" tone="violet" icon={<FlaskConical size={13} />} />
        <StatCard label="Latest experiments" value={formatInt(latest?.headline?.experiments ?? 0)} hint="Model × modality combinations" tone="amber" icon={<BrainCircuit size={13} />} />
        <StatCard label="Data class" value="SYNTHETIC" hint="Never cite as operational performance" tone="green" />
      </div>

      <div className="grid grid-2">
        <Card title="Run a new benchmark" eyebrow="Synthetic generator + scikit-learn">
          <div className="grid grid-2">
            <Field label="Run name" className="search-field"><input className="input" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} /></Field>
            <Field label="Seed"><input className="input" type="number" value={form.seed} onChange={(event) => setForm({ ...form, seed: Number(event.target.value) })} /></Field>
            <Field label="Synthetic events"><input className="input" type="number" min="80" max="1200" value={form.n_events} onChange={(event) => setForm({ ...form, n_events: Number(event.target.value) })} /></Field>
            <Field label="Test fraction"><input className="input" type="number" min="0.15" max="0.5" step="0.05" value={form.test_size} onChange={(event) => setForm({ ...form, test_size: Number(event.target.value) })} /></Field>
            <Field label="Missing modality rate"><input className="input" type="number" min="0" max="0.8" step="0.05" value={form.missing_modality_rate} onChange={(event) => setForm({ ...form, missing_modality_rate: Number(event.target.value) })} /></Field>
            <Field label="Label noise rate"><input className="input" type="number" min="0" max="0.25" step="0.01" value={form.label_noise_rate} onChange={(event) => setForm({ ...form, label_noise_rate: Number(event.target.value) })} /></Field>
          </div>
          <Button onClick={runBenchmark} loading={busy} className="w-full" style={{ marginTop: 10 }}><Play size={13} /> Execute benchmark</Button>
          <div className="tiny dim" style={{ marginTop: 8 }}>A 240-event run trains several model families and performs permutation importance and calibration; runtime can be tens of seconds.</div>
          {error && <div style={{ marginTop: 10 }}><Alert tone="danger" title="Benchmark failed" onDismiss={() => setError(null)}>{error}</Alert></div>}
          {notice && <div style={{ marginTop: 10 }}><Alert tone="success" onDismiss={() => setNotice(null)}>{notice}</Alert></div>}
          {lastRun && (
            <div style={{ marginTop: 10 }}>
              <Link to={`/benchmark/${lastRun.id}`} className="btn btn-secondary btn-sm">Open new run <ArrowRight size={12} /></Link>
            </div>
          )}
        </Card>

        <Card title="Methodology" eyebrow="What is actually evaluated">
          <div className="eyebrow">Labels</div>
          <div className="pill-row" style={{ marginBottom: 10 }}>{methodology.data?.labels.map((label) => <span className="badge badge-neutral" key={label}>{label}</span>)}</div>
          <div className="eyebrow">Model families</div>
          <ul className="honesty-list">{methodology.data?.models.map((model) => <li key={model.key}><strong>{model.name}</strong></li>)}</ul>
          <div className="eyebrow" style={{ marginTop: 10 }}>Validation policy</div>
          <ul className="honesty-list">{methodology.data?.validation.map((item) => <li key={item}>{item}</li>)}</ul>
          <div className="divider" />
          <div className="eyebrow">Explicit limitations</div>
          <ul className="honesty-list">{methodology.data?.limitations.map((item) => <li key={item}>{item}</li>)}</ul>
        </Card>
      </div>

      <div className="mt-16">
        <Card title="Benchmark history" eyebrow={`${runs.data?.total ?? 0} runs`}>
          {items.length > 0 ? (
            <DataTable columns={['Run', 'Name', 'Seed', 'Events', 'Experiments', 'Dataset hash', 'Created', '']}>
              {items.map((run) => (
                <tr key={run.id}>
                  <td className="mono tiny">{run.run_code}</td>
                  <td className="small">{run.name}</td>
                  <td className="num">{run.seed}</td>
                  <td className="num">{formatInt(run.headline?.dataset_events)}</td>
                  <td className="num">{formatInt(run.headline?.experiments)}</td>
                  <td className="mono tiny">{run.dataset_hash ? `${run.dataset_hash.slice(0, 16)}…` : '—'}</td>
                  <td className="small nowrap">{formatDate(run.created_at)}</td>
                  <td className="actions-cell"><Link to={`/benchmark/${run.id}`} className="btn btn-ghost btn-sm">Inspect <ArrowRight size={12} /></Link></td>
                </tr>
              ))}
            </DataTable>
          ) : (
            <p className="small muted">No benchmark runs stored. Run one above to populate the history.</p>
          )}
        </Card>
      </div>

      <div className="mt-16 grid grid-2">
        <Card title="Calibration & confidence" eyebrow="Built into every new run">
          <ul className="honesty-list">
            <li>Post-hoc multiclass temperature scaling is fitted on a calibration subset that is disjoint from the test split.</li>
            <li>Reliability bins, Brier score, log loss, ECE and confidence–accuracy gap are reported for raw and calibrated test probabilities.</li>
            <li>Calibration can worsen ECE on a small synthetic test set; the result is reported as measured, not tuned to look good.</li>
            <li>Confidence is a model output, not a frequentist interval or a real-world probability of a meteor.</li>
          </ul>
        </Card>
        <Card title="Explanation & leakage" eyebrow="Model behavior, not causation">
          <ul className="honesty-list">
            <li>Permutation importance and local occlusion describe fitted model behavior on synthetic features.</li>
            <li>The leakage audit verifies event-disjoint train/test/calibration splits and zero identifier overlap.</li>
            <li>Imputers and scalers are fitted inside sklearn pipelines, not on the test data.</li>
            <li>Test events are used only for final evaluation and explanation, never model selection.</li>
          </ul>
        </Card>
      </div>
    </>
  )
}
