'use client'


import { useTranslation } from './LocaleContext'
import { Fragment, useCallback, useEffect, useMemo, useState } from 'react'
import { reportDateKey as getCurrentMotionDate } from '../utils/reportTime.mjs'
import { useAccount } from './AccountContext'
import { ImuScoreCard } from './ImuScoreCard'
import { LanguageToggle } from './LanguageToggle'
import { MotionDashboard, TrendChart } from './MotionDashboard'
import { MOTION_BASELINE_MIN_DAYS, compareMotionDay, getCurrentMotionMonthKey, loadMonthlyMotionData, motionDuration } from '../data/motionData'
import {
  loadMotionOverviewEnrichment,
  mergeTurningStabilityIntoBaseline,
  mergeTurningStabilityIntoRows,
} from '../data/motionOverviewMetrics'

function monthPeriodLabel(monthKey, language = 'en') {
  return new Date(`${monthKey}-01T00:00:00Z`).toLocaleDateString(language === 'zh' ? 'zh-CN' : 'en-AU', {
    year: 'numeric',
    month: 'long',
    timeZone: 'UTC',
  })
}

const MOVEMENT_PAGE_SIZE = 10
const RECENT_EVENT_LIMIT = 8

function formatSteps(value) {
  return Number.isFinite(Number(value)) ? Math.round(Number(value)).toLocaleString() : '—'
}

function tableDateLabel(date, language = 'en') {
  return new Date(`${date}T00:00:00Z`).toLocaleDateString(language === 'zh' ? 'zh-CN' : 'en-AU', { day: 'numeric', month: 'short', timeZone: 'UTC' })
}

function eventTimeLabel(timestamp) {
  return new Date(timestamp).toLocaleTimeString('en-AU', { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false, timeZone: 'Asia/Shanghai' })
}

function eventDateTimeLabel(timestamp, language = 'en') {
  const date = new Date(timestamp).toLocaleDateString(language === 'zh' ? 'zh-CN' : 'en-AU', { day: 'numeric', month: 'short', timeZone: 'Asia/Shanghai' })
  return `${date} · ${eventTimeLabel(timestamp).slice(0, 5)}`
}

function eventTypeLabel(event) {
  const raw = event.eventType || String(event.description || '').replace(/^Detected\s+/i, '').replace(/\s+event.*$/i, '') || 'Elevated motion'
  return raw.replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase())
}

function eventLocationLabel(location) {
  return location || 'Unknown'
}

const motionComparisonFields = [
  ['steps', 'Daily steps', '每日步数', 'steps', '步', 'Steps', '↗', 'teal'],
  ['walkingTimeMin', 'Walking time', '行走时间', '', '', 'Walking', '◒', 'blue'],
  ['activeTimeMin', 'Active time', '活动时间', '', '', 'Active', '◉', 'violet'],
  ['sedentaryTimeMin', 'Inactivity', '不活动', '', '', 'Inactivity', '◌', 'amber'],
  ['avgCadence', 'Stride Variability', '步态', 'spm', '步/分', 'Stride Variability', '≈', 'rose'],
  ['sitToStand', 'Sit-to-stand', '坐到站', 'events', '次', 'Transitions', '↑', 'sky'],
  ['turningStabilityScore', 'Turning stability', '转身稳定性', '/100', '/100', 'Turning', '↻', 'orange'],
  ['movementIntensityScore', 'Postural sway', '姿势晃动', 'score', '分', 'Sway', '✦', 'teal'],
]

function formatMotionComparisonValue(field, value) {
  if (value == null || Number.isNaN(Number(value))) return '—'
  if (['walkingTimeMin', 'activeTimeMin', 'sedentaryTimeMin'].includes(field)) return motionDuration(value)
  if (field === 'steps') return Math.round(value).toLocaleString()
  if (field === 'movementIntensityScore') return Number(value).toFixed(1)
  if (field === 'turningStabilityScore') return `${Math.round(value)} /100`
  return String(Math.round(value))
}

