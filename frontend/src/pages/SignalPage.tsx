import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Activity, Download, FlaskConical, Play, Radio, Waves } from 'lucide-react'
import { api } from '../lib/api'
import type { LabChart, LabChartSeries, Observation, Paginated } from '../lib/types'
import { formatDate, formatInt, formatNumber, formatPercent } from '../lib/format'
import {
  Alert,
  Badge,
  Button,
  Card,
  ErrorBox,
  Field,
  JsonBlock,
  KeyValue,
  Loading,
  PageHeader,
  ProgressBar,
  Select,
  SourceBadge,
  useAsync,
} from '../components/ui'
import { LabChartView, LineSeriesChart } from '../components/charts'

interface WaveformResponse {
  observation_id: number
  time_s: number[]
  amplitude: number[]
  envelope: number[]
  unit: string
  sampling_rate_hz: number
  n_samples: number
  decimated_points: number
  waveform: Record<string, any>
  provenance: Record<string, any>
  checksum_note: string
}

interface ProcessResult {
  synthetic_input: boolean
  config: Record<string, any>
  waveform: { time_s: number[]; original: number[]; processed: number[]; envelope: number[]; unit: string }
  spectrum: { frequencies_hz: number[]; psd: number[]; fft_frequencies_hz: number[]; fft_amplitude: number[] }
  spectrogram: { time_s: number[]; frequencies_hz: number[]; magnitude_db: number[][] }
  features: Record<string, number | string | boolean | null>
  quality: Record<string, number | string | boolean | null>
  gap_info: Record<string, any>
  methods: Record<string, string>
  assumptions: string[]
  applied_high_cut_hz: number
  nyquist_hz: number
  provenance: Record<string, any>
}

