'use client'

import { useTranslation } from './LocaleContext'
import { reportDateKey } from '../utils/reportTime.mjs'
import { Fragment, useEffect, useMemo, useState } from 'react'
import { buildBlanketReport, loadMonthlySleepData, getPreviousMonth, buildSleepBaseline, compareSleepDay, compareSleepOverview, formatSleepBaselineDelta } from '../data/reportData'
import { ReportCharts } from './ReportCharts'
import { LanguageToggle } from './LanguageToggle'

const PAGE_SIZE = 8

const sleepComparisonFields = [
  ['sleep_duration_min', 'Sleep duration', '睡眠时长', 'min', '分钟'],
  ['sleep_score', 'Sleep score', '睡眠评分', 'points', '分'],
  ['sleep_efficiency', 'Sleep efficiency', '睡眠效率', '%', '%'],
  ['avg_heart_rate', 'Average heart rate', '平均心率', 'bpm', '次/分钟'],
  ['avg_respiratory_rate', 'Average respiratory rate', '平均呼吸率', 'br/min', '次/分钟'],
  ['bed_exit_count', 'Bed exits', '离床次数', 'events', '次'],
  ['apnea_count', 'Apnea-related events', '呼吸暂停相关事件', 'events', '次'],
]

function SleepBaselineDetails({ record, baseline, language, baselineMessage }) {
  const localize = useTranslation(language)

  const zh = language === 'zh'
  const comparison = compareSleepDay(record, baseline)

  if (!comparison) {
    const message = baseline?.status === 'ready'
      ? (zh ? '当天缺少可用于对比的有效睡眠记录。' : 'A valid sleep record is unavailable for this day.')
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
        {localize(sleepComparisonFields.map(([field, label, chineseLabel, unit, chineseUnit]) => {
          const item = comparison[field]
          if (!item) return null

          const displayUnit = zh ? chineseUnit : unit
          const changeUnit = field === 'sleep_efficiency' ? (zh ? '个百分点' : 'pp') : displayUnit
          const meta = {
            sleep_duration_min: ['Duration', '◷', 'teal'],
            sleep_score: ['Score', '✦', 'violet'],
            sleep_efficiency: ['Efficiency', '↗', 'blue'],
            avg_heart_rate: ['Heart rate', '♥', 'rose'],
            avg_respiratory_rate: ['Respiratory rate', '≈', 'amber'],
            bed_exit_count: ['Bed exits', '↗', 'sky'],
            apnea_count: ['Apnea events', '•', 'orange']
          }[field]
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
            changeText = zh ? `上月该指标只有 ${item.validDays} 天有效数据，至少需要 7 天。` : `Only ${item.validDays} valid baseline days; at least 7 are required.`
          } else {
            const sign = item.change > 0 ? '+' : ''
            changeText = `${sign}${item.change} ${changeUnit}`

            if (field !== 'sleep_efficiency') {
              if (item.percent === null) {
                changeText += zh ? '（基线为 0，不计算百分比）' : ' (baseline is 0; percentage unavailable)'
              } else {
                const percentSign = item.percent > 0 ? '+' : ''
                changeText += ` (${percentSign}${item.percent}%)`
              }
            }
          }

          const changeTone = item.status !== 'ready' ? 'muted' : item.change > 0 ? 'up' : item.change < 0 ? 'down' : 'flat'

          return (
            <article key={field} className={`comparison-card comparison-card-${meta[2]} ${item.status !== 'ready' ? 'is-muted' : ''}`}>
              <div className="comparison-card-head">
                <span className="comparison-card-title"><i aria-hidden="true">{localize(meta[1])}</i>{localize(zh ? chineseLabel : label)}</span>
                <span className="comparison-card-type">{localize(meta[0])}</span>
              </div>

              <div className="comparison-values">
                <div>
                  <small>{localize(zh ? '当天' : 'Daily')}</small>
                  <strong>{localize(item.current ?? '—')}</strong>
                  <span>{localize(displayUnit)}</span>
                </div>
                <span className="comparison-vs">{localize("vs")}</span>
                <div className="baseline-value">
                  <small>{localize(zh ? '上月平均' : 'Baseline mean')}</small>
                  <strong>{localize(item.baseline ?? '—')}</strong>
                  <span>{localize(displayUnit)}</span>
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

function Trend({ tone = 'good', children }) {
  const localize = useTranslation()
 return <div className={`kpi-trend ${tone}`}>{localize(children)}</div> }

function sleepDeltaTone(item, higherIsAttention = false) {
  if (!item || item.status !== 'ready' || item.change == null) return 'stable'
  if (Math.abs(item.change) < 0.5) return 'stable'
  const worse = higherIsAttention ? item.change > 0 : item.change < 0
  return worse ? 'attention' : 'good'
}

function sortValue(row, key) {
  return key === 'date'
    ? row.date
    : key === 'duration'
      ? row.durationMin
      : key === 'efficiency'
        ? row.efficiencyValue
        : row[key]
}

function downloadCsv(rows) {
  const fields = [
    'Date',
    'Bedtime',
    'Wake-up',
    'Sleep duration',
    'Efficiency',
    'Score',
    'Heart rate',
    'Respiratory rate',
    'Bed exits',
    'Apneas',
    'AHI',
    'Status'
  ]

  const data = rows.map((r) => [
    r.date,
    r.bedtime,
    r.wakeup,
    r.duration,
    r.efficiency,
    r.score,
    r.avgHr,
    r.avgRr,
    r.bedExits ?? '',
    r.apneas,
    r.ahi,
    'Recorded'
  ].join(','))

  const url = URL.createObjectURL(
    new Blob(
      [[fields.join(','), ...data].join('\n')],
      { type: 'text/csv;charset=utf-8' }
    )
  )

  const link = document.createElement('a')
  link.href = url
  link.download = 'monthly-sleep-report.csv'
  link.click()
  URL.revokeObjectURL(url)
}

export function BlanketReport({ activePage = 'overview', language, onLanguageChange, initialMonth }) {
  const localize = useTranslation(language)

  const [month, setMonth] = useState(() => initialMonth || reportDateKey().slice(0,7))
  const [refreshKey, setRefreshKey] = useState(0)

  const [sort, setSort] = useState({
    key: 'date',
    direction: 'desc'
  })

  const [page, setPage] = useState(0)
  const [expanded, setExpanded] = useState(null)
  const [csvRows, setCsvRows] = useState([])
  const [previousRows, setPreviousRows] = useState([])
  const [deviceId, setDeviceId] = useState('')
  const [loadedMonth, setLoadedMonth] = useState('')
  const [lastUpdated, setLastUpdated] = useState(null)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState(null)
  const zh = language === 'zh'
  const waitingForData = loading || (!loadError && loadedMonth !== month)

  const currentRows = useMemo(() => {
    if (loadedMonth !== month || !deviceId) return []
    return csvRows.filter((row) => String(row.device_id) === deviceId)
  }, [csvRows, deviceId, loadedMonth, month])

  const { rows, summary } = useMemo(() => buildBlanketReport(month, currentRows), [month, currentRows])

  const baseline = useMemo(() => {
    if (loading || loadError || loadedMonth !== month || !deviceId) return null
    return buildSleepBaseline(month, previousRows, deviceId)
  }, [month, previousRows, deviceId, loadedMonth, loading, loadError])

  const overviewComparison = useMemo(
    () => compareSleepOverview(summary, baseline),
    [summary, baseline],
  )

  useEffect(() => {
    let cancelled = false

    async function loadData() {
      setLoading(true)
      setLoadError(null)
      setLoadedMonth('')
      setCsvRows([])
      setPreviousRows([])

      try {
        const previousMonth = getPreviousMonth(month)
        const [currentData, previousData] = await Promise.all([
          loadMonthlySleepData(month),
          loadMonthlySleepData(previousMonth),
        ])

        if (cancelled) return

        setCsvRows(currentData)
        setPreviousRows(previousData)

        const ids = [...currentData, ...previousData].map((row) => row.device_id)
        const devices = [...new Set(ids.filter((id) => id != null).map(String))]

        // Keep current device when still present; otherwise pick the first available.
        setDeviceId((current) => (current && devices.includes(current) ? current : (devices[0] || '')))
        setPage(0)
        setExpanded(null)
        setLastUpdated(new Date())
        setLoadedMonth(month)
      } catch (error) {
        if (cancelled) return
        console.error('Failed to load sleep data:', error)
        setCsvRows([])
        setPreviousRows([])
        setLoadError(error.message || 'Unable to load sleep data.')
      } finally {
        if (!cancelled) setLoading(false)
      }
    }

    loadData()
    return () => { cancelled = true }
  }, [month, refreshKey])

  const periodLabel = new Date(`${month}-01T00:00:00Z`).toLocaleDateString(zh ? 'zh-CN' : 'en-AU', { year: 'numeric', month: 'long', timeZone: 'UTC' })

  const sortedRows = useMemo(
    () =>
      [...rows].sort((a, b) => {
        const left = sortValue(a, sort.key)
        const right = sortValue(b, sort.key)

        const value =
          typeof left === 'string'
            ? left.localeCompare(right)
            : left - right

        return sort.direction === 'asc'
          ? value
          : -value
      }),
    [rows, sort]
  )

  const pageRows = sortedRows.slice(
    page * PAGE_SIZE,
    page * PAGE_SIZE + PAGE_SIZE
  )

  const pageCount = Math.max(
    1,
    Math.ceil(rows.length / PAGE_SIZE)
  )

  const selectMonth = (value) => {
    setMonth(value)
    setPage(0)
    setExpanded(null)
  }

  const changeSort = (key) => {
    setSort((current) => ({
      key,
      direction:
        current.key === key &&
        current.direction === 'desc'
          ? 'asc'
          : 'desc'
    }))

    setPage(0)
  }

  const sortMark = (key) =>
    sort.key === key
      ? sort.direction === 'desc'
        ? ' ↓'
        : ' ↑'
      : ''

  let baselineMessage = ''

  if (loadError) {
    baselineMessage = zh ? '基线数据加载失败，请重试。' : 'Could not load baseline data. Please retry.'
  } else if (waitingForData) {
    baselineMessage = zh ? '正在加载上月基线…' : 'Loading previous-month baseline…'
  } else if (!deviceId) {
    baselineMessage = zh ? '请选择设备；若没有可选设备，请先导入睡眠数据。' : 'Select a device. If none are available, import sleep data first.'
  } else if (baseline?.status === 'missing_previous_month') {
    baselineMessage = zh ? `${baseline.month} 上月数据缺失，暂不进行对比。` : `Previous month data is missing (${baseline.month}). Comparison is unavailable.`
  } else if (baseline?.status === 'insufficient_data') {
    baselineMessage = zh ? `${baseline.month} 只有 ${baseline.validDays} 个有效记录日，至少需要 7 天。` : `${baseline.month} has only ${baseline.validDays} valid days. At least 7 are required.`
  } else if (baseline?.status === 'ready') {
    baselineMessage = zh ? `基线已建立：基于 ${baseline.month} 的 ${baseline.validDays} 个有效记录日。` : `Baseline ready: based on ${baseline.validDays} valid days from ${baseline.month}.`
  }

  let summaryMessage = ''

  if (loadError) {
    summaryMessage = `Could not load sleep records: ${loadError}`
  } else if (waitingForData) {
    summaryMessage = 'Loading sleep records…'
  } else if (!deviceId) {
    summaryMessage = 'Select a device to view its sleep records.'
  } else if (summary.recordedNights === 0) {
    summaryMessage = 'No sleep records are available for this device in the selected month.'
  } else {
    summaryMessage = `${summary.recordedNights} recorded nights are available for this device. Review the nightly records and sleep metrics below.`
  }

  const dataStatus = loadError ? 'Load failed' : waitingForData ? 'Loading…' : !deviceId ? 'Select device' : rows.length ? 'Records loaded' : 'No current-month records'
  const exportDisabled = waitingForData || !!loadError || rows.length === 0

  return (
    <section className="monthly-report">

      <div className="report-hero">
        <div>
          <span className="eyebrow">{localize("Sleep blanket · Monthly report")}</span>

          <h2>{localize("Monthly sleep report")}</h2>

          <p className="report-period">
            {localize(periodLabel)}
            <span />
            {localize(summary.recordedNights)}{localize(" of")}{localize(' ')}
            {localize(summary.nightsInPeriod)}{localize(" nights recorded")}</p>
        </div>

        <div className="resident-card report-resident-context">
          <LanguageToggle
            language={language}
            onChange={onLanguageChange}
          />

          <div className="resident-device">
            <em>
              <i /> {localize(dataStatus)}
            </em>
          </div>
        </div>
      </div>

      <div className="report-toolbar">
        <div className="report-range">
          <span className="calendar-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
              <rect x="3.5" y="5" width="17" height="15.5" rx="2.5" />
              <path d="M8 3.5v3.5M16 3.5v3.5M3.5 10h17" />
            </svg>
          </span>

          <input type="month" className="month-select" aria-label={localize("Reporting month")} value={month} onChange={(e) => { if (e.target.value) selectMonth(e.target.value) }} />

          <span className="range-label">{localize("Monthly")}</span>
        </div>

        <div className="report-actions">
          <span className="updated-label">{localize("Last loaded: ")}{localize(lastUpdated ? lastUpdated.toLocaleString(zh ? 'zh-CN' : 'en-AU') : '—')}
          </span>

          <button
            type="button"
            className="icon-btn"
            title={localize("Refresh report")}
            disabled={waitingForData}
            onClick={() =>
              setRefreshKey(
                (key) => key + 1
              )
            }
          >
            ↻
          </button>

          <button
            type="button"
            className="btn export-btn"
            onClick={() => window.print()}
            disabled={exportDisabled}
          >{localize("Export / Print")}</button>

          <button
            type="button"
            className="btn"
            disabled={exportDisabled}
            onClick={() =>
              downloadCsv(rows)
            }
          >{localize("Download CSV")}</button>
        </div>
      </div>

      <div className={activePage === 'overview' ? '' : 'report-page-hidden'}>
      <div className="monthly-summary" role="status">
        <span className="summary-pulse" />
        <p><b>{localize(zh ? '上月个人基线' : 'Previous-month personal baseline')}</b>{localize(' ')}{localize(baselineMessage)}</p>
      </div>

      <div className="section-head report-section-head">
        <div>
          <span className="eyebrow">{localize("Monthly overview")}</span>

          <h3>{localize("Sleep at a glance")}</h3>
        </div>

        <span className="baseline-note">
          {localize(zh ? '本月平均值对照上月个人基线' : 'Month average vs previous-month baseline')}
        </span>
      </div>

      <div className="summary-grid enhanced-summary-grid">

        <div className="summary-card">
          <div className="s-lbl">{localize("Avg sleep duration")}</div>

          <div className="s-val">
            {localize(summary.avgDuration)}
          </div>

          <Trend tone={sleepDeltaTone(overviewComparison?.sleep_duration_min)}>
            {localize(formatSleepBaselineDelta(overviewComparison, 'sleep_duration_min', zh))}
          </Trend>
        </div>

        <div className="summary-card">
          <div className="s-lbl">{localize("Avg sleep score")}</div>

          <div className="s-val">
            {localize(summary.avgScore)}
          </div>

          <Trend tone={sleepDeltaTone(overviewComparison?.sleep_score)}>
            {localize(formatSleepBaselineDelta(overviewComparison, 'sleep_score', zh))}
          </Trend>
        </div>

        <div className="summary-card">
          <div className="s-lbl">{localize("Avg sleep efficiency")}</div>

          <div className="s-val">
            {localize(summary.avgEfficiency)}
            <span className="unit">%</span>
          </div>

          <Trend tone={sleepDeltaTone(overviewComparison?.sleep_efficiency)}>
            {localize(formatSleepBaselineDelta(overviewComparison, 'sleep_efficiency', zh))}
          </Trend>
        </div>

        <div className="summary-card">
          <div className="s-lbl">{localize("Avg heart rate")}</div>

          <div className="s-val">
            {localize(summary.avgHr)}
            <span className="unit">{localize("bpm")}</span>
          </div>

          <Trend tone={sleepDeltaTone(overviewComparison?.avg_heart_rate)}>
            {localize(formatSleepBaselineDelta(overviewComparison, 'avg_heart_rate', zh))}
          </Trend>
        </div>

        <div className="summary-card">
          <div className="s-lbl">{localize("Avg respiratory rate")}</div>

          <div className="s-val">
            {localize(summary.avgRr)}
            <span className="unit">{localize("br/min")}</span>
          </div>

          <Trend tone={sleepDeltaTone(overviewComparison?.avg_respiratory_rate)}>
            {localize(formatSleepBaselineDelta(overviewComparison, 'avg_respiratory_rate', zh))}
          </Trend>
        </div>

        <div className="summary-card apnea-summary">
          <div className="s-lbl">{localize("Apnea-related events")}</div>

          <div className="s-val">
            {localize(summary.totalApnea)}
          </div>

          <Trend tone={sleepDeltaTone(overviewComparison?.apnea_count, true)}>
            {localize(formatSleepBaselineDelta(overviewComparison, 'apnea_count', zh))}
          </Trend>
        </div>
      </div>
      </div>

      <div className={activePage === 'trends' ? '' : 'report-page-hidden'}>
      <div className="section-head report-section-head">
        <div>
          <span className="eyebrow">{localize("Sleep trends")}</span>

          <h3>{localize("Patterns across the month")}</h3>
        </div>

        <span className="chart-hint">{localize("Daily values ·")}{localize(' ')}
          {localize(summary.recordedNights)}{localize(" records")}</span>
      </div>

      <ReportCharts rows={rows} />
      </div>

      <div className={activePage === 'records' ? '' : 'report-page-hidden'}>
      <div className="section-head report-section-head records-head">
        <div>
          <span className="eyebrow">{localize("Nightly records")}</span>

          <h3>{localize("Sleep details")}</h3>
        </div>

        <span className="chart-hint">{localize("Select a night to view device readings")}</span>
      </div>

      <div className="report-table-wrap">
        <div className="table-scroll">

          <table className="report-table compact-report-table">

            <thead>
              <tr>
                {localize([
                  ['date', 'Date'],
                  ['bedtime', 'Bedtime'],
                  ['wakeup', 'Wake-up'],
                  ['duration', 'Sleep duration'],
                  ['efficiency', 'Efficiency'],
                  ['score', 'Score'],
                  ['bedExits', 'Bed exits'],
                ].map(([key, label]) => (
                  <th key={key}>
                    <button
                      onClick={() =>
                        changeSort(key)
                      }
                    >
                      {localize(label)}
                      {localize(sortMark(key))}
                    </button>
                  </th>
                )))}

                <th>{localize("Status")}</th>
                <th aria-label={localize("Expand details")} />
              </tr>
            </thead>

            <tbody>
              {localize(pageRows.length === 0 && <tr><td colSpan="9">{localize(summaryMessage)}</td></tr>)}
              {localize(pageRows.map((row) => {
                const open = expanded === row.date
                const recordDate = row.date.replaceAll('/', '-')
                const record = currentRows.find((item) => item.date === recordDate)

                return (
                  <Fragment key={row.date}>
                    <tr
                      className={open ? 'is-expanded' : ''}
                      onClick={() =>
                        setExpanded(
                          open
                            ? null
                            : row.date
                        )
                      }
                    >
                      <td className="date-cell">
                        {localize(row.date)}
                      </td>

                      <td>
                        {localize(row.bedtime)}
                      </td>

                      <td>
                        {localize(row.wakeup)}
                      </td>

                      <td>
                        {localize(row.duration)}
                      </td>

                      <td>
                        {localize(row.efficiency)}
                      </td>

                      <td>
                        {localize(row.score)}
                      </td>

                      <td>
                        {localize(row.bedExits ?? '—')}
                      </td>

                      <td>
                        <span className="record-status normal">{localize("Recorded")}</span>
                      </td>

                      <td>
                        <button
                          className="expand-row"
                          aria-label={localize(`Show details for ${row.date}`)}
                        >
                          {localize(open
                            ? '−'
                            : '+')}
                        </button>
                      </td>
                    </tr>

                    {localize(open && (
                      <tr className="detail-row">
                        <td colSpan="9">
                          <SleepBaselineDetails record={record} baseline={baseline} language={language} baselineMessage={baselineMessage} />
                        </td>
                      </tr>
                    ))}
                  </Fragment>
                )
              }))}
            </tbody>
          </table>
        </div>

        <div className="table-pagination">
          <span>{localize("Showing")}{localize(' ')}
            {localize(rows.length ? page * PAGE_SIZE + 1 : 0)}–
            {localize(Math.min(
              (page + 1) * PAGE_SIZE,
              rows.length
            ))}{localize(' ')}{localize("of ")}{localize(rows.length)}{localize(" recorded nights")}</span>

          <div>
            <button
              disabled={page === 0}
              onClick={() =>
                setPage(
                  (value) => value - 1
                )
              }
            >{localize("Previous")}</button>

            <b>
              {localize(page + 1)} / {localize(pageCount)}
            </b>

            <button
              disabled={
                page >= pageCount - 1
              }
              onClick={() =>
                setPage(
                  (value) => value + 1
                )
              }
            >{localize("Next")}</button>
          </div>
        </div>
      </div>
      </div>

      <p className="report-disclaimer">{localize("For monitoring support only; not intended for medical diagnosis. Reported values summarise recorded device data and are not a clinical risk classification.")}</p>

    </section>
  )
}