function MotionBaselineDetails({ day, baseline, language, baselineMessage }) {
  const localize = useTranslation(language)

  const zh = language === 'zh'
  const comparison = compareMotionDay(day, baseline)

  if (!comparison) {
    const message = baseline?.status === 'ready'
      ? (zh ? '当天缺少可用于对比的有效活动记录。' : 'A valid movement record is unavailable for this day.')
      : baselineMessage

    return (
      <section className="baseline-panel baseline-panel-empty">
        <div className="baseline-panel-head">
          <div>
            <h4>{localize(zh ? '个人基线' : 'Personal baseline')}</h4>
          </div>
        </div>
        <p>{localize(message)}</p>
      </section>
    )
  }

  return (
    <section className="baseline-panel">
      <div className="baseline-panel-head">
        <div>
          <h4>{localize(zh ? '个人基线' : 'Personal baseline')}</h4>
        </div>
      </div>

      <div className="comparison-grid">
        {localize(motionComparisonFields.map(([field, label, chineseLabel, unit, chineseUnit, type, icon, tone]) => {
          const item = comparison[field]
          if (!item) return null

          const displayUnit = zh ? chineseUnit : unit
          const changeUnit = ['walkingTimeMin', 'activeTimeMin', 'sedentaryTimeMin'].includes(field)
            ? (zh ? '分钟' : 'min')
            : displayUnit
          const currentNumber = Number(item.current)
          const baselineNumber = Number(item.baseline)
          const maxValue = Math.max(
            Number.isFinite(currentNumber) ? Math.abs(currentNumber) : 0,
            Number.isFinite(baselineNumber) ? Math.abs(baselineNumber) : 0,
            1
          )
          const currentWidth = Number.isFinite(currentNumber) ? Math.max(6, Math.min(100, Math.abs(currentNumber) / maxValue * 100)) : 0
          const baselineWidth = Number.isFinite(baselineNumber) ? Math.max(6, Math.min(100, Math.abs(baselineNumber) / maxValue * 100)) : 0
          let changeText = ''

          if (item.status === 'missing_current') {
            changeText = zh ? '当天指标缺失或无效，无法比较。' : 'The daily value is missing or invalid.'
          } else if (item.status === 'insufficient_baseline') {
            changeText = zh
              ? `上月该指标只有 ${item.validDays} 天有效数据，至少需要 ${MOTION_BASELINE_MIN_DAYS} 天。`
              : `Only ${item.validDays} valid baseline days; at least ${MOTION_BASELINE_MIN_DAYS} are required.`
          } else {
            const roundedChange = ['walkingTimeMin', 'activeTimeMin', 'sedentaryTimeMin', 'steps', 'avgCadence', 'sitToStand', 'turningStabilityScore'].includes(field)
              ? Math.round(item.change)
              : item.change
            const sign = roundedChange >= 0 ? '+' : ''
            changeText = `${sign}${roundedChange} ${changeUnit}`.trim()

            if (item.percent === null) {
              changeText += zh ? '（基线为 0，不计算百分比）' : ' (baseline is 0; percentage unavailable)'
            } else {
              const percentSign = item.percent >= 0 ? '+' : ''
              changeText += ` (${percentSign}${item.percent}%)`
            }
          }

          const changeTone = item.status !== 'ready' ? 'muted' : item.change > 0 ? 'up' : item.change < 0 ? 'down' : 'flat'

          return (
            <article key={field} className={`comparison-card comparison-card-${tone} ${item.status !== 'ready' ? 'is-muted' : ''}`}>
              <div className="comparison-card-head">
                <span className="comparison-card-title"><i aria-hidden="true">{localize(icon)}</i>{localize(zh ? chineseLabel : label)}</span>
                <span className="comparison-card-type">{localize(type)}</span>
              </div>

              <div className="comparison-values">
                <div>
                  <small>{localize(zh ? '当天' : 'Daily')}</small>
                  <strong>{localize(formatMotionComparisonValue(field, item.current))}</strong>
                  {localize(displayUnit ? <span>{localize(displayUnit)}</span> : null)}
                </div>
                <span className="comparison-vs">{localize("vs")}</span>
                <div className="baseline-value">
                  <small>{localize(zh ? '上月平均' : 'Baseline mean')}</small>
                  <strong>{localize(formatMotionComparisonValue(field, item.baseline))}</strong>
                  {localize(displayUnit ? <span>{localize(displayUnit)}</span> : null)}
                </div>
              </div>

              <div className="comparison-meter" aria-hidden="true">
                <span className="comparison-meter-baseline" style={{ width: `${baselineWidth}%` }} />
                <span className="comparison-meter-current" style={{ width: `${currentWidth}%` }} />
              </div>

              <div className="comparison-card-foot">
                <span>{localize(zh ? '变化' : 'Change')}</span>
                <strong className={`comparison-change ${changeTone}`}>{localize(changeText)}</strong>
              </div>
              <small className="comparison-valid-days">{localize(zh ? '上月有效天数' : 'Valid baseline days')}: {localize(item.validDays)}</small>
            </article>
          )
        }))}
      </div>
    </section>
  )
}

