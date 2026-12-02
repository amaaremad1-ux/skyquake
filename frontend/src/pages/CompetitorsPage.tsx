import { useMemo, useState } from 'react'
import { Building2, ExternalLink, Globe2, Layers, Search, ShieldCheck, Sparkles } from 'lucide-react'
import { api } from '../lib/api'
import type { Competitor } from '../lib/types'
import { formatInt } from '../lib/format'
import {
  Alert,
  Badge,
  Button,
  Card,
  DataTable,
  ErrorBox,
  Field,
  KeyValue,
  Loading,
  Modal,
  PageHeader,
  Select,
  StatCard,
  Tabs,
  useAsync,
} from '../components/ui'

interface CompetitorList {
  items: Competitor[]
  total: number
  categories: string[]
  notice: string
}

interface Landscape {
  total_systems: number
  direct_systems: number
  adjacent_systems: number
  public_api_systems: number
  category_counts: Record<string, number>
  relationship_counts: Record<string, number>
  modality_coverage: Record<string, number>
  capability_coverage: Record<string, number>
  reference_sources: { title: string; url: string }[]
  derivation: string
}

interface MatrixRow {
  slug: string
  name: string
  acronym: string
  category: string
  relationship: string
  scope: string
  modalities: string[]
  observation_methods: string[]
  public_api: boolean
  data_availability: string
  coverage: string
  strength_count: number
  limitation_count: number
  opportunity_count: number
  research_status: string
  last_verified: string
}

interface Opportunity {
  opportunity: string
  systems: string[]
  system_count: number
  categories: string[]
}

const TABS = [
  { key: 'atlas', label: 'System atlas' },
  { key: 'matrix', label: 'Capability matrix' },
  { key: 'opportunities', label: 'Integration opportunities' },
  { key: 'sources', label: 'Verified sources' },
]

function referenceLabel(reference: string | { title?: string; url?: string; note?: string }) {
  if (typeof reference === 'string') return { title: reference, url: reference.startsWith('http') ? reference : '' }
  return { title: reference.title || reference.url || reference.note || 'Reference', url: reference.url || '' }
}