export function SignalPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const observations = useAsync<Paginated<Observation>>(() => api.get('/observations?limit=500'))
  const withWaveform = useMemo(
    () => (observations.data?.items ?? []).filter((item) => item.has_waveform),
    [observations.data],
  )
  const initialId = Number(searchParams.get('observation')) || withWaveform[0]?.id || 0
  const [selectedId, setSelectedId] = useState(initialId)
  const [secondId, setSecondId] = useState<number>(0)
  const [processConfig, setProcessConfig] = useState({
    detrend: 'linear',
    demean: true,
    bandpass: true,
    low_cut_hz: 0.2,
    high_cut_hz: 8,
    notch_hz: '',
    window: 'hann',
    nperseg: 512,
  })
  const [processResult, setProcessResult] = useState<ProcessResult | null>(null)
  const [processing, setProcessing] = useState(false)
  const [processError, setProcessError] = useState<string | null>(null)
  const [waveletConfig, setWaveletConfig] = useState({ min_frequency_hz: 0.2, max_frequency_hz: 8, n_frequencies: 32 })
  const [waveletResult, setWaveletResult] = useState<{ frequencies_hz: number[]; time_s: number[]; power: number[][]; note: string } | null>(null)
  const [waveletBusy, setWaveletBusy] = useState(false)
  const [waveletError, setWaveletError] = useState<string | null>(null)
  const [xcorrLag, setXcorrLag] = useState(10)
  const [xcorrResult, setXcorrResult] = useState<Record<string, any> | null>(null)
  const [xcorrBusy, setXcorrBusy] = useState(false)
  const [xcorrError, setXcorrError] = useState<string | null>(null)

  const selected = withWaveform.find((item) => item.id === selectedId) ?? withWaveform[0] ?? null
  // Keep the latest waveform list in a ref so the reset effect below does not
  // depend on the list identity: runProcessing reloads the observations and a
  // new memo identity would otherwise wipe the result that was just rendered.
  const withWaveformRef = useRef(withWaveform)
  withWaveformRef.current = withWaveform
  const waveform = useAsync<WaveformResponse>(
    () => (selected ? api.get(`/observations/${selected.id}/waveform?max_points=2000`) : Promise.resolve(null as unknown as WaveformResponse)),
    [selected?.id],
  )

  useEffect(() => {
    if (!selectedId && withWaveform.length) setSelectedId(withWaveform[0].id)
  }, [selectedId, withWaveform])

  useEffect(() => {
    const other = withWaveformRef.current.find((item) => item.id !== selected?.id)
    setSecondId(other?.id ?? 0)
    setProcessResult(null)
    setWaveletResult(null)
    setXcorrResult(null)
    setProcessError(null)
    setWaveletError(null)
    setXcorrError(null)
    // Reset only when the selected observation actually changes; depending on
    // the withWaveform array identity would clear results after every reload.
  }, [selected?.id])

  const choose = (id: number) => {
    setSelectedId(id)
    setSearchParams({ observation: String(id) }, { replace: true })
  }

  const runProcessing = async () => {
    if (!selected) return
    setProcessing(true)
    setProcessError(null)
    try {
      const response = await api.post<{ result: ProcessResult }>(`/observations/${selected.id}/process`, {
        observation_id: selected.id,
        detrend: processConfig.detrend,
        demean: processConfig.demean,
        bandpass: processConfig.bandpass,
        low_cut_hz: Number(processConfig.low_cut_hz),
        high_cut_hz: Number(processConfig.high_cut_hz),
        notch_hz: processConfig.notch_hz ? Number(processConfig.notch_hz) : null,
        window: processConfig.window,
        nperseg: Number(processConfig.nperseg),
      })
      setProcessResult(response.result)
      waveform.reload()
      observations.reload()
    } catch (error) {
      setProcessError(error instanceof Error ? error.message : String(error))
    } finally {
      setProcessing(false)
    }
  }

  const runWavelet = async () => {
    if (!selected) return
    setWaveletBusy(true)
    setWaveletError(null)
    try {
      const response = await api.post<{ frequencies_hz: number[]; time_s: number[]; power: number[][]; note: string }>(
        `/observations/${selected.id}/wavelet`,
        { observation_id: selected.id, wavelet: 'ricker', ...waveletConfig },
      )
      setWaveletResult(response)
    } catch (error) {
      setWaveletError(error instanceof Error ? error.message : String(error))
    } finally {
      setWaveletBusy(false)
    }
  }

  const runCrossCorrelation = async () => {
    if (!selected || !secondId) return
    setXcorrBusy(true)
    setXcorrError(null)
    try {
      const response = await api.post<Record<string, any>>('/observations/cross-correlation', {
        first_observation_id: selected.id,
        second_observation_id: secondId,
        max_lag_s: Number(xcorrLag),
      })
      setXcorrResult(response)
    } catch (error) {
      setXcorrError(error instanceof Error ? error.message : String(error))
    } finally {
      setXcorrBusy(false)
    }
  }

  if (observations.loading) return <Loading label="Loading waveform inventory…" />
  if (observations.error) return <ErrorBox error={observations.error} onRetry={observations.reload} />
  if (withWaveform.length === 0) {
    return (
      <Card title="No stored waveforms">
        <p className="small muted">No observation currently has a bundled waveform. Real curated records intentionally have no substituted synthetic waveforms.</p>
      </Card>
    )
  }

  const spectrumSeries: LabChartSeries[] = processResult
    ? [{ name: 'PSD', x: processResult.spectrum.frequencies_hz, y: processResult.spectrum.psd, color: '#22d3ee' }]
    : []
  const waveformSeries: LabChartSeries[] = processResult
    ? [
        { name: 'Original', x: processResult.waveform.time_s, y: processResult.waveform.original, color: '#64748b' },
        { name: 'Processed', x: processResult.waveform.time_s, y: processResult.waveform.processed, color: '#22d3ee' },
        { name: 'Envelope', x: processResult.waveform.time_s, y: processResult.waveform.envelope, color: '#f59e0b' },
      ]
    : waveform.data
      ? [
          { name: 'Amplitude', x: waveform.data.time_s, y: waveform.data.amplitude, color: '#22d3ee' },
          { name: 'Envelope', x: waveform.data.time_s, y: waveform.data.envelope, color: '#f59e0b' },
        ]
      : []

  const spectrogramChart: LabChart | null = processResult
    ? {
        kind: 'heatmap',
        title: 'Spectrogram',
        x_label: 'time (s)',
        y_label: 'frequency (Hz)',
        x: processResult.spectrogram.time_s,
        y: processResult.spectrogram.frequencies_hz,
        z: processResult.spectrogram.magnitude_db,
      }
    : null

  const waveletChart: LabChart | null = waveletResult
    ? {
        kind: 'heatmap',
        title: 'Ricker CWT power',
        x_label: 'time (s)',
        y_label: 'frequency (Hz)',
        x: waveletResult.time_s,
        y: waveletResult.frequencies_hz,
        z: waveletResult.power,
      }
    : null

  const featureKeys = ['snr_db', 'dominant_frequency_hz', 'spectral_centroid_hz', 'spectral_bandwidth_hz', 'kurtosis', 'crest_factor', 'signal_energy', 'active_duration_s', 'zero_crossing_rate_hz', 'spectral_flatness']

  return (
    <>
      <PageHeader
        eyebrow="Signal analysis"
        title="Signal workspace"
        subtitle="Process a stored synthetic waveform with real SciPy/NumPy operations: detrending, filtering, spectral estimation, spectrogram, CWT and cross-correlation. Every output is reproducible from the shown parameters."
        actions={
          selected?.id ? (
            <a className="btn btn-secondary btn-md" href={`/api/observations/${selected.id}/waveform.csv`} target="_blank" rel="noreferrer">
              <Download size={14} /> Download CSV
            </a>
          ) : undefined
        }
      />

      <Alert tone="warning" title="Waveform provenance">
        Only synthetic scenarios have stored waveform files. A missing waveform for a real curated observation is reported explicitly and is never replaced.
      </Alert>

      <div className="grid grid-3 mt-16" style={{ marginBottom: 14 }}>
        <Card title="Observation" eyebrow="Select a channel" compact>
          <Select
            value={String(selected?.id ?? '')}
            onChange={(value) => choose(Number(value))}
            options={withWaveform.map((item) => ({
              value: String(item.id),
              label: `${item.observation_uid} · ${item.modality} · ${item.station_code ?? 'no station'}`,
            }))}
          />
          {selected && (
            <div className="stack" style={{ gap: 5, marginTop: 10 }}>
              <div className="row-between small"><span className="dim">Event</span><span>{selected.event_code ?? '—'}</span></div>
              <div className="row-between small"><span className="dim">Observed</span><span>{formatDate(selected.observed_at)}</span></div>
              <div className="row-between small"><span className="dim">Sample rate</span><span className="mono">{formatNumber(selected.sampling_rate_hz, 1)} Hz</span></div>
              <div className="row-between small"><span className="dim">Duration</span><span className="mono">{formatNumber(selected.duration_s, 1)} s</span></div>
              <div className="row-between small"><span className="dim">Provenance</span><SourceBadge synthetic={selected.is_synthetic} /></div>
            </div>
          )}
        </Card>
        <Card title="Processing configuration" eyebrow="SciPy pipeline" compact>
          <div className="grid grid-2" style={{ gap: 8 }}>
            <Field label="Detrend">
              <Select
                value={processConfig.detrend}
                onChange={(value) => setProcessConfig({ ...processConfig, detrend: value })}
                options={[{ value: 'linear', label: 'Linear' }, { value: 'constant', label: 'Constant' }, { value: 'none', label: 'None' }]}
              />
            </Field>
            <Field label="FFT window">
              <Select
                value={processConfig.window}
                onChange={(value) => setProcessConfig({ ...processConfig, window: value })}
                options={['hann', 'hamming', 'blackman', 'boxcar'].map((value) => ({ value, label: value }))}
              />
            </Field>
            <Field label="Low cut (Hz)">
              <input className="input" type="number" step="0.05" value={processConfig.low_cut_hz} onChange={(event) => setProcessConfig({ ...processConfig, low_cut_hz: Number(event.target.value) })} />
            </Field>
            <Field label="High cut (Hz)">
              <input className="input" type="number" step="0.5" value={processConfig.high_cut_hz} onChange={(event) => setProcessConfig({ ...processConfig, high_cut_hz: Number(event.target.value) })} />
            </Field>
            <Field label="Notch (Hz, optional)">
              <input className="input" type="number" step="0.1" value={processConfig.notch_hz} onChange={(event) => setProcessConfig({ ...processConfig, notch_hz: event.target.value })} />
            </Field>
            <Field label="Segment length">
              <input className="input" type="number" step="128" value={processConfig.nperseg} onChange={(event) => setProcessConfig({ ...processConfig, nperseg: Number(event.target.value) })} />
            </Field>
          </div>
          <div className="row" style={{ gap: 12, marginTop: 8 }}>
            <label className="checkbox-row"><input type="checkbox" checked={processConfig.demean} onChange={(event) => setProcessConfig({ ...processConfig, demean: event.target.checked })} /> Demean</label>
            <label className="checkbox-row"><input type="checkbox" checked={processConfig.bandpass} onChange={(event) => setProcessConfig({ ...processConfig, bandpass: event.target.checked })} /> Band-pass</label>
          </div>
          <Button onClick={runProcessing} loading={processing} className="w-full" style={{ marginTop: 10 }}><Play size={13} /> Run processing</Button>
        </Card>
        <Card title="Wavelet & correlation" eyebrow="Time-frequency and association" compact>
          <div className="grid grid-3" style={{ gap: 7 }}>
            <Field label="Min Hz"><input className="input" type="number" step="0.1" value={waveletConfig.min_frequency_hz} onChange={(event) => setWaveletConfig({ ...waveletConfig, min_frequency_hz: Number(event.target.value) })} /></Field>
            <Field label="Max Hz"><input className="input" type="number" step="0.5" value={waveletConfig.max_frequency_hz} onChange={(event) => setWaveletConfig({ ...waveletConfig, max_frequency_hz: Number(event.target.value) })} /></Field>
            <Field label="Frequencies"><input className="input" type="number" step="1" value={waveletConfig.n_frequencies} onChange={(event) => setWaveletConfig({ ...waveletConfig, n_frequencies: Number(event.target.value) })} /></Field>
          </div>
          <Button variant="secondary" onClick={runWavelet} loading={waveletBusy} className="w-full" style={{ marginTop: 8 }}><Waves size={13} /> Run Ricker CWT</Button>
          <div className="divider" />
          <Field label="Second observation">
            <Select
              value={String(secondId)}
              onChange={(value) => setSecondId(Number(value))}
              options={withWaveform.filter((item) => item.id !== selected?.id).map((item) => ({ value: String(item.id), label: item.observation_uid }))}
            />
          </Field>
          <div className="row" style={{ gap: 7, marginTop: 7 }}>
            <input className="input" style={{ width: 90 }} type="number" min="1" max="60" value={xcorrLag} onChange={(event) => setXcorrLag(Number(event.target.value))} />
            <span className="small muted">max lag (s)</span>
            <Button variant="secondary" size="sm" onClick={runCrossCorrelation} loading={xcorrBusy} disabled={!secondId}>Correlate</Button>
          </div>
          <div className="tiny dim" style={{ marginTop: 7 }}>Cross-correlation requires matching sampling rates and is a similarity measure, not proof of a shared source.</div>
        </Card>
      </div>

      {processError && <div style={{ marginBottom: 12 }}><Alert tone="danger" title="Processing failed" onDismiss={() => setProcessError(null)}>{processError}</Alert></div>}
      {waveletError && <div style={{ marginBottom: 12 }}><Alert tone="danger" title="Wavelet failed" onDismiss={() => setWaveletError(null)}>{waveletError}</Alert></div>}
      {xcorrError && <div style={{ marginBottom: 12 }}><Alert tone="danger" title="Cross-correlation failed" onDismiss={() => setXcorrError(null)}>{xcorrError}</Alert></div>}

      <div className="grid grid-2">
        <Card title="Waveform" eyebrow={waveform.data ? `${formatInt(waveform.data.n_samples)} samples · ${waveform.data.decimated_points} displayed` : 'Loading'}>
          {waveform.loading ? <Loading label="Reading stored CSV…" /> : waveform.error ? <ErrorBox error={waveform.error} onRetry={waveform.reload} /> : waveformSeries.length ? (
            <>
              <LineSeriesChart series={waveformSeries} xLabel="time (s)" yLabel={`amplitude (${waveform.data?.unit ?? ''})`} height={260} />
              <div className="tiny dim" style={{ marginTop: 6 }}>
                Checksum: <span className="mono">{waveform.data?.waveform?.checksum_sha256?.slice(0, 24)}…</span> · {waveform.data?.checksum_note}
              </div>
            </>
          ) : <p className="small muted">No waveform series.</p>}
        </Card>
        <Card title="Power spectral density" eyebrow="Welch estimate">
          {processResult ? (
            <>
              <LineSeriesChart series={spectrumSeries} xLabel="frequency (Hz)" yLabel="PSD" height={260} />
              <div className="row small muted" style={{ gap: 12 }}>
                <span>Nyquist: {formatNumber(processResult.nyquist_hz, 1)} Hz</span>
                <span>Applied high cut: {formatNumber(processResult.applied_high_cut_hz, 2)} Hz</span>
                <span>Method: {processResult.methods?.psd ?? 'Welch'}</span>
              </div>
            </>
          ) : (
            <div className="empty-state" style={{ padding: 30 }}>
              <Activity size={24} />
              <h3>Run processing to compute the spectrum</h3>
              <p className="small">The API uses Welch averaging with the selected window and segment length.</p>
            </div>
          )}
        </Card>
      </div>

      {processResult && (
        <>
          <div className="mt-16 grid grid-2">
            <Card title="Spectrogram" eyebrow={`${processResult.spectrogram.frequencies_hz.length} frequency bins × ${processResult.spectrogram.time_s.length} time bins`}>
              {spectrogramChart && <LabChartView chart={spectrogramChart} />}
            </Card>
            <Card title="Extracted features" eyebrow="Computed from the processed signal">
              <div className="metric-grid">
                {featureKeys.filter((key) => key in processResult.features).map((key) => (
                  <div className="metric-tile" key={key}>
                    <div className="label">{key.replaceAll('_', ' ')}</div>
                    <div className="value">{typeof processResult.features[key] === 'number' ? formatNumber(processResult.features[key] as number, 3) : String(processResult.features[key] ?? '—')}</div>
                  </div>
                ))}
              </div>
              <div className="divider" />
              <div className="row-between small"><span className="muted">Detection score</span><strong className="mono-text">{formatNumber(processResult.features.detection_score as number, 3)}</strong></div>
              <div className="row-between small"><span className="muted">SNR</span><strong className="mono-text">{formatNumber(processResult.features.snr_db as number, 2)} dB</strong></div>
              <ProgressBar value={Number(processResult.features.detection_score ?? 0) * 100} tone="amber" label={formatPercent(Number(processResult.features.detection_score ?? 0))} />
              <div className="tiny dim" style={{ marginTop: 8 }}>The detection score is a heuristic feature combination, not a probability. {processResult.assumptions?.[0]}</div>
            </Card>
          </div>

          <div className="mt-16 grid grid-2">
            <Card title="Quality control" eyebrow="Measured on the stored samples">
              <div className="grid grid-2">
                {Object.entries(processResult.quality).filter(([, value]) => typeof value === 'number' || typeof value === 'boolean').map(([key, value]) => (
                  <div className="metric-tile" key={key}>
                    <div className="label">{key.replaceAll('_', ' ')}</div>
                    <div className="value">{typeof value === 'boolean' ? (value ? 'yes' : 'no') : formatNumber(value as number, 2)}</div>
                  </div>
                ))}
              </div>
              <JsonBlock value={processResult.gap_info} label="Gap diagnostics" />
            </Card>
            <Card title="Processing methods" eyebrow="Traceable configuration">
              <KeyValue rows={Object.entries(processResult.methods ?? {}).map(([key, value]) => ({ label: key.replaceAll('_', ' '), value: String(value) }))} />
              <JsonBlock value={processResult.config} label="Config hash / parameters" />
              <JsonBlock value={processResult.provenance} label="Provenance" />
            </Card>
          </div>
        </>
      )}

      {waveletChart && (
        <div className="mt-16">
          <Card title="Continuous wavelet transform" eyebrow="Ricker wavelet">
            <LabChartView chart={waveletChart} />
            <div className="tiny dim" style={{ marginTop: 8 }}>{waveletResult?.note}</div>
          </Card>
        </div>
      )}

      {xcorrResult && (
        <div className="mt-16">
          <Card
            title="Cross-correlation"
            eyebrow={`best lag ${formatNumber(xcorrResult.best_lag_s, 3)} s · peak ${formatNumber(xcorrResult.best_correlation, 3)}`}
            actions={<Badge tone="warn">Not causal proof</Badge>}
          >
            <LineSeriesChart
              series={[{ name: 'Normalized correlation', x: xcorrResult.lags_s, y: xcorrResult.correlation, color: '#a78bfa' }]}
              xLabel="lag (s)"
              yLabel="correlation"
              height={260}
            />
            <div className="row small muted" style={{ gap: 14, marginTop: 6 }}>
              <span>Normalization: {String(xcorrResult.normalization)}</span>
              <span>Max lag searched: {formatNumber(xcorrResult.max_lag_s, 1)} s</span>
              <span>{String(xcorrResult.caveat)}</span>
            </div>
          </Card>
        </div>
      )}

      <div className="mt-16 row" style={{ gap: 8 }}>
        {selected?.event_id && <Link to={`/events/${selected.event_id}`} className="btn btn-ghost btn-sm"><Radio size={12} /> Open linked event</Link>}
        <Link to="/labs/signal-processing" className="btn btn-ghost btn-sm"><FlaskConical size={12} /> Signal processing laboratory</Link>
        <span className="tiny dim" style={{ marginLeft: 'auto' }}>Files and computed features are served by the FastAPI backend; no client-side simulation.</span>
      </div>
    </>
  )
}