function downloadMotionCsv(rows) {
  const fields = ['Date', 'Steps', 'Walking', 'Active', 'Inactivity', 'Stride Variability', 'Sit-to-stand', 'Turning stability', 'Coverage', 'Status']
  const escapeCsv = (value) => `"${String(value ?? '').replaceAll('"', '""')}"`
  const data = rows.map((row) => [
    row.date,
    row.steps,
    motionDuration(row.walkingTimeMin),
    motionDuration(row.activeTimeMin),
    motionDuration(row.sedentaryTimeMin),
    `${Math.round(row.avgCadence)} spm`,
    row.sitToStand,
    row.turningStabilityScore != null ? `${Math.round(row.turningStabilityScore)} /100` : '—',
    `${row.completenessPercent.toFixed(1)}%`,
    row.completenessPercent >= 95 ? 'Complete' : 'Review coverage',
  ])
  const csv = [fields, ...data].map((line) => line.map(escapeCsv).join(',')).join('\n')
  const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = 'daily-movement-summary.csv'
  link.click()
  URL.revokeObjectURL(url)
}

function SafetyStatCard({ label, value, detail, tone, icon }) {
  const localize = useTranslation()

  return <article className={`safety-stat-card ${tone}`}>
    <div className="safety-stat-icon">{localize(icon)}</div>
    <span className="safety-stat-label">{localize(label)}</span>
    <strong className={`safety-stat-value${tone === 'location' ? ' text-value' : ''}`}>{localize(value)}</strong>
    <span className="safety-stat-detail">{localize(detail)}</span>
  </article>
}

