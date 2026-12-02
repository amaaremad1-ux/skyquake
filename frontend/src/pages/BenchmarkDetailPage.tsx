import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, BarChart3, BrainCircuit, CheckCircle2, GitBranch, ShieldCheck } from 'lucide-react'
import { api } from '../lib/api'
import type { BenchmarkRun } from '../lib/types'
import { formatDate, formatInt, formatNumber, formatPercent } from '../lib/format'
import {
  Alert,
  Badge,
  Button,
  Card,
  DataTable,
  ErrorBox,
  JsonBlock,
  KeyValue,
  Loading,
  PageHeader,
  ProgressBar,
  SourceBadge,
  Tabs,
  useAsync,
} from '../components/ui'
import { ConfusionMatrix } from '../components/charts'

const TABS = [
  { key: 'overview', label: 'Overview' },
  { key: 'calibration', label: 'Calibration & confidence' },
  { key: 'explainability', label: 'Explainability' },
  { key: 'experiments', label: 'Experiments' },
  { key: 'governance', label: 'Leakage & model card' },
]

const METRIC_LABELS: Record<string, string> = {
  accuracy: 'Accuracy',
  precision_macro: 'Precision (macro)',
  recall_macro: 'Recall (macro)',
  f1_macro: 'F1 (macro)',
  f1_weighted: 'F1 (weighted)',
  brier_multiclass: 'Brier (multiclass)',
  log_loss: 'Log loss',
  ece: 'ECE',
  specificity_macro: 'Specificity (macro)',
  false_positive_rate_macro: 'False-positive rate (macro)',
}

function reliabilityRows(bins: Record<string, any>[] | undefined) {
  return (bins ?? []).filter((bin) => bin.count > 0)
}

