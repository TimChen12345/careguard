
import { useTranslation } from './LocaleContext'
import { useEffect, useMemo, useState } from 'react'
import {
  ACTIVITY_COLORS,
  TREND_OPTIONS,
  compareMotionDay,
  formatMotionBaselineDelta,
  pickOverviewMotionDay,
} from '../data/motionData'
import {
  loadMotionOverviewEnrichment,
  strideCardForDay,
  swayCardForDay,
  turningStabilityCardForDay,
} from '../data/motionOverviewMetrics'
import { inactivityCardForDay } from '../data/inactivityDisplay'

const ACTIVITY_LABELS = {
  rest: ['Rest', '休息'],
  sleep: ['Night sleep', '夜间睡眠'],
  lying: ['Lying / resting', '躺卧 / 休息'],
  sitting: ['Sitting', '坐姿'],
  standing: ['Standing', '站立'],
  walking: ['Walking', '行走'],
  turning: ['Turning', '转身'],
  household_activity: ['Household activity', '家务活动'],
  outdoor_walking: ['Outdoor walking', '户外行走'],
  sit_to_stand: ['Sit to stand', '坐到站'],
  stand_to_sit: ['Stand to sit', '站到坐'],
  fast_walking: ['Fast walking', '快速行走'],
  slow_walking: ['Slow walking', '慢速行走'],
  bending: ['Bending', '弯腰'],
  getting_out_of_bed: ['Getting out of bed', '起床'],
  going_to_bed: ['Going to bed', '上床'],
  other: ['Other', '其他'],
}

function activityLabel(activity, zh) {
  return ACTIVITY_LABELS[activity]?.[zh ? 1 : 0] ?? activity.replaceAll('_', ' ')
}

function formatDate(date, zh = false) {
  return new Date(`${date}T00:00:00Z`).toLocaleDateString(zh ? 'zh-CN' : 'en-AU', { year: 'numeric', month: 'short', day: 'numeric', timeZone: 'UTC' })
}

function formatTime(minutes) {
  const hour = Math.floor(minutes / 60) % 24
  const minute = Math.round(minutes % 60)
  return `${String(hour).padStart(2, '0')}:${String(minute).padStart(2, '0')}`
}

function formatMinutes(value) {
  const rounded = Math.max(0, Math.round(Number(value) || 0))
  return `${Math.floor(rounded / 60)}h ${String(rounded % 60).padStart(2, '0')}m`
}

function formatNumber(value) {
  return Math.round(Number(value) || 0).toLocaleString()
}

function centeredTooltipStyle(index, count) {
  const left = ((index + 0.5) / Math.max(count, 1)) * 100
  const transform = index <= 1 ? 'translateX(0)' : index >= count - 2 ? 'translateX(-100%)' : 'translateX(-50%)'
  return { left: `${left}%`, transform }
}

function timelineTooltipStyle(segment) {
  const midpoint = segment.startMinute + segment.durationMin / 2
  const left = Math.max(7, Math.min(93, (midpoint / 1440) * 100))
  const transform = left <= 12 ? 'translateX(0)' : left >= 88 ? 'translateX(-100%)' : 'translateX(-50%)'
  return { left: `${left}%`, transform }
}

function dayScopeLabel(date, zh) {
  return `${zh ? '数据日期' : 'Data date'} · ${formatDate(date, zh)}`
}

function MetricCard({ icon, label, value, unit, detail, tone, simulation = false }) {
  const localize = useTranslation()

  return <article className={`summary-card motion-kpi-card ${tone}`}>
    <div className="motion-kpi-icon">{localize(icon)}</div>
    <div className="s-lbl">{localize(label)}{localize(simulation ? <span className="motion-kpi-sim-badge">{localize('Simulation')}</span> : null)}</div>
    <div className="s-val">{localize(value)}{localize(unit ? <span className="unit">{localize(unit)}</span> : null)}</div>
    <div className="motion-kpi-detail"><span className="dot" />{localize(detail)}</div>
  </article>
}

