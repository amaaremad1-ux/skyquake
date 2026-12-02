import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
// MapLibre v6 ships named ESM exports only (no default export), so a namespace
// import is required. It also loads its GeoJSON/vector worker from a URL; Vite
// resolves the bundled worker file below in dev and production builds. Without
// this the map never fires its `load` event ("Worker failed to load").
import * as maplibregl from 'maplibre-gl'
import maplibreWorkerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'
import type { Map as MapLibreMap, MapMouseEvent } from 'maplibre-gl'
import { feature } from 'topojson-client'
import landTopology from 'world-atlas/land-110m.json'
import 'maplibre-gl/dist/maplibre-gl.css'

maplibregl.setWorkerUrl(maplibreWorkerUrl)
import { Filter, Layers, MapPin, Maximize2, Radio, RotateCcw, Telescope } from 'lucide-react'
import { api } from '../lib/api'
import type { EventSummary, Paginated, Station } from '../lib/types'
import { formatDate, formatInt, formatPercent } from '../lib/format'
import { Badge, ErrorBox, Loading, Select, SourceBadge, useAsync } from '../components/ui'

interface LandGeometry {
  type: string
  coordinates: unknown
}

function buildLandGeoJson() {
  const topology = landTopology as unknown as { objects: { land: unknown } }
  const land = feature(topology as never, topology.objects.land as never) as unknown as
    | { type: string; features: { geometry: LandGeometry }[] }
    | { type: string; geometry: LandGeometry }
  if (land.type === 'FeatureCollection') return land as unknown as GeoJSON.FeatureCollection
  return { type: 'FeatureCollection', features: [{ type: 'Feature', properties: {}, geometry: (land as { geometry: LandGeometry }).geometry }] } as unknown as GeoJSON.FeatureCollection
}

const BASE_STYLE: maplibregl.StyleSpecification = {
  version: 8,
  sources: {},
  layers: [
    { id: 'background', type: 'background', paint: { 'background-color': '#050a12' } },
  ],
}