function SafetyTrendChart({ days, language }) {
  const localize = useTranslation(language)

  const zh = language === 'zh'
  const [activeIndex, setActiveIndex] = useState(null)
  const plotLeft = 34
  const plotBottom = 170
  const plotTop = 18
  const plotWidth = 680
  const plotHeight = plotBottom - plotTop
  const maxValue = Math.max(1, ...days.map((day) => day.total))
  const slotWidth = plotWidth / Math.max(days.length, 1)
  const barWidth = Math.max(5, slotWidth - 4)
  const activeDay = activeIndex === null ? null : days[activeIndex]
  const activeX = activeIndex === null ? 0 : plotLeft + activeIndex * slotWidth + slotWidth / 2
  const updateHover = (event) => {
    if (!days.length) return
    const rect = event.currentTarget.getBoundingClientRect()
    const ratio = Math.max(0, Math.min(0.999, (event.clientX - rect.left) / rect.width))
    setActiveIndex(Math.floor(ratio * days.length))
  }

  return <article className="safety-chart-card safety-trend-card">
    <div className="safety-chart-head">
      <div><h4>{localize(zh ? '30 天事件趋势' : '30-day event trend')}</h4><p>{localize(zh ? '按日期查看风险事件数量' : 'Elevated motion events by day')}</p></div>
      <div className="safety-chart-legend"><span><i className="high-key" />{localize("High")}</span><span><i className="moderate-key" />{localize("Moderate")}</span><span><i className="low-key" />{localize("Low")}</span></div>
    </div>
    {localize(days.length ? <div className="safety-trend-plot" onMouseMove={updateHover} onMouseLeave={() => setActiveIndex(null)}>
      <svg viewBox="0 0 740 200" role="img" aria-label={localize("30-day safety event trend")} preserveAspectRatio="none">
        {localize([0, 0.5, 1].map((ratio) => {
          const y = plotBottom - ratio * plotHeight
          return <line key={ratio} x1={plotLeft} y1={y} x2={plotLeft + plotWidth} y2={y} className="safety-grid-line" />
        }))}
          {localize(days.map((day, index) => {
          const x = plotLeft + index * slotWidth + (slotWidth - barWidth) / 2
          const highHeight = (day.high / maxValue) * plotHeight
          const moderateHeight = (day.moderate / maxValue) * plotHeight
          const lowHeight = (day.low / maxValue) * plotHeight
          const lowY = plotBottom - lowHeight
          const moderateY = lowY - moderateHeight
          const highY = moderateY - highHeight
          return <g key={day.date}>
            <rect x={x} y={highY} width={barWidth} height={highHeight} rx="1.5" className="safety-high-bar"><title>{localize(`${day.date}: ${day.high} high, ${day.moderate} moderate, ${day.low} low`)}</title></rect>
            <rect x={x} y={moderateY} width={barWidth} height={moderateHeight} className="safety-moderate-bar" />
            <rect x={x} y={lowY} width={barWidth} height={lowHeight} className="safety-low-bar" />
          </g>
          }))}
        {localize(activeDay ? <line x1={activeX} y1={plotTop} x2={activeX} y2={plotBottom} className="safety-trend-crosshair" /> : null)}
        <text x={plotLeft} y="194" className="safety-axis-label">{localize(days[0]?.date.slice(5))}</text>
        <text x={plotLeft + plotWidth / 2} y="194" textAnchor="middle" className="safety-axis-label">{localize(days[Math.floor(days.length / 2)]?.date.slice(5))}</text>
        <text x={plotLeft + plotWidth} y="194" textAnchor="end" className="safety-axis-label">{localize(days.at(-1)?.date.slice(5))}</text>
      </svg>
      {localize(activeDay ? <div className="safety-chart-tooltip" style={{ left: `${Math.max(13, Math.min(87, ((activeIndex + 0.5) / days.length) * 100))}%` }} role="status">
        <b>{localize(activeDay.date)}</b>
        <span><i className="high-key" />{localize("High")}<strong>{localize(activeDay.high)}</strong></span>
        <span><i className="moderate-key" />{localize("Moderate")}<strong>{localize(activeDay.moderate)}</strong></span>
        <span><i className="low-key" />{localize("Low")}<strong>{localize(activeDay.low)}</strong></span>
        <span className="tooltip-total">{localize("Total")}<strong>{localize(activeDay.total)}</strong></span>
      </div> : null)}
    </div> : <div className="safety-chart-empty">{localize(zh ? '等待事件数据…' : 'Waiting for event data…')}</div>)}
  </article>
}

function RiskDistribution({ counts, language }) {
  const localize = useTranslation(language)

  const zh = language === 'zh'
  const total = counts.high + counts.moderate + counts.low
  const values = [
    { key: 'high', label: zh ? '高风险' : 'High risk', value: counts.high, className: 'high' },
    { key: 'moderate', label: zh ? '中等风险' : 'Moderate risk', value: counts.moderate, className: 'moderate' },
    { key: 'low', label: zh ? '低风险' : 'Low risk', value: counts.low, className: 'low' },
  ]
  return <article className="safety-chart-card risk-distribution-card">
    <div className="safety-chart-head"><div><h4>{localize(zh ? '风险分布' : 'Risk distribution')}</h4><p>{localize(zh ? '按风险等级汇总' : 'Events grouped by severity')}</p></div><strong className="risk-total">{localize(total)}</strong></div>
    <div className="risk-stack" aria-label={localize("Risk distribution")}>{localize(values.map((item) => <span key={item.key} className={item.className} style={{ width: `${total ? (item.value / total) * 100 : 0}%` }} />))}</div>
    <div className="risk-distribution-list">{localize(values.map((item) => <div key={item.key}><span><i className={item.className} />{localize(item.label)}</span><strong>{localize(item.value)}</strong><small>{localize(total ? Math.round((item.value / total) * 100) : 0)}%</small></div>))}</div>
    <p className="risk-distribution-note">{localize(zh ? '颜色仅表示优先级，不代表临床诊断。' : 'Colour indicates review priority, not a clinical diagnosis.')}</p>
  </article>
}

