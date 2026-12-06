'use client'


import { useTranslation } from './LocaleContext'
import { useState } from 'react'
import { accelerationMagnitudeG, orientationDegrees } from '../data/motionData'
import { fmtClock } from '../utils/time'

function pointsFor(values, min, max) {
  const span = max - min
  return values.map((value, index) => {
    const x = 5 + (index / Math.max(values.length - 1, 1)) * 90
    const ratio = Math.max(0, Math.min(1, (value - min) / span))
    const y = 92 - ratio * 78
    return `${x.toFixed(2)},${y.toFixed(2)}`
  }).join(' ')
}


function Tooltip({ timestamp, acceleration, orientation, left }) {
  const localize = useTranslation()

  return <div className="motion-chart-tooltip live-chart-tooltip" style={{ left }} role="status">
    <b>{localize(fmtClock(new Date(timestamp)))}</b>
    <span><i style={{ background: '#72e5d8' }} />{localize("Acceleration")}<strong>{localize(acceleration.toFixed(2))}{localize(" g")}</strong></span>
    <span><i style={{ background: '#8da9ff' }} />{localize("Orientation")}<strong>{localize(orientation.toFixed(1))}°</strong></span>
  </div>
}

export function MotionLiveChart({ rows }) {
  const localize = useTranslation()

  const [activeIndex, setActiveIndex] = useState(null)
  const recent = rows.slice(-60)
  const acceleration = recent.map(accelerationMagnitudeG)
  const orientation = recent.map(orientationDegrees)
  const activeRow = activeIndex === null ? null : recent[activeIndex]
  const activeAcceleration = activeIndex === null ? 0 : acceleration[activeIndex]
  const activeOrientation = activeIndex === null ? 0 : orientation[activeIndex]
  const x = activeIndex === null ? 0 : 5 + (activeIndex / Math.max(recent.length - 1, 1)) * 90
  const activeTimestamp = activeRow ? activeRow.timestamp : null

  return <div className="motion-live-chart" onMouseLeave={() => setActiveIndex(null)}>
    <svg className="motion-live-svg" viewBox="0 0 100 100" preserveAspectRatio="none" aria-label={localize("Recent acceleration and orientation")} role="img">
      {localize([20, 42, 64, 86].map((y) => <line key={y} x1="0" y1={y} x2="100" y2={y} className="motion-live-grid-line" />))}
      <polyline points={pointsFor(acceleration, 0.75, 1.25)} fill="none" stroke="#72e5d8" strokeWidth="2.2" vectorEffect="non-scaling-stroke" strokeLinecap="round" strokeLinejoin="round" />
      <polyline points={pointsFor(orientation, -45, 45)} fill="none" stroke="#8da9ff" strokeWidth="2.2" vectorEffect="non-scaling-stroke" strokeLinecap="round" strokeLinejoin="round" />
      {localize(activeIndex !== null ? <line x1={x} y1="8" x2={x} y2="94" className="motion-live-crosshair" /> : null)}
    </svg>
    <div className="motion-live-hover-grid">
      {localize(recent.map((row, index) => {
        const timestamp = row.timestamp
        return <div key={row.timestamp} className={`motion-live-hover-cell${activeIndex === index ? ' active' : ''}`} onMouseEnter={() => setActiveIndex(index)} onFocus={() => setActiveIndex(index)} tabIndex="0" role="button" aria-label={localize(`${fmtClock(new Date(timestamp))} sensor reading`)} />
      }))}
    </div>
    {localize(activeRow ? <Tooltip timestamp={activeTimestamp} acceleration={activeAcceleration} orientation={activeOrientation} left={`${((activeIndex + 0.5) / Math.max(recent.length, 1)) * 100}%`} /> : null)}
  </div>
}
