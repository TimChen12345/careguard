'use client'


import { useTranslation } from './LocaleContext'
import { useState } from 'react'
import { fmtClock } from '../utils/time'

const SERIES_LEN = 60
const W = 1000
const H = 220
const PAD_X = 6
const PAD_Y = 14
const HR_MIN = 40
const HR_MAX = 100
const RR_MIN = 8
const RR_MAX = 24

function toFinite(value, fallback = 0) {
  const num = Number(value)
  return Number.isFinite(num) ? num : fallback
}

function xFor(i, count) {
  if (count <= 1) return W - PAD_X
  return PAD_X + (i / (count - 1)) * (W - PAD_X * 2)
}

function yForHr(v) {
  return H - PAD_Y - ((toFinite(v, HR_MIN) - HR_MIN) / (HR_MAX - HR_MIN)) * (H - PAD_Y * 2)
}

function yForRr(v) {
  return H - PAD_Y - ((toFinite(v, RR_MIN) - RR_MIN) / (RR_MAX - RR_MIN)) * (H - PAD_Y * 2)
}

function normalizeSeries(series) {
  const values = (series ?? []).map((value) => toFinite(value, null)).filter((value) => value != null)
  if (values.length === 0) return []
  if (values.length <= SERIES_LEN) return values
  return values.slice(-SERIES_LEN)
}

function normalizeTimestamps(timestamps, count) {
  const values = (timestamps ?? []).filter(Boolean)
  if (values.length === 0) return Array.from({ length: count }, () => null)
  const trimmed = values.length <= SERIES_LEN ? values : values.slice(-SERIES_LEN)
  while (trimmed.length < count) trimmed.unshift(trimmed[0])
  return trimmed
}

function Tooltip({ timestamp, hr, rr, left }) {
  const localize = useTranslation()

  return (
    <div className="motion-chart-tooltip live-chart-tooltip" style={{ left }} role="status">
      <b>{localize(timestamp ? fmtClock(new Date(timestamp)) : '--:--:--')}</b>
      <span>
        <i style={{ background: '#f43f5e' }} />{localize("Heart rate")}<strong>{localize(hr)}{localize(" bpm")}</strong>
      </span>
      <span>
        <i style={{ background: '#2dd4bf' }} />{localize("Respiratory rate")}<strong>{localize(rr)}{localize(" br/min")}</strong>
      </span>
    </div>
  )
}

export function VitalChart({ hrSeries, rrSeries, timestamps }) {
  const localize = useTranslation()

  const [activeIndex, setActiveIndex] = useState(null)
  const hr = normalizeSeries(hrSeries)
  const rr = normalizeSeries(rrSeries)
  const count = Math.max(hr.length, rr.length, 1)

  const hrAligned = hr.length ? [...hr] : Array.from({ length: count }, () => (HR_MIN + HR_MAX) / 2)
  const rrAligned = rr.length ? [...rr] : Array.from({ length: count }, () => (RR_MIN + RR_MAX) / 2)
  while (hrAligned.length < count) hrAligned.unshift(hrAligned[0])
  while (rrAligned.length < count) rrAligned.unshift(rrAligned[0])
  const timeAligned = normalizeTimestamps(timestamps, count)

  const grid = []
  for (let i = 0; i <= 6; i++) {
    const gx = PAD_X + (i / 6) * (W - PAD_X * 2)
    grid.push(
      <line key={`vx-${i}`} x1={gx} y1={0} x2={gx} y2={H} stroke="#1b2c48" strokeWidth="1" />,
    )
  }
  for (let i = 0; i <= 4; i++) {
    const gy = (i / 4) * H
    grid.push(
      <line key={`hy-${i}`} x1={0} y1={gy} x2={W} y2={gy} stroke="#1b2c48" strokeWidth="1" />,
    )
  }

  const hrPts = hrAligned.map((v, i) => `${xFor(i, count)},${yForHr(v)}`).join(' ')
  const rrPts = rrAligned.map((v, i) => `${xFor(i, count)},${yForRr(v)}`).join(' ')
  const lastIndex = count - 1
  const showIndex = activeIndex ?? lastIndex
  const showX = xFor(showIndex, count)
  const showHr = Math.round(toFinite(hrAligned[showIndex], 0))
  const showRr = Math.round(toFinite(rrAligned[showIndex], 0))
  const showHrY = yForHr(showHr)
  const showRrY = yForRr(showRr)
  const crossX = activeIndex === null ? null : xFor(activeIndex, count)

  return (
    <div className="vital-live-chart" onMouseLeave={() => setActiveIndex(null)}>
      <svg
        className="chart-svg"
        viewBox={`0 0 ${W} ${H}`}
        preserveAspectRatio="none"
        aria-label={localize("Recent heart rate and respiratory rate")}
        role="img"
      >
        {localize(grid)}
        <polyline
          points={hrPts}
          fill="none"
          stroke="#f43f5e"
          strokeWidth="2.2"
          strokeLinejoin="round"
          strokeLinecap="round"
        />
        <polyline
          points={rrPts}
          fill="none"
          stroke="#2dd4bf"
          strokeWidth="2.2"
          strokeLinejoin="round"
          strokeLinecap="round"
        />
        {localize(crossX != null ? (
          <line
            x1={crossX}
            y1={PAD_Y}
            x2={crossX}
            y2={H - PAD_Y}
            stroke="#d0e2ee"
            strokeWidth="1.2"
            strokeDasharray="4 4"
          />
        ) : null)}
        <circle cx={showX} cy={showHrY} r="4" fill="#f43f5e" />
        <circle cx={showX} cy={showRrY} r="4" fill="#2dd4bf" />
        {localize(activeIndex === null ? (
          <>
            <text x={showX - 9} y={showHrY - 9} textAnchor="end" className="chart-value chart-value-hr">
              {localize(showHr)}{localize(" bpm")}</text>
            <text x={showX - 9} y={showRrY + 17} textAnchor="end" className="chart-value chart-value-rr">
              {localize(showRr)}{localize(" br/min")}</text>
          </>
        ) : null)}
      </svg>
      <div className="motion-live-hover-grid">
        {localize(hrAligned.map((_, index) => {
          const stamp = timeAligned[index]
          const label = stamp
            ? fmtClock(new Date(stamp))
            : `sample ${index + 1}`
          return (
            <div
              key={`vital-hover-${index}`}
              className={`motion-live-hover-cell${activeIndex === index ? ' active' : ''}`}
              onMouseEnter={() => setActiveIndex(index)}
              onFocus={() => setActiveIndex(index)}
              tabIndex={0}
              role="button"
              aria-label={localize(`${label} vital reading`)}
            />
          )
        }))}
      </div>
      {localize(activeIndex !== null ? (
        <Tooltip
          timestamp={timeAligned[activeIndex]}
          hr={Math.round(toFinite(hrAligned[activeIndex], 0))}
          rr={Math.round(toFinite(rrAligned[activeIndex], 0))}
          left={`${((activeIndex + 0.5) / Math.max(count, 1)) * 100}%`}
        />
      ) : null)}
    </div>
  )
}

export { SERIES_LEN }