function MetricSection({ day, baseline, language, enrichment, enrichmentStatus }) {
  const localize = useTranslation(language)

  const zh = language === 'zh'
  const comparison = compareMotionDay(day, baseline)
  const ready = baseline?.status === 'ready'
  const inactivity = inactivityCardForDay(enrichment, day.date, {
    status: enrichmentStatus,
    zh,
  })
  const stride = strideCardForDay(enrichment, day, zh)
  const turningStability = turningStabilityCardForDay(enrichment, day, zh)
  const sway = swayCardForDay(enrichment, zh)
  const loadingSupport = enrichmentStatus === 'loading'
    ? (zh ? '正在加载支持信息…' : 'Loading support…')
    : null

  const metrics = [
    { icon: '↗', label: zh ? '每日步数' : 'Daily steps', value: formatNumber(day.steps), unit: zh ? '步' : 'steps', tone: 'steps', field: 'steps', useBaseline: true },
    { icon: '◒', label: zh ? '行走时间' : 'Walking time', value: formatMinutes(day.walkingTimeMin), tone: 'walking', field: 'walkingTimeMin', useBaseline: true },
    { icon: '◉', label: zh ? '活动时间' : 'Active time', value: formatMinutes(day.activeTimeMin), tone: 'active', field: 'activeTimeMin', useBaseline: true },
    {
      icon: '◌',
      label: zh ? '最长连续不活动' : 'Longest inactive period',
      value: inactivity.value,
      unit: inactivity.unit,
      tone: 'sedentary',
      detail: inactivity.detail,
      simulation: inactivity.simulation,
      useBaseline: false,
    },
    {
      icon: '≈',
      label: zh ? '步态变异' : 'Stride Variability',
      value: stride.value,
      unit: stride.unit,
      tone: 'cadence',
      detail: loadingSupport || stride.detail,
      simulation: stride.simulation,
      useBaseline: false,
    },
    { icon: '↑', label: zh ? '坐到站' : 'Sit-to-stand', value: day.sitToStand, unit: zh ? '次' : 'times', tone: 'transition', field: 'sitToStand', useBaseline: true },
    {
      icon: '↻',
      label: zh ? '转身稳定性' : 'Turning stability',
      value: turningStability.value,
      unit: turningStability.unit,
      tone: 'turns',
      detail: loadingSupport || turningStability.detail,
      simulation: turningStability.simulation,
      useBaseline: false,
    },
    {
      icon: '✦',
      label: zh ? '姿势晃动' : 'Postural sway',
      value: sway.value,
      unit: sway.unit,
      tone: 'intensity',
      detail: loadingSupport || sway.detail,
      simulation: sway.simulation,
      useBaseline: false,
    },
  ]
  const baselineNote = !baseline
    ? (zh ? '正在加载上月基线…' : 'Loading previous-month baseline…')
    : baseline.status === 'ready'
      ? (zh
        ? `基线已建立：基于 ${baseline.month} 的 ${baseline.validDays} 个有效记录日。步态 / 姿势晃动 / 转身稳定性为独立演示数据。`
        : `Baseline ready: based on ${baseline.validDays} valid days from ${baseline.month}. Stride Variability, postural sway, and turning stability use labelled simulation datasets.`)
      : baseline.status === 'missing_previous_month'
        ? (zh ? `${baseline.month} 上月数据缺失，暂不进行对比。` : `Previous month data is missing (${baseline.month}). Comparison is unavailable.`)
        : (zh
          ? `${baseline.month} 只有 ${baseline.validDays} 个有效记录日，至少需要 ${baseline.minimumDays} 天。`
          : `${baseline.month} has only ${baseline.validDays} valid days. At least ${baseline.minimumDays} are required.`)

  return <>
    <div className="section-head motion-section-head"><div><span className="eyebrow">{localize(zh ? '当日核心指标' : 'Daily core metrics')}</span><h3>{localize(zh ? '上一完整日的活动结果' : 'Last completed day')}</h3></div><span className="baseline-note">{localize(formatDate(day.date, zh))}</span></div>
    <div className="summary-grid motion-kpi-grid">
      {localize(metrics.map((metric) => (
        <MetricCard
          key={metric.label}
          icon={metric.icon}
          label={metric.label}
          value={metric.value}
          unit={metric.unit}
          tone={metric.tone}
          simulation={metric.simulation}
          detail={
            metric.useBaseline
              ? (ready ? formatMotionBaselineDelta(comparison, metric.field, zh) : (zh ? 'Baseline 未就绪' : 'Baseline pending'))
              : metric.detail
          }
        />
      )))}
    </div>
    <div className="motion-baseline-note"><span className="summary-pulse" /><span>{localize(baselineNote)}</span></div>
  </>
}