export function CompetitorsPage() {
  const competitors = useAsync<CompetitorList>(() => api.get('/competitors'))
  const landscape = useAsync<Landscape>(() => api.get('/competitors/landscape'))
  const matrix = useAsync<{ items: MatrixRow[]; total: number; note: string }>(() => api.get('/competitors/matrix'))
  const opportunities = useAsync<{ items: Opportunity[]; total: number; note: string }>(() => api.get('/competitors/opportunities'))
  const [tab, setTab] = useState('atlas')
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('')
  const [relationship, setRelationship] = useState('')
  const [selected, setSelected] = useState<Competitor | null>(null)

  const items = competitors.data?.items ?? []
  const filtered = useMemo(
    () =>
      items.filter((item) => {
        if (category && item.category !== category) return false
        if (relationship && item.relationships !== relationship) return false
        if (search.trim()) {
          const needle = search.trim().toLowerCase()
          if (!`${item.name} ${item.acronym} ${item.category} ${item.scientific_purpose} ${(item.modalities ?? []).join(' ')} ${(item.capabilities ?? []).join(' ')}`.toLowerCase().includes(needle)) return false
        }
        return true
      }),
    [items, category, relationship, search],
  )

  if (competitors.loading || landscape.loading) return <Loading label="Loading competitor research atlas…" />
  if (competitors.error) return <ErrorBox error={competitors.error} onRetry={competitors.reload} />
  if (landscape.error) return <ErrorBox error={landscape.error} onRetry={landscape.reload} />

  const meta = landscape.data!

  return (
    <>
      <PageHeader
        eyebrow="Competitive research"
        title="30-system competitor atlas"
        subtitle="A public-source survey of meteor, infrasound, seismic and environmental monitoring systems. It records documented capabilities and limitations; it is not a scored product ranking or private capability assessment."
      />

      <Alert tone="info" title="Research status">{competitors.data?.notice}</Alert>

      <div className="grid grid-4 mt-16" style={{ marginBottom: 16 }}>
        <StatCard label="Systems curated" value={formatInt(meta.total_systems)} hint={`${meta.direct_systems} direct / ${meta.adjacent_systems} adjacent`} tone="cyan" icon={<Building2 size={13} />} />
        <StatCard label="Public API systems" value={formatInt(meta.public_api_systems)} hint="Documented public programmatic access" tone="violet" icon={<Globe2 size={13} />} />
        <StatCard label="Categories" value={formatInt(Object.keys(meta.category_counts).length)} hint={Object.keys(meta.category_counts).slice(0, 2).join(' · ')} tone="amber" icon={<Layers size={13} />} />
        <StatCard label="Reference sources" value={formatInt(meta.reference_sources.length)} hint="Official documentation and program pages" tone="green" icon={<ShieldCheck size={13} />} />
      </div>

      <div className="filter-bar">
        <Field label="Search" className="search-field">
          <div className="row" style={{ gap: 6 }}>
            <Search size={14} className="dim" />
            <input className="input" placeholder="System, acronym, capability, modality…" value={search} onChange={(event) => setSearch(event.target.value)} />
          </div>
        </Field>
        <Field label="Category">
          <Select value={category} onChange={setCategory} placeholder="All categories" options={(competitors.data?.categories ?? []).map((value) => ({ value, label: value }))} />
        </Field>
        <Field label="Relationship">
          <Select value={relationship} onChange={setRelationship} placeholder="All relationships" options={Object.keys(meta.relationship_counts).map((value) => ({ value, label: `${value} (${meta.relationship_counts[value]})` }))} />
        </Field>
        <span className="small muted" style={{ marginLeft: 'auto' }}>{filtered.length} of {items.length} systems</span>
      </div>

      <Tabs tabs={TABS.map((item) => ({ ...item, count: item.key === 'atlas' ? filtered.length : item.key === 'matrix' ? matrix.data?.total : item.key === 'opportunities' ? opportunities.data?.total : meta.reference_sources.length }))} active={tab} onChange={setTab} />

      {tab === 'atlas' && (
        <>
          <div className="grid grid-3">
            {filtered.map((system) => (
              <button className="competitor-card" key={system.slug} onClick={() => setSelected(system)}>
                <div className="row-between">
                  <div className="competitor-acronym">{system.acronym || system.name.slice(0, 5).toUpperCase()}</div>
                  <Badge tone={system.relationships === 'direct' ? 'info' : 'neutral'}>{system.relationships}</Badge>
                </div>
                <h3>{system.name}</h3>
                <div className="tiny dim">{system.category} · {system.country_or_scope}</div>
                <p>{system.scientific_purpose}</p>
                <div className="pill-row">
                  {(system.modalities ?? []).slice(0, 4).map((modality) => <span className="tag" key={modality}>{modality}</span>)}
                  {system.public_api && <span className="tag tag-ok">public API</span>}
                </div>
                <div className="competitor-card-foot">
                  <span>{system.capabilities?.length ?? 0} capabilities · {system.documented_limitations?.length ?? 0} limitations</span>
                  <ExternalLink size={13} />
                </div>
              </button>
            ))}
          </div>
          {filtered.length === 0 && <Card title="No matching systems"><p className="small muted">Change the filters to inspect the catalog.</p></Card>}
          <div className="tiny dim" style={{ marginTop: 10 }}>{meta.derivation} Last verification dates are stored per system.</div>
        </>
      )}

      {tab === 'matrix' && (
        <Card title="Documented-capability matrix" eyebrow={matrix.data?.note}>
          {matrix.loading ? <Loading inline label="Loading matrix…" /> : matrix.error ? <ErrorBox error={matrix.error} onRetry={matrix.reload} /> : (
            <DataTable columns={['System', 'Category', 'Relationship', 'Scope', 'Modalities', 'Public API', 'Data availability', 'Strengths', 'Limits', 'Opportunities', 'Verified']} dense>
              {matrix.data?.items.map((row) => (
                <tr key={row.slug}>
                  <td>
                    <button className="table-link" onClick={() => { const found = items.find((item) => item.slug === row.slug); if (found) setSelected(found) }}>
                      {row.acronym || row.name}
                    </button>
                  </td>
                  <td className="small">{row.category}</td>
                  <td><Badge tone={row.relationship === 'direct' ? 'info' : 'neutral'}>{row.relationship}</Badge></td>
                  <td className="small">{row.scope}</td>
                  <td className="small">{row.modalities.join(' · ')}</td>
                  <td>{row.public_api ? <Badge tone="ok">yes</Badge> : <Badge tone="neutral">no</Badge>}</td>
                  <td className="small">{row.data_availability}</td>
                  <td className="num">{row.strength_count}</td>
                  <td className="num">{row.limitation_count}</td>
                  <td className="num">{row.opportunity_count}</td>
                  <td className="small nowrap">{row.last_verified}</td>
                </tr>
              ))}
            </DataTable>
          )}
          <div className="tiny dim" style={{ marginTop: 8 }}>Counts refer to catalogued bullet points, not an aggregate score. The matrix deliberately omits invented performance figures.</div>
        </Card>
      )}

      {tab === 'opportunities' && (
        <div className="grid grid-2">
          <Card title="Recurring integration opportunities" eyebrow={`${opportunities.data?.total ?? 0} distinct opportunities`}>
            {opportunities.loading ? <Loading inline label="Loading opportunities…" /> : opportunities.error ? <ErrorBox error={opportunities.error} onRetry={opportunities.reload} /> : (
              <div className="stack" style={{ gap: 8 }}>
                {opportunities.data?.items.slice(0, 30).map((item) => (
                  <div className="research-note" key={item.opportunity}>
                    <h4>{item.opportunity}</h4>
                    <p>{item.systems.join(' · ')}</p>
                    <div className="tiny dim">{item.system_count} systems · {item.categories.join(', ')}</div>
                  </div>
                ))}
              </div>
            )}
            <div className="tiny dim" style={{ marginTop: 8 }}>{opportunities.data?.note}</div>
          </Card>
          <div className="stack">
            <Card title="Modality coverage" eyebrow="Systems mentioning each modality">
              <DataTable columns={['Modality', 'Systems']} dense>
                {Object.entries(meta.modality_coverage).map(([modality, count]) => (
                  <tr key={modality}><td>{modality}</td><td className="num">{formatInt(count)}</td></tr>
                ))}
              </DataTable>
            </Card>
            <Card title="Capability coverage" eyebrow="Most frequently documented capabilities">
              <DataTable columns={['Capability', 'Systems']} dense>
                {Object.entries(meta.capability_coverage).slice(0, 16).map(([capability, count]) => (
                  <tr key={capability}><td className="small">{capability}</td><td className="num">{formatInt(count)}</td></tr>
                ))}
              </DataTable>
            </Card>
          </div>
        </div>
      )}

      {tab === 'sources' && (
        <div className="grid grid-2">
          <Card title="Official sources" eyebrow={`${meta.reference_sources.length} URLs in the catalog`}>
            <div className="source-list">
              {meta.reference_sources.map((source) => (
                <a key={`${source.title}-${source.url}`} className="source-row" href={source.url} target="_blank" rel="noopener noreferrer">
                  <span>{source.title}</span>
                  <ExternalLink size={12} />
                </a>
              ))}
            </div>
            <div className="tiny dim" style={{ marginTop: 8 }}>Links are published program documentation or data portals. Availability and content can change; re-verify before operational use.</div>
          </Card>
          <Card title="Research method" eyebrow="How this atlas was assembled">
            <ul className="honesty-list">
              <li>Each system was curated from public official sources and program documentation.</li>
              <li>Capabilities and limitations are transcribed at the level of documented public information.</li>
              <li>No private internal capability, procurement or performance claim is included.</li>
              <li>No ranked score is computed; counts are provided for navigation only.</li>
              <li>{meta.derivation}</li>
            </ul>
            <div className="divider" />
            <KeyValue rows={[
              { label: 'Direct systems', value: formatInt(meta.direct_systems), mono: true },
              { label: 'Adjacent systems', value: formatInt(meta.adjacent_systems), mono: true },
              { label: 'Public API systems', value: formatInt(meta.public_api_systems), mono: true },
              { label: 'Total curated', value: formatInt(meta.total_systems), mono: true },
            ]} />
          </Card>
        </div>
      )}

      <Modal
        open={Boolean(selected)}
        onClose={() => setSelected(null)}
        title={selected ? `${selected.acronym ? `${selected.acronym} · ` : ''}${selected.name}` : 'System'}
        wide
        footer={<><Button variant="ghost" onClick={() => setSelected(null)}>Close</Button>{selected?.official_url && <a className="btn btn-secondary btn-md" href={selected.official_url} target="_blank" rel="noopener noreferrer">Official site <ExternalLink size={13} /></a>}</>}
      >
        {selected && (
          <div className="stack">
            <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
              <Badge tone={selected.relationships === 'direct' ? 'info' : 'neutral'}>{selected.relationships}</Badge>
              <Badge tone="neutral">{selected.category}</Badge>
              {selected.public_api ? <Badge tone="ok">public API</Badge> : <Badge tone="neutral">no public API</Badge>}
              <span className="tiny dim">verified {selected.last_verified}</span>
            </div>
            <div>
              <div className="eyebrow">Purpose</div>
              <p className="small" style={{ lineHeight: 1.6 }}>{selected.scientific_purpose}</p>
              <p className="tiny dim">{selected.country_or_scope}</p>
            </div>
            <div className="grid grid-2">
              <div>
                <div className="eyebrow">Capabilities</div>
                <ul className="honesty-list">{(selected.capabilities ?? []).map((item) => <li key={item}>{item}</li>)}</ul>
                <div className="eyebrow" style={{ marginTop: 10 }}>Observed data & coverage</div>
                <p className="small">{selected.data_availability}</p>
                <p className="small">{selected.coverage}</p>
                <p className="small muted">Architecture: {selected.data_architecture}</p>
              </div>
              <div>
                <div className="eyebrow">Documented limitations</div>
                <ul className="honesty-list">{(selected.documented_limitations ?? []).map((item) => <li key={item}>{item}</li>)}</ul>
                <div className="eyebrow" style={{ marginTop: 10 }}>Strengths</div>
                <ul className="honesty-list">{(selected.strengths ?? []).map((item) => <li key={item}>{item}</li>)}</ul>
              </div>
            </div>
            <div className="grid grid-2">
              <div>
                <div className="eyebrow">Integration opportunities</div>
                <ul className="honesty-list">{(selected.integration_opportunities ?? []).map((item) => <li key={item}>{item}</li>)}</ul>
                <div className="eyebrow" style={{ marginTop: 10 }}>Lessons for SKYQUAKE</div>
                <ul className="honesty-list">{(selected.lessons ?? []).map((item) => <li key={item}>{item}</li>)}</ul>
              </div>
              <div>
                <div className="eyebrow">API notes</div>
                <p className="small">{selected.api_notes || 'No documented public API notes.'}</p>
                <div className="eyebrow" style={{ marginTop: 10 }}>Modalities & methods</div>
                <div className="pill-row" style={{ marginBottom: 8 }}>{(selected.modalities ?? []).map((item) => <span className="badge badge-neutral" key={item}>{item}</span>)}</div>
                <div className="pill-row">{(selected.observation_methods ?? []).map((item) => <span className="tag" key={item}>{item}</span>)}</div>
              </div>
            </div>
            <div>
              <div className="eyebrow">References</div>
              <div className="source-list">
                {(selected.references ?? []).map((reference, index) => {
                  const ref = referenceLabel(reference)
                  return ref.url ? (
                    <a key={`${ref.title}-${index}`} className="source-row" href={ref.url} target="_blank" rel="noopener noreferrer"><span>{ref.title}</span><ExternalLink size={12} /></a>
                  ) : <div className="source-row" key={`${ref.title}-${index}`}><span>{ref.title}</span></div>
                })}
              </div>
            </div>
            <Alert tone="info" title="Research snapshot">{selected.research_status}. This record describes public information and does not imply SKYQUAKE has replicated or validated the system.</Alert>
          </div>
        )}
      </Modal>

      <div className="mt-16">
        <Card title="What this atlas is not" eyebrow="Explicit non-claims">
          <ul className="honesty-list">
            <li>Not a market-size estimate, procurement recommendation or competitive scorecard.</li>
            <li>Not evidence that SKYQUAKE outperforms any listed system.</li>
            <li>Not an assessment of private capabilities or unpublished failure modes.</li>
            <li>Not automatically refreshed; each system carries a last-verified date.</li>
          </ul>
          <div className="pill-row" style={{ marginTop: 8 }}>
            <span className="badge badge-neutral"><Sparkles size={11} /> curated public research</span>
            <span className="badge badge-neutral">no fabricated benchmarks</span>
          </div>
        </Card>
      </div>
    </>
  )
}