export function MapPage() {
  const events = useAsync<Paginated<EventSummary>>(() => api.get('/events?limit=300&sort=quality'))
  const stations = useAsync<Paginated<Station>>(() => api.get('/stations?include_sensors=false'))
  const [mode, setMode] = useState<'all' | 'real' | 'synthetic'>('all')
  const [modality, setModality] = useState('')
  const [eventType, setEventType] = useState('')
  const [search, setSearch] = useState('')
  const [showStations, setShowStations] = useState(true)
  const [selected, setSelected] = useState<EventSummary | null>(null)
  const containerRef = useRef<HTMLDivElement>(null)
  const mapRef = useRef<MapLibreMap | null>(null)
  const [mapReady, setMapReady] = useState(false)
  const [mapError, setMapError] = useState<string | null>(null)

  const allEvents = events.data?.items ?? []
  const stationList = stations.data?.items ?? []
  const eventTypes = useMemo(() => Array.from(new Set(allEvents.map((event) => event.event_type))).sort(), [allEvents])
  const modalities = useMemo(
    () => Array.from(new Set(allEvents.flatMap((event) => event.modalities))).sort(),
    [allEvents],
  )

  const visible = useMemo(
    () =>
      allEvents.filter((event) => {
        if (mode === 'real' && event.is_synthetic) return false
        if (mode === 'synthetic' && !event.is_synthetic) return false
        if (modality && !event.modalities.includes(modality)) return false
        if (eventType && event.event_type !== eventType) return false
        if (search.trim()) {
          const needle = search.trim().toLowerCase()
          if (!`${event.title} ${event.event_code} ${event.event_type}`.toLowerCase().includes(needle)) return false
        }
        return event.latitude !== null && event.longitude !== null
      }),
    [allEvents, mode, modality, eventType, search],
  )

  const eventGeoJson = useMemo<GeoJSON.FeatureCollection>(
    () => ({
      type: 'FeatureCollection',
      features: visible.map((event) => ({
        type: 'Feature',
        geometry: { type: 'Point', coordinates: [event.longitude ?? 0, event.latitude ?? 0] },
        properties: {
          id: event.id,
          title: event.title,
          event_code: event.event_code,
          event_type: event.event_type,
          synthetic: event.is_synthetic,
          confidence: event.classification_confidence,
          modalities: event.modalities.join(', '),
          origin_time: event.origin_time,
        },
      })),
    }),
    [visible],
  )

  const stationGeoJson = useMemo<GeoJSON.FeatureCollection>(
    () => ({
      type: 'FeatureCollection',
      features: stationList.map((station) => ({
        type: 'Feature',
        geometry: { type: 'Point', coordinates: [station.longitude, station.latitude] },
        properties: {
          station_code: station.station_code,
          name: station.name,
          status: station.status,
          synthetic: station.is_synthetic,
          modalities: station.modalities.join(', '),
        },
      })),
    }),
    [stationList],
  )

  useEffect(() => {
    // The map container only exists once events/stations finish loading (the
    // component early-returns to a loading state), so the map must be created
    // when the data is ready, not once on mount when containerRef is still null.
    if (events.loading || stations.loading || events.error || stations.error) return
    const container = containerRef.current
    if (!container || mapRef.current) return
    try {
      const map = new maplibregl.Map({
        container,
        style: BASE_STYLE,
        center: [-40, 35],
        zoom: 1.7,
        minZoom: 1,
        maxZoom: 9,
        attributionControl: false,
        renderWorldCopies: true,
      })
      mapRef.current = map
      // Exposed for browser-driven smoke tests and debugging; not used by the app logic.
      ;(window as unknown as { __skyquakeMap?: unknown }).__skyquakeMap = map
      map.addControl(new maplibregl.NavigationControl({ showCompass: true }), 'bottom-right')
      map.addControl(new maplibregl.ScaleControl({ unit: 'metric' }), 'bottom-left')
      map.on('load', () => {
        map.addSource('land', { type: 'geojson', data: buildLandGeoJson() })
        map.addLayer({ id: 'land-fill', type: 'fill', source: 'land', paint: { 'fill-color': '#122430', 'fill-opacity': 0.95 } })
        map.addLayer({ id: 'land-line', type: 'line', source: 'land', paint: { 'line-color': '#2b4a56', 'line-width': 0.6 } })
        map.addLayer({
          id: 'graticule',
          type: 'line',
          source: {
            type: 'geojson',
            data: (() => {
              const features: GeoJSON.Feature[] = []
              for (let longitude = -180; longitude <= 180; longitude += 30) {
                features.push({ type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: [[longitude, -85], [longitude, 85]] } })
              }
              for (let latitude = -60; latitude <= 60; latitude += 30) {
                features.push({ type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: [[-180, latitude], [180, latitude]] } })
              }
              return { type: 'FeatureCollection', features }
            })(),
          },
          paint: { 'line-color': 'rgba(56,189,248,0.08)', 'line-width': 0.5 },
        })
        map.addSource('events', { type: 'geojson', data: eventGeoJson })
        map.addLayer({
          id: 'event-halo',
          type: 'circle',
          source: 'events',
          paint: {
            'circle-radius': 13,
            'circle-color': ['case', ['==', ['get', 'synthetic'], true], '#fbbf24', '#34d399'] as maplibregl.ExpressionSpecification,
            'circle-opacity': 0.14,
            'circle-stroke-width': 0,
          },
        })
        map.addLayer({
          id: 'events',
          type: 'circle',
          source: 'events',
          paint: {
            'circle-radius': ['interpolate', ['linear'], ['get', 'confidence'], 0, 4, 1, 8],
            'circle-color': ['case', ['==', ['get', 'synthetic'], true], '#fbbf24', '#34d399'] as maplibregl.ExpressionSpecification,
            'circle-stroke-color': '#04121a',
            'circle-stroke-width': 1.2,
          },
        })
        map.addSource('stations', { type: 'geojson', data: stationGeoJson })
        map.addLayer({
          id: 'stations',
          type: 'circle',
          source: 'stations',
          paint: {
            'circle-radius': 7,
            'circle-color': '#a78bfa',
            'circle-opacity': 0.9,
            'circle-stroke-color': '#e9d5ff',
            'circle-stroke-width': 1,
          },
        })
        map.on('click', 'events', (event: MapMouseEvent & { features?: maplibregl.MapGeoJSONFeature[] }) => {
          const hit = event.features?.[0]
          if (!hit) return
          const id = Number(hit.properties?.id)
          const found = allEvents.find((item) => item.id === id)
          if (found) setSelected(found)
        })
        map.on('mouseenter', 'events', () => {
          map.getCanvas().style.cursor = 'pointer'
        })
        map.on('mouseleave', 'events', () => {
          map.getCanvas().style.cursor = ''
        })
        setMapReady(true)
      })
      map.on('error', (error: { error?: { message?: string } }) => setMapError(error.error?.message ?? 'Map rendering error'))
    } catch (error) {
      setMapError(error instanceof Error ? error.message : String(error))
    }
    return () => {
      mapRef.current?.remove()
      mapRef.current = null
    }
    // The map instance is created when data first becomes available; later data
    // updates are applied through the source objects below.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [events.loading, stations.loading, events.error, stations.error])

  useEffect(() => {
    const map = mapRef.current
    if (!map || !mapReady) return
    const source = map.getSource('events') as maplibregl.GeoJSONSource | undefined
    source?.setData(eventGeoJson)
  }, [eventGeoJson, mapReady])

  useEffect(() => {
    const map = mapRef.current
    if (!map || !mapReady) return
    const source = map.getSource('stations') as maplibregl.GeoJSONSource | undefined
    source?.setData(stationGeoJson)
    if (map.getLayer('stations')) map.setLayoutProperty('stations', 'visibility', showStations ? 'visible' : 'none')
  }, [stationGeoJson, showStations, mapReady])

  const resetView = () => {
    mapRef.current?.flyTo({ center: [-40, 35], zoom: 1.7, duration: 700 })
    setSelected(null)
  }

  const focusOn = (event: EventSummary) => {
    setSelected(event)
    if (event.longitude !== null && event.latitude !== null) {
      mapRef.current?.flyTo({ center: [event.longitude, event.latitude], zoom: 4.4, duration: 900 })
    }
  }

  if (events.loading || stations.loading) return <Loading label="Loading geo layer…" />
  if (events.error) return <ErrorBox error={events.error} onRetry={events.reload} />
  if (stations.error) return <ErrorBox error={stations.error} onRetry={stations.reload} />

  const realCount = visible.filter((event) => !event.is_synthetic).length
  const syntheticCount = visible.length - realCount

  return (
    <>
      <div className="page-header" style={{ marginBottom: 14 }}>
        <div>
          <div className="eyebrow">Geographic intelligence</div>
          <h1>Geo map</h1>
          <p className="page-subtitle">
            Vector basemap bundled with the application — no external tile server. Event markers encode provenance; station markers are metadata locations, not live feeds.
          </p>
        </div>
        <div className="page-actions">
          <button className="btn btn-secondary btn-md" onClick={() => setShowStations((value) => !value)}>
            <Radio size={14} /> {showStations ? 'Hide stations' : 'Show stations'}
          </button>
          <button className="btn btn-secondary btn-md" onClick={resetView}>
            <RotateCcw size={14} /> Reset view
          </button>
        </div>
      </div>

      <div className="map-page-wrap">
        <div ref={containerRef} className="map-canvas" />
        {!mapReady && !mapError && <div className="loading-block" style={{ position: 'absolute', inset: 0 }}>Rendering vector map…</div>}
        {mapError && (
          <div className="alert alert-danger" style={{ position: 'absolute', inset: 'auto 14px 14px 14px', zIndex: 6 }}>
            <span>Map error: {mapError}</span>
          </div>
        )}
        <div className="map-overlay map-filters">
          <div className="row" style={{ gap: 6, marginBottom: 9 }}>
            <Filter size={13} style={{ color: 'var(--cyan)' }} />
            <strong style={{ fontSize: 11 }}>Map filters</strong>
          </div>
          <div className="stack" style={{ gap: 8 }}>
            <input className="input" placeholder="Search events…" value={search} onChange={(event) => setSearch(event.target.value)} />
            <div className="map-toolbar">
              {(['all', 'real', 'synthetic'] as const).map((value) => (
                <button key={value} className={mode === value ? 'active' : ''} onClick={() => setMode(value)}>
                  {value === 'all' ? 'All' : value === 'real' ? 'Real' : 'Synthetic'}
                </button>
              ))}
            </div>
            <Select
              value={modality}
              onChange={setModality}
              placeholder="All modalities"
              ariaLabel="Filter by modality"
              options={modalities.map((value) => ({ value, label: value }))}
            />
            <Select
              value={eventType}
              onChange={setEventType}
              placeholder="All event types"
              ariaLabel="Filter by event type"
              options={eventTypes.map((value) => ({ value, label: value }))}
            />
            <div className="small dim">
              {formatInt(visible.length)} plotted · {formatInt(realCount)} real · {formatInt(syntheticCount)} synthetic
            </div>
          </div>
        </div>

        {selected && (
          <div className="map-overlay map-detail">
            <div className="row-between" style={{ alignItems: 'flex-start' }}>
              <div className="eyebrow">{selected.event_code}</div>
              <SourceBadge synthetic={selected.is_synthetic} />
            </div>
            <h3 style={{ marginTop: 5 }}>{selected.title}</h3>
            <div className="stack" style={{ gap: 4, marginTop: 8 }}>
              <div className="row-between small"><span className="dim">Type</span><span>{selected.event_type}</span></div>
              <div className="row-between small"><span className="dim">Origin</span><span>{formatDate(selected.origin_time)}</span></div>
              <div className="row-between small"><span className="dim">Coordinates</span><span className="mono">{selected.latitude?.toFixed(3)}, {selected.longitude?.toFixed(3)}</span></div>
              <div className="row-between small"><span className="dim">Confidence</span><span>{formatPercent(selected.classification_confidence)}</span></div>
              <div className="row-between small"><span className="dim">Observations</span><span>{formatInt(selected.observation_count)}</span></div>
            </div>
            <div className="pill-row" style={{ marginTop: 8 }}>
              {selected.modalities.map((item) => (
                <span className={`badge badge-neutral`} key={item}>{item}</span>
              ))}
            </div>
            <Link to={`/events/${selected.id}`} className="btn btn-primary btn-sm w-full" style={{ marginTop: 10 }}>
              <Telescope size={13} /> Investigate event
            </Link>
            <div className="row" style={{ gap: 5, marginTop: 5 }}>
              <button className="btn btn-ghost btn-sm flex-1" onClick={() => { setSelected(null); resetView() }}>Clear</button>
              <button className="btn btn-ghost btn-sm flex-1" onClick={() => focusOn(selected)}><MapPin size={12} /> Center</button>
            </div>
          </div>
        )}

        <div className="map-overlay map-legend">
          <div className="row" style={{ gap: 10 }}>
            <span><span className="legend-swatch" style={{ background: '#34d399' }} />Real event</span>
            <span><span className="legend-swatch" style={{ background: '#fbbf24' }} />Synthetic event</span>
            <span><span className="legend-swatch" style={{ background: '#a78bfa' }} />Station metadata</span>
          </div>
          <div className="tiny dim" style={{ marginTop: 5 }}>
            <Layers size={10} style={{ verticalAlign: -1 }} /> Land geometry: world-atlas 110m (public domain). Events from the SKYQUAKE API.
          </div>
        </div>
        <div className="map-overlay map-counter">
          <Maximize2 size={10} style={{ verticalAlign: -1 }} /> {formatInt(visible.length)} / {formatInt(allEvents.length)} events
        </div>
      </div>

      <div className="grid grid-3 mt-16">
        <div className="stat-card stat-green">
          <div className="stat-label"><Telescope size={12} /> Visible real events</div>
          <div className="stat-value">{formatInt(realCount)}</div>
          <div className="stat-hint">Curated summary-table records with published coordinates.</div>
        </div>
        <div className="stat-card stat-amber">
          <div className="stat-label"><Telescope size={12} /> Visible synthetic events</div>
          <div className="stat-value">{formatInt(syntheticCount)}</div>
          <div className="stat-hint">Generated scenarios for workflow and UI testing.</div>
        </div>
        <div className="stat-card stat-violet">
          <div className="stat-label"><Radio size={12} /> Station markers</div>
          <div className="stat-value">{formatInt(showStations ? stationList.length : 0)}</div>
          <div className="stat-hint">Real public metadata and clearly labeled synthetic stations.</div>
        </div>
      </div>
      <div className="mt-16">
        <div className="card">
          <div className="card-header">
            <div>
              <div className="eyebrow">Plotted records</div>
              <h2 className="card-title">Filtered event list</h2>
            </div>
            <Badge tone="info">{formatInt(visible.length)} rows</Badge>
          </div>
          <div className="card-body">
            <div className="selection-list" style={{ maxHeight: 260 }}>
              {visible.slice(0, 60).map((event) => (
                <button key={event.id} className={`selection-item ${selected?.id === event.id ? 'active' : ''}`} onClick={() => focusOn(event)}>
                  <span>
                    <span>{event.title}</span>
                    <span className="uid">{event.event_code} · {event.event_type}</span>
                  </span>
                  <SourceBadge synthetic={event.is_synthetic} />
                </button>
              ))}
              {visible.length === 0 && <p className="small muted">No events match the current filters.</p>}
            </div>
          </div>
        </div>
      </div>
    </>
  )
}