function Timeline({ day, language }) {
  const localize = useTranslation(language)

  const zh = language === 'zh'
  const [activeIndex, setActiveIndex] = useState(null)
  const activeSegment = activeIndex === null ? null : day.timeline[activeIndex]
  return <section className="motion-dashboard-card motion-timeline-card">
    <div className="motion-card-head"><div><span className="eyebrow">{localize(zh ? '24 小时活动时间线' : '24-hour activity timeline')}</span><h3>{localize(zh ? '一天中什么时候活动、什么时候休息' : 'Activity & rest across the day')}</h3><p className="motion-card-note">{localize(zh ? '单日视图，不是 30 天平均' : 'Single-day view · not a 30-day average')}</p></div><div className="motion-card-meta"><span className="motion-day-badge">{localize(dayScopeLabel(day.date, zh))}</span><span className="chart-hint">00:00–24:00 · {localize(zh ? '北京时间' : 'Beijing time (UTC+8)')}</span></div></div>
    <div className="timeline-axis"><span>00:00</span><span>06:00</span><span>12:00</span><span>18:00</span><span>24:00</span></div>
    <div className="timeline-chart-wrap" onMouseLeave={() => setActiveIndex(null)}>
      <div className="motion-timeline-track" role="img" aria-label={localize(zh ? '24 小时活动时间线' : '24-hour activity timeline')}>
        {localize(day.timeline.map((segment, index) => <div key={`${segment.activity}-${segment.startMinute}-${index}`} className={`motion-timeline-segment${activeIndex === index ? ' active' : ''}`} style={{ width: `${Math.max((segment.durationMin / 1440) * 100, 0.08)}%`, background: ACTIVITY_COLORS[segment.activity] ?? ACTIVITY_COLORS.other }} title={localize(`${activityLabel(segment.activity, zh)} · ${formatTime(segment.startMinute)}–${formatTime(segment.endMinute)}`)} onMouseEnter={() => setActiveIndex(index)} onFocus={() => setActiveIndex(index)} tabIndex="0" role="button" aria-label={localize(`${activityLabel(segment.activity, zh)} ${formatTime(segment.startMinute)}–${formatTime(segment.endMinute)}`)} />))}
      </div>
      {localize(activeSegment ? <div className="motion-chart-tooltip timeline-chart-tooltip" style={timelineTooltipStyle(activeSegment)} role="status">
        <b>{localize(activityLabel(activeSegment.activity, zh))}</b>
        <span>{localize(zh ? '时间' : 'Time')}<strong>{localize(formatTime(activeSegment.startMinute))}–{localize(formatTime(activeSegment.endMinute))}</strong></span>
        <span>{localize(zh ? '持续' : 'Duration')}<strong>{localize(formatMinutes(activeSegment.durationMin))}</strong></span>
      </div> : null)}
    </div>
    <div className="motion-activity-legend">
      {localize(Object.keys(ACTIVITY_COLORS).filter((activity) => day.timeline.some((segment) => segment.activity === activity)).map((activity) => <span key={activity}><i style={{ background: ACTIVITY_COLORS[activity] }} />{localize(activityLabel(activity, zh))}</span>))}
    </div>
    <div className="timeline-summary"><span>{localize(zh ? '最长不活动时段' : 'Prolonged inactive periods')} <b>{localize(day.prolongedInactivePeriods)}</b></span><span>{localize(zh ? '行走片段' : 'Walking episodes')} <b>{localize(day.walkingEpisodes)}</b></span><span>{localize(zh ? '记录完整率' : 'Coverage')} <b>{localize(day.completenessPercent.toFixed(1))}%</b></span></div>
  </section>
}

