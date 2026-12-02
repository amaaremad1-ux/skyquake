import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Compass, Globe2, Pause, Play, Radio, Telescope } from 'lucide-react'
import { Earth3D } from '../components/Earth3D'
import type { EarthMode } from '../components/Earth3D'
import { ErrorBox, Loading, SourceBadge } from '../components/ui'
import { useAsync } from '../components/ui'
import { api } from '../lib/api'
import type { EventSummary, Paginated, Station } from '../lib/types'
import { formatDate, formatInt } from '../lib/format'

export function EarthPage() {
  const events = useAsync<Paginated<EventSummary>>(() => api.get('/events?limit=300&sort=quality'))
  const stations = useAsync<Paginated<Station>>(() => api.get('/stations?include_sensors=false'))
  const [mode, setMode] = useState<EarthMode>('all')
  const [selected, setSelected] = useState<EventSummary | null>(null)
  const [autoRotate, setAutoRotate] = useState(true)

  const visible = useMemo(() => {
    const items = events.data?.items ?? []
    return items.filter((event) => (mode === 'all' ? true : mode === 'real' ? !event.is_synthetic : event.is_synthetic))
  }, [events.data, mode])

  if (events.loading || stations.loading) return <Loading label="Building the geospatial scene…" />
  if (events.error) return <ErrorBox error={events.error} onRetry={events.reload} />

  const realCount = visible.filter((event) => !event.is_synthetic).length
  const syntheticCount = visible.filter((event) => event.is_synthetic).length

  return (
    <>
      <div className="page-header" style={{ marginBottom: 14 }}>
        <div>
          <div className="eyebrow">Three-dimensional observatory</div>
          <h1>Earth view</h1>
          <p className="page-subtitle">
            Rotate the globe to inspect catalog events and station metadata. Marker color encodes provenance; selecting a marker opens the event record.
          </p>
        </div>
        <div className="page-actions">
          <button className={`btn btn-secondary btn-md ${mode === 'all' ? 'active' : ''}`} onClick={() => setMode('all')}>All</button>
          <button className={`btn btn-secondary btn-md`} onClick={() => setMode('real')}><span className="status-dot status-active" /> Real</button>
          <button className={`btn btn-secondary btn-md`} onClick={() => setMode('synthetic')}><span className="status-dot status-warning" /> Synthetic</button>
          <button className="btn btn-ghost btn-md" onClick={() => setAutoRotate((value) => !value)}>
            {autoRotate ? <Pause size={14} /> : <Play size={14} />} {autoRotate ? 'Pause' : 'Rotate'}
          </button>
        </div>
      </div>
      <div style={{ position: 'relative' }}>
        <Earth3D
          events={events.data?.items ?? []}
          stations={stations.data?.items ?? []}
          mode={mode}
          selectedEventId={selected?.id ?? null}
          onSelectEvent={setSelected}
          autoRotate={autoRotate}
        />
        <div className="earth-overlay earth-title-card">
          <div className="row" style={{ gap: 7 }}>
            <Globe2 size={15} style={{ color: 'var(--cyan)' }} />
            <h2 style={{ margin: 0 }}>Global event field</h2>
          </div>
          <p style={{ marginTop: 5 }}>
            {formatInt(visible.length)} catalog events · {formatInt(realCount)} real · {formatInt(syntheticCount)} synthetic.
            Curated Zenodo events and synthetic scenarios are rendered separately by color.
          </p>
          <div className="pill-row" style={{ marginTop: 9 }}>
            <span className="badge badge-real">REAL</span>
            <span className="badge badge-synthetic">SYNTHETIC</span>
            <span className="badge badge-info">STATIONS</span>
          </div>
        </div>
        {selected && (
          <div className="earth-overlay earth-selected">
            <div className="row-between" style={{ alignItems: 'flex-start' }}>
              <div className="eyebrow">{selected.event_code}</div>
              <SourceBadge synthetic={selected.is_synthetic} />
            </div>
            <h3 style={{ fontSize: 14, marginTop: 6, lineHeight: 1.35 }}>{selected.title}</h3>
            <div className="stack" style={{ gap: 5, marginTop: 9 }}>
              <div className="row-between small"><span className="dim">Type</span><span>{selected.event_type}</span></div>
              <div className="row-between small"><span className="dim">Origin</span><span>{formatDate(selected.origin_time)}</span></div>
              <div className="row-between small"><span className="dim">Classification</span><span>{selected.classification_confidence.toFixed(1)}%</span></div>
              <div className="row-between small"><span className="dim">Modalities</span><span>{selected.modalities.join(', ')}</span></div>
            </div>
            <Link to={`/events/${selected.id}`} className="btn btn-primary btn-sm w-full" style={{ marginTop: 10 }}>
              <Telescope size={13} /> Open event passport <ArrowRight size={12} />
            </Link>
            <button className="btn btn-ghost btn-sm w-full" style={{ marginTop: 4 }} onClick={() => setSelected(null)}>
              Clear selection
            </button>
          </div>
        )}
        <div className="earth-overlay earth-legend">
          <span><span className="legend-swatch" style={{ background: '#34d399' }} />Real event</span>
          <span><span className="legend-swatch" style={{ background: '#fbbf24' }} />Synthetic event</span>
          <span><span className="legend-swatch" style={{ background: '#a78bfa' }} />Station metadata</span>
        </div>
        <div className="earth-overlay" style={{ bottom: 16, right: 72, padding: '7px 10px', background: 'rgba(7,12,21,0.76)', border: '1px solid var(--border)', borderRadius: 8, fontFamily: 'var(--mono)', fontSize: 9, color: 'var(--muted)' }}>
          <Compass size={11} style={{ verticalAlign: -2, marginRight: 4 }} />
          {formatInt(stations.data?.items.length ?? 0)} stations · drag to orbit
        </div>
      </div>
      <div className="grid grid-3 mt-16">
        <div className="stat-card stat-cyan">
          <div className="stat-label"><Telescope size={12} /> Real curated events</div>
          <div className="stat-value">{formatInt(realCount)}</div>
          <div className="stat-hint">Zenodo 15868512 summary records; raw waveforms are not substituted.</div>
        </div>
        <div className="stat-card stat-amber">
          <div className="stat-label"><Telescope size={12} /> Synthetic scenarios</div>
          <div className="stat-value">{formatInt(syntheticCount)}</div>
          <div className="stat-hint">Generated event geometry and multimodal scenarios for software testing.</div>
        </div>
        <div className="stat-card stat-violet">
          <div className="stat-label"><Radio size={12} /> Station metadata</div>
          <div className="stat-value">{formatInt(stations.data?.items.length ?? 0)}</div>
          <div className="stat-hint">Real public metadata for ELFO and IU-ANMO; other station entries are synthetic.</div>
        </div>
      </div>
    </>
  )
}