export function MotionReport({ activePage = 'overview', language, onLanguageChange }) {
  const localize = useTranslation(language)

  const account = useAccount()
  const [month, setMonth] = useState(() => getCurrentMotionMonthKey())
  const [report, setReport] = useState(null)
  const [enrichment, setEnrichment] = useState(null)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState(null)
  const [showAllEvents, setShowAllEvents] = useState(false)
  const [movementPage, setMovementPage] = useState(0)
  const [selectedMotionDate, setSelectedMotionDate] = useState(null)

  const loadReport = useCallback(async () => {
    setLoading(true)
    setLoadError(null)
    try {
      const nextReport = await loadMonthlyMotionData({ monthKey: month, subjectId: account?.subjectId })
      setReport(nextReport)
      setMovementPage(0)
      setSelectedMotionDate(null)
      setShowAllEvents(false)
      try {
        setEnrichment(await loadMotionOverviewEnrichment(nextReport, account?.subjectId))
      } catch (enrichError) {
        console.error('Failed to load turning-stability enrichment:', enrichError)
        setEnrichment(null)
      }
    } catch (error) {
      console.error('Failed to load generated IMU report:', error)
      setReport(null)
      setEnrichment(null)
      setLoadError(error.message)
    } finally {
      setLoading(false)
    }
  }, [month, account?.subjectId])

  useEffect(() => { loadReport() }, [loadReport])

  const summary = report?.summary
  const rows = useMemo(
    () => mergeTurningStabilityIntoRows(report?.rows ?? [], enrichment),
    [report?.rows, enrichment],
  )
  const fallEvents = report?.fallEvents ?? []
  const ready = Boolean(summary) && !loading
  const zh = language === 'zh'
  const profile = summary?.profile

  const sortedSafetyEvents = useMemo(() => [...fallEvents].sort((a, b) => String(b.timestamp).localeCompare(String(a.timestamp))), [fallEvents])

  const safetySummary = useMemo(() => {
    const counts = { high: 0, moderate: 0, low: 0 }
    const locations = {}
    fallEvents.forEach((event) => {
      const severity = String(event.severity || 'Low').toLowerCase()
      if (severity === 'high' || severity === 'moderate' || severity === 'low') counts[severity] += 1
      const location = eventLocationLabel(event.location)
      locations[location] = (locations[location] ?? 0) + 1
    })
    const mostFrequentLocation = Object.entries(locations).sort((a, b) => b[1] - a[1])[0]?.[0] ?? '—'
    return { counts, total: fallEvents.length, mostFrequentLocation, latestEvent: sortedSafetyEvents[0] ?? null }
  }, [fallEvents, sortedSafetyEvents])

  const safetyTrendDays = useMemo(() => {
    const countsByDate = new Map()
    rows.forEach((row) => countsByDate.set(row.date, { date: row.date, high: 0, moderate: 0, low: 0, total: 0 }))
    fallEvents.forEach((event) => {
      const date = String(event.timestamp).slice(0, 10)
      const day = countsByDate.get(date) ?? { date, high: 0, moderate: 0, low: 0, total: 0 }
      const severity = String(event.severity || 'Low').toLowerCase()
      if (severity === 'high' || severity === 'moderate' || severity === 'low') day[severity] += 1
      day.total += 1
      countsByDate.set(date, day)
    })
    return [...countsByDate.values()].sort((a, b) => a.date.localeCompare(b.date))
  }, [fallEvents, rows])

  const movementRows = useMemo(() => {
    return [...rows].sort((a, b) => b.date.localeCompare(a.date))
  }, [rows])

  const movementPageCount = Math.max(1, Math.ceil(movementRows.length / MOVEMENT_PAGE_SIZE))
  const movementPageRows = movementRows.slice(movementPage * MOVEMENT_PAGE_SIZE, movementPage * MOVEMENT_PAGE_SIZE + MOVEMENT_PAGE_SIZE)
  const motionBaseline = useMemo(
    () => mergeTurningStabilityIntoBaseline(report?.baseline, enrichment),
    [report?.baseline, enrichment],
  )
  let baselineMessage = ''
  if (loadError) {
    baselineMessage = zh ? '基线数据加载失败，请重试。' : 'Could not load baseline data. Please retry.'
  } else if (!motionBaseline) {
    baselineMessage = zh ? '正在加载上月基线…' : 'Loading previous-month baseline…'
  } else if (motionBaseline.status === 'missing_previous_month') {
    baselineMessage = zh ? `${motionBaseline.month} 上月数据缺失，暂不进行对比。` : `Previous month data is missing (${motionBaseline.month}). Comparison is unavailable.`
  } else if (motionBaseline.status === 'insufficient_data') {
    baselineMessage = zh
      ? `${motionBaseline.month} 只有 ${motionBaseline.validDays} 个有效记录日，至少需要 ${motionBaseline.minimumDays} 天。`
      : `${motionBaseline.month} has only ${motionBaseline.validDays} valid days. At least ${motionBaseline.minimumDays} are required.`
  } else if (motionBaseline.status === 'ready') {
    baselineMessage = zh
      ? `基线已建立：基于 ${motionBaseline.month} 的 ${motionBaseline.validDays} 个有效记录日。`
      : `Baseline ready: based on ${motionBaseline.validDays} valid days from ${motionBaseline.month}.`
  }

  return <section className="monthly-report motion-report">
    <div className="report-hero" id="motion-overview">
      <div><span className="eyebrow">{localize("6-Axis Motion Sensor ")}</span><h2>{localize(zh ? '模拟 IMU 活动报告' : 'IMU activity report')}</h2><p className="report-period"><strong>{localize(monthPeriodLabel(month, language))}</strong><span />{localize(ready ? `${summary.recordedDays} daily records` : 'Loading generated records')}</p></div>
      <div className="resident-card report-resident-context"><LanguageToggle language={language} onChange={onLanguageChange} /><div><span>{localize("Resident")}</span><strong>{account?.displayName || (zh ? '住户' : 'Resident')}</strong><small>{localize("User ID · ")}{localize(profile?.userId ?? 'SYN-OPENSIM-001')}</small></div><em><i /> {localize(ready ? 'Data synced' : 'Loading data')}</em></div>
    </div>

    {localize(activePage === 'overview' && ready && <ImuScoreCard language={language} date={rows.filter(row=>row.date < getCurrentMotionDate()).at(-1)?.date || `${month}-01`} />)}

    <div className="report-toolbar"><div className="report-range"><span className="calendar-icon" aria-hidden="true"><svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><rect x="3.5" y="5" width="17" height="15.5" rx="2.5" /><path d="M8 3.5v3.5M16 3.5v3.5M3.5 10h17" /></svg></span><input type="month" className="month-select" aria-label={localize("Reporting month")} value={month} onChange={(event) => { if (event.target.value) setMonth(event.target.value) }} /><span className="range-label">{localize("Monthly")}</span></div><div className="report-actions"><span className="motion-record-count">{localize(ready ? `${summary.generatedRecords.toLocaleString()} one-minute windows` : 'Preparing data')}</span><button type="button" className="btn export-report-btn" onClick={() => window.print()}>{localize("Export report")}</button><button type="button" className="icon-btn" title={localize("Reload generated IMU data")} onClick={loadReport}>↻</button></div></div>

    <div className={activePage === 'overview' ? '' : 'report-page-hidden'}>{localize(ready ? <MotionDashboard report={report} language={language} /> : <div className="motion-loading">{localize(loadError ?? 'Loading generated IMU data…')}</div>)}</div>

    <section className={`motion-report-section safety-section${activePage === 'safety' ? '' : ' report-page-hidden'}`} id="motion-safety-events">
      <div className="section-head report-section-head safety-section-head"><div><span className="eyebrow">{localize("Safety monitoring")}</span><h3>{localize(zh ? '安全事件' : 'Safety events')}</h3><p className="section-subtitle">{localize(zh ? '先查看整体风险概况，再检查最近的运动事件。这里的事件是风险信号，不代表已确认跌倒。' : 'Start with the overall risk picture, then review recent elevated motion events. These are risk signals, not confirmed falls.')}</p></div><div className="safety-latest-event">{localize(safetySummary.latestEvent ? <><span>{localize("Latest event")}</span><strong>{localize(eventDateTimeLabel(safetySummary.latestEvent.timestamp, language))}</strong><small>{localize(eventLocationLabel(safetySummary.latestEvent.location))}</small></> : <span>{localize("No events recorded")}</span>)}</div></div>

      <div className="safety-summary-grid"><SafetyStatCard label={zh ? '事件总数' : 'Total events'} value={ready ? safetySummary.total : '—'} detail="All analysed windows" tone="total" icon="∑" /><SafetyStatCard label={zh ? '高风险' : 'High risk'} value={ready ? safetySummary.counts.high : '—'} detail="Review first" tone="high" icon="!" /><SafetyStatCard label={zh ? '中等风险' : 'Moderate risk'} value={ready ? safetySummary.counts.moderate : '—'} detail="Review when needed" tone="moderate" icon="△" /><SafetyStatCard label={zh ? '低风险' : 'Low risk'} value={ready ? safetySummary.counts.low : '—'} detail="Low review priority" tone="low" icon="✓" /><SafetyStatCard label={zh ? '最常见位置' : 'Most frequent location'} value={ready ? safetySummary.mostFrequentLocation : '—'} detail="Across recorded events" tone="location" icon="⌖" /></div>

      <div className="safety-visuals"><SafetyTrendChart days={safetyTrendDays} language={language} /><RiskDistribution counts={safetySummary.counts} language={language} /></div>

      <div className="section-head report-section-head safety-events-head"><div><span className="eyebrow">{localize("Recent safety events")}</span><h3>{localize(showAllEvents ? 'All analysed events' : 'Latest event windows')}</h3></div><button type="button" className="link-btn" onClick={() => setShowAllEvents((value) => !value)}>{localize(showAllEvents ? 'Show recent only' : `View all ${safetySummary.total} events`)}</button></div>
      <div className="report-table-wrap safety-events-table-wrap"><div className="table-scroll"><table className="report-table safety-events-table"><thead><tr><th>{localize("Date & time")}</th><th>{localize("Location")}</th><th>{localize("Event")}</th><th>{localize("Risk")}</th></tr></thead><tbody>
        {localize(ready && sortedSafetyEvents.length ? (showAllEvents ? sortedSafetyEvents : sortedSafetyEvents.slice(0, RECENT_EVENT_LIMIT)).map((event) => <tr key={event.id} className={String(event.severity || 'low').toLowerCase()}><td className="event-datetime">{localize(eventDateTimeLabel(event.timestamp, language))}</td><td><span className={`location-badge${eventLocationLabel(event.location) === 'Unknown' ? ' unknown' : ''}`}>{localize(eventLocationLabel(event.location))}</span></td><td className="event-type">{localize(eventTypeLabel(event))}</td><td><span className={`fall-risk-badge ${String(event.severity || 'Low').toLowerCase()}`}>{localize(event.severity)} · {localize(event.riskScore)}/100</span></td></tr>) : <tr><td colSpan="4" className="fall-events-loading">{localize(loading ? 'Loading safety event analysis…' : 'No safety events recorded.')}</td></tr>)}
      </tbody></table></div><div className="table-footnote"><span>{localize(showAllEvents ? `Showing all ${safetySummary.total} analysed events` : `Showing ${Math.min(RECENT_EVENT_LIMIT, safetySummary.total)} of ${safetySummary.total} events`)}</span><span>{localize("High-risk rows are marked with a red edge")}</span></div></div>
    </section>

    <section className={`motion-report-section movement-summary-section${activePage === 'daily' ? '' : ' report-page-hidden'}`} id="motion-daily-activity">
      <div className="section-head report-section-head movement-section-head"><div><span className="eyebrow">{localize("Daily movement")}</span><h3>{localize("Daily Movement Summary")}</h3><p className="section-subtitle">{localize("All ")}{localize(movementRows.length)}{localize(" days · Loaded from MySQL · ")}{localize(summary?.baselineStatus === 'ready' ? `Baseline ready (${summary.baselineMonth}, ${summary.baselineValidDays} days)` : 'Baseline pending')}</p></div><div className="movement-summary-actions"><button type="button" className="btn" onClick={() => downloadMotionCsv(movementRows)} disabled={!movementRows.length}>{localize("Export CSV")}</button></div></div>

      <div className="report-table-wrap movement-table-wrap"><div className="table-scroll"><table className="report-table movement-table"><thead><tr><th>{localize("Date")}</th><th>{localize("Steps")}</th><th>{localize("Walking")}</th><th>{localize("Active")}</th><th>{localize("Stride Variability")}</th><th>{localize("Coverage")}</th><th>{localize("Status")}</th></tr></thead><tbody>
        {localize(movementPageRows.map((row) => {
          const selected = selectedMotionDate === row.date
          const coverageStatus = row.completenessPercent >= 95 ? { label: 'Complete', tone: 'normal' } : { label: 'Review coverage', tone: 'warning' }
          const dayComparison = motionBaseline?.status === 'ready' ? 'Baseline compared' : 'Baseline pending'
          return (
            <Fragment key={row.date}>
              <tr className={selected ? 'selected-row' : ''} onClick={() => setSelectedMotionDate(selected ? null : row.date)} tabIndex="0" onKeyDown={(event) => { if (event.key === 'Enter' || event.key === ' ') setSelectedMotionDate(selected ? null : row.date) }}>
                <td className="date-cell">{localize(tableDateLabel(row.date, language))}</td>
                <td><strong className="steps-value">{localize(formatSteps(row.steps))}</strong></td>
                <td>{localize(motionDuration(row.walkingTimeMin))}</td>
                <td>{localize(motionDuration(row.activeTimeMin))}</td>
                <td>{localize(Math.round(row.avgCadence))}{localize(" spm")}</td>
                <td><div className="coverage-cell"><span>{localize(row.completenessPercent.toFixed(1))}%</span><span className="coverage-bar"><i style={{ width: `${Math.min(100, row.completenessPercent)}%` }} /></span></div></td>
                <td><div className="movement-status-cell"><span className={`movement-status ${coverageStatus.tone}`}>{localize(coverageStatus.label)}</span><small>{localize(dayComparison)}</small></div></td>
              </tr>
              {localize(selected ? (
                <tr className="movement-detail-row" onClick={(event) => event.stopPropagation()}>
                  <td colSpan="7">
                    <MotionBaselineDetails day={row} baseline={motionBaseline} language={language} baselineMessage={baselineMessage} />
                  </td>
                </tr>
              ) : null)}
            </Fragment>
          )
        }))}
        {localize(!movementPageRows.length ? <tr><td colSpan="7" className="fall-events-loading">{localize(loading ? 'Loading daily movement records…' : 'No movement records available.')}</td></tr> : null)}
      </tbody></table></div><div className="movement-pagination"><span>{localize("Showing ")}{localize(movementRows.length ? movementPage * MOVEMENT_PAGE_SIZE + 1 : 0)}–{localize(Math.min((movementPage + 1) * MOVEMENT_PAGE_SIZE, movementRows.length))}{localize(" of ")}{localize(movementRows.length)}{localize(" days")}</span><div><button type="button" disabled={movementPage === 0} onClick={() => setMovementPage((value) => value - 1)}>{localize("Previous")}</button><b>{localize(movementPage + 1)} / {localize(movementPageCount)}</b><button type="button" disabled={movementPage >= movementPageCount - 1} onClick={() => setMovementPage((value) => value + 1)}>{localize("Next")}</button></div></div></div>
    </section>
    <section className={`motion-report-section report-trends-page${activePage === 'trends' ? '' : ' report-page-hidden'}`} id="motion-30-day-trends">
      <div className="section-head report-section-head"><div><span className="eyebrow">{localize("Movement trends")}</span><h3>{localize("30-day movement trends")}</h3><p className="section-subtitle">{localize("Explore one daily movement metric at a time across the full reporting period.")}</p></div></div>
      {localize(ready ? <TrendChart rows={rows} baseline={report?.baseline} language={language} /> : <div className="motion-loading">{localize(loadError ?? 'Loading generated IMU data…')}</div>)}

    </section>
    <p className="report-disclaimer">{localize(zh ? '本页从 MySQL 加载可复现的合成 IMU 数据与上月个人基线对比。这些数值不应被解释为真实用户数据、诊断结果或临床风险分类。' : 'This page loads reproducible synthetic IMU data and previous-month personal baseline comparisons from MySQL. Values are not real-user measurements, diagnoses, or clinical risk classifications.')}</p>
  </section>
}