function ActivityComposition({ day, language }) {
  const localize = useTranslation(language)

  const zh = language === 'zh'
  const [activeIndex, setActiveIndex] = useState(null)
  const restMinutes = Number(day.restTimeMin || 0) + Number(day.sleepTimeMin || 0)
  const fields = [
    ['rest', restMinutes], ['sitting', day.sittingTimeMin], ['lying', day.lyingTimeMin], ['walking', Math.max(0, day.walkingTimeMin - day.outdoorWalkingTimeMin)],
    ['standing', day.standingTimeMin], ['household_activity', day.householdTimeMin], ['outdoor_walking', day.outdoorWalkingTimeMin], ['other', day.otherTimeMin],
  ]
  const total = fields.reduce((sum, [, value]) => sum + Number(value || 0), 0) || 1
  const activeField = activeIndex === null ? null : fields[activeIndex]
  return <section className="motion-dashboard-card composition-card">
    <div className="motion-card-head"><div><span className="eyebrow">{localize(zh ? '每日活动组成' : 'Daily activity composition')}</span><h3>{localize(zh ? '当天时间分配' : 'How the day was distributed')}</h3><p className="motion-card-note">{localize(zh ? '单日活动构成，不是月度平均' : 'Daily composition · not a monthly average')}</p></div><div className="motion-card-meta"><span className="motion-day-badge">{localize(dayScopeLabel(day.date, zh))}</span><span className="chart-hint">{localize(formatMinutes(total))} {localize(zh ? '已分类' : 'classified')}</span></div></div>
    <div className="composition-chart-wrap" onMouseLeave={() => setActiveIndex(null)}>
      <div className="composition-track" role="img" aria-label={localize(zh ? '每日活动组成' : 'Daily activity composition')}>{localize(fields.map(([activity, value], index) => <div key={activity} className={activeIndex === index ? 'active' : ''} style={{ width: `${(value / total) * 100}%`, background: ACTIVITY_COLORS[activity] ?? '#b9c3d0' }} title={localize(`${activityLabel(activity, zh)} ${formatMinutes(value)}`)} onMouseEnter={() => setActiveIndex(index)} onFocus={() => setActiveIndex(index)} tabIndex="0" role="button" aria-label={localize(`${activityLabel(activity, zh)} ${formatMinutes(value)}`)} />))}</div>
      {localize(activeField ? <div className="motion-chart-tooltip composition-chart-tooltip" style={centeredTooltipStyle(activeIndex, fields.length)} role="status">
        <b>{localize(activityLabel(activeField[0], zh))}</b>
        <span>{localize(zh ? '时长' : 'Duration')}<strong>{localize(formatMinutes(activeField[1]))}</strong></span>
        <span>{localize(zh ? '占比' : 'Share')}<strong>{localize(Math.round((activeField[1] / total) * 100))}%</strong></span>
      </div> : null)}
    </div>
    <div className="composition-list">{localize(fields.map(([activity, value]) => <div key={activity} className="composition-row"><span><i style={{ background: ACTIVITY_COLORS[activity] ?? '#b9c3d0' }} />{localize(activityLabel(activity, zh))}</span><strong>{localize(formatMinutes(value))}</strong><small>{localize(Math.round((value / total) * 100))}%</small></div>))}</div>
  </section>
}

