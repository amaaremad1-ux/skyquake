import { useMemo, useState } from 'react'
import { CheckCircle2, Database, Download, ExternalLink, FileCheck2, HardDrive, RefreshCw, ShieldCheck, XCircle } from 'lucide-react'
import { api, downloadUrl } from '../lib/api'
import type { Dataset } from '../lib/types'
import { formatBytes, formatDate, formatInt } from '../lib/format'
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
  Modal,
  PageHeader,
  SourceBadge,
  StatCard,
  Tabs,
  useAsync,
} from '../components/ui'

interface DatasetList {
  items: Dataset[]
  total: number
  real_datasets: number
  synthetic_datasets: number
  notice: string
}

interface LedgerEntry {
  key: string
  name: string
  source: string
  doi?: string | null
  license: string
  verified_at: string
  records: string
  bundled: boolean
  endpoint?: string
  bundled_files?: Record<string, string>
  not_bundled?: string[]
  data_class: string
}

interface Ledger {
  real_sources: LedgerEntry[]
  synthetic_sources: { key: string; name: string; data_class: string; note: string }[]
  statement: string
}

interface DatasetDetail {
  dataset: Dataset & {
    linked_event_count: number
    linked_event_preview: { id: number; event_code: string; title: string; origin_time: string; is_synthetic: boolean }[]
    files: { key: string; available: boolean; size_bytes: number; download_url: string | null }[]
  }
  notice: string
}

interface VerifyResponse {
  dataset: string
  verified_at: string
  checks: { file: string; exists: boolean; size_bytes?: number; expected_sha256: string; actual_sha256: string | null; match: boolean }[]
  all_match: boolean
  summary_table: { file: string; size_bytes: number; sha256: string; note: string } | null
  action: string
}

const TABS = [
  { key: 'datasets', label: 'Dataset registry' },
  { key: 'ledger', label: 'Provenance ledger' },
]

