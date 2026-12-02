import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Download, Filter, Plus, Telescope } from 'lucide-react'
import { api, queryString } from '../lib/api'
import type { EventSummary, Paginated } from '../lib/types'
import { formatDate, formatInt, formatPercent, titleCase } from '../lib/format'
import { useAuth } from '../context/AuthContext'
import {
  Alert,
  Badge,
  Button,
  Card,
  DataTable,
  ErrorBox,
  Field,
  Loading,
  Modal,
  PageHeader,
  Select,
  SourceBadge,
  StatCard,
  useAsync,
} from '../components/ui'

const PAGE_SIZE = 20

export function EventsPage() {
  const { canWrite } = useAuth()
  const [q, setQ] = useState('')
  const [eventType, setEventType] = useState('')
  const [modality, setModality] = useState('')
  const [synthetic, setSynthetic] = useState('')
  const [reviewStatus, setReviewStatus] = useState('')
  const [sort, setSort] = useState('newest')
  const [page, setPage] = useState(0)
  const [modalOpen, setModalOpen] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)
  const [formError, setFormError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [form, setForm] = useState({
    event_code: '',
    title: '',
    event_type: 'Meteor Airburst-like',
    origin_time: new Date().toISOString().slice(0, 16),
    latitude: '',
    longitude: '',
    altitude_km: '',
    summary: '',
  })

  const params = useMemo(
    () => ({
      q: q || undefined,
      event_type: eventType || undefined,
      modality: modality || undefined,
      synthetic: synthetic === '' ? undefined : synthetic === 'real' ? false : true,
      review_status: reviewStatus || undefined,
      sort,
      limit: PAGE_SIZE,
      offset: page * PAGE_SIZE,
    }),
    [q, eventType, modality, synthetic, reviewStatus, sort, page],
  )

  const events = useAsync<Paginated<EventSummary>>(
    () => api.get(`/events${queryString(params)}`),
    [JSON.stringify(params)],
  )
  const dashboard = useAsync<Record<string, any>>(() => api.get('/system/dashboard'))

  const facets = events.data?.facets
  const eventTypes = facets?.event_types ?? []
  const total = events.data?.total ?? 0
  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE))
  const counts = dashboard.data?.counts ?? {}

  const resetFilters = () => {
    setQ('')
    setEventType('')
    setModality('')
    setSynthetic('')
    setReviewStatus('')
    setSort('newest')
    setPage(0)
  }

  const createEvent = async () => {
    setBusy(true)
    setFormError(null)
    try {
      await api.post('/events', {
        event_code: form.event_code.trim(),
        title: form.title.trim(),
        event_type: form.event_type,
        origin_time: new Date(form.origin_time).toISOString(),
        latitude: form.latitude ? Number(form.latitude) : null,
        longitude: form.longitude ? Number(form.longitude) : null,
        altitude_km: form.altitude_km ? Number(form.altitude_km) : null,
        summary: form.summary,
        is_synthetic: true,
        source: 'SKYQUAKE analyst-entered synthetic scenario',
        provenance: { label: 'SYNTHETIC', entered_manually: true },
      })
      setModalOpen(false)
      setNotice('Synthetic candidate event registered. It is explicitly marked SYNTHETIC.')
      setForm({ ...form, event_code: '', title: '', summary: '', latitude: '', longitude: '', altitude_km: '' })
      events.reload()
      dashboard.reload()
    } catch (error) {
      setFormError(error instanceof Error ? error.message : String(error))
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <PageHeader
        eyebrow="Event catalog"
        title="Event explorer"
        subtitle="Search the curated real-event catalog and clearly separated synthetic scenarios. Filters and sorting run against the API, not a client-side sample."
        actions={
          <>
            <Link to="/map" className="btn btn-secondary btn-md"><Filter size={14} /> Map view</Link>
            {canWrite ? (
              <Button onClick={() => setModalOpen(true)}><Plus size={14} /> Register synthetic event</Button>
            ) : (
              <Button variant="secondary" disabled title="Viewer role cannot create events"><Plus size={14} /> Register event</Button>
            )}
          </>
        }
      />

      {notice && <div style={{ marginBottom: 14 }}><Alert tone="success" onDismiss={() => setNotice(null)}>{notice}</Alert></div>}

      <div className="grid grid-4" style={{ marginBottom: 16 }}>
        <StatCard label="Matching events" value={formatInt(total)} hint={`${formatInt(counts.real_events)} real / ${formatInt(counts.synthetic_events)} synthetic in catalog`} tone="cyan" icon={<Telescope size={13} />} />
        <StatCard label="Infrasound records" value={formatInt(counts.real_observations)} hint="Curated summary-table arrivals" tone="amber" />
        <StatCard label="Synthetic observations" value={formatInt(counts.synthetic_observations)} hint="Labeled generated waveforms and features" tone="violet" />
        <StatCard label="Review queue" value={formatInt((dashboard.data?.review_queue ?? []).length)} hint="Human review required by policy" tone="red" />
      </div>

      <div className="filter-bar">
        <Field label="Search" className="search-field">
          <input className="input" placeholder="Event code, title or source…" value={q} onChange={(event) => { setQ(event.target.value); setPage(0) }} />
        </Field>
        <Field label="Event type">
          <Select
            value={eventType}
            onChange={(value) => { setEventType(value); setPage(0) }}
            placeholder="All types"
            options={eventTypes.map((item) => ({ value: item.value, label: `${titleCase(item.value)} (${item.count})` }))}
          />
        </Field>
        <Field label="Modality">
          <Select
            value={modality}
            onChange={(value) => { setModality(value); setPage(0) }}
            placeholder="All modalities"
            options={['infrasound', 'seismic', 'optical', 'satellite', 'environmental', 'magnetic'].map((value) => ({ value, label: titleCase(value) }))}
          />
        </Field>
        <Field label="Provenance">
          <Select
            value={synthetic}
            onChange={(value) => { setSynthetic(value); setPage(0) }}
            placeholder="All records"
            options={[{ value: 'real', label: 'Real only' }, { value: 'synthetic', label: 'Synthetic only' }]}
          />
        </Field>
        <Field label="Review status">
          <Select
            value={reviewStatus}
            onChange={(value) => { setReviewStatus(value); setPage(0) }}
            placeholder="Any status"
            options={['pending', 'needs_review', 'in_review', 'approved', 'rejected'].map((value) => ({ value, label: titleCase(value) }))}
          />
        </Field>
        <Field label="Sort">
          <Select
            value={sort}
            onChange={(value) => { setSort(value); setPage(0) }}
            options={[
              { value: 'newest', label: 'Newest first' },
              { value: 'oldest', label: 'Oldest first' },
              { value: 'confidence', label: 'Confidence' },
              { value: 'uncertainty', label: 'Uncertainty' },
              { value: 'quality', label: 'Data quality' },
            ]}
          />
        </Field>
        <Button variant="ghost" onClick={resetFilters}>Reset</Button>
      </div>

      <Card
        title="Catalog records"
        eyebrow={`${formatInt(total)} matching events`}
        actions={
          <a className="btn btn-ghost btn-sm" href={`/api/events/geojson?limit=300`} target="_blank" rel="noreferrer">
            <Download size={12} /> GeoJSON
          </a>
        }
      >
        {events.loading ? (
          <Loading label="Querying events…" />
        ) : events.error ? (
          <ErrorBox error={events.error} onRetry={events.reload} />
        ) : events.data && events.data.items.length > 0 ? (
          <>
            <DataTable
              columns={['Event', 'Type', 'Origin time', 'Modalities', 'Confidence', 'Quality', 'Review', 'Provenance', '']}
            >
              {events.data.items.map((event) => (
                <tr key={event.id}>
                  <td style={{ maxWidth: 330 }}>
                    <Link to={`/events/${event.id}`} className="table-link">{event.title}</Link>
                    <div className="mono tiny dim" style={{ marginTop: 2 }}>{event.event_code}</div>
                  </td>
                  <td className="small nowrap">{event.event_type}</td>
                  <td className="small nowrap">{formatDate(event.origin_time)}</td>
                  <td>
                    <div className="pill-row">
                      {event.modalities.map((item) => (
                        <span className="badge badge-neutral" key={item}>{item}</span>
                      ))}
                    </div>
                  </td>
                  <td className="num">{formatPercent(event.classification_confidence)}</td>
                  <td className="num">{formatPercent(event.data_quality, 0, true)}</td>
                  <td><Badge tone={event.review_status === 'approved' ? 'ok' : event.review_status === 'rejected' ? 'danger' : 'warn'}>{titleCase(event.review_status)}</Badge></td>
                  <td><SourceBadge synthetic={event.is_synthetic} /></td>
                  <td className="actions-cell">
                    <Link to={`/events/${event.id}`} className="btn btn-ghost btn-sm">Open <ArrowRight size={12} /></Link>
                  </td>
                </tr>
              ))}
            </DataTable>
            <div className="pagination">
              <span>Page {page + 1} of {pageCount}</span>
              <button className="btn btn-secondary btn-sm" disabled={page === 0} onClick={() => setPage((value) => Math.max(0, value - 1))}>Previous</button>
              <button className="btn btn-secondary btn-sm" disabled={page + 1 >= pageCount} onClick={() => setPage((value) => value + 1)}>Next</button>
            </div>
          </>
        ) : (
          <p className="small muted">No events match the current filters.</p>
        )}
      </Card>

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title="Register a synthetic candidate event"
        wide
        footer={
          <>
            <Button variant="ghost" onClick={() => setModalOpen(false)}>Cancel</Button>
            <Button onClick={createEvent} loading={busy} disabled={!form.event_code || !form.title || !form.origin_time}>Register event</Button>
          </>
        }
      >
        <Alert tone="warning" title="This action creates a SYNTHETIC record">
          Analyst-entered scenarios are stored with explicit synthetic provenance and can never be mistaken for curated real data.
        </Alert>
        {formError && <div style={{ marginTop: 12 }}><Alert tone="danger" title="Registration failed" onDismiss={() => setFormError(null)}>{formError}</Alert></div>}
        <div className="form-grid" style={{ marginTop: 14 }}>
          <Field label="Event code" required hint="Unique, e.g. SYN-2026-010">
            <input className="input" value={form.event_code} onChange={(event) => setForm({ ...form, event_code: event.target.value })} />
          </Field>
          <Field label="Event type">
            <Select
              value={form.event_type}
              onChange={(value) => setForm({ ...form, event_type: value })}
              options={['Meteor Airburst-like', 'Earthquake-like', 'Atmospheric Disturbance', 'Unknown'].map((value) => ({ value, label: value }))}
            />
          </Field>
          <Field label="Title" required className="search-field">
            <input className="input" value={form.title} onChange={(event) => setForm({ ...form, title: event.target.value })} />
          </Field>
          <Field label="Origin time (UTC)" required>
            <input className="input" type="datetime-local" value={form.origin_time} onChange={(event) => setForm({ ...form, origin_time: event.target.value })} />
          </Field>
          <Field label="Latitude">
            <input className="input" type="number" step="0.0001" value={form.latitude} onChange={(event) => setForm({ ...form, latitude: event.target.value })} />
          </Field>
          <Field label="Longitude">
            <input className="input" type="number" step="0.0001" value={form.longitude} onChange={(event) => setForm({ ...form, longitude: event.target.value })} />
          </Field>
          <Field label="Altitude (km)">
            <input className="input" type="number" step="0.1" value={form.altitude_km} onChange={(event) => setForm({ ...form, altitude_km: event.target.value })} />
          </Field>
        </div>
        <div style={{ marginTop: 12 }}>
          <Field label="Summary">
            <textarea className="textarea" value={form.summary} onChange={(event) => setForm({ ...form, summary: event.target.value })} />
          </Field>
        </div>
      </Modal>
    </>
  )
}