export function TrendChart({ rows, baseline, language }) {
  const localize = useTranslation(language)

  const zh = language === 'zh'
  const [field, setField] = useState(TREND_OPTIONS[0].field)
  const [activeIndex, setActiveIndex] = useState(null)
  const option = TREND_OPTIONS.find((item) => item.field === field) ?? TREND_OPTIONS[0]
  const turningBaseline = rows.find((row) => Number.isFinite(Number(row.turningStabilityBaselineScore)))
    ?.turningStabilityBaselineScore
  const baselineMean = option.field === 'turningStabilityScore'
    ? (Number.isFinite(Number(turningBaseline)) ? Number(turningBaseline) : null)
    : (baseline?.status === 'ready' ? Number(baseline.metrics?.[option.field]?.mean) : null)
  const chart = useMemo(() => {
    const values = rows.map((row) => {
      const raw = row[option.field]
      if (raw == null || raw === '') return null
      const number = Number(raw)
      return Number.isFinite(number) ? number : null
    })
    const numeric = values.filter((value) => value != null)
    const max = Math.max(...(numeric.length ? numeric : [0]), Number.isFinite(baselineMean) ? baselineMean : 0, 1)
    const min = Math.min(...(numeric.length ? numeric : [0]), Number.isFinite(baselineMean) ? baselineMean : 0, 0)
    const padding = Math.max((max - min) * 0.14, 1)
    const low = Math.max(0, min - padding)
    const high = max + padding
    const points = values.map((value, index) => {
      const x = 40 + (index / Math.max(values.length - 1, 1)) * 680
      const plotted = value == null ? null : value
      const y = plotted == null
        ? null
        : 184 - ((plotted - low) / Math.max(high - low, 1)) * 144
      return { x, y, value: plotted, row: rows[index] }
    })
    const baselineY = Number.isFinite(baselineMean)
      ? 184 - ((baselineMean - low) / Math.max(high - low, 1)) * 144
      : null
    return { points, low, high, baselineY }
  }, [option, rows, baselineMean])
  const polyline = chart.points
    .filter((point) => point.y != null)
    .map((point) => `${point.x},${point.y}`)
    .join(' ')
  const activePoint = activeIndex === null ? null : chart.points[activeIndex]
  return <section className="motion-dashboard-card motion-trend-card">
    <div className="motion-card-head trend-card-head"><div><span className="eyebrow">{localize(zh ? '30 天趋势' : '30-day trend')}</span><h3>{localize(zh ? '每日活动指标变化' : 'Daily movement metrics')}</h3><p>{localize(zh ? '下拉选择一个指标；虚线为上月个人基线均值。' : 'Select one metric. The dashed line is the previous-month personal baseline mean.')}</p></div><label className="trend-select-label"><span>{localize(zh ? '指标' : 'Metric')}</span><select value={field} onChange={(event) => setField(event.target.value)} aria-label={localize(zh ? '选择趋势指标' : 'Select trend metric')}>{localize(TREND_OPTIONS.map((item) => <option key={item.field} value={item.field}>{localize(item.label)}</option>))}</select></label></div>
    <div className="trend-legend"><span><i className="trend-line-key" />{localize(zh ? '每日数值' : 'Daily value')}</span><span className="trend-baseline-key">{localize(baseline?.status === 'ready' ? (zh ? `上月基线 (${baseline.month})` : `Prev-month baseline (${baseline.month})`) : (zh ? 'Baseline 未就绪' : 'Baseline not ready'))}</span></div>
    <div className="motion-trend-plot"><div className="motion-trend-svg-wrap" onMouseLeave={() => setActiveIndex(null)}>
      <svg viewBox="0 0 760 220" role="img" aria-label={localize(`${option.label} ${zh ? '30 天趋势' : '30-day trend'}`)} preserveAspectRatio="none">
        {localize([40, 88, 136, 184].map((y) => <line key={y} x1="40" x2="720" y1={y} y2={y} className="motion-trend-grid-line" />))}
        {localize(chart.baselineY != null ? <line x1="40" x2="720" y1={chart.baselineY} y2={chart.baselineY} className="motion-trend-baseline-line" /> : null)}
        <polyline points={polyline} className="motion-trend-polyline" />
        {localize(activePoint ? <line x1={activePoint.x} y1="18" x2={activePoint.x} y2="196" className="motion-trend-crosshair" /> : null)}
        {localize(chart.points.map((point, index) => (
          point.y == null ? null : (
            <circle key={rows[index].date} cx={point.x} cy={point.y} r={activeIndex === index ? '5' : '3.1'} className="motion-trend-dot">
              <title>{localize(formatDate(point.row.date, zh))}: {localize(option.format(point.value))}</title>
            </circle>
          )
        )))}
      </svg>
      <div className="trend-hover-grid">{localize(rows.map((row, index) => <div key={row.date} className={activeIndex === index ? 'active' : ''} onMouseEnter={() => setActiveIndex(index)} onFocus={() => setActiveIndex(index)} onBlur={() => setActiveIndex(null)} tabIndex="0" role="button" aria-label={localize(`${formatDate(row.date, zh)}: ${option.format(row[option.field])}`)} />))}</div>
      {localize(activePoint ? <div className="motion-chart-tooltip trend-chart-tooltip" style={{ left: `${(activePoint.x / 760) * 100}%`, transform: activeIndex <= 1 ? 'translateX(0)' : activeIndex >= rows.length - 2 ? 'translateX(-100%)' : 'translateX(-50%)' }} role="status">
        <b>{localize(formatDate(activePoint.row.date, zh))}</b>
        <span>{localize(option.label)}<strong>{localize(option.format(activePoint.value))}</strong></span>
        {localize(Number.isFinite(baselineMean) ? <span>{localize(zh ? '上月基线' : 'Baseline')}<strong>{localize(option.format(baselineMean))}</strong></span> : null)}
      </div> : null)}
    </div><div className="trend-y-labels"><span>{localize(option.format(chart.high))}</span><span>{localize(option.format((chart.high + chart.low) / 2))}</span><span>{localize(option.format(chart.low))}</span></div></div>
    <div className="motion-chart-days"><span>{localize(rows[0]?.date)}</span><span>{localize(rows[Math.floor(rows.length / 2)]?.date)}</span><span>{localize(rows.at(-1)?.date)}</span></div>
    <div className="trend-footnote">{localize(baseline?.status === 'ready' ? (zh ? `虚线为 ${baseline.month} 个人基线均值（${baseline.validDays} 天）。` : `Dashed line is the ${baseline.month} personal baseline mean (${baseline.validDays} days).`) : (zh ? '上月基线尚未就绪。' : 'Previous-month baseline is not ready yet.'))}</div>
  </section>
}