export function DatasetsPage() {
  const datasets = useAsync<DatasetList>(() => api.get('/datasets'))
  const ledger = useAsync<Ledger>(() => api.get('/datasets/provenance-ledger'))
  const [tab, setTab] = useState('datasets')
  const [selected, setSelected] = useState<Dataset | null>(null)
  const [detail, setDetail] = useState<DatasetDetail | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState<string | null>(null)
  const [verify, setVerify] = useState<VerifyResponse | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const items = datasets.data?.items ?? []
  const bundled = useMemo(() => items.filter((item) => item.status === 'available_subset').length, [items])

  const openDataset = async (dataset: Dataset) => {
    setSelected(dataset)
    setDetail(null)
    setDetailError(null)
    setDetailLoading(true)
    try {
      const response = await api.get<DatasetDetail>(`/datasets/${dataset.slug}`)
      setDetail(response)
    } catch (cause) {
      setDetailError(cause instanceof Error ? cause.message : String(cause))
    } finally {
      setDetailLoading(false)
    }
  }

  const verifyDatasets = async () => {
    setBusy(true)
    setError(null)
    setNotice(null)
    setVerify(null)
    try {
      const response = await api.post<VerifyResponse>('/datasets/zenodo-15868512/verify')
      setVerify(response)
      setNotice(response.all_match ? 'Zenodo 15868512 bundled archives match the recorded SHA-256 hashes.' : 'One or more bundled Zenodo files did not match the recorded hashes. Treat the local copy as altered or incomplete.')
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause))
    } finally {
      setBusy(false)
    }
  }

  if (datasets.loading || ledger.loading) return <Loading label="Loading provenance registry…" />
  if (datasets.error) return <ErrorBox error={datasets.error} onRetry={datasets.reload} />
  if (ledger.error) return <ErrorBox error={ledger.error} onRetry={ledger.reload} />

  return (
    <>
      <PageHeader
        eyebrow="Data provenance"
        title="Dataset registry & ledger"
        subtitle="Inspect exactly what is bundled, what is live external metadata, what is synthetic and what remains unavailable. Hash verification is computed from the local files, not asserted."
        actions={
          <>
            <Button variant="secondary" onClick={() => { datasets.reload(); ledger.reload() }}><RefreshCw size={14} /> Refresh</Button>
            <Button onClick={verifyDatasets} loading={busy}><ShieldCheck size={14} /> Verify Zenodo bundle</Button>
          </>
        }
      />

      <Alert tone="info" title="Provenance statement">{ledger.data?.statement}</Alert>
      {error && <div style={{ marginTop: 12 }}><Alert tone="danger" title="Verification failed" onDismiss={() => setError(null)}>{error}</Alert></div>}
      {notice && <div style={{ marginTop: 12 }}><Alert tone={verify?.all_match === false ? 'danger' : 'success'} onDismiss={() => setNotice(null)}>{notice}</Alert></div>}

      <div className="grid grid-4 mt-16" style={{ marginBottom: 16 }}>
        <StatCard label="Registered datasets" value={formatInt(datasets.data?.total ?? 0)} hint={`${formatInt(datasets.data?.real_datasets ?? 0)} real/external · ${formatInt(datasets.data?.synthetic_datasets ?? 0)} synthetic`} tone="cyan" icon={<Database size={13} />} />
        <StatCard label="Bundled subsets" value={formatInt(bundled)} hint="Files stored locally and hash-recorded" tone="violet" icon={<HardDrive size={13} />} />
        <StatCard label="Real sources in ledger" value={formatInt(ledger.data?.real_sources.length ?? 0)} hint="Live or bundled public sources" tone="green" icon={<FileCheck2 size={13} />} />
        <StatCard label="Synthetic suites" value={formatInt(ledger.data?.synthetic_sources.length ?? 0)} hint="Labs, benchmark and demonstration scenarios" tone="amber" icon={<Database size={13} />} />
      </div>

      <Tabs tabs={TABS.map((item) => ({ ...item, count: item.key === 'datasets' ? items.length : ledger.data?.real_sources.length }))} active={tab} onChange={setTab} />

      {tab === 'datasets' && (
        <div className="grid grid-2">
          {items.map((dataset) => (
            <Card
              key={dataset.id}
              title={dataset.name}
              eyebrow={`${dataset.dataset_type} · ${dataset.source}`}
              actions={<SourceBadge synthetic={dataset.is_synthetic} label={dataset.provenance_label} />}
            >
              <p className="small" style={{ lineHeight: 1.55 }}>{dataset.description}</p>
              <div className="grid grid-2" style={{ marginTop: 10 }}>
                <KeyValue rows={[
                  { label: 'Status', value: <Badge tone={dataset.status === 'available_subset' ? 'ok' : dataset.status === 'available_live' ? 'info' : 'neutral'}>{dataset.status}</Badge> },
                  { label: 'License', value: dataset.license },
                  { label: 'Versions', value: formatInt(dataset.version_count), mono: true },
                  { label: 'Slug', value: dataset.slug, mono: true },
                ]} />
                <KeyValue rows={[
                  { label: 'Access', value: dataset.access_notes },
                  { label: 'Created', value: formatDate(dataset.created_at) },
                  { label: 'Citation', value: dataset.citation ? dataset.citation.slice(0, 90) + (dataset.citation.length > 90 ? '…' : '') : '—' },
                  { label: 'URL', value: dataset.url ? <a className="table-link" href={dataset.url} target="_blank" rel="noopener noreferrer">Open source <ExternalLink size={11} /></a> : '—' },
                ]} />
              </div>
              {dataset.versions.length > 0 && (
                <div className="dataset-version">
                  <div className="row-between">
                    <span className="eyebrow">Latest version hash</span>
                    <span className="tiny dim">{dataset.versions[0].version}</span>
                  </div>
                  <div className="mono tiny hash-wrap">{dataset.versions[0].checksum_sha256}</div>
                  <div className="tiny dim">{formatBytes(dataset.versions[0].size_bytes)} · {formatInt(dataset.versions[0].row_count)} rows</div>
                </div>
              )}
              <div className="row" style={{ gap: 8, marginTop: 10 }}>
                <Button size="sm" variant="secondary" onClick={() => openDataset(dataset)}>Inspect dataset</Button>
                {dataset.slug === 'zenodo-15868512' && <Button size="sm" variant="ghost" onClick={verifyDatasets} loading={busy}><ShieldCheck size={12} /> Verify hashes</Button>}
              </div>
            </Card>
          ))}
        </div>
      )}

      {tab === 'ledger' && (
        <div className="stack">
          <Card title="Real and external sources" eyebrow="Bundled data, live metadata and declared gaps">
            <div className="stack" style={{ gap: 10 }}>
              {ledger.data?.real_sources.map((entry) => (
                <div className="ledger-entry" key={entry.key}>
                  <div className="row-between">
                    <div>
                      <h3 style={{ fontSize: 13 }}>{entry.name}</h3>
                      <div className="tiny dim">{entry.source} · verified {entry.verified_at}</div>
                    </div>
                    <Badge tone={entry.bundled ? 'ok' : 'info'}>{entry.bundled ? 'bundled locally' : 'live external'}</Badge>
                  </div>
                  <div className="grid grid-2" style={{ marginTop: 8 }}>
                    <KeyValue rows={[
                      { label: 'Data class', value: entry.data_class },
                      { label: 'Records', value: entry.records },
                      { label: 'License', value: entry.license },
                      { label: 'DOI', value: entry.doi || '—', mono: true },
                    ]} />
                    <div>
                      {entry.endpoint && <div className="small"><span className="dim">Endpoint:</span> <a className="table-link mono tiny" href={entry.endpoint} target="_blank" rel="noopener noreferrer">{entry.endpoint}</a></div>}
                      {entry.bundled_files && (
                        <>
                          <div className="eyebrow" style={{ marginTop: 6 }}>Bundled SHA-256</div>
                          {Object.entries(entry.bundled_files).map(([file, hash]) => (
                            <div key={file} className="tiny mono hash-wrap">{file}: {hash}</div>
                          ))}
                        </>
                      )}
                      {entry.not_bundled && (
                        <>
                          <div className="eyebrow" style={{ marginTop: 6 }}>Not bundled</div>
                          <div className="pill-row">{entry.not_bundled.map((item) => <span className="tag tag-warn" key={item}>{item}</span>)}</div>
                        </>
                      )}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </Card>

          <Card title="Synthetic sources" eyebrow="Clearly separated from real data">
            <div className="grid grid-3">
              {ledger.data?.synthetic_sources.map((entry) => (
                <div className="metric-tile" key={entry.key}>
                  <div className="label">{entry.data_class}</div>
                  <div className="value" style={{ fontSize: 14 }}>{entry.name}</div>
                  <div className="note">{entry.note}</div>
                </div>
              ))}
            </div>
          </Card>
        </div>
      )}

      {verify && (
        <div className="mt-16">
          <Card
            title="Zenodo bundle hash verification"
            eyebrow={`${verify.action} · checked ${formatDate(verify.verified_at)}`}
            actions={<Badge tone={verify.all_match ? 'ok' : 'danger'}>{verify.all_match ? <><CheckCircle2 size={11} /> all match</> : <><XCircle size={11} /> mismatch</>}</Badge>}
          >
            <DataTable columns={['File', 'Exists', 'Size', 'Expected SHA-256', 'Actual SHA-256', 'Match']} dense>
              {verify.checks.map((check) => (
                <tr key={check.file}>
                  <td className="mono tiny">{check.file}</td>
                  <td>{check.exists ? <Badge tone="ok">yes</Badge> : <Badge tone="danger">missing</Badge>}</td>
                  <td className="num">{check.size_bytes ? formatBytes(check.size_bytes) : '—'}</td>
                  <td className="mono tiny hash-wrap">{check.expected_sha256}</td>
                  <td className="mono tiny hash-wrap">{check.actual_sha256 ?? '—'}</td>
                  <td>{check.match ? <Badge tone="ok">match</Badge> : <Badge tone="danger">no match</Badge>}</td>
                </tr>
              ))}
            </DataTable>
            {verify.summary_table && (
              <div className="dataset-version" style={{ marginTop: 10 }}>
                <div className="eyebrow">Extracted summary table</div>
                <div className="mono tiny hash-wrap">{verify.summary_table.file}</div>
                <div className="tiny dim">{formatBytes(verify.summary_table.size_bytes)} · {verify.summary_table.sha256}</div>
                <div className="tiny dim">{verify.summary_table.note}</div>
              </div>
            )}
          </Card>
        </div>
      )}

      <Modal
        open={Boolean(selected)}
        onClose={() => { setSelected(null); setDetail(null) }}
        title={selected?.name ?? 'Dataset'}
        wide
        footer={<><Button variant="ghost" onClick={() => { setSelected(null); setDetail(null) }}>Close</Button>{selected?.url && <a className="btn btn-secondary btn-md" href={selected.url} target="_blank" rel="noopener noreferrer">Source record <ExternalLink size={13} /></a>}</>}
      >
        {selected && (
          <div className="stack">
            <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
              <SourceBadge synthetic={selected.is_synthetic} label={selected.provenance_label} />
              <Badge tone="neutral">{selected.status}</Badge>
              <Badge tone="info">{selected.license}</Badge>
            </div>
            <p className="small" style={{ lineHeight: 1.6 }}>{selected.description}</p>
            <KeyValue rows={[
              { label: 'Source', value: selected.source },
              { label: 'Citation', value: selected.citation || '—' },
              { label: 'Access notes', value: selected.access_notes },
              { label: 'Created', value: formatDate(selected.created_at) },
            ]} />
            {detailLoading && <Loading label="Loading dataset detail…" inline />}
            {detailError && <ErrorBox error={new Error(detailError)} />}
            {detail && (
              <>
                <div className="divider" />
                <div className="eyebrow">Local versions</div>
                {detail.dataset.versions.length ? (
                  <DataTable columns={['Version', 'SHA-256', 'Size', 'Rows', 'Imported', 'Metadata']} dense>
                    {detail.dataset.versions.map((version) => (
                      <tr key={version.id}>
                        <td className="small">{version.version}</td>
                        <td className="mono tiny hash-wrap">{version.checksum_sha256}</td>
                        <td className="num">{formatBytes(version.size_bytes)}</td>
                        <td className="num">{formatInt(version.row_count)}</td>
                        <td className="small nowrap">{formatDate(version.imported_at)}</td>
                        <td><JsonBlock value={version.metadata_json} label="Version metadata" /></td>
                      </tr>
                    ))}
                  </DataTable>
                ) : <p className="small muted">This dataset is available through a live service and has no local stored version.</p>}
                {detail.dataset.files.length > 0 && (
                  <>
                    <div className="eyebrow">Bundled files</div>
                    <div className="stack" style={{ gap: 6 }}>
                      {detail.dataset.files.map((file) => (
                        <div className="row-between ledger-file" key={file.key}>
                          <span className="mono tiny">{file.key}</span>
                          <span className="small dim">{file.available ? formatBytes(file.size_bytes) : 'not available on disk'}</span>
                          {file.available && file.download_url ? (
                            <a className="btn btn-ghost btn-sm" href={downloadUrl(file.download_url.replace(/^\/api/, ''))} target="_blank" rel="noreferrer"><Download size={12} /> Download</a>
                          ) : <Badge tone="danger">missing</Badge>}
                        </div>
                      ))}
                    </div>
                  </>
                )}
                {detail.dataset.linked_event_count > 0 && (
                  <>
                    <div className="eyebrow">Linked events · {formatInt(detail.dataset.linked_event_count)}</div>
                    <DataTable columns={['Event code', 'Title', 'Origin time', 'Provenance']} dense>
                      {detail.dataset.linked_event_preview.map((event) => (
                        <tr key={event.id}>
                          <td className="mono tiny">{event.event_code}</td>
                          <td className="small">{event.title}</td>
                          <td className="small nowrap">{formatDate(event.origin_time)}</td>
                          <td><Badge tone={event.is_synthetic ? 'synthetic' : 'real'}>{event.is_synthetic ? 'SYNTHETIC' : 'REAL'}</Badge></td>
                        </tr>
                      ))}
                    </DataTable>
                    <div className="tiny dim">Preview limited to 20 linked events; the count reflects the full result.</div>
                  </>
                )}
                <div className="tiny dim">{detail.notice}</div>
              </>
            )}
          </div>
        )}
      </Modal>
    </>
  )
}
