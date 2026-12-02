import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, FlaskConical, Search, Sparkles } from 'lucide-react'
import { api } from '../lib/api'
import type { LabDefinition } from '../lib/types'
import { formatInt, titleCase } from '../lib/format'
import { Alert, Badge, Card, ErrorBox, Loading, PageHeader, StatCard, useAsync } from '../components/ui'

interface LabCatalog {
  items: LabDefinition[]
  total: number
  categories: string[]
  provenance: string
}

const ICON_MAP: Record<string, string> = {
  meteor: '☄', quake: '◉', infrasound: '〜', optical: '◎', satellite: '▣', magnetic: '⌁', atmosphere: '≈', environment: '❖',
}

export function LabsPage() {
  const catalog = useAsync<LabCatalog>(() => api.get('/labs'))
  const [category, setCategory] = useState('')
  const [search, setSearch] = useState('')

  const labs = catalog.data?.items ?? []
  const categories = catalog.data?.categories ?? []
  const filtered = useMemo(
    () =>
      labs.filter((lab) => {
        if (category && lab.category !== category) return false
        if (search.trim()) {
          const needle = search.trim().toLowerCase()
          if (!`${lab.title} ${lab.tagline} ${lab.description} ${lab.modalities.join(' ')} ${lab.key}`.toLowerCase().includes(needle)) return false
        }
        return true
      }),
    [labs, category, search],
  )

  if (catalog.loading) return <Loading label="Loading laboratory catalog…" />
  if (catalog.error) return <ErrorBox error={catalog.error} onRetry={catalog.reload} />

  const modalityCount = new Set(labs.flatMap((lab) => lab.modalities)).size

  return (
    <>
      <PageHeader
        eyebrow="Scientific laboratories"
        title="24 interactive laboratories"
        subtitle="Each laboratory runs real NumPy/SciPy computations from the parameters and seed you choose. Every output is synthetic or explicitly modeled and permanently labeled."
      />

      <Alert tone="warning" title="Synthetic result policy">{catalog.data?.provenance}</Alert>

      <div className="grid grid-4 mt-16" style={{ marginBottom: 16 }}>
        <StatCard label="Laboratories" value={formatInt(labs.length)} hint="Full catalog, not a demo subset" tone="cyan" icon={<FlaskConical size={13} />} />
        <StatCard label="Categories" value={formatInt(categories.length)} hint={categories.slice(0, 3).join(' · ')} tone="violet" icon={<Sparkles size={13} />} />
        <StatCard label="Modalities covered" value={formatInt(modalityCount)} hint={Array.from(new Set(labs.flatMap((lab) => lab.modalities))).join(' · ')} tone="amber" />
        <StatCard label="Provenance label" value="SYNTHETIC" hint="Results are reproducible from seed + parameters" tone="green" />
      </div>

      <div className="filter-bar">
        <label className="field search-field">
          <span className="field-label">Search laboratories</span>
          <div className="row" style={{ gap: 6 }}>
            <Search size={14} className="dim" />
            <input className="input" placeholder="Meteor, infrasound, calibration, network…" value={search} onChange={(event) => setSearch(event.target.value)} />
          </div>
        </label>
        <div className="field">
          <span className="field-label">Category</span>
          <div className="pill-row">
            <button className={`chip ${category === '' ? 'active' : ''}`} onClick={() => setCategory('')}>All</button>
            {categories.map((item) => (
              <button key={item} className={`chip ${category === item ? 'active' : ''}`} onClick={() => setCategory(item)}>{item}</button>
            ))}
          </div>
        </div>
      </div>

      <div className="grid grid-3">
        {filtered.map((lab) => (
          <Link to={`/labs/${lab.key}`} className="lab-card" key={lab.key}>
            <div className="row-between">
              <div className="lab-icon">{ICON_MAP[lab.icon] ?? '✦'}</div>
              <Badge tone="synthetic">SYNTHETIC</Badge>
            </div>
            <div className="lab-category">{lab.category}</div>
            <h3>{lab.title}</h3>
            <p>{lab.tagline}</p>
            <div className="lab-card-foot">
              <div className="pill-row">
                {lab.modalities.map((item) => <span className="tag" key={item}>{item}</span>)}
              </div>
              <ArrowRight size={13} />
            </div>
          </Link>
        ))}
      </div>

      {filtered.length === 0 && (
        <Card title="No laboratories match">
          <p className="small muted">Clear the search or category filter to see all 24 laboratories.</p>
        </Card>
      )}

      <div className="mt-16 grid grid-2">
        <Card title="What runs where" eyebrow="Honest compute boundary">
          <ul className="honesty-list">
            <li>Parameters are validated by the backend before execution; invalid ranges return an explicit 422 error.</li>
            <li>Every run stores parameters, seed, config hash, duration and user in the experiments table.</li>
            <li>Charts and tables are generated from the actual computation result, not curated screenshots or mock values.</li>
            <li>Labs do not ingest live sensor streams and cannot forecast real events.</li>
          </ul>
        </Card>
        <Card title="Reproducibility" eyebrow="Observed, not assumed">
          <p className="small" style={{ lineHeight: 1.65 }}>
            Labs derive results deterministically from their parameter dictionary and random seed where the underlying model is deterministic. The experiment history preserves the full result so you can compare a fresh run against the original. A matching config hash is evidence of identical inputs, not proof of scientific validity.
          </p>
          <div className="pill-row" style={{ marginTop: 8 }}>
            <span className="badge badge-neutral">{titleCase('seed-controlled')}</span>
            <span className="badge badge-neutral">SciPy</span>
            <span className="badge badge-neutral">NumPy</span>
            <span className="badge badge-neutral">stored hashes</span>
          </div>
        </Card>
      </div>
    </>
  )
}
