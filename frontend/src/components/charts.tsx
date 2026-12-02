import { useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from 'recharts'
import type { LabChart, LabChartSeries } from '../lib/types'
import { formatNumber } from '../lib/format'

const PALETTE = ['#22d3ee', '#f59e0b', '#a78bfa', '#34d399', '#fb7185', '#60a5fa', '#facc15', '#f472b6']

type Point = Record<string, number | string>

function numeric(value: number | string): number {
  const parsed = typeof value === 'number' ? value : Number(value)
  return Number.isFinite(parsed) ? parsed : 0
}

function buildLineRows(series: LabChartSeries[], maxPoints = 700): Point[] {
  const longest = Math.max(...series.map((item) => item.x.length), 0)
  if (!longest) return []
  const step = Math.max(1, Math.ceil(longest / maxPoints))
  const rows: Point[] = []
  for (let index = 0; index < longest; index += step) {
    const row: Point = { __index: index }
    const first = series[0]
    const xValue = first?.x[index]
    row.x = typeof xValue === 'number' ? Number(xValue.toFixed(5)) : String(xValue ?? index)
    series.forEach((item, seriesIndex) => {
      const value = item.y[index]
      row[`s${seriesIndex}`] = typeof value === 'number' ? value : Number(value)
    })
    rows.push(row)
  }
  return rows
}

function axisTick(value: number | string): string {
  if (typeof value === 'number') {
    const abs = Math.abs(value)
    if (abs >= 1e6 || (abs !== 0 && abs < 1e-3)) return value.toExponential(1)
    return formatNumber(value, abs >= 100 ? 0 : 2)
  }
  return String(value).length > 14 ? `${String(value).slice(0, 12)}…` : String(value)
}

const tooltipStyle = {
  backgroundColor: '#0b1220',
  border: '1px solid #243145',
  borderRadius: 8,
  color: '#e6edf7',
  fontSize: 12,
}

function SeriesTooltip({ active, payload, label }: { active?: boolean; payload?: { name?: string; value?: number | string; color?: string }[]; label?: string }) {
  if (!active || !payload?.length) return null
  return (
    <div style={tooltipStyle} className="chart-tooltip">
      <div className="chart-tooltip-label">{String(label ?? '')}</div>
      {payload.map((item, index) => (
        <div key={index} className="chart-tooltip-row">
          <span style={{ color: item.color }}>{item.name}</span>
          <span>{typeof item.value === 'number' ? formatNumber(item.value, 4) : String(item.value)}</span>
        </div>
      ))}
    </div>
  )
}

export function LineSeriesChart({
  series,
  height = 280,
  xLabel,
  yLabel,
  maxPoints = 700,
}: {
  series: LabChartSeries[]
  height?: number
  xLabel?: string
  yLabel?: string
  maxPoints?: number
}) {
  const rows = useMemo(() => buildLineRows(series, maxPoints), [series, maxPoints])
  if (!rows.length) return <div className="chart-empty">No series data</div>
  const isCategory = typeof rows[0]?.x === 'string'
  return (
    <div className="chart-block">
      <ResponsiveContainer width="100%" height={height}>
        <LineChart data={rows} margin={{ top: 8, right: 16, left: 4, bottom: 16 }}>
          <CartesianGrid stroke="#1c2637" strokeDasharray="3 3" />
          <XAxis
            dataKey="x"
            type={isCategory ? 'category' : 'number'}
            domain={isCategory ? undefined : ['dataMin', 'dataMax']}
            tick={{ fill: '#7787a0', fontSize: 10 }}
            tickFormatter={axisTick}
            stroke="#263449"
            label={xLabel ? { value: xLabel, position: 'insideBottom', offset: -8, fill: '#7787a0', fontSize: 10 } : undefined}
            minTickGap={28}
          />
          <YAxis
            tick={{ fill: '#7787a0', fontSize: 10 }}
            tickFormatter={axisTick}
            stroke="#263449"
            width={62}
            label={yLabel ? { value: yLabel, angle: -90, position: 'insideLeft', fill: '#7787a0', fontSize: 10 } : undefined}
          />
          <Tooltip content={<SeriesTooltip />} />
          {series.length > 1 && <Legend wrapperStyle={{ fontSize: 11, color: '#8ea0ba' }} />}
          {series.map((item, index) => (
            <Line
              key={`${item.name}-${index}`}
              type="monotone"
              dataKey={`s${index}`}
              name={item.name}
              stroke={item.color ?? PALETTE[index % PALETTE.length]}
              strokeWidth={1.6}
              dot={false}
              isAnimationActive={false}
              connectNulls
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

function GenericBarChart({ series, xLabel, yLabel, height = 280 }: { series: LabChartSeries[]; xLabel?: string; yLabel?: string; height?: number }) {
  const rows = useMemo(() => {
    const longest = Math.max(...series.map((item) => item.x.length), 0)
    return Array.from({ length: longest }, (_, index) => {
      const row: Point = { x: String(series[0]?.x[index] ?? index) }
      series.forEach((item, seriesIndex) => {
        row[`s${seriesIndex}`] = numeric(item.y[index] as number)
      })
      return row
    })
  }, [series])
  if (!rows.length) return <div className="chart-empty">No series data</div>
  return (
    <div className="chart-block">
      <ResponsiveContainer width="100%" height={height}>
        <BarChart data={rows} margin={{ top: 8, right: 16, left: 4, bottom: 30 }}>
          <CartesianGrid stroke="#1c2637" strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="x" tick={{ fill: '#7787a0', fontSize: 10 }} stroke="#263449" interval={0} angle={rows.length > 8 ? -25 : 0} textAnchor={rows.length > 8 ? 'end' : 'middle'} height={rows.length > 8 ? 54 : 24} tickFormatter={axisTick} />
          <YAxis tick={{ fill: '#7787a0', fontSize: 10 }} tickFormatter={axisTick} stroke="#263449" width={58} label={yLabel ? { value: yLabel, angle: -90, position: 'insideLeft', fill: '#7787a0', fontSize: 10 } : undefined} />
          <Tooltip content={<SeriesTooltip />} />
          {series.length > 1 && <Legend wrapperStyle={{ fontSize: 11 }} />}
          {series.map((item, index) => (
            <Bar
              key={`${item.name}-${index}`}
              dataKey={`s${index}`}
              name={item.name}
              fill={item.color ?? PALETTE[index % PALETTE.length]}
              radius={[3, 3, 0, 0]}
              isAnimationActive={false}
            />
          ))}
        </BarChart>
      </ResponsiveContainer>
      {xLabel && <div className="chart-axis-label">{xLabel}</div>}
    </div>
  )
}

function GenericScatterChart({ series, height = 300 }: { series: LabChartSeries[]; height?: number }) {
  const numericSeries = series.map((item) => ({
    ...item,
    points: item.x
      .map((x, index) => ({ x: numeric(x), y: numeric(item.y[index] as number) }))
      .filter((point) => Number.isFinite(point.x) && Number.isFinite(point.y)),
  }))
  const allX = numericSeries.flatMap((item) => item.points.map((point) => point.x))
  if (!allX.length) return <div className="chart-empty">No scatter data</div>
  return (
    <div className="chart-block">
      <ResponsiveContainer width="100%" height={height}>
        <ScatterChart margin={{ top: 12, right: 20, bottom: 18, left: 4 }}>
          <CartesianGrid stroke="#1c2637" strokeDasharray="3 3" />
          <XAxis type="number" dataKey="x" name="x" domain={['dataMin', 'dataMax']} tick={{ fill: '#7787a0', fontSize: 10 }} tickFormatter={axisTick} stroke="#263449" />
          <YAxis type="number" dataKey="y" name="y" domain={['dataMin', 'dataMax']} tick={{ fill: '#7787a0', fontSize: 10 }} tickFormatter={axisTick} stroke="#263449" width={58} />
          <ZAxis range={[28, 28]} />
          <Tooltip cursor={{ strokeDasharray: '3 3' }} content={<SeriesTooltip />} />
          {numericSeries.length > 1 && <Legend wrapperStyle={{ fontSize: 11 }} />}
          {numericSeries.map((item, index) => (
            <Scatter key={`${item.name}-${index}`} name={item.name} data={item.points} fill={item.color ?? PALETTE[index % PALETTE.length]} isAnimationActive={false} />
          ))}
        </ScatterChart>
      </ResponsiveContainer>
    </div>
  )
}

function colorForRatio(ratio: number): string {
  const stops: [number, number, number][] = [
    [8, 18, 34],
    [12, 74, 110],
    [8, 145, 178],
    [34, 211, 238],
    [250, 204, 21],
  ]
  const position = Math.max(0, Math.min(0.9999, ratio)) * (stops.length - 1)
  const index = Math.floor(position)
  const fraction = position - index
  const from = stops[index]
  const to = stops[Math.min(stops.length - 1, index + 1)]
  const rgb = from.map((channel, channelIndex) => Math.round(channel + (to[channelIndex] - channel) * fraction))
  return `rgb(${rgb[0]}, ${rgb[1]}, ${rgb[2]})`
}

function Heatmap({ chart }: { chart: LabChart }) {
  const [hover, setHover] = useState<{ x: number; y: number; value: number } | null>(null)
  const z = chart.z ?? []
  const x = chart.x ?? []
  const y = chart.y ?? []
  if (!z.length || !z[0]?.length) return <div className="chart-empty">No heatmap matrix</div>
  const rows = z.length
  const cols = z[0].length
  const flat = z.flat().filter((value) => Number.isFinite(value))
  const min = Math.min(...flat)
  const max = Math.max(...flat)
  const span = max - min || 1
  const yStep = Math.max(1, Math.ceil(rows / 34))
  const xStep = Math.max(1, Math.ceil(cols / 44))
  const displayRows = z.filter((_, index) => index % yStep === 0)
  const displayY = y.filter((_, index) => index % yStep === 0)
  const displayX = x.filter((_, index) => index % xStep === 0)
  return (
    <div className="heatmap-block">
      <div className="heatmap-wrap">
        <div className="heatmap-y-labels">
          {displayY.map((value, index) => (
            <span key={index}>{axisTick(value)}</span>
          ))}
        </div>
        <div className="heatmap-grid" style={{ gridTemplateColumns: `repeat(${displayRows[0]?.length ?? cols}, minmax(0, 1fr))` }}>
          {displayRows.map((row, rowIndex) =>
            row
              .filter((_, columnIndex) => columnIndex % xStep === 0)
              .map((value, columnIndex) => (
                <div
                  key={`${rowIndex}-${columnIndex}`}
                  className="heatmap-cell"
                  style={{ backgroundColor: colorForRatio((value - min) / span) }}
                  onMouseEnter={() => setHover({ x: columnIndex * xStep, y: rowIndex * yStep, value })}
                  onMouseLeave={() => setHover(null)}
                  title={`${axisTick(y[rowIndex * yStep] ?? rowIndex)} / ${axisTick(x[columnIndex * xStep] ?? columnIndex)}: ${formatNumber(value, 3)}`}
                />
              )),
          )}
        </div>
      </div>
      <div className="heatmap-x-labels">
        <span>{axisTick(displayX[0] ?? 0)}</span>
        <span>{hover ? `${axisTick(displayX[hover.x] ?? hover.x)} · ${formatNumber(hover.value, 2)}` : `${chart.x_label ?? 'x'} →`}</span>
        <span>{axisTick(displayX[displayX.length - 1] ?? 0)}</span>
      </div>
      <div className="heatmap-scale">
        <span>{formatNumber(min, 2)}</span>
        <div className="heatmap-gradient" />
        <span>{formatNumber(max, 2)}</span>
        <span className="heatmap-axis-name">{chart.y_label ?? 'y'}</span>
      </div>
    </div>
  )
}

export function LabChartView({ chart, height = 280 }: { chart: LabChart; height?: number }) {
  const series = chart.series ?? []
  const kind = chart.kind?.toLowerCase() ?? 'line'
  if (kind === 'heatmap') return <Heatmap chart={chart} />
  if (kind === 'scatter') return <GenericScatterChart series={series} height={height} />
  if (kind === 'bar') return <GenericBarChart series={series} xLabel={chart.x_label} yLabel={chart.y_label} height={height} />
  return <LineSeriesChart series={series} xLabel={chart.x_label} yLabel={chart.y_label} height={height} />
}

export function LineChartCard({
  title,
  subtitle,
  series,
  height = 300,
}: {
  title: string
  subtitle?: ReactNode
  series: LabChartSeries[]
  height?: number
}) {
  return (
    <div className="chart-card">
      <div className="chart-card-head">
        <div>
          <h3>{title}</h3>
          {subtitle && <p>{subtitle}</p>}
        </div>
      </div>
      <LineSeriesChart series={series} height={height} />
    </div>
  )
}

export function ConfusionMatrix({
  matrix,
  labels,
}: {
  matrix: number[][]
  labels: string[]
}) {
  const max = Math.max(1, ...matrix.flat())
  return (
    <div className="confusion-wrap">
      <div className="confusion-grid" style={{ gridTemplateColumns: `120px repeat(${labels.length}, minmax(52px, 1fr))` }}>
        <div className="confusion-corner">actual ↓ / pred →</div>
        {labels.map((label) => (
          <div key={label} className="confusion-head">
            {label}
          </div>
        ))}
        {matrix.map((row, rowIndex) => (
          <div key={labels[rowIndex]} className="confusion-row">
            <div className="confusion-label">{labels[rowIndex]}</div>
            {row.map((count, columnIndex) => {
              const isDiagonal = rowIndex === columnIndex
              const ratio = count / max
              return (
                <div
                  key={`${rowIndex}-${columnIndex}`}
                  className={`confusion-cell ${isDiagonal ? 'correct' : ''}`}
                  style={{ backgroundColor: isDiagonal ? `rgba(34, 211, 238, ${0.12 + ratio * 0.65})` : `rgba(251, 113, 133, ${0.04 + ratio * 0.42})` }}
                  title={`Actual ${labels[rowIndex]} predicted ${labels[columnIndex]}: ${count}`}
                >
                  {count}
                </div>
              )
            })}
          </div>
        ))}
      </div>
    </div>
  )
}

export function Sparkline({ values, color = '#22d3ee' }: { values: number[]; color?: string }) {
  const ref = useRef<HTMLCanvasElement>(null)
  return (
    <canvas
      ref={(node) => {
        ref.current = node
        if (!node || values.length < 2) return
        const context = node.getContext('2d')
        if (!context) return
        const width = node.clientWidth * 2
        const height = node.clientHeight * 2
        node.width = width
        node.height = height
        context.clearRect(0, 0, width, height)
        const min = Math.min(...values)
        const max = Math.max(...values)
        const span = max - min || 1
        context.beginPath()
        context.strokeStyle = color
        context.lineWidth = 3
        values.forEach((value, index) => {
          const x = (index / (values.length - 1)) * width
          const y = height - ((value - min) / span) * (height - 10) - 5
          if (index === 0) context.moveTo(x, y)
          else context.lineTo(x, y)
        })
        context.stroke()
      }}
      className="sparkline"
    />
  )
}

export function HistogramBars({ values }: { values: { label: string; value: number; color?: string }[] }) {
  const max = Math.max(1, ...values.map((item) => item.value))
  return (
    <div className="histogram">
      {values.map((item) => (
        <div key={item.label} className="histogram-item">
          <div className="histogram-track">
            <div style={{ width: `${(item.value / max) * 100}%`, background: item.color ?? '#22d3ee' }} />
          </div>
          <span>{item.label}</span>
          <strong>{formatNumber(item.value, 2)}</strong>
        </div>
      ))}
    </div>
  )
}

export function NetworkBars({ data }: { data: { label: string; value: number }[] }) {
  return (
    <div className="network-bars">
      {data.map((item) => (
        <div key={item.label} className="network-bar-row">
          <span>{item.label}</span>
          <div className="network-bar-track">
            <div style={{ width: `${Math.min(100, item.value * 100)}%` }} />
          </div>
          <strong>{(item.value * 100).toFixed(0)}%</strong>
        </div>
      ))}
    </div>
  )
}