export function MotionDashboard({ report, language = 'en' }) {
  const localize = useTranslation(language)

  const rows = report?.rows ?? []
  // Prefer yesterday (last completed Beijing day), not the in-progress current day.
  const selectedDay = pickOverviewMotionDay(rows)
  const [enrichment, setEnrichment] = useState(null)
  const [enrichmentStatus, setEnrichmentStatus] = useState('loading')

  const enrichmentKey = [
    report?.summary?.profile?.userId,
    report?.rows?.[0]?.date,
    selectedDay?.date,
    report?.rows?.length,
  ].join('|')

  useEffect(() => {
    if (!report?.rows?.length) {
      setEnrichment(null)
      setEnrichmentStatus('empty')
      return undefined
    }

    let cancelled = false
    setEnrichmentStatus('loading')
    loadMotionOverviewEnrichment(report)
      .then((next) => {
        if (cancelled) return
        setEnrichment(next)
        setEnrichmentStatus('ready')
      })
      .catch(() => {
        if (cancelled) return
        console.error('Failed to load motion overview enrichment')
        setEnrichment({ inactivity: null, turning: null, sway: null, stride: null, errors: { inactivity: true } })
        setEnrichmentStatus('error')
      })

    return () => {
      cancelled = true
    }
  }, [enrichmentKey, report])

  if (!rows.length) return <div className="motion-loading">{localize("Loading generated IMU data…")}</div>
  if (!selectedDay) {
    return <div className="motion-loading">{localize("Waiting for a completed day (yesterday) before overview metrics are shown…")}</div>
  }
  return <div className="motion-dashboard">
    <MetricSection
      day={selectedDay}
      baseline={report?.baseline}
      language={language}
      enrichment={enrichment}
      enrichmentStatus={enrichmentStatus}
    />
    <div className="motion-dashboard-grid"><Timeline day={selectedDay} language={language} /><ActivityComposition day={selectedDay} language={language} /></div>
  </div>
}