export function BenchmarkDetailPage() {
  const { id } = useParams()
  const detail = useAsync<{ benchmark: BenchmarkRun }>(() => api.get(`/benchmarks/${Number(id)}`), [id])
  const [tab, setTab] = useState('overview')
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [reproduction, setReproduction] = useState<Record<string, any> | null>(null)
  const [reliabilityMode, setReliabilityMode] = useState<'raw' | 'calibrated'>('raw')
  const [localIndex, setLocalIndex] = useState(0)

  if (detail.loading) return <Loading label="Loading benchmark artifact…" />
  if (detail.error) return <ErrorBox error={detail.error} onRetry={detail.reload} />
  if (!detail.data) return <ErrorBox error={new Error('Benchmark not found')} />

  const run = detail.data.benchmark
  const metrics = run.metrics ?? {}
  const primary = metrics.primary_model ?? {}
  const primaryMetrics = primary.metrics ?? {}
  const dataset = metrics.dataset ?? {}
  const calibration = metrics.calibration ?? {}
  const explainability = metrics.explainability ?? {}
  const leakage = metrics.leakage_audit ?? {}
  const modelCard = metrics.model_card ?? {}
  const experiments: Record<string, any>[] = metrics.experiments ?? []
  const reliability = reliabilityRows(reliabilityMode === 'raw' ? calibration.reliability_uncalibrated : calibration.reliability_calibrated)
  const localExamples: Record<string, any>[] = explainability.local_occlusion_examples ?? []
  const local = localExamples[localIndex]

  const reproduce = async () => {
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      const response = await api.post<Record<string, any>>(`/benchmarks/${run.id}/reproduce`)
      setReproduction(response)
      setNotice(`Reproduction stored as ${response.benchmark.run_code}. Dataset hash match: ${response.dataset_hash_match ? 'yes' : 'no'}.`)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause))
    } finally {
      setBusy(false)
    }
  }

  const calibratedWorse = Number(calibration.calibrated_test_metrics?.ece) > Number(calibration.uncalibrated_test_metrics?.ece)

  return (
    <>
      <PageHeader
        eyebrow={`${run.run_code} · ${run.status}`}
        title={run.name}
        subtitle={`Seeded synthetic benchmark created ${formatDate(run.created_at)}. Primary model: ${primary.model ?? 'not stored'}. Dataset hash ${run.dataset_hash.slice(0, 20)}…`}
        actions={
          <>
            <Link to="/benchmark" className="btn btn-secondary btn-md"><ArrowLeft size={14} /> Benchmark center</Link>
            <Button onClick={reproduce} loading={busy}><GitBranch size={14} /> Reproduce</Button>
          </>
        }
      />

      <div className="row" style={{ gap: 8, marginBottom: 12 }}>
        <SourceBadge synthetic={run.synthetic} label="SYNTHETIC BENCHMARK" />
        <Badge tone={run.status === 'completed' ? 'ok' : 'warn'}>{run.status}</Badge>
        {leakage.passed ? <Badge tone="ok"><ShieldCheck size={11} /> leakage audit passed</Badge> : <Badge tone="danger">leakage audit not passed</Badge>}
        <Badge tone="info">test events: {formatInt(primary.n_test_events)}</Badge>
      </div>

      {error && <div style={{ marginBottom: 12 }}><Alert tone="danger" title="Action failed" onDismiss={() => setError(null)}>{error}</Alert></div>}
      {notice && <div style={{ marginBottom: 12 }}><Alert tone="success" onDismiss={() => setNotice(null)}>{notice}</Alert></div>}
      {reproduction && (
        <div style={{ marginBottom: 12 }}>
          <Alert tone="info" title="Reproduction complete">
            <Link to={`/benchmark/${reproduction.benchmark.id}`} className="table-link">{reproduction.benchmark.run_code}</Link> · dataset hash match: {String(reproduction.dataset_hash_match)} · {formatNumber(reproduction.duration_ms, 1)} ms
          </Alert>
        </div>
      )}

      <div className="benchmark-hero">
        <div className="card">
          <div className="card-header">
            <div>
              <div className="eyebrow">Primary model</div>
              <h2 className="card-title">{primary.model ?? 'Model artifact'}</h2>
            </div>
            <Badge tone="synthetic">synthetic fit</Badge>
          </div>
          <div className="card-body">
            <div className="grid grid-4">
              {(['accuracy', 'f1_macro', 'brier_multiclass', 'ece'] as const).map((key) => (
                <div className="metric-tile" key={key}>
                  <div className="label">{METRIC_LABELS[key]}</div>
                  <div className="value">{formatNumber(primaryMetrics[key], 4)}</div>
                  <div className="note">{key === 'ece' ? 'raw test probabilities' : 'test split'}</div>
                </div>
              ))}
            </div>
            <div className="row small muted" style={{ gap: 12, marginTop: 8 }}>
              <span>Train events: {formatInt(primary.n_train_events)}</span>
              <span>Test events: {formatInt(primary.n_test_events)}</span>
              <span>Modalities: {(primary.modalities ?? []).join(' · ')}</span>
              <span>Calibration: {primary.calibration_method ?? 'none'}</span>
            </div>
          </div>
        </div>
        <div className="card">
          <div className="card-header"><div><div className="eyebrow">Dataset</div><h2 className="card-title">Synthetic cohort</h2></div></div>
          <div className="card-body">
            <KeyValue
              rows={[
                { label: 'Events', value: formatInt(dataset.n_events), mono: true },
                { label: 'Train', value: formatInt(dataset.n_train), mono: true },
                { label: 'Test', value: formatInt(dataset.n_test), mono: true },
                { label: 'Test fraction', value: formatPercent(dataset.test_fraction), mono: true },
                { label: 'Missing rate', value: formatPercent(dataset.missing_modality_rate), mono: true },
                { label: 'Label noise', value: formatPercent(dataset.label_noise_rate), mono: true },
                { label: 'Leakage check', value: dataset.leakage_check ?? '—' },
              ]}
            />
            <div className="tiny dim" style={{ marginTop: 8 }}>{dataset.generation}</div>
          </div>
        </div>
      </div>

      <div className="mt-16">
        <Tabs tabs={TABS} active={tab} onChange={setTab} />
      </div>

      {tab === 'overview' && (
        <div className="stack">
          <div className="grid grid-2">
            <Card title="Primary model metrics" eyebrow="Test split · synthetic">
              <DataTable columns={['Metric', 'Value']} dense>
                {Object.entries(primaryMetrics).filter(([key, value]) => typeof value === 'number' && METRIC_LABELS[key]).map(([key, value]) => (
                  <tr key={key}><td className="small">{METRIC_LABELS[key]}</td><td className="num">{formatNumber(value as number, 4)}</td></tr>
                ))}
                <tr><td className="small">Accuracy 95% CI</td><td className="num">{(primaryMetrics.accuracy_ci95 ?? []).map((value: number) => formatNumber(value, 3)).join(' – ') || '—'}</td></tr>
                <tr><td className="small">Macro F1 95% CI</td><td className="num">{(primaryMetrics.f1_macro_ci95 ?? []).map((value: number) => formatNumber(value, 3)).join(' – ') || '—'}</td></tr>
              </DataTable>
              <div className="tiny dim" style={{ marginTop: 8 }}>Bootstrap intervals describe split/estimation variability on generated events, not real-world generalization.</div>
            </Card>
            <Card title="Confusion matrix" eyebrow={`${formatInt(primary.n_test_events)} test events`}>
              {primary.confusion_matrix && primary.labels ? (
                <ConfusionMatrix matrix={primary.confusion_matrix} labels={primary.labels} />
              ) : <p className="small muted">No confusion matrix stored for this run.</p>}
            </Card>
          </div>

          <div className="grid grid-2">
            <Card title="Class balance" eyebrow="True synthetic labels">
              <DataTable columns={['Class', 'True total', 'Train', 'Test']} dense>
                {(primary.labels ?? []).map((label: string) => (
                  <tr key={label}>
                    <td className="small">{label}</td>
                    <td className="num">{formatInt(dataset.true_label_distribution?.[label])}</td>
                    <td className="num">{formatInt(dataset.class_balance_train?.[label])}</td>
                    <td className="num">{formatInt(dataset.class_balance_test?.[label])}</td>
                  </tr>
                ))}
              </DataTable>
            </Card>
            <Card title="Reproducibility & non-evaluated dimensions" eyebrow="Reported honestly">
              <KeyValue
                rows={[
                  { label: 'Seed', value: String(metrics.reproducibility?.seed ?? run.seed), mono: true },
                  { label: 'Config hash', value: metrics.reproducibility?.config_hash ?? '—', mono: true },
                  { label: 'Runtime', value: `${formatNumber(metrics.reproducibility?.runtime_ms, 1)} ms`, mono: true },
                  { label: 'Dataset hash', value: run.dataset_hash || '—', mono: true },
                ]}
              />
              <div className="divider" />
              <ul className="honesty-list">
                {Object.entries(metrics.not_evaluated ?? {}).map(([key, value]) => (
                  <li key={key}><strong>{key.replaceAll('_', ' ')}</strong>: {String(value)}</li>
                ))}
              </ul>
            </Card>
          </div>
        </div>
      )}

      {tab === 'calibration' && (
        <div className="stack">
          <Alert tone={calibratedWorse ? 'warning' : 'info'} title="Calibration result is reported as measured">
            Method: {calibration.method ?? 'not stored'}; temperature {formatNumber(calibration.temperature, 4)}. {calibratedWorse ? 'Calibrated ECE is worse than raw ECE on this test split. The platform does not hide this; temperature scaling improves some proper scores while reliability can degrade on small samples.' : 'Calibrated ECE is not worse than raw ECE on this test split.'}
          </Alert>

          <div className="grid grid-2">
            <Card title="Raw vs calibrated" eyebrow={`${formatInt(calibration.counts?.test_events)} untouched test events`}>
              <DataTable columns={['Metric', 'Raw', 'Calibrated']} dense>
                {['accuracy', 'brier_multiclass', 'log_loss', 'ece', 'mean_confidence', 'confidence_accuracy_gap', 'mean_normalized_entropy', 'high_confidence_share', 'n'].map((key) => (
                  <tr key={key}>
                    <td className="small">{key.replaceAll('_', ' ')}</td>
                    <td className="num">{formatNumber(calibration.uncalibrated_test_metrics?.[key], 4)}</td>
                    <td className="num">{formatNumber(calibration.calibrated_test_metrics?.[key], 4)}</td>
                  </tr>
                ))}
              </DataTable>
              <div className="tiny dim" style={{ marginTop: 8 }}>{calibration.split_policy}</div>
            </Card>
            <Card title="Confidence estimation" eyebrow="Definition and caveat">
              <KeyValue
                rows={[
                  { label: 'Definition', value: calibration.confidence_estimation?.definition ?? '—' },
                  { label: 'Mean calibrated confidence', value: formatPercent(calibration.confidence_estimation?.mean_calibrated_confidence) },
                  { label: 'Confidence–accuracy gap', value: formatNumber(calibration.confidence_estimation?.confidence_accuracy_gap, 4), mono: true },
                  { label: 'Mean normalized entropy', value: formatNumber(calibration.confidence_estimation?.mean_normalized_entropy, 4), mono: true },
                  { label: 'High-confidence share @ 0.8', value: formatPercent(calibration.confidence_estimation?.high_confidence_share_at_0_8) },
                ]}
              />
              <Alert tone="warning" title="Not a frequentist interval">{calibration.confidence_estimation?.caveat}</Alert>
              <div className="divider" />
              <div className="row" style={{ gap: 6 }}>
                <Button size="sm" variant={reliabilityMode === 'raw' ? 'primary' : 'secondary'} onClick={() => setReliabilityMode('raw')}>Raw bins</Button>
                <Button size="sm" variant={reliabilityMode === 'calibrated' ? 'primary' : 'secondary'} onClick={() => setReliabilityMode('calibrated')}>Calibrated bins</Button>
              </div>
              <div className="reliability-list" style={{ marginTop: 10 }}>
                {reliability.map((bin) => (
                  <div className="reliability-row" key={`${bin.bin_lower}-${bin.bin_upper}`}>
                    <span>{bin.bin_lower.toFixed(1)}–{bin.bin_upper.toFixed(1)}</span>
                    <div className="reliability-track">
                      <div className="conf" style={{ width: `${Number(bin.mean_confidence) * 100}%` }} />
                      <div className="acc" style={{ left: `${Number(bin.accuracy) * 100}%` }} />
                    </div>
                    <span>{formatNumber(bin.accuracy * 100, 0)}% / {bin.count}</span>
                  </div>
                ))}
                {reliability.length === 0 && <p className="small muted">No populated reliability bins.</p>}
              </div>
              <div className="tiny dim" style={{ marginTop: 6 }}>Cyan bar = mean confidence. Amber marker = observed accuracy. Right text = accuracy / bin count.</div>
            </Card>
          </div>

          <Card title="Calibration caveats" eyebrow="Stated by the implementation">
            <ul className="honesty-list">{(calibration.caveats ?? []).map((item: string) => <li key={item}>{item}</li>)}</ul>
          </Card>
        </div>
      )}

      {tab === 'explainability' && (
        <div className="stack">
          <div className="grid grid-2">
            <Card title="Permutation importance" eyebrow="Drop in primary metric when shuffled">
              {((explainability.global_permutation_importance ?? primary.feature_importance) ?? []).slice(0, 16).map((item: Record<string, any>) => {
                const max = Math.max(...((explainability.global_permutation_importance ?? primary.feature_importance) ?? []).map((row: Record<string, any>) => Math.abs(Number(row.importance))))
                const value = Number(item.importance)
                return (
                  <div className="importance-row" key={item.feature}>
                    <span>{item.feature}</span>
                    <div className="track"><div style={{ width: `${Math.max(1, (Math.abs(value) / (max || 1)) * 100)}%`, background: value < 0 ? 'var(--red)' : undefined }} /></div>
                    <strong>{formatNumber(value, 4)}</strong>
                  </div>
                )
              })}
              <div className="tiny dim" style={{ marginTop: 8 }}>{explainability.methods?.global}</div>
            </Card>
            <Card title="Feature-group importance" eyebrow="Aggregated permuted groups">
              <DataTable columns={['Group', 'Mean importance']} dense>
                {Object.entries(explainability.global_group_importance ?? {}).map(([group, value]) => (
                  <tr key={group}><td>{group}</td><td className="num">{formatNumber(value as number, 4)}</td></tr>
                ))}
              </DataTable>
              <div className="divider" />
              <ul className="honesty-list">{(explainability.caveats ?? []).map((item: string) => <li key={item}>{item}</li>)}</ul>
            </Card>
          </div>

          <Card
            title="Local occlusion explanation"
            eyebrow={local ? `${local.event_uid} · true ${local.true_label}` : 'No examples'}
            actions={localExamples.length > 1 ? <div className="pill-row">{localExamples.map((example, index) => <button key={example.event_uid} className={`chip ${index === localIndex ? 'active' : ''}`} onClick={() => setLocalIndex(index)}>{index + 1}</button>)}</div> : undefined}
          >
            {local ? (
              <>
                <div className="row small" style={{ gap: 12, marginBottom: 8 }}>
                  <span>Pipeline label: <strong>{local.pipeline_label}</strong></span>
                  <span>Raw predicted probability: {formatNumber(local.predicted_probability, 4)}</span>
                </div>
                <DataTable columns={['Feature', 'Original value', 'Occluded value', 'Probability drop']} dense>
                  {(local.top_contributors ?? []).map((item: Record<string, any>) => (
                    <tr key={item.feature}>
                      <td className="mono tiny">{item.feature}</td>
                      <td className="num">{formatNumber(item.original_value, 4)}</td>
                      <td className="num">{formatNumber(item.occluded_value, 4)}</td>
                      <td className="num">{formatNumber(item.probability_drop, 4)}</td>
                    </tr>
                  ))}
                </DataTable>
                <div className="tiny dim" style={{ marginTop: 8 }}>{local.confidence_interpretation} {local.note} {explainability.methods?.local}</div>
              </>
            ) : <p className="small muted">No local explanation examples stored.</p>}
          </Card>
        </div>
      )}

      {tab === 'experiments' && (
        <Card title="Model × modality experiments" eyebrow={`${experiments.length} fitted experiments`}>
          <DataTable columns={['Combination', 'Model', 'Modalities', 'Accuracy', 'F1 macro', 'Brier', 'Log loss', 'ECE']} dense>
            {experiments.map((item, index) => (
              <tr key={`${item.combination}-${index}`}>
                <td className="small">{item.combination}</td>
                <td className="small">{String(item.model).replaceAll('_', ' ')}</td>
                <td className="small">{(item.modalities ?? []).join(' · ')}</td>
                <td className="num">{formatNumber(item.metrics?.accuracy, 4)}</td>
                <td className="num">{formatNumber(item.metrics?.f1_macro, 4)}</td>
                <td className="num">{formatNumber(item.metrics?.brier_multiclass, 4)}</td>
                <td className="num">{formatNumber(item.metrics?.log_loss, 4)}</td>
                <td className="num">{formatNumber(item.metrics?.ece, 4)}</td>
              </tr>
            ))}
          </DataTable>
          <div className="tiny dim" style={{ marginTop: 8 }}>All rows are synthetic fits. No row is a real-world benchmark result.</div>
        </Card>
      )}

      {tab === 'governance' && (
        <div className="stack">
          <div className="grid grid-2">
            <Card title="Leakage audit" eyebrow={leakage.status ?? (leakage.passed ? 'passed' : 'unknown')} actions={<Badge tone={leakage.passed ? 'ok' : 'danger'}>{leakage.passed ? <><CheckCircle2 size={11} /> passed</> : 'failed'}</Badge>}>
              <div className="leakage-grid">
                {Object.entries(leakage.unique_groups ?? {}).map(([group, count]) => (
                  <div className="leakage-check" key={group}><strong>{group}</strong>{formatInt(count as number)} unique event groups</div>
                ))}
                {Object.entries(leakage.overlap_counts ?? {}).map(([pair, count]) => (
                  <div className="leakage-check" key={pair}><strong>{pair}</strong>{formatInt(count as number)} overlapping events</div>
                ))}
                <div className="leakage-check"><strong>label excluded</strong>{String(leakage.label_excluded_from_features)}</div>
              </div>
              <div className="divider" />
              <KeyValue rows={[
                { label: 'Split policy', value: leakage.policy ?? '—' },
                { label: 'Imputation scope', value: leakage.imputation_scope ?? '—' },
                { label: 'Test usage', value: leakage.test_usage ?? '—' },
              ]} />
            </Card>
            <Card title="Model card" eyebrow={modelCard.version ?? 'Not stored'}>
              <KeyValue rows={[
                { label: 'Name', value: modelCard.name ?? '—' },
                { label: 'Family', value: modelCard.model_family ?? '—' },
                { label: 'Purpose', value: modelCard.purpose ?? '—' },
                { label: 'Training data', value: modelCard.training_data ?? '—' },
                { label: 'Calibration', value: modelCard.calibration ?? '—' },
                { label: 'Intended use', value: modelCard.intended_use ?? '—' },
                { label: 'Monitoring', value: modelCard.monitoring ?? '—' },
              ]} />
              <div className="divider" />
              <div className="eyebrow">Not intended for</div>
              <ul className="honesty-list">{(modelCard.not_intended_for ?? []).map((item: string) => <li key={item}>{item}</li>)}</ul>
            </Card>
          </div>
          <Card title="Dataset provenance" eyebrow="Generation boundary">
            <ul className="honesty-list">
              <li>{dataset.generation}</li>
              <li>{dataset.split_policy}</li>
              <li>Feature groups: {Object.keys(modelCard.feature_groups ?? metrics.dataset?.feature_groups ?? {}).join(' · ') || 'stored feature list'}</li>
              <li>No real curated events were used to train these benchmark models.</li>
            </ul>
            <JsonBlock value={metrics.dataset_provenance ?? dataset} label="Dataset provenance JSON" />
          </Card>
          <Card title="Limitations" eyebrow="Required reading">
            <ul className="honesty-list">{(metrics.limitations ?? []).map((item: string) => <li key={item}>{item}</li>)}</ul>
            <JsonBlock value={metrics} label="Full benchmark artifact" />
          </Card>
        </div>
      )}

      <div className="mt-16">
        <Card title="Completion signals" eyebrow="Measured, not claimed">
          <div className="grid grid-3">
            <div>
              <div className="row-between small"><span>Leakage gate</span><strong>{leakage.passed ? 'passed' : 'failed'}</strong></div>
              <ProgressBar value={leakage.passed ? 100 : 0} tone={leakage.passed ? 'green' : 'red'} />
            </div>
            <div>
              <div className="row-between small"><span>Calibration available</span><strong>{calibration.temperature ? 'yes' : 'no'}</strong></div>
              <ProgressBar value={calibration.temperature ? 100 : 0} tone="cyan" />
            </div>
            <div>
              <div className="row-between small"><span>Explainability exported</span><strong>{explainability.global_permutation_importance ? 'yes' : 'no'}</strong></div>
              <ProgressBar value={explainability.global_permutation_importance ? 100 : 0} tone="violet" />
            </div>
          </div>
          <div className="row" style={{ gap: 8, marginTop: 12 }}>
            <Link to="/monitoring" className="btn btn-secondary btn-sm"><BarChart3 size={12} /> Open model monitoring</Link>
            <Link to="/competitors" className="btn btn-ghost btn-sm"><BrainCircuit size={12} /> Competitor context</Link>
            <span className="tiny dim" style={{ marginLeft: 'auto' }}>Artifact source: stored benchmark run #{run.id} · {run.dataset_hash.slice(0, 12)}…</span>
          </div>
        </Card>
      </div>
    </>
  )
}
