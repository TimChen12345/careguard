'use client'

import { useTranslation } from './LocaleContext'
import { useState } from 'react'

const PAD = 8

function yFor(value, min, max) {
  const safeValue = Math.max(min, Math.min(max, value))

  return (100 - PAD - ((safeValue - min) / Math.max(max - min, 1)) * (100 - PAD * 2))
}

function pointsFor(data, min, max) {
  return data.map((value, index) => `${(PAD + (index / Math.max(data.length - 1, 1)) * (100 - PAD * 2)).toFixed(2)},${yFor(value, min, max).toFixed(2)}`).join(' ')
}

function Tooltip({ row, values, left }) {
  const localize = useTranslation()

  return <div className="chart-tooltip" style={{ left: `${left}%` }} role="status"><b>{localize(row.date)}</b>{localize(values.map((value) => <span key={value.label}><i style={{ background: value.color }} />{localize(value.label)}<strong>{localize(value.value)}</strong></span>))}</div>
}

function formatDate(date) {
  if (!date) return ''
  const parts = date.split('/')
  return `${Number(parts[2])}/${Number(parts[1])}`
}

function InteractiveChart({ rows, datasets, min, max, bars = false }) {
  const localize = useTranslation()

  const [activeIndex, setActiveIndex] = useState(null)
  const allValues = datasets.flatMap((set) => set.values)
  const chartMin = Math.min(min, ...allValues)
  const chartMax = Math.max(max, ...allValues)
  const updateHover = (event) => {
    const rect = event.currentTarget.getBoundingClientRect()
    const ratio = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width))
    setActiveIndex(Math.round(ratio * (rows.length - 1)))
  }
  const activeRow = activeIndex === null ? null : rows[activeIndex]
  const x = activeIndex === null ? 0 : PAD + (activeIndex / Math.max(rows.length - 1, 1)) * (100 - PAD * 2)
  const tooltipValues = !activeRow ? [] : datasets.map((set) => ({ label: set.label, color: set.color, value: set.format(set.values[activeIndex]) }))
  const barWidth = 82 / rows.length
  return <div className="interactive-chart" onMouseMove={updateHover} onMouseLeave={() => setActiveIndex(null)} onTouchMove={updateHover}>
    <svg className="report-chart-svg" viewBox="0 0 100 100" preserveAspectRatio="none" aria-label={localize("Hover over chart for nightly values")} role="img">
      {localize([20, 40, 60, 80].map((y) => <line key={y} x1="0" y1={y} x2="100" y2={y} className="report-grid-line" />))}
      {localize(bars ? datasets[0].values.map((value, index) => { const height = (value / Math.max(max, 1)) * 82; return <rect key={index} x={9 + index * barWidth} y={92 - height} width={Math.max(barWidth - 1.5, 1)} height={height} rx="1.2" className={value >= 3 ? 'attention-bar' : 'normal-bar'} opacity={activeIndex === null || activeIndex === index ? 1 : .55} /> }) : datasets.map((set) => <polyline key={set.label} points={pointsFor(set.values, chartMin, chartMax)} fill="none" stroke={set.color} strokeWidth="2.2" vectorEffect="non-scaling-stroke" strokeLinecap="round" strokeLinejoin="round" opacity={activeIndex === null ? 1 : .72} />))}
      {localize(activeRow && <><line x1={x} y1="6" x2={x} y2="94" className="chart-crosshair" />{localize(!bars && datasets.map((set) => <circle key={set.label} cx={x} cy={yFor(set.values[activeIndex], chartMin, chartMax)} r="2.3" fill="#fff" stroke={set.color} strokeWidth="1.3" vectorEffect="non-scaling-stroke" />))}</>)}
    </svg>
    {localize(activeRow && <Tooltip row={activeRow} values={tooltipValues} left={Math.max(10, Math.min(90, (x / 100) * 100))} />)}
  </div>
}

function ChartCard({ title, detail, legend, rows, datasets, min, max, bars }) {
  const localize = useTranslation()

  return <article className="report-chart-card"><div className="report-chart-head"><div><h4>{localize(title)}</h4><p>{localize(detail)}</p></div>{localize(legend && <div className="report-legend">{localize(legend)}</div>)}</div><InteractiveChart rows={rows} datasets={datasets} min={min} max={max} bars={bars} /><div className="chart-days"><span>{localize(formatDate(rows[0]?.date))}</span><span>{localize(formatDate(rows[Math.floor(rows.length / 2)]?.date))}</span><span>{localize(formatDate(rows[rows.length - 1]?.date))}</span></div></article>
}

export function ReportCharts({ rows }) {
  const localize = useTranslation()

  if (!rows.length) return <div className="monthly-summary"><p>{localize("No sleep records are available for this month. Sleep trends will appear when data is available.")}</p></div>

  const ordered = [...rows].sort((a, b) => a.date.localeCompare(b.date))
  const duration = ordered.map((row) => row.durationMin / 60); const score = ordered.map((row) => row.score); const efficiency = ordered.map((row) => row.efficiencyValue)
  const heartRate = ordered.map((row) => row.avgHrValue); const respiratoryRate = ordered.map((row) => row.avgRrValue); const apneas = ordered.map((row) => row.apneas)
  return <div className="report-charts">
    <ChartCard title={localize("Sleep duration")} detail="Hours per recorded night" rows={ordered} min={5} max={9} datasets={[{ label: 'Duration', color: '#14b8a6', values: duration, format: (value) => `${value.toFixed(1)} h` }]} />
    <ChartCard title={localize("Sleep score & efficiency")} detail="Nightly quality indicators" rows={ordered} min={55} max={100} legend={<><span><i className="score-dot" />{localize("Score")}</span><span><i className="efficiency-dot" />{localize("Efficiency")}</span></>} datasets={[{ label: 'Score', color: '#4f46e5', values: score, format: (value) => value }, { label: 'Efficiency', color: '#14b8a6', values: efficiency, format: (value) => `${value}%` }]} />
    <ChartCard title={localize("Heart & respiratory rate")} detail="Average rate per night" rows={ordered} min={10} max={75} legend={<><span><i className="heart-dot" />{localize("Heart rate")}</span><span><i className="breath-dot" />{localize("Respiratory rate")}</span></>} datasets={[{ label: 'Heart rate', color: '#f43f5e', values: heartRate, format: (value) => `${value} bpm` }, { label: 'Respiratory rate', color: '#f59e0b', values: respiratoryRate, format: (value) => `${value} br/min` }]} />
    <ChartCard title={localize("Apnea-related events")} detail="Per recorded night" rows={ordered} min={0} max={Math.max(...apneas, 1)} bars datasets={[{ label: 'Events', color: '#e59628', values: apneas, format: (value) => `${value} event${value === 1 ? '' : 's'}` }]} />
  </div>
}
